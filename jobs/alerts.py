"""Job alert emails: when a role goes live, email candidates whose profile matches it.

- "matches" (default): only if the match score is at least JOB_ALERT_MIN_SCORE.
- "all": every new role.
- "off": never.
Each candidate gets at most one email per role (JobAlert rows). Sending runs in a
background thread so publishing a role stays fast.
"""
import logging
import threading

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db import connection, transaction
from django.template.loader import render_to_string
from django.urls import reverse

from .matching import match
from .models import Job, JobAlert, Profile

log = logging.getLogger(__name__)
UNSUB_SALT = "job-alerts-off"


def delivers_email():
    """False while emails only go to the console/log (no email account connected)."""
    return "console" not in settings.EMAIL_BACKEND and "dummy" not in settings.EMAIL_BACKEND


def unsubscribe_token(user):
    return signing.dumps({"u": user.pk}, salt=UNSUB_SALT, compress=True)


def user_from_token(token):
    try:
        data = signing.loads(token, salt=UNSUB_SALT)  # no expiry: old emails keep working
    except signing.BadSignature:
        return None
    return get_user_model().objects.filter(pk=data.get("u")).first()


def recipients(job):
    """[(user, match_dict)] who should hear about this role and haven't yet."""
    if not job.is_accepting:
        return []
    already = set(JobAlert.objects.filter(job=job).values_list("user_id", flat=True))
    out = []
    profiles = (Profile.objects.select_related("user")
                .filter(user__is_active=True, user__is_staff=False, user__is_superuser=False)
                .exclude(user__email="").exclude(alert_level=Profile.AlertLevel.OFF)
                .exclude(user_id__in=already))
    for p in profiles:
        m = match(job, p)
        if p.alert_level == Profile.AlertLevel.ALL:
            out.append((p.user, m))
        elif m["score"] is not None and m["score"] >= settings.JOB_ALERT_MIN_SCORE:
            out.append((p.user, m))
    return out


def _message(job, user, m, base_url):
    profile = getattr(user, "profile", None)
    name = (profile.full_name if profile else "") or user.get_full_name() or ""
    job_url = base_url + job.get_absolute_url()
    unsub_url = base_url + reverse("jobs:alerts_off", args=[unsubscribe_token(user)])
    ctx = {
        "job": job, "name": name, "m": m, "job_url": job_url, "apply_url": job_url + "#apply",
        "profile_url": base_url + reverse("jobs:profile"), "unsub_url": unsub_url,
        "COMPANY_NAME": settings.COMPANY_NAME, "base_url": base_url,
    }
    score = f" ({m['score']}% match)" if m.get("score") is not None else ""
    subject = f"New role for you: {job.title} at {job.company_name}{score}"
    msg = EmailMultiAlternatives(
        subject, render_to_string("emails/job_alert.txt", ctx), None, [user.email],
        reply_to=[settings.EMAIL_REPLY_TO],
        headers={"List-Unsubscribe": f"<{unsub_url}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
    )
    msg.attach_alternative(render_to_string("emails/job_alert.html", ctx), "text/html")
    return msg


def send_job_alerts(job_id, base_url):
    """Send any alerts still due for this role. Safe to call repeatedly."""
    sent = 0
    try:
        job = Job.objects.filter(pk=job_id).first()
        if job is None:
            return 0
        if not delivers_email():
            # Not connected: emails would only be printed to the log. Don't mark anyone as
            # alerted, so they still get the email once email is set up.
            for user, m in recipients(job):
                _message(job, user, m, base_url).send()  # still logged, for checking the content
            return 0
        conn = get_connection()
        for user, m in recipients(job):
            alert, created = JobAlert.objects.get_or_create(user=user, job=job, defaults={"score": m["score"]})
            if not created:
                continue  # another run got there first
            try:
                conn.send_messages([_message(job, user, m, base_url)])
                sent += 1
            except Exception:  # keep going for everyone else; allow a retry later
                log.exception("Job alert to user %s for job %s failed", user.pk, job.pk)
                alert.delete()
    finally:
        if settings.JOB_ALERTS_ASYNC:
            connection.close()  # this thread's DB connection
    return sent


def send_pending_alerts(request):
    """Send alerts still due for every open role (e.g. after connecting email). Returns emails sent."""
    base_url = request.build_absolute_uri("/").rstrip("/")
    total = 0
    for job in Job.objects.filter(status=Job.Status.OPEN):
        if job.is_accepting:
            total += send_job_alerts(job.pk, base_url) or 0
    return total


def queue_job_alerts(job, request):
    """Call after a role is saved as open. Returns how many candidates will be emailed."""
    if job.status != Job.Status.OPEN or not job.is_accepting:
        return 0
    count = len(recipients(job))
    if not count:
        return 0
    base_url = request.build_absolute_uri("/").rstrip("/")
    if settings.JOB_ALERTS_ASYNC:
        transaction.on_commit(lambda: threading.Thread(
            target=send_job_alerts, args=(job.pk, base_url), daemon=True).start())
    else:
        send_job_alerts(job.pk, base_url)
    return count
