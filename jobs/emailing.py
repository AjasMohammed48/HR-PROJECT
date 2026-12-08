"""Build the pre-filled application email for a job + candidate.

The same rules are mirrored in static/js/apply.js so the draft updates live
as the candidate types. Keep the two in sync.
"""
import re

PLACEHOLDER = re.compile(r"\{(\w+)\}")

CANDIDATE_FIELDS = [
    "name", "email", "phone", "location", "current_role", "experience",
    "notice_period", "skills", "linkedin", "portfolio", "resume", "cover_note",
]

PLACEHOLDER_HELP = {
    "job_title": "Job title",
    "company": "Hiring company",
    "job_location": "Job location",
    "name": "Candidate name",
    "email": "Candidate email",
    "phone": "Candidate phone",
    "location": "Candidate's current city",
    "current_role": "Current role",
    "experience": "Total experience",
    "notice_period": "Notice period",
    "skills": "Key skills",
    "linkedin": "LinkedIn profile",
    "portfolio": "Portfolio / website",
    "resume": "Resume link",
    "cover_note": "Candidate's short note",
}


def job_context(job):
    return {
        "job_title": job.title,
        "company": job.company_name,
        "job_location": job.location,
    }


def candidate_context(user=None, profile=None):
    ctx = {k: "" for k in CANDIDATE_FIELDS}
    if user is not None and user.is_authenticated:
        ctx["name"] = user.get_full_name()
        ctx["email"] = user.email
    if profile is not None:
        resume = profile.resume_link
        ctx.update({
            "name": profile.full_name or ctx["name"],
            "phone": profile.phone,
            "location": profile.location,
            "current_role": profile.current_role,
            "experience": profile.experience,
            "notice_period": profile.notice_period,
            "skills": profile.skills,
            "linkedin": profile.linkedin_url,
            "portfolio": profile.portfolio_url,
            "resume": resume,
            "cover_note": profile.cover_note,
        })
    return ctx


def fill_body(template, ctx):
    lines = []
    for line in template.splitlines():
        keys = PLACEHOLDER.findall(line)
        if keys and any(not str(ctx.get(k, "")).strip() for k in keys):
            continue  # drop lines the candidate has nothing for
        lines.append(PLACEHOLDER.sub(lambda m: str(ctx.get(m.group(1), "")).strip(), line))
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def fill_subject(template, ctx):
    text = PLACEHOLDER.sub(lambda m: str(ctx.get(m.group(1), "")).strip(), template)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" -|,:").strip()


def build_email(job, ctx):
    full = {**ctx, **job_context(job)}
    return fill_subject(job.email_subject, full), fill_body(job.email_body, full)
