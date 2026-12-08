import json
from datetime import timedelta

from django.contrib import messages
from .decorators import staff_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST
from urllib.parse import urlencode

from .emailing import PLACEHOLDER_HELP, build_email, candidate_context
from .alerts import queue_job_alerts, user_from_token
from .matching import deck, match
from .phone import choices as phone_choices, split_phone
from .forms import JobForm, ProfileForm, ResumeUploadForm
from .models import RESUME_MAX_COUNT, Application, Job, Profile, SavedJob


def _open_jobs():
    today = timezone.localdate()
    return Job.objects.filter(status=Job.Status.OPEN).filter(Q(closes_on__isnull=True) | Q(closes_on__gte=today))


def _profile_for(user):
    if not user.is_authenticated:
        return None
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


def _resume_url(request, resume):
    """Private share link included in the application: opens for whoever receives it,
    but is an unguessable hash, not an id."""
    if not resume.share_token:
        resume.save()  # creates the token
    return request.build_absolute_uri(resume.share_path())


def _candidate_ctx(request, profile):
    ctx = candidate_context(request.user, profile)
    # An uploaded active resume wins over a pasted resume link.
    if profile and profile.active_resume_id:
        ctx["resume"] = _resume_url(request, profile.active_resume)
    return ctx


def _matches_for(user, profile, jobs):
    """{job_id: match} for a signed-in candidate with profile details; {} otherwise."""
    if not (user.is_authenticated and not user.is_staff and profile):
        return {}
    out = {j.pk: match(j, profile) for j in jobs}
    return {k: v for k, v in out.items() if v["score"] is not None}


def _saved_ids(user):
    if not user.is_authenticated:
        return set()
    return set(SavedJob.objects.filter(user=user).values_list("job_id", flat=True))


# ---------------------------------------------------------------- public

def job_list(request):
    jobs = _open_jobs()
    q = request.GET.get("q", "").strip()
    location = request.GET.get("location", "").strip()
    mode = request.GET.get("mode", "")
    etype = request.GET.get("type", "")
    if q:
        jobs = jobs.filter(Q(title__icontains=q) | Q(skills__icontains=q) | Q(department__icontains=q)
                           | Q(company__icontains=q) | Q(summary__icontains=q))
    if location:
        jobs = jobs.filter(location__icontains=location)
    if mode in Job.WorkMode.values:
        jobs = jobs.filter(work_mode=mode)
    if etype in Job.EmploymentType.values:
        jobs = jobs.filter(employment_type=etype)

    page = Paginator(jobs, 12).get_page(request.GET.get("page"))
    profile = _profile_for(request.user)
    match_deck = deck(list(_open_jobs()[:30]), profile if (profile and not request.user.is_staff) else None)
    return render(request, "jobs/job_list.html", {
        "page": page,
        "matches": _matches_for(request.user, profile, page.object_list),
        "deck": match_deck,
        "deck_scored": any(c["score"] is not None for c in match_deck),
        "profile": profile,
        "saved_ids": _saved_ids(request.user),
        "total_open": _open_jobs().count(),
        "q": q, "location": location, "mode": mode, "etype": etype,
        "work_modes": Job.WorkMode.choices,
        "employment_types": Job.EmploymentType.choices,
        "filtered": any([q, location, mode, etype]),
    })


def job_detail(request, slug):
    job = get_object_or_404(Job, slug=slug)
    if job.status == Job.Status.DRAFT and not request.user.is_staff:
        raise Http404
    profile = _profile_for(request.user)
    ctx = _candidate_ctx(request, profile)
    subject, body = build_email(job, ctx)
    phone_cc, phone_local = split_phone(ctx["phone"])
    apply_data = {
        "to": job.apply_email if job.accepts_email else "",
        "cc": job.cc_email if job.accepts_email else "",
        "whatsapp": job.whatsapp_digits if job.accepts_whatsapp else "",
        "subjectTemplate": job.email_subject,
        "bodyTemplate": job.email_body,
        "job": {"job_title": job.title, "company": job.company_name,
                "job_location": job.location},
        "candidate": ctx,
        "trackUrl": reverse("jobs:track", args=[job.slug]),
        "resumes": [],
    }
    resumes = list(request.user.resumes.all()) if request.user.is_authenticated else []
    for r in resumes:
        apply_data["resumes"].append({"id": r.pk, "title": r.title, "url": _resume_url(request, r)})
    if profile and profile.resume_link:
        apply_data["resumes"].append({"id": "", "title": "My resume link", "url": profile.resume_link})
    related = _open_jobs().exclude(pk=job.pk).filter(
        Q(department=job.department) | Q(location=job.location)
    )[:3] if job.department or job.location else []
    return render(request, "jobs/job_detail.html", {
        "job": job,
        "profile": profile,
        "subject": subject,
        "body": body,
        "apply_data": apply_data,
        "profile_has_details": bool(profile and (profile.phone or profile.current_role or profile.experience)),
        "related": related,
        "saved_ids": _saved_ids(request.user),
        "my_match": _matches_for(request.user, profile, [job]).get(job.pk),
        "resumes": resumes,
        "active_resume_id": profile.active_resume_id if profile else None,
        "country_codes": phone_choices(),
        "phone_cc": phone_cc,
        "phone_local": phone_local,
    })


@csrf_exempt  # sent with navigator.sendBeacon, which cannot set the CSRF header; it only logs a count
@require_POST
def track_apply(request, slug):
    job = get_object_or_404(Job, slug=slug)
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        data = {}
    method = data.get("method")
    if method not in Application.Method.values or method == Application.Method.LINK:
        return JsonResponse({"ok": False}, status=400)
    _log(request, job, method, data)
    return JsonResponse({"ok": True})


def apply_link(request, slug):
    job = get_object_or_404(Job, slug=slug)
    if not job.accepts_link:
        raise Http404
    _log(request, job, Application.Method.LINK, {})
    return HttpResponseRedirect(job.apply_url)


def _log(request, job, method, data):
    user = request.user if request.user.is_authenticated else None
    # Count one apply per person/session per job per method per day.
    key = f"applied:{job.pk}:{method}:{timezone.localdate()}"
    if request.session.get(key):
        return
    request.session[key] = True
    profile = _profile_for(request.user)
    resume = None
    if user:
        rid = str(data.get("resume_id") or "")
        resume = (user.resumes.filter(pk=rid).first() if rid.isdigit() else None) or \
            (profile.active_resume if profile else None)
    Application.objects.create(
        job=job, user=user, method=method, resume=resume,
        name=(data.get("name") or (profile.full_name if profile else "") or "")[:120],
        email=(data.get("email") or (user.email if user else "") or "")[:254],
        phone=(data.get("phone") or (profile.phone if profile else "") or "")[:30],
    )


def _safe_next(url):
    return url if url and url.startswith("/") and not url.startswith("//") else ""


@require_http_methods(["GET", "POST"])
def toggle_save(request, slug):
    """POST toggles a saved job. GET only ever saves: it is where sign-in
    returns a signed-out user who pressed Save, so the save isn't lost."""
    job = get_object_or_404(Job, slug=slug)
    wants_json = request.headers.get("Accept", "").startswith("application/json")
    back = _safe_next(request.POST.get("next") or request.GET.get("next")) or job.get_absolute_url()
    if not request.user.is_authenticated:
        after = f"{reverse('jobs:save', args=[job.slug])}?{urlencode({'next': back})}"
        login = f"{reverse('account_login')}?{urlencode({'next': after})}"
        if wants_json:
            return JsonResponse({"login": login}, status=401)
        return redirect(login)
    saved, created = SavedJob.objects.get_or_create(user=request.user, job=job)
    if request.method == "POST" and not created:
        saved.delete()
    elif request.method == "GET":
        created = True
    if wants_json:
        return JsonResponse({"saved": created, "count": request.user.saved_jobs.count()})
    messages.success(request, f"Saved “{job.title}”." if created else f"Removed “{job.title}” from saved jobs.")
    return redirect(back)


@login_required
def saved_jobs(request):
    saves = SavedJob.objects.filter(user=request.user).select_related("job")
    return render(request, "jobs/saved.html", {
        "saves": saves,
        "matches": _matches_for(request.user, _profile_for(request.user), [s.job for s in saves]),
        "saved_ids": {s.job_id for s in saves},
    })


@login_required
def profile_edit(request):
    profile = _profile_for(request.user)
    next_url = request.GET.get("next") or request.POST.get("next") or ""
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = ""
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile saved. Your details will fill in every application email.")
            return redirect(next_url or "jobs:profile")
    else:
        form = ProfileForm(instance=profile, user=request.user)
    return render(request, "jobs/profile.html", {
        "form": form, "profile": profile, "next": next_url,
        "resumes": request.user.resumes.all(),
        "upload_form": ResumeUploadForm(user=request.user),
        "resume_limit": RESUME_MAX_COUNT,
    })


# ---------------------------------------------------------------- dashboard

@staff_required
def dashboard(request):
    now = timezone.now()
    week_ago = now - timedelta(days=7)
    jobs = Job.objects.annotate(
        apply_count=Count("applications"),
        week_count=Count("applications", filter=Q(applications__created_at__gte=week_ago)),
    )
    status = request.GET.get("status", "")
    if status in Job.Status.values:
        jobs = jobs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        jobs = jobs.filter(Q(title__icontains=q) | Q(location__icontains=q) | Q(company__icontains=q))
    jobs = jobs.order_by("-created_at")

    apps = Application.objects.all()
    by_method = dict(apps.values_list("method").annotate(n=Count("id")))
    return render(request, "dashboard/home.html", {
        "jobs": jobs,
        "status": status,
        "q": q,
        "statuses": Job.Status.choices,
        "stats": {
            "open": Job.objects.filter(status=Job.Status.OPEN).count(),
            "total_applies": apps.count(),
            "week_applies": apps.filter(created_at__gte=week_ago).count(),
            "candidates": Profile.objects.exclude(full_name="").count(),
        },
        "by_method": [(label, by_method.get(value, 0)) for value, label in Application.Method.choices],
        "recent": apps.select_related("job", "user")[:8],
    })


@staff_required
def job_create(request):
    form = JobForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        job = form.save(commit=False)
        job.created_by = request.user
        job.save()
        messages.success(request, (f"Published “{job.title}”." if job.status == Job.Status.OPEN
                                   else f"Saved “{job.title}” as {job.get_status_display().lower()}.")
                         + _alert_note(queue_job_alerts(job, request)))
        return redirect("dashboard:home")
    return render(request, "dashboard/job_form.html", {"form": form, "placeholders": PLACEHOLDER_HELP})


@staff_required
def job_edit(request, pk):
    job = get_object_or_404(Job, pk=pk)
    form = JobForm(request.POST or None, instance=job)
    if request.method == "POST" and form.is_valid():
        job = form.save()
        # Alerts only go to candidates who haven't heard about this role yet.
        messages.success(request, f"Saved changes to “{job.title}”." + _alert_note(queue_job_alerts(job, request)))
        return redirect("dashboard:home")
    return render(request, "dashboard/job_form.html", {"form": form, "job": job, "placeholders": PLACEHOLDER_HELP})


@staff_required
@require_POST
def job_status(request, pk):
    job = get_object_or_404(Job, pk=pk)
    new = request.POST.get("status")
    if new in Job.Status.values:
        job.status = new
        job.save(update_fields=["status", "updated_at"])
        messages.success(request, f"“{job.title}” is now {job.get_status_display().lower()}."
                         + _alert_note(queue_job_alerts(job, request)))
    return redirect(request.POST.get("next") or "dashboard:home")


@staff_required
@require_POST
def job_duplicate(request, pk):
    job = get_object_or_404(Job, pk=pk)
    job.pk, job.slug, job.status = None, "", Job.Status.DRAFT
    job.title = f"{job.title} (copy)"
    job.created_by = request.user
    job.save()
    messages.success(request, "Copied as a draft. Edit it and set status to Open to publish.")
    return redirect("dashboard:job_edit", pk=job.pk)


@staff_required
@require_POST
def job_delete(request, pk):
    job = get_object_or_404(Job, pk=pk)
    title = job.title
    job.delete()  # also removes its application records and saves; messages keep their text
    messages.success(request, f"Deleted “{title}”.")
    back = request.POST.get("next", "")
    if back.startswith(reverse("dashboard:home")) and not back.startswith("//"):
        return redirect(back)
    return redirect("dashboard:home")


@staff_required
def applications(request):
    apps = Application.objects.select_related("job", "user", "user__profile", "resume")
    job_id = request.GET.get("job")
    method = request.GET.get("method", "")
    job = None
    if job_id and job_id.isdigit():
        job = get_object_or_404(Job, pk=job_id)
        apps = apps.filter(job=job)
    if method in Application.Method.values:
        apps = apps.filter(method=method)
    page = Paginator(apps, 30).get_page(request.GET.get("page"))
    return render(request, "dashboard/applications.html", {
        "page": page, "job": job, "method": method,
        "methods": Application.Method.choices,
        "jobs": Job.objects.order_by("title").only("id", "title", "location"),
    })


@staff_required
def resume(request, pk):
    """Old-style link: the candidate's current active resume."""
    from .resume_views import serve
    profile = get_object_or_404(Profile, pk=pk)
    if not profile.active_resume_id:
        raise Http404
    return serve(profile.active_resume)


# ---------------------------------------------------------------- error pages

def page_not_found(request, exception=None):
    path = request.path
    return render(request, "404.html", {
        "missing_job": path.startswith("/jobs/"),
        "open_jobs": _open_jobs()[:3],
    }, status=404)


def server_error(request):
    """Rendered with a bare context: the site may be half-broken when this runs."""
    from django.conf import settings
    from django.http import HttpResponseServerError
    from django.template import loader
    try:
        html = loader.get_template("500.html").render({
            "COMPANY_NAME": settings.COMPANY_NAME, "COMPANY_EMAIL": settings.COMPANY_EMAIL,
        })
    except Exception:  # never fail while reporting a failure
        html = "<h1>Something went wrong</h1><p>Please try again in a minute.</p>"
    return HttpResponseServerError(html)



def _alert_note(count):
    if not count:
        return ""
    from .alerts import delivers_email
    who = f"{count} candidate{'s' if count != 1 else ''}"
    if delivers_email():
        return f" Emailing {who} about it."
    return f" {who.capitalize()} will get a job alert once email is connected (Dashboard, Email)."


@staff_required
def email_settings(request):
    """Is email connected? Send a test email; send job alerts that are still due."""
    from django.conf import settings as dj
    from django.core.mail import EmailMessage
    from .alerts import delivers_email, recipients, send_pending_alerts
    connected = delivers_email()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "test":
            to = (request.POST.get("to") or request.user.email or "").strip()
            if not to:
                messages.error(request, "Add an email address to send the test to.")
            else:
                try:
                    EmailMessage(f"Test email from {dj.COMPANY_NAME}",
                                 f"This is a test from your {dj.COMPANY_NAME} careers site. If you can read it, email works.",
                                 None, [to], reply_to=[dj.EMAIL_REPLY_TO]).send(fail_silently=False)
                    if connected:
                        messages.success(request, f"Sent a test email to {to}. Check the inbox (and spam).")
                    else:
                        messages.warning(request, "Email isn't connected yet, so the test was only written to logs/server.log.")
                except Exception as exc:  # show the provider's reason in plain words
                    messages.error(request, _smtp_hint(exc))
        elif action == "pending":
            if not connected:
                messages.warning(request, "Connect email first. Then press this again to send the job alerts that are waiting.")
            else:
                try:
                    n = send_pending_alerts(request)
                    messages.success(request, f"Sent {n} job alert email{'s' if n != 1 else ''}." if n else "No job alerts are waiting.")
                except Exception as exc:
                    messages.error(request, _smtp_hint(exc))
        return redirect("dashboard:email")
    waiting = sum(len(recipients(j)) for j in _open_jobs())
    return render(request, "dashboard/email.html", {
        "connected": connected, "host": dj.EMAIL_HOST, "smtp_user": dj.EMAIL_HOST_USER, "port": dj.EMAIL_PORT,
        "from_email": dj.DEFAULT_FROM_EMAIL, "reply_to": dj.EMAIL_REPLY_TO, "waiting": waiting,
    })


def _smtp_hint(exc):
    text = f"{exc.__class__.__name__}: {exc}"
    low = text.lower()
    if "authentication" in low or "535" in low or "username and password not accepted" in low:
        return ("The email server rejected the login. For Gmail, use an App Password (Google Account, Security, "
                "2-Step Verification, App passwords), not your normal password.")
    if "timed out" in low or "connection refused" in low or "nodename" in low or "name or service" in low:
        return "Couldn't reach the email server. Check EMAIL_HOST and EMAIL_PORT in .env (Gmail: smtp.gmail.com, 587)."
    return f"Sending failed: {text[:200]}"


@csrf_exempt  # one-click unsubscribe from email apps (RFC 8058) posts without a CSRF token
def alerts_off(request, token):
    """Unsubscribe link in job alert emails. Works without signing in.
    GET shows a confirm button so link scanners can't unsubscribe people by accident."""
    user = user_from_token(token)
    if user is None:
        raise Http404("This link isn't valid any more.")
    profile = _profile_for(user) or Profile.objects.get_or_create(user=user)[0]
    if request.method == "POST":
        profile.alert_level = Profile.AlertLevel.OFF
        profile.save(update_fields=["alert_level"])
        return render(request, "jobs/alerts_off.html", {"done": True, "email": user.email})
    return render(request, "jobs/alerts_off.html", {"done": False, "email": user.email,
                                                    "already_off": profile.alert_level == Profile.AlertLevel.OFF})


# ---------------------------------------------------------------- share previews

def _share_chips(job):
    return (job.location, job.get_work_mode_display(), job.get_employment_type_display(), job.salary)


def job_share_image(request, slug):
    """Preview picture for shared job links (og:image)."""
    from django.conf import settings
    from django.http import HttpResponse
    from .share_image import job_image
    job = get_object_or_404(Job, slug=slug)
    if job.status == Job.Status.DRAFT and not request.user.is_staff:
        raise Http404
    data = job_image(job.pk, job.updated_at.isoformat(), job.title, job.company_name,
                     tuple(_share_chips(job)), request.get_host(), settings.COMPANY_NAME)
    resp = HttpResponse(data, content_type="image/jpeg")
    resp["Cache-Control"] = "public, max-age=86400"
    return resp


def site_share_image(request):
    from django.conf import settings
    from django.http import HttpResponse
    from .share_image import job_image
    n = _open_jobs().count()
    data = job_image(0, str(n), f"Open roles at {settings.COMPANY_NAME}", "",
                     (f"{n} open role{'s' if n != 1 else ''}", "Apply in one email", "WhatsApp too"),
                     request.get_host(), settings.COMPANY_NAME)
    resp = HttpResponse(data, content_type="image/jpeg")
    resp["Cache-Control"] = "public, max-age=3600"
    return resp
