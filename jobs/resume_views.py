"""Candidates manage several resumes; staff can open any of them."""
import re

from django.contrib import messages
from .decorators import staff_required
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from . import resume_parser
from .forms import ResumeUploadForm
from .models import Profile, Resume


def serve(resume, download=False):
    try:
        fh = resume.file.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("This file is no longer available.")
    # PDFs open in the browser; Word files download.
    return FileResponse(fh, filename=resume.filename, as_attachment=download or not resume.is_pdf)


def _back(request):
    nxt = request.POST.get("next", "")
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else "/profile/#resumes"


@login_required
@require_POST
def upload(request):
    form = ResumeUploadForm(request.POST, request.FILES, user=request.user)
    if form.is_valid():
        resume = form.save(commit=False)
        resume.user = request.user
        resume.title = form.cleaned_data["title"]
        resume.original_name = request.FILES["file"].name[:200]
        resume.size = request.FILES["file"].size
        resume.save()
        profile, _ = Profile.objects.get_or_create(user=request.user)
        first = profile.active_resume_id is None
        if first or request.POST.get("make_active"):
            profile.active_resume = resume
            profile.save(update_fields=["active_resume"])
        note = autofill_after_upload(request, resume, profile)
        messages.success(request, f"Uploaded “{resume.title}”." + (" It's your active resume." if first or request.POST.get("make_active") else "") + note)
    else:
        errors = [e for errs in form.errors.values() for e in errs]
        messages.error(request, errors[0] if errors else "That file couldn't be uploaded.")
    return redirect(_back(request))


@login_required
def view_own(request, pk):
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    return serve(resume, download=request.GET.get("download") == "1")


@login_required
@require_POST
def make_active(request, pk):
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    profile, _ = Profile.objects.get_or_create(user=request.user)
    profile.active_resume = resume
    profile.save(update_fields=["active_resume"])
    messages.success(request, f"“{resume.title}” is now your active resume.")
    return redirect(_back(request))


@login_required
@require_POST
def rename(request, pk):
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    title = " ".join((request.POST.get("title") or "").split())[:80]
    if title:
        resume.title = title
        resume.save(update_fields=["title"])
        messages.success(request, f"Renamed to “{title}”.")
    return redirect(_back(request))


@login_required
@require_POST
def delete(request, pk):
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    title = resume.title
    profile, _ = Profile.objects.get_or_create(user=request.user)
    was_active = profile.active_resume_id == resume.pk
    resume.delete()  # file removed by the post_delete signal
    if was_active:
        profile.active_resume = request.user.resumes.first()
        profile.save(update_fields=["active_resume"])
    msg = f"Deleted “{title}”."
    if was_active and profile.active_resume:
        msg += f" “{profile.active_resume.title}” is now your active resume."
    messages.success(request, msg)
    return redirect(_back(request))


@staff_required
def staff_view(request, pk):
    return serve(get_object_or_404(Resume, pk=pk), download=request.GET.get("download") == "1")


# ---------------------------------------------------------------- auto fill from resume

PROFILE_FIELDS = [f for f in resume_parser.FIELDS if f[0] != "email"]  # email comes from the sign-in account


def _known_skills():
    from .forms import skill_suggestions
    return skill_suggestions()


def _read(resume):
    with resume.file.open("rb") as fh:
        return resume_parser.read_resume(fh, resume.filename, _known_skills())


def _merge_skills(current, found):
    out, seen = [], set()
    for s in (current or "").split(",") + (found or "").split(","):
        s = " ".join(s.split())
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return ", ".join(out[:30])


def fill_empty_fields(profile, found):
    """Fill only fields the candidate hasn't filled yet. Returns the labels that were filled."""
    filled = []
    for key, label in PROFILE_FIELDS:
        value = (found.get(key) or "").strip()
        if value and not (getattr(profile, key) or "").strip():
            setattr(profile, key, value[: profile._meta.get_field(key).max_length or None])
            filled.append(label.lower())
    if filled:
        profile.save()
    return filled


def autofill_after_upload(request, resume, profile):
    try:
        found = _read(resume)
    except resume_parser.UnreadableResume as exc:
        return f" We couldn't read details from it automatically: {exc}"
    filled = fill_empty_fields(profile, found)
    if filled:
        return f" We filled in your {', '.join(filled[:-1]) + ' and ' + filled[-1] if len(filled) > 1 else filled[0]} from it. Check them below."
    if any(found.values()):
        return " Your profile already had these details. Use “Fill profile” on the resume to compare and update."
    return ""


@login_required
def autofill(request, pk):
    """Review what was found in a resume and choose which fields to use."""
    from django.shortcuts import render
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    profile, _ = Profile.objects.get_or_create(user=request.user)
    try:
        found = _read(resume)
    except resume_parser.UnreadableResume as exc:
        messages.error(request, f"We couldn't read “{resume.title}”: {exc} You can still type your details in.")
        return redirect("/profile/#resumes")

    if request.method == "POST":
        chosen = set(request.POST.getlist("use"))
        changed = []
        for key, label in PROFILE_FIELDS:
            if key in chosen and found.get(key):
                new = _merge_skills(profile.skills, found[key]) if key == "skills" else found[key]
                setattr(profile, key, new[: profile._meta.get_field(key).max_length or None])
                changed.append(label.lower())
        if changed:
            profile.save()
            messages.success(request, f"Updated your {', '.join(changed)} from “{resume.title}”.")
        else:
            messages.info(request, "Nothing was changed.")
        return redirect("/profile/")

    rows = []
    for key, label in PROFILE_FIELDS:
        current = (getattr(profile, key) or "").strip()
        value = (found.get(key) or "").strip()
        shown = _merge_skills(current, value) if key == "skills" and value else value
        rows.append({
            "key": key, "label": label, "current": current, "found": value, "result": shown,
            "same": bool(value) and shown.lower() == current.lower(),
            "checked": bool(value) and not current,  # pre-tick only empty fields
        })
    return render(request, "jobs/resume_autofill.html", {
        "resume": resume, "rows": rows,
        "found_any": any(r["found"] and not r["same"] for r in rows),
        "email_found": found.get("email", ""), "account_email": request.user.email,
    })


@require_POST
def read_for_quick_apply(request):
    """Job page "Fill from my resume": read an uploaded file and return the details.
    The file is never saved. Limited to 20 reads an hour per visitor."""
    import time
    from django.http import JsonResponse
    from .models import RESUME_EXTENSIONS, RESUME_MAX_BYTES
    from .phone import split_phone

    now = time.time()
    hits = [t for t in request.session.get("resume_reads", []) if now - t < 3600]
    if len(hits) >= 20:
        return JsonResponse({"error": "You've read a lot of resumes in the last hour. Please type your details in."}, status=429)
    f = request.FILES.get("file")
    if not f:
        return JsonResponse({"error": "Choose a resume file."}, status=400)
    if not f.name.lower().endswith(tuple(e for e in RESUME_EXTENSIONS if e != ".doc")):
        return JsonResponse({"error": "Use a PDF or .docx file."}, status=400)
    if f.size > RESUME_MAX_BYTES:
        return JsonResponse({"error": "That file is over 5 MB."}, status=400)
    request.session["resume_reads"] = hits + [now]
    try:
        found = resume_parser.read_resume(f, f.name, _known_skills())
    except resume_parser.UnreadableResume as exc:
        return JsonResponse({"error": f"We couldn't read that file. {exc}"}, status=422)
    cc, local = split_phone(found["phone"]) if found["phone"] else ("", "")
    data = {
        "name": found["full_name"], "email": found["email"], "phone_cc": cc, "phone_local": local,
        "experience": found["experience"], "current_role": found["current_role"], "linkedin": found["linkedin_url"],
    }
    return JsonResponse({"found": {k: v for k, v in data.items() if v}})


# ---------------------------------------------------------------- private share links

def shared(request, token, slug=""):
    """Open a resume from its share link. Anyone with the link can view it; the token is
    a 40-character hash, so links can't be guessed. Not indexed, not cached."""
    if not re.fullmatch(r"[0-9a-f]{40}", token or ""):
        raise Http404
    resume = Resume.objects.select_related("user", "user__profile").filter(share_token=token).first()
    return _serve_shared(request, resume)


def shared_short(request, name, code):
    """Short email link: /<candidate-name>/cv-<code>. Only the code is checked;
    the name is for people reading the link."""
    if not re.fullmatch(r"[a-z0-9]{6,8}", code or ""):
        raise Http404
    resume = Resume.objects.select_related("user", "user__profile").filter(short_code=code).first()
    return _serve_shared(request, resume)


def _serve_shared(request, resume):
    if resume is None or not resume.user.is_active:
        raise Http404("This resume link has expired or been replaced.")
    response = serve(resume, download=request.GET.get("download") == "1")
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    response["Referrer-Policy"] = "no-referrer"
    return response


@login_required
@require_POST
def reset_link(request, pk):
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    resume.reset_share_link()
    messages.success(request, f"Made a new link for “{resume.title}”. Links you shared before no longer open it.")
    return redirect(_back(request))
