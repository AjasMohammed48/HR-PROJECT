from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .utils import whatsapp_number


DEFAULT_SUBJECT = "Application for {job_title} - {name}"

DEFAULT_BODY = """Dear Hiring Team,

I would like to apply for the {job_title} position at {company}.

Name: {name}
Email: {email}
Phone: {phone}
Location: {location}
Current role: {current_role}
Total experience: {experience}
Notice period: {notice_period}
Key skills: {skills}
LinkedIn: {linkedin}
Portfolio: {portfolio}
Resume: {resume}

{cover_note}

I have attached my resume for your review. I look forward to hearing from you.

Regards,
{name}"""


class Job(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", "Full-time"
        PART_TIME = "part_time", "Part-time"
        CONTRACT = "contract", "Contract"
        INTERNSHIP = "internship", "Internship"

    class WorkMode(models.TextChoices):
        ONSITE = "onsite", "On-site"
        HYBRID = "hybrid", "Hybrid"
        REMOTE = "remote", "Remote"

    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    company = models.CharField(
        max_length=160, blank=True,
        help_text="Hiring company. Leave blank to use your own company name.",
    )
    department = models.CharField(max_length=120, blank=True)
    location = models.CharField(max_length=160, blank=True)
    work_mode = models.CharField(max_length=10, choices=WorkMode.choices, default=WorkMode.ONSITE)
    employment_type = models.CharField(
        max_length=12, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME
    )
    experience = models.CharField(max_length=60, blank=True, help_text='e.g. "3-5 years"')
    salary = models.CharField(max_length=80, blank=True, help_text='e.g. "8-12 LPA". Leave blank to hide.')
    openings = models.PositiveIntegerField(default=1)
    summary = models.CharField(
        max_length=280, blank=True,
        help_text="One or two lines shown on the job card. Leave blank to use the start of the description.",
    )
    description = models.TextField(blank=True, help_text="About the role.")
    responsibilities = models.TextField(blank=True, help_text="One point per line.")
    requirements = models.TextField(blank=True, help_text="One point per line.")
    skills = models.CharField(max_length=300, blank=True, help_text="Comma separated.")

    apply_by_email = models.BooleanField("Email", default=True)
    apply_by_whatsapp = models.BooleanField("WhatsApp", default=False)
    apply_by_link = models.BooleanField("Company link", default=False)
    apply_email = models.EmailField(blank=True, help_text="Applications are sent to this address.")
    apply_whatsapp = models.CharField(
        "WhatsApp number", max_length=20, blank=True,
        help_text="Pick the country code, then the number.",
    )
    cc_email = models.EmailField(blank=True, help_text="Optional CC on every application email.")
    apply_url = models.URLField(blank=True, max_length=500, help_text="Your careers page or ATS link.")
    email_subject = models.CharField(
        max_length=200, default=DEFAULT_SUBJECT,
        help_text="Placeholders like {job_title}, {company} and {name} are filled in for the candidate.",
    )
    email_body = models.TextField(
        default=DEFAULT_BODY,
        help_text="Lines whose placeholders the candidate has not filled are removed automatically.",
    )

    status = models.CharField(max_length=6, choices=Status.choices, default=Status.OPEN)
    is_featured = models.BooleanField(default=False, help_text="Pin to the top of the list.")
    closes_on = models.DateField(null=True, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_featured", "-created_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.title}-{self.location}")[:160] or "job"
            slug, n = base, 2
            while Job.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("jobs:detail", args=[self.slug])

    @property
    def code(self):
        return f"THR-{self.pk:04d}" if self.pk else "THR-NEW"

    @property
    def company_name(self):
        return self.company or settings.COMPANY_NAME

    @property
    def accepts_email(self):
        return self.apply_by_email and bool(self.apply_email)

    @property
    def whatsapp_digits(self):
        return whatsapp_number(self.apply_whatsapp or settings.COMPANY_WHATSAPP)

    @property
    def whatsapp_display(self):
        d = self.whatsapp_digits
        if len(d) == 12 and d.startswith("91"):
            return f"+91 {d[2:7]} {d[7:]}"
        return f"+{d}" if d else ""

    @property
    def accepts_whatsapp(self):
        return self.apply_by_whatsapp and bool(self.whatsapp_digits)

    @property
    def accepts_link(self):
        return self.apply_by_link and bool(self.apply_url)

    @property
    def quick_apply(self):
        """Email or WhatsApp: the one-click, pre-filled ways to apply."""
        return self.accepts_email or self.accepts_whatsapp

    @property
    def apply_channels(self):
        names = [n for n, on in (("Email", self.apply_by_email), ("WhatsApp", self.apply_by_whatsapp),
                                 ("Company link", self.apply_by_link)) if on]
        return ", ".join(names) or "Not set"

    @property
    def is_accepting(self):
        if self.status != self.Status.OPEN:
            return False
        return not (self.closes_on and self.closes_on < timezone.localdate())

    @property
    def is_new(self):
        return (timezone.now() - self.created_at).days < 7

    @property
    def card_summary(self):
        if self.summary:
            return self.summary
        text = " ".join(self.description.split())
        return text[:200].rsplit(" ", 1)[0] + "…" if len(text) > 200 else text

    def responsibility_list(self):
        return [ln.strip(" -•*\t") for ln in self.responsibilities.splitlines() if ln.strip(" -•*\t")]

    def requirement_list(self):
        return [ln.strip(" -•*\t") for ln in self.requirements.splitlines() if ln.strip(" -•*\t")]

    def skill_list(self):
        return [s.strip() for s in self.skills.split(",") if s.strip()]


import hashlib
import hmac
import os
import secrets
import uuid


def resume_upload_to(instance, filename):
    # Random prefix so two files with the same name don't clash and paths can't be guessed.
    return f"resumes/{instance.user_id}/{uuid.uuid4().hex[:12]}_{os.path.basename(filename)}"


RESUME_EXTENSIONS = (".pdf", ".doc", ".docx")
RESUME_MAX_BYTES = 5 * 1024 * 1024
RESUME_MAX_COUNT = 10


def new_share_salt():
    return secrets.token_hex(8)


SHORT_CODE_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"  # no l/1/o/0, easy to read


def new_short_code():
    return "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(6))


class Resume(models.Model):
    """A candidate can keep several resumes, e.g. one per kind of role."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resumes")
    title = models.CharField(max_length=80, help_text='e.g. "Accounts resume"')
    file = models.FileField(upload_to=resume_upload_to)
    original_name = models.CharField(max_length=200, blank=True)
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    # Private share link: /r/<share_token>/<name-title>/. The token is an HMAC of the
    # candidate's name, username and this resume, keyed with SECRET_KEY, so it can't be
    # guessed or counted up like an id. Changing the salt makes a new link.
    share_salt = models.CharField(max_length=16, default=new_share_salt)
    share_token = models.CharField(max_length=40, unique=True, null=True, blank=True, editable=False)
    # Short link used in emails: /<candidate-name>/cv-<short_code>. The name part is only
    # for reading; the 6-character code (one per resume) is what opens it.
    short_code = models.CharField(max_length=8, unique=True, null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.title

    def compute_share_token(self):
        profile = getattr(self.user, "profile", None)
        name = (profile.full_name if profile else "") or self.user.get_full_name()
        message = "|".join([str(self.pk), self.user.get_username(), name, self.file.name, self.share_salt])
        return hmac.new(settings.SECRET_KEY.encode(), message.encode(), hashlib.sha256).hexdigest()[:40]

    @staticmethod
    def unique_short_code():
        while True:
            code = new_short_code()
            if not Resume.objects.filter(short_code=code).exists():
                return code

    def save(self, *args, **kwargs):
        if not self.short_code:
            self.short_code = self.unique_short_code()
        super().save(*args, **kwargs)
        if not self.share_token and self.pk:  # needs the id, so set right after the first save
            self.share_token = self.compute_share_token()
            Resume.objects.filter(pk=self.pk).update(share_token=self.share_token)

    def reset_share_link(self):
        """Make a new link; the old ones stop working."""
        self.share_salt = new_share_salt()
        self.share_token = self.compute_share_token()
        self.short_code = self.unique_short_code()
        self.save(update_fields=["share_salt", "share_token", "short_code"])

    @property
    def share_slug(self):
        profile = getattr(self.user, "profile", None)
        who = (profile.full_name if profile else "") or self.user.get_username()
        return slugify(f"{who} {self.title}")[:70] or "resume"

    @property
    def name_slug(self):
        profile = getattr(self.user, "profile", None)
        who = (profile.full_name if profile else "") or self.user.get_full_name() or self.user.get_username()
        return slugify(who)[:40].strip("-") or "candidate"

    def share_path(self):
        """Short, readable link used in emails, e.g. /shameer-shajahan/cv-k7p2qx"""
        if not self.short_code:
            self.save()
        return reverse("jobs:resume_short", args=[self.name_slug, self.short_code])

    @property
    def filename(self):
        return self.original_name or os.path.basename(self.file.name).split("_", 1)[-1]

    @property
    def extension(self):
        return os.path.splitext(self.filename)[1].lstrip(".").upper()

    @property
    def is_pdf(self):
        return self.filename.lower().endswith(".pdf")


class Profile(models.Model):
    """Candidate details used to fill application emails."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    location = models.CharField(max_length=120, blank=True)
    current_role = models.CharField(max_length=120, blank=True, help_text="e.g. Senior Accountant at ABC Ltd")
    experience = models.CharField(max_length=40, blank=True, help_text='e.g. "4 years"')
    notice_period = models.CharField(max_length=40, blank=True, help_text='e.g. "30 days" or "Immediate"')
    skills = models.CharField(max_length=300, blank=True)
    linkedin_url = models.URLField(blank=True)
    portfolio_url = models.URLField(blank=True)
    active_resume = models.ForeignKey(
        "Resume", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Included in applications unless another one is picked.",
    )
    resume_link = models.URLField(
        blank=True, help_text="A shareable link to your resume, e.g. Google Drive. Included in the email."
    )
    cover_note = models.TextField(
        blank=True, max_length=1200, help_text="A short paragraph added to every application email."
    )
    class AlertLevel(models.TextChoices):
        ALL = "all", "Every new role"
        MATCHES = "matches", "Only roles that match me"
        OFF = "off", "No job alerts"

    alert_level = models.CharField(
        "Job alert emails", max_length=8, choices=AlertLevel.choices, default=AlertLevel.ALL,
    )
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspension_note = models.CharField(max_length=300, blank=True, help_text="Only staff see this.")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.full_name or self.user.get_username()

    @property
    def completeness(self):
        fields = [self.full_name, self.phone, self.location, self.current_role, self.experience,
                  self.skills, self.linkedin_url, self.active_resume_id or self.resume_link]
        return round(100 * sum(bool(f) for f in fields) / len(fields))


class Application(models.Model):
    """Logged each time a candidate opens an email draft or the company link."""

    class Method(models.TextChoices):
        GMAIL = "gmail", "Gmail"
        OUTLOOK = "outlook", "Outlook"
        MAILTO = "mailto", "Mail app"
        WHATSAPP = "whatsapp", "WhatsApp"
        COPY = "copy", "Copied email"
        LINK = "link", "Company link"

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="applications"
    )
    method = models.CharField(max_length=8, choices=Method.choices)
    resume = models.ForeignKey(
        Resume, null=True, blank=True, on_delete=models.SET_NULL, related_name="applications",
        help_text="The resume the candidate chose for this application.",
    )
    name = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name or 'Anonymous'} - {self.job} ({self.get_method_display()})"

    @property
    def contact_email(self):
        return self.email or (self.user.email if self.user_id and self.user else "")

    @property
    def contact_phone(self):
        if self.phone:
            return self.phone
        profile = getattr(self.user, "profile", None) if self.user_id else None
        return profile.phone if profile else ""


class SavedJob(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_jobs")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="saves")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "job"], name="unique_saved_job")]

    def __str__(self):
        return f"{self.user} saved {self.job}"


class Conversation(models.Model):
    """One message thread between the company (any staff member) and a candidate."""

    candidate = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversation"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(default=timezone.now, db_index=True)
    staff_last_read_at = models.DateTimeField(null=True, blank=True)
    candidate_last_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"Conversation with {self.candidate}"

    def unread_for_staff(self):
        qs = self.messages.filter(from_staff=False)
        return qs.filter(created_at__gt=self.staff_last_read_at) if self.staff_last_read_at else qs

    def unread_for_candidate(self):
        qs = self.messages.filter(from_staff=True)
        return qs.filter(created_at__gt=self.candidate_last_read_at) if self.candidate_last_read_at else qs


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    from_staff = models.BooleanField(default=False)
    job = models.ForeignKey(
        Job, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages",
        help_text="The role this message is about, if any.",
    )
    body = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{'Staff' if self.from_staff else 'Candidate'}: {self.body[:40]}"


class JobAlert(models.Model):
    """One alert email per candidate per role, so re-saving a role never re-sends."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_alerts")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="alerts")
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "job"], name="one_alert_per_job")]

    def __str__(self):
        return f"{self.job} -> {self.user}"
