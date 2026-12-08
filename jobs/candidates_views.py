"""Staff management of candidate accounts: view, suspend/reactivate, remove."""
from django.contrib import messages
from .decorators import staff_required
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .utils import whatsapp_number
from .models import Application, Conversation, Profile, SavedJob

User = get_user_model()


def _candidates():
    return User.objects.filter(is_staff=False, is_superuser=False)


def _sign_in_methods(user):
    providers = {a.provider for a in user.socialaccount_set.all()}
    names = [label for key, label in (("google", "Google"), ("linkedin", "LinkedIn")) if key in providers]
    if user.has_usable_password():
        names.append("Email")
    return names or ["Email"]


def _end_sessions(user):
    """Sign the user out everywhere. Sessions are few, so a scan is fine here."""
    uid = str(user.pk)
    for s in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        if s.get_decoded().get("_auth_user_id") == uid:
            s.delete()


@staff_required
def candidate_list(request):
    users = (_candidates().select_related("profile")
             .prefetch_related("socialaccount_set")
             .annotate(app_count=Count("applications", distinct=True)))
    status = request.GET.get("status", "")
    if status == "active":
        users = users.filter(is_active=True)
    elif status == "suspended":
        users = users.filter(is_active=False)
    q = request.GET.get("q", "").strip()
    if q:
        users = users.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
                             | Q(profile__full_name__icontains=q) | Q(profile__phone__icontains=q)
                             | Q(profile__skills__icontains=q))
    users = users.order_by("-date_joined")
    page = Paginator(users, 25).get_page(request.GET.get("page"))
    for u in page.object_list:
        u.methods = _sign_in_methods(u)
    base = _candidates()
    return render(request, "dashboard/candidates.html", {
        "page": page, "status": status, "q": q,
        "counts": {"all": base.count(), "active": base.filter(is_active=True).count(),
                   "suspended": base.filter(is_active=False).count()},
    })


@staff_required
def candidate_detail(request, pk):
    user = get_object_or_404(_candidates().prefetch_related("socialaccount_set"), pk=pk)
    profile, _ = Profile.objects.get_or_create(user=user)
    convo = Conversation.objects.filter(candidate=user).annotate(n=Count("messages")).first()
    return render(request, "dashboard/candidate_detail.html", {
        "member": user,
        "profile": profile,
        "methods": _sign_in_methods(user),
        "applications": Application.objects.filter(user=user).select_related("job", "resume")[:50],
        "resumes": user.resumes.all(),
        "saved": SavedJob.objects.filter(user=user).select_related("job")[:50],
        "message_count": convo.n if convo else 0,
        "whatsapp": whatsapp_number(profile.phone),
    })


@staff_required
@require_POST
def candidate_status(request, pk):
    user = get_object_or_404(_candidates(), pk=pk)
    profile, _ = Profile.objects.get_or_create(user=user)
    name = profile.full_name or user.email or user.get_username()
    action = request.POST.get("action")
    if action == "suspend":
        user.is_active = False
        user.save(update_fields=["is_active"])
        profile.suspended_at = timezone.now()
        profile.suspension_note = (request.POST.get("note") or "").strip()[:300]
        profile.save(update_fields=["suspended_at", "suspension_note"])
        _end_sessions(user)
        messages.success(request, f"Suspended {name}. They've been signed out and can't sign in until you reactivate them.")
    elif action == "reactivate":
        user.is_active = True
        user.save(update_fields=["is_active"])
        profile.suspended_at = None
        profile.suspension_note = ""
        profile.save(update_fields=["suspended_at", "suspension_note"])
        messages.success(request, f"Reactivated {name}. They can sign in again.")
    return redirect(_back(request, pk))


@staff_required
@require_POST
def candidate_remove(request, pk):
    user = get_object_or_404(_candidates(), pk=pk)
    profile = Profile.objects.filter(user=user).first()
    name = (profile.full_name if profile else "") or user.email or user.get_username()
    # Application rows keep the candidate's name/email, so remove them with the account.
    Application.objects.filter(user=user).delete()
    _end_sessions(user)
    user.delete()  # cascades: profile, resumes (+ files), saved jobs, conversation + messages, social logins
    messages.success(request, f"Removed {name} and all their data.")
    return redirect("dashboard:candidates")


def _back(request, pk):
    nxt = request.POST.get("next", "")
    if nxt.startswith(reverse("dashboard:home")) and not nxt.startswith("//"):
        return nxt
    return reverse("dashboard:candidate", args=[pk])
