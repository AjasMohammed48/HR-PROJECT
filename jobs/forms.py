import json

from django import forms
from django.conf import settings

from . import phone
from .models import RESUME_EXTENSIONS, RESUME_MAX_BYTES, Job, Profile, Resume
from .utils import whatsapp_number


class PhoneWidget(forms.MultiWidget):
    """Country code picker + number box."""

    template_name = "widgets/phone.html"
    use_fieldset = False

    def __init__(self, attrs=None):
        super().__init__([
            forms.Select(choices=phone.choices(), attrs={"aria-label": "Country code", "data-cc": ""}),
            forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "autocomplete": "tel-national",
                                   "placeholder": "98765 43210"}),
        ], attrs)

    def decompress(self, value):
        return list(phone.split_phone(value)) if value else [phone.DEFAULT_CC, ""]

    def id_for_label(self, id_):
        return f"{id_}_1" if id_ else ""

    def get_context(self, name, value, attrs):
        ctx = super().get_context(name, value, attrs)
        ctx["widget"]["cc"] = ctx["widget"]["subwidgets"][0]["value"][0] if ctx["widget"]["subwidgets"][0]["value"] else phone.DEFAULT_CC
        return ctx


class PhoneField(forms.MultiValueField):
    """Stores "+<code> <digits>". Empty when no number is typed."""

    widget = PhoneWidget

    def __init__(self, **kwargs):
        kwargs.setdefault("require_all_fields", False)
        super().__init__(fields=[forms.ChoiceField(choices=phone.choices()), forms.CharField(required=False)],
                         **kwargs)

    def compress(self, data_list):
        if not data_list:
            return ""
        cc, number = (data_list + ["", ""])[:2]
        if not (number or "").strip():
            return ""
        cc = cc or phone.DEFAULT_CC
        if not phone.is_valid(cc, number):
            raise forms.ValidationError("Enter a valid mobile number for the selected country.")
        return phone.join_phone(cc, number)


COMMON_SKILLS = [
    "Accounting", "Tally Prime", "GST", "TDS", "Excel", "MIS reports", "Payroll", "Recruitment",
    "Onboarding", "Customer service", "Communication", "Sales", "Marketing", "Digital marketing",
    "Data entry", "Python", "Java", "JavaScript", "React", "SQL", "AutoCAD", "Project management",
    "Team leadership", "Inventory management", "Logistics", "Driving licence", "Tamil", "English",
    "Hindi", "Malayalam", "Arabic",
]


def skill_suggestions(limit=300):
    """Skills already used on the site, plus a few common ones."""
    from .models import RESUME_EXTENSIONS, RESUME_MAX_BYTES, Job, Profile, Resume
    seen = {}
    rows = list(Job.objects.exclude(skills="").values_list("skills", flat=True)[:500]) + \
        list(Profile.objects.exclude(skills="").values_list("skills", flat=True)[:1000])
    for row in rows + [", ".join(COMMON_SKILLS)]:
        for s in row.split(","):
            s = " ".join(s.split())
            if s and s.lower() not in seen:
                seen[s.lower()] = s
    return sorted(seen.values(), key=str.lower)[:limit]


def skills_widget(placeholder):
    return forms.TextInput(attrs={"data-skills": "", "placeholder": placeholder})


def _attach_suggestions(field):
    field.widget.attrs["data-suggest"] = json.dumps(skill_suggestions())


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = [
            "title", "company", "department", "location", "work_mode", "employment_type",
            "experience", "salary", "openings", "closes_on", "summary", "description",
            "responsibilities", "requirements", "skills",
            "apply_by_email", "apply_by_whatsapp", "apply_by_link",
            "apply_email", "cc_email", "apply_whatsapp", "apply_url", "email_subject", "email_body",
            "status", "is_featured",
        ]
        widgets = {
            "closes_on": forms.DateInput(attrs={"type": "date"}),
            "summary": forms.Textarea(attrs={"rows": 2}),
            "description": forms.Textarea(attrs={"rows": 6}),
            "responsibilities": forms.Textarea(attrs={"rows": 6}),
            "requirements": forms.Textarea(attrs={"rows": 6}),
            "email_body": forms.Textarea(attrs={"rows": 14, "class": "mono"}),
            "skills": skills_widget("Type a skill, then press Enter"),
        }

    apply_whatsapp = PhoneField(required=False, label="WhatsApp number")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["is_featured"].label = "Feature this role"
        self.fields["skills"].help_text = "Add each skill the role needs. Press Enter or comma after each one."
        _attach_suggestions(self.fields["skills"])
        self.fields["apply_email"].help_text = (
            f"Applications are sent here. Leave blank to use {settings.COMPANY_EMAIL}."
        )
        if settings.COMPANY_WHATSAPP:
            self.fields["apply_whatsapp"].help_text = (
                f"With country code. Leave blank to use {settings.COMPANY_WHATSAPP}."
            )
        else:
            # Needed whenever WhatsApp is ticked, so don't label it optional.
            self.fields["apply_whatsapp"].hide_optional = True
        # Optional template fields fall back to the defaults when cleared.
        self.fields["email_subject"].required = False
        self.fields["email_body"].required = False

    def clean_skills(self):
        return _clean_skills(self.cleaned_data.get("skills"))

    def clean_email_subject(self):
        return self.cleaned_data.get("email_subject") or Job._meta.get_field("email_subject").default

    def clean_email_body(self):
        return self.cleaned_data.get("email_body") or Job._meta.get_field("email_body").default

    def clean(self):
        data = super().clean()
        by_email, by_wa, by_link = (data.get(f) for f in ("apply_by_email", "apply_by_whatsapp", "apply_by_link"))
        if not (by_email or by_wa or by_link):
            self.add_error("apply_by_email", "Pick at least one way for candidates to apply.")
        if by_email and not data.get("apply_email"):
            # Skipped: send applications to the company inbox.
            data["apply_email"] = settings.COMPANY_EMAIL
        if by_wa:
            number = data.get("apply_whatsapp") or settings.COMPANY_WHATSAPP
            if not number:
                self.add_error("apply_whatsapp", "Add the WhatsApp number applications should go to.")
            elif not whatsapp_number(number):
                self.add_error("apply_whatsapp", "Enter a valid WhatsApp number for the selected country.")
        if by_link and not data.get("apply_url"):
            self.add_error("apply_url", "Add the company link candidates should apply on.")
        return data


class ProfileForm(forms.ModelForm):
    email = forms.EmailField(required=False, disabled=True, help_text="From your sign-in account.")
    phone = PhoneField(required=False, label="Mobile number", help_text="Pick your country code, then the number.")

    class Meta:
        model = Profile
        fields = [
            "full_name", "phone", "location", "current_role", "experience", "notice_period",
            "skills", "linkedin_url", "portfolio_url", "resume_link", "cover_note", "alert_level",
        ]
        widgets = {
            "cover_note": forms.Textarea(attrs={"rows": 4}),
            "skills": skills_widget("Type a skill, then press Enter"),
            "alert_level": forms.RadioSelect,
        }
        labels = {
            "linkedin_url": "LinkedIn profile",
            "portfolio_url": "Portfolio or website",
            "resume_link": "Resume link",
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["email"].initial = user.email
        self.fields["email"].hide_optional = True
        self.fields["alert_level"].required = False
        self.fields["skills"].label = "Key skills"
        self.fields["skills"].help_text = "Add your main skills one at a time. They're listed in your applications."
        _attach_suggestions(self.fields["skills"])
        self.order_fields(["full_name", "email"])

    def clean_skills(self):
        return _clean_skills(self.cleaned_data.get("skills"))


def _clean_skills(value):
    """Tidy a comma list: trim, collapse spaces, drop duplicates (case-insensitive), max 30."""
    out, seen = [], set()
    for s in (value or "").split(","):
        s = " ".join(s.split())[:40]
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return ", ".join(out[:30])


def _profile_alert_default(form):
    return form.cleaned_data.get("alert_level") or form.instance.alert_level or "all"


ProfileForm.clean_alert_level = _profile_alert_default


class ResumeUploadForm(forms.ModelForm):
    class Meta:
        model = Resume
        fields = ["title", "file"]
        labels = {"title": "Name this resume", "file": "File"}
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Accounts resume", "maxlength": 80}),
            "file": forms.ClearableFileInput(attrs={"accept": ",".join(RESUME_EXTENSIONS)}),
        }
        help_texts = {"title": "", "file": "PDF or Word, up to 5 MB."}

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["title"].required = False

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if not f:
            raise forms.ValidationError("Choose a file to upload.")
        if not f.name.lower().endswith(RESUME_EXTENSIONS):
            raise forms.ValidationError("Upload a PDF or Word file (.pdf, .doc, .docx).")
        if f.size > RESUME_MAX_BYTES:
            raise forms.ValidationError("That file is over 5 MB. Upload a smaller one.")
        return f

    def clean(self):
        data = super().clean()
        from .models import RESUME_MAX_COUNT
        if self.user is not None and self.user.resumes.count() >= RESUME_MAX_COUNT:
            raise forms.ValidationError(
                f"You can keep up to {RESUME_MAX_COUNT} resumes. Delete one you no longer use first.")
        if not data.get("title") and data.get("file"):
            name = data["file"].name.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip()
            data["title"] = name[:80] or "My resume"
        return data
