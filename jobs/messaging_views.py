"""Two-way messages between the company (staff) and candidates."""
from django.conf import settings
from django.contrib import messages as flash
from .decorators import staff_required
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import Application, Conversation, Job, Message, Profile
from .utils import whatsapp_number  # noqa: F401  (re-exported for templates/tags)

User = get_user_model()
MAX_LEN = 4000


def _read_body(request):
    body = (request.POST.get("body") or "").strip()
    return body[:MAX_LEN]


def _render_messages(request, msgs, viewer_is_staff):
    return render_to_string("messaging/_messages.html", {
        "msgs": msgs, "viewer_is_staff": viewer_is_staff,
    }, request=request)


def _poll(request, convo, viewer_is_staff):
    after = request.GET.get("after", "0")
    after = int(after) if after.isdigit() else 0
    new = list(convo.messages.filter(id__gt=after).select_related("sender", "job")) if convo else []
    if new and convo:
        _mark_read(convo, viewer_is_staff)
    return JsonResponse({
        "html": _render_messages(request, new, viewer_is_staff) if new else "",
        "last_id": new[-1].id if new else after,
    })


def _mark_read(convo, viewer_is_staff):
    field = "staff_last_read_at" if viewer_is_staff else "candidate_last_read_at"
    setattr(convo, field, timezone.now())
    convo.save(update_fields=[field])


def _notify(request, msg, had_unread):
    """Email the other side, once per batch of unread messages."""
    if had_unread:
        return
    convo = msg.conversation
    candidate = convo.candidate
    name = getattr(getattr(candidate, "profile", None), "full_name", "") or candidate.get_full_name() or candidate.email
    about = f"\n\nAbout: {msg.job.title}" if msg.job else ""
    if msg.from_staff:
        if not candidate.email:
            return
        link = request.build_absolute_uri(reverse("jobs:messages"))
        subject = f"New message from {settings.COMPANY_NAME}"
        body = (f"Hi {name},\n\n{settings.COMPANY_NAME} sent you a message:{about}\n\n{msg.body}\n\n"
                f"Read and reply here: {link}")
        to = [candidate.email]
    else:
        link = request.build_absolute_uri(reverse("dashboard:thread", args=[candidate.pk]))
        subject = f"New message from {name}"
        body = f"{name} ({candidate.email}) wrote:{about}\n\n{msg.body}\n\nReply here: {link}"
        to = [settings.COMPANY_EMAIL]
    send_mail(subject, body, None, to, fail_silently=True)


def _send(request, convo, sender, from_staff, job=None):
    body = _read_body(request)
    if not body:
        return None
    unread = convo.unread_for_staff() if not from_staff else convo.unread_for_candidate()
    had_unread = unread.exists()
    msg = Message.objects.create(conversation=convo, sender=sender, from_staff=from_staff, job=job, body=body)
    convo.updated_at = msg.created_at
    # Sending a message means you've read the thread.
    if from_staff:
        convo.staff_last_read_at = msg.created_at
    else:
        convo.candidate_last_read_at = msg.created_at
    convo.save(update_fields=["updated_at", "staff_last_read_at", "candidate_last_read_at"])
    _notify(request, msg, had_unread)
    return msg


# ---------------------------------------------------------------- candidate

@login_required
def candidate_thread(request):
    if request.user.is_staff:
        return redirect("dashboard:inbox")
    convo = Conversation.objects.filter(candidate=request.user).first()
    if request.method == "POST" and _read_body(request):
        convo = convo or Conversation.objects.create(candidate=request.user)
        job_id = request.POST.get("job", "")
        job = Job.objects.filter(pk=job_id).first() if job_id.isdigit() else None
        if _send(request, convo, request.user, from_staff=False, job=job):
            return redirect(f"{reverse('jobs:messages')}#latest")
    elif request.method == "POST":
        flash.error(request, "Write a message before sending.")
    msgs = convo.messages.select_related("sender", "job") if convo else []
    if convo:
        _mark_read(convo, viewer_is_staff=False)
    about = request.GET.get("job", "")
    about_job = Job.objects.filter(pk=about).exclude(status=Job.Status.DRAFT).first() if about.isdigit() else None
    # Roles they can tag: ones they applied to, plus the role they came from.
    choices = list(Job.objects.filter(applications__user=request.user).distinct()[:20])
    if about_job and about_job not in choices:
        choices.insert(0, about_job)
    return render(request, "messaging/candidate_thread.html", {
        "convo": convo,
        "msgs": msgs,
        "about_job": about_job,
        "job_choices": choices,
        "poll_url": reverse("jobs:messages_poll"),
    })


@login_required
def candidate_poll(request):
    convo = Conversation.objects.filter(candidate=request.user).first()
    return _poll(request, convo, viewer_is_staff=False)


# ---------------------------------------------------------------- staff

@staff_required
def inbox(request):
    last = Message.objects.filter(conversation=OuterRef("pk")).order_by("-created_at", "-id")
    convos = (Conversation.objects.select_related("candidate", "candidate__profile")
              .annotate(last_body=Subquery(last.values("body")[:1]),
                        last_from_staff=Subquery(last.values("from_staff")[:1]),
                        unread=Count("messages", filter=Q(messages__from_staff=False) & (
                            Q(staff_last_read_at__isnull=True) | Q(messages__created_at__gt=F("staff_last_read_at")))))
              .filter(last_body__isnull=False))
    show = request.GET.get("show", "")
    if show == "unread":
        convos = convos.filter(unread__gt=0)

    q = request.GET.get("q", "").strip()
    people = []
    if q:
        people = (User.objects.filter(is_staff=False)
                  .filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
                          | Q(profile__full_name__icontains=q) | Q(profile__phone__icontains=q))
                  .select_related("profile").distinct()[:20])
    return render(request, "messaging/inbox.html", {
        "convos": convos, "show": show, "q": q, "people": people,
    })


@staff_required
def staff_thread(request, user_id):
    candidate = get_object_or_404(User, pk=user_id, is_staff=False)
    profile, _ = Profile.objects.get_or_create(user=candidate)
    convo = Conversation.objects.filter(candidate=candidate).first()
    if request.method == "POST" and _read_body(request):
        convo = convo or Conversation.objects.create(candidate=candidate)
        job_id = request.POST.get("job", "")
        job = Job.objects.filter(pk=job_id).first() if job_id.isdigit() else None
        if _send(request, convo, request.user, from_staff=True, job=job):
            return redirect(f"{reverse('dashboard:thread', args=[candidate.pk])}#latest")
    elif request.method == "POST":
        flash.error(request, "Write a message before sending.")
    if convo:
        _mark_read(convo, viewer_is_staff=True)
    applied = {}  # latest application per role, newest first
    for a in Application.objects.filter(user=candidate).select_related("job").order_by("-created_at"):
        applied.setdefault(a.job_id, a)
    applied = list(applied.values())
    about = request.GET.get("job", "")
    return render(request, "messaging/staff_thread.html", {
        "candidate": candidate,
        "profile": profile,
        "convo": convo,
        "msgs": convo.messages.select_related("sender", "job") if convo else [],
        "applied": applied,
        "jobs": Job.objects.order_by("-created_at").only("id", "title", "location")[:100],
        "about_job_id": int(about) if about.isdigit() else (applied[0].job_id if applied else None),
        "whatsapp": whatsapp_number(profile.phone),
        "resumes": candidate.resumes.all(),
        "poll_url": reverse("dashboard:thread_poll", args=[candidate.pk]),
    })


@staff_required
def staff_poll(request, user_id):
    convo = Conversation.objects.filter(candidate_id=user_id).first()
    return _poll(request, convo, viewer_is_staff=True)


def unread_counts(user):
    """Used by the context processor for nav badges."""
    if not user.is_authenticated:
        return 0
    if user.is_staff:
        return (Conversation.objects.filter(messages__from_staff=False)
                .filter(Q(staff_last_read_at__isnull=True) | Q(messages__created_at__gt=F("staff_last_read_at")))
                .distinct().count())
    convo = Conversation.objects.filter(candidate=user).first()
    return convo.unread_for_candidate().count() if convo else 0
