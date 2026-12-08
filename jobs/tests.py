import re
import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .emailing import build_email, candidate_context
from .models import Application, Job, SavedJob


def make_job(**kw):
    data = dict(title="Senior Accountant", location="Chennai", summary="s", description="d",
                apply_email="hr@example.com")
    data.update(kw)
    return Job.objects.create(**data)


class EmailTemplateTests(TestCase):
    def test_empty_candidate_drops_lines_and_trims_subject(self):
        job = make_job()
        subject, body = build_email(job, candidate_context())
        self.assertEqual(subject, "Application for Senior Accountant")
        self.assertNotIn("{", body)
        self.assertNotIn("Phone:", body)
        self.assertIn("Senior Accountant position", body)

    def test_profile_values_fill_in(self):
        job = make_job()
        user = get_user_model().objects.create_user("p", "p@example.com", "x")
        user.profile.full_name = "Priya"
        user.profile.phone = "98765"
        user.profile.save()
        subject, body = build_email(job, candidate_context(user, user.profile))
        self.assertTrue(subject.endswith("- Priya"))
        self.assertIn("Phone: 98765", body)
        self.assertIn("Email: p@example.com", body)


class PublicViewTests(TestCase):
    def test_list_shows_only_open_jobs(self):
        make_job(title="Open one")
        make_job(title="Draft one", status=Job.Status.DRAFT)
        r = self.client.get(reverse("jobs:list"))
        self.assertContains(r, "Open one")
        self.assertNotContains(r, "Draft one")

    def test_draft_hidden_from_public(self):
        job = make_job(status=Job.Status.DRAFT)
        self.assertEqual(self.client.get(job.get_absolute_url()).status_code, 404)

    def test_detail_has_prefilled_subject_and_contacts(self):
        job = make_job()
        r = self.client.get(job.get_absolute_url())
        self.assertContains(r, "Application for Senior Accountant")
        self.assertContains(r, "ig.me/m/tharickhr")
        self.assertContains(r, "linkedin.com/in/tharick-hr")

    def test_track_logs_once_per_day(self):
        job = make_job()
        url = reverse("jobs:track", args=[job.slug])
        payload = json.dumps({"method": "gmail", "name": "A"})
        self.client.post(url, payload, content_type="application/json")
        self.client.post(url, payload, content_type="application/json")
        self.assertEqual(Application.objects.count(), 1)

    def test_company_link_redirects_and_logs(self):
        job = make_job(apply_by_email=False, apply_by_link=True, apply_url="https://example.com/a")
        r = self.client.get(reverse("jobs:apply_link", args=[job.slug]))
        self.assertRedirects(r, "https://example.com/a", fetch_redirect_response=False)
        self.assertEqual(Application.objects.get().method, "link")


class DashboardTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user("admin", "a@example.com", "pw", is_staff=True)

    def test_requires_staff(self):
        r = self.client.get(reverse("dashboard:home"))
        self.assertEqual(r.status_code, 302)

    def test_create_job_validates_apply_target(self):
        self.client.force_login(self.staff)
        form = dict(title="Driver", location="Madurai", work_mode="onsite", employment_type="full_time",
                    openings=1, summary="s", description="d", apply_by_link="on", apply_url="",
                    email_subject="x", email_body="y", status="open")
        r = self.client.post(reverse("dashboard:job_create"), form)
        self.assertContains(r, "Add the company link")
        form["apply_url"] = "https://example.com/apply"
        r = self.client.post(reverse("dashboard:job_create"), form)
        self.assertRedirects(r, reverse("dashboard:home"))
        self.assertEqual(Job.objects.get().created_by, self.staff)


class SavedJobTests(TestCase):
    def setUp(self):
        self.job = make_job()
        self.user = get_user_model().objects.create_user("c", "c@example.com", "pw")
        self.url = reverse("jobs:save", args=[self.job.slug])

    def test_toggle_with_json(self):
        self.client.force_login(self.user)
        r = self.client.post(self.url, HTTP_ACCEPT="application/json")
        self.assertEqual(r.json()["saved"], True)
        r = self.client.post(self.url, HTTP_ACCEPT="application/json")
        self.assertEqual(r.json()["saved"], False)

    def test_signed_out_save_goes_to_login_then_saves(self):
        r = self.client.post(self.url, HTTP_ACCEPT="application/json")
        self.assertEqual(r.status_code, 401)
        self.assertIn("/accounts/login/", r.json()["login"])
        # After sign-in, allauth redirects back to the save URL with GET.
        self.client.force_login(self.user)
        self.client.get(self.url)
        self.client.get(self.url)  # repeated GET must not unsave
        self.assertTrue(self.user.saved_jobs.filter(job=self.job).exists())

    def test_saved_page_lists_job(self):
        self.client.force_login(self.user)
        self.client.post(self.url)
        r = self.client.get(reverse("jobs:saved"))
        self.assertContains(r, "Senior Accountant")
        self.assertContains(r, 'aria-pressed="true"')


class MinimalJobTests(TestCase):
    def test_title_only_job_posts_and_renders(self):
        staff = get_user_model().objects.create_user("s", "s@example.com", "pw", is_staff=True)
        self.client.force_login(staff)
        r = self.client.post(reverse("dashboard:job_create"), dict(
            title="Delivery Driver", work_mode="onsite", employment_type="full_time", openings=1,
            apply_by_email="on", status="open", email_subject="", email_body=""))
        self.assertRedirects(r, reverse("dashboard:home"))
        job = Job.objects.get()
        self.assertEqual(job.apply_email, "careers@tharickhr.com")
        self.assertIn("{job_title}", job.email_body)
        self.assertContains(self.client.get(reverse("jobs:list")), "Delivery Driver")
        self.assertContains(self.client.get(job.get_absolute_url()), "Open in Gmail")


from django.core import mail  # noqa: E402

from .models import Conversation, JobAlert, Message  # noqa: E402


class MessagingTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.staff = U.objects.create_user("hr", "hr@example.com", "pw", is_staff=True)
        self.cand = U.objects.create_user("cand", "cand@example.com", "pw")
        self.other = U.objects.create_user("other", "other@example.com", "pw")
        self.cand.profile.full_name = "Priya Raman"
        self.cand.profile.save()
        self.job = make_job()

    def staff_send(self, body, **extra):
        self.client.force_login(self.staff)
        return self.client.post(reverse("dashboard:thread", args=[self.cand.pk]), {"body": body, **extra})

    def test_staff_message_reaches_candidate_with_badge_and_email(self):
        r = self.staff_send("Hi Priya, are you free for a call tomorrow?", job=self.job.pk)
        self.assertRedirects(r, reverse("dashboard:thread", args=[self.cand.pk]) + "#latest",
                             fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["cand@example.com"])
        self.assertIn("free for a call", mail.outbox[0].body)

        self.client.force_login(self.cand)
        home = self.client.get(reverse("jobs:list"))
        self.assertContains(home, '1 unread')  # nav badge
        page = self.client.get(reverse("jobs:messages"))
        self.assertContains(page, "free for a call")
        self.assertContains(page, "About <a")
        # Reading clears the badge.
        self.assertNotContains(self.client.get(reverse("jobs:list")), '1 unread')

    def test_one_email_per_unread_batch(self):
        self.staff_send("First")
        self.staff_send("Second")
        self.assertEqual(len(mail.outbox), 1)

    def test_candidate_reply_shows_in_staff_inbox(self):
        self.staff_send("Hello")
        self.client.force_login(self.cand)
        self.client.post(reverse("jobs:messages"), {"body": "Yes, 11am works."})
        self.assertEqual(mail.outbox[-1].to, ["careers@tharickhr.com"])
        self.client.force_login(self.staff)
        inbox = self.client.get(reverse("dashboard:inbox"))
        self.assertContains(inbox, "Priya Raman")
        self.assertContains(inbox, "Yes, 11am works.")
        self.assertContains(inbox, 'aria-label="1 unread">1<')  # exact count, not doubled
        self.client.post(reverse("jobs:messages"), {"body": "x"})  # staff posting doesn't touch candidate view
        self.client.force_login(self.cand)
        self.client.post(reverse("jobs:messages"), {"body": "One more thing."})
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("dashboard:inbox")), 'aria-label="2 unread">2<')

    def test_candidates_only_see_their_own_thread(self):
        self.staff_send("Private note for Priya")
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("jobs:messages")), "Private note")
        self.assertEqual(self.client.get(reverse("jobs:messages_poll") + "?after=0").json()["html"], "")
        # Dashboard threads are staff-only.
        r = self.client.get(reverse("dashboard:thread", args=[self.cand.pk]))
        self.assertEqual(r.status_code, 403)

    def test_poll_returns_only_new_messages(self):
        self.staff_send("One")
        first = Message.objects.get().id
        self.staff_send("Two")
        self.client.force_login(self.cand)
        data = self.client.get(reverse("jobs:messages_poll") + f"?after={first}").json()
        self.assertIn("Two", data["html"])
        self.assertNotIn("One", data["html"])

    def test_empty_message_is_rejected(self):
        self.staff_send("   ")
        self.assertFalse(Conversation.objects.exists())

    def test_staff_cannot_open_thread_with_staff(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("dashboard:thread", args=[self.staff.pk])).status_code, 404)

    def test_applications_page_offers_contact_options(self):
        Application.objects.create(job=self.job, user=self.cand, method="gmail", name="Priya", email="cand@example.com")
        Application.objects.create(job=self.job, method="gmail", name="Walk-in", email="w@example.com", phone="98765 43210")
        self.client.force_login(self.staff)
        r = self.client.get(reverse("dashboard:applications"))
        self.assertContains(r, reverse("dashboard:thread", args=[self.cand.pk]))
        self.assertContains(r, "https://wa.me/919876543210")
        self.assertContains(r, "tel:98765 43210")


class DeleteJobTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user("hr2", "hr2@example.com", "pw", is_staff=True)
        self.job = make_job()
        Application.objects.create(job=self.job, method="gmail", name="A")

    def test_dashboard_row_has_delete_with_warning(self):
        self.client.force_login(self.staff)
        r = self.client.get(reverse("dashboard:home"))
        self.assertContains(r, reverse("dashboard:job_delete", args=[self.job.pk]))
        self.assertContains(r, "Its 1 application record will be deleted too.")

    def test_staff_can_delete(self):
        self.client.force_login(self.staff)
        r = self.client.post(reverse("dashboard:job_delete", args=[self.job.pk]), {"next": "/dashboard/?status=open"})
        self.assertRedirects(r, "/dashboard/?status=open", fetch_redirect_response=False)
        self.assertFalse(Job.objects.exists())
        self.assertFalse(Application.objects.exists())
        self.assertEqual(self.client.get(self.job.get_absolute_url()).status_code, 404)

    def test_delete_needs_staff_and_post(self):
        url = reverse("dashboard:job_delete", args=[self.job.pk])
        self.client.post(url)  # signed out
        self.client.force_login(get_user_model().objects.create_user("c3", "c3@example.com", "pw"))
        self.client.post(url)  # not staff
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 405)  # GET never deletes
        self.assertTrue(Job.objects.filter(pk=self.job.pk).exists())


class CandidateManagementTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.staff = U.objects.create_user("boss", "boss@example.com", "pw", is_staff=True)
        self.cand = U.objects.create_user("riya", "riya@example.com", "pw")
        self.cand.profile.full_name = "Riya Menon"
        self.cand.profile.save()
        self.job = make_job()

    def as_staff(self):
        self.client.force_login(self.staff)

    def test_list_shows_candidates_not_staff(self):
        self.as_staff()
        r = self.client.get(reverse("dashboard:candidates"))
        self.assertContains(r, "Riya Menon")
        self.assertContains(r, "Active")
        self.assertNotContains(r, "boss@example.com")

    def test_list_requires_staff(self):
        self.client.force_login(self.cand)
        self.assertEqual(self.client.get(reverse("dashboard:candidates")).status_code, 403)

    def test_suspend_signs_out_and_blocks_sign_in_then_reactivate(self):
        cand_client = self.client_class()
        cand_client.force_login(self.cand)
        self.assertContains(cand_client.get(reverse("jobs:profile")), "Riya Menon")

        self.as_staff()
        self.client.post(reverse("dashboard:candidate_status", args=[self.cand.pk]),
                         {"action": "suspend", "note": "Spam messages"})
        self.cand.refresh_from_db()
        self.assertFalse(self.cand.is_active)
        self.assertEqual(self.cand.profile.suspension_note, "Spam messages")
        # Existing session is gone; profile page now asks to sign in.
        self.assertEqual(cand_client.get(reverse("jobs:profile")).status_code, 302)
        # Signing in again is refused with the suspended page.
        r = self.client_class().post(reverse("account_login"), {"login": "riya", "password": "pw"}, follow=True)
        self.assertContains(r, "This account is suspended")
        self.assertContains(self.client.get(reverse("dashboard:candidates") + "?status=suspended"), "Riya Menon")

        self.client.post(reverse("dashboard:candidate_status", args=[self.cand.pk]), {"action": "reactivate"})
        self.cand.refresh_from_db()
        self.assertTrue(self.cand.is_active)
        self.assertIsNone(self.cand.profile.suspended_at)
        self.assertTrue(self.client_class().login(username="riya", password="pw"))

    def test_remove_deletes_account_and_data(self):
        Application.objects.create(job=self.job, user=self.cand, method="gmail", name="Riya", email="riya@example.com")
        SavedJob.objects.create(user=self.cand, job=self.job)
        convo = Conversation.objects.create(candidate=self.cand)
        Message.objects.create(conversation=convo, sender=self.cand, body="hi")
        self.as_staff()
        r = self.client.post(reverse("dashboard:candidate_remove", args=[self.cand.pk]))
        self.assertRedirects(r, reverse("dashboard:candidates"))
        self.assertFalse(get_user_model().objects.filter(pk=self.cand.pk).exists())
        self.assertFalse(Application.objects.exists())
        self.assertFalse(SavedJob.objects.exists())
        self.assertFalse(Message.objects.exists())
        self.assertTrue(Job.objects.filter(pk=self.job.pk).exists())  # the job itself stays

    def test_staff_accounts_are_protected(self):
        self.as_staff()
        other_staff = get_user_model().objects.create_user("hr9", "hr9@example.com", "pw", is_staff=True)
        for url in (reverse("dashboard:candidate_status", args=[other_staff.pk]),
                    reverse("dashboard:candidate_remove", args=[other_staff.pk])):
            self.assertEqual(self.client.post(url, {"action": "suspend"}).status_code, 404)
        other_staff.refresh_from_db()
        self.assertTrue(other_staff.is_active)

    def test_actions_need_post(self):
        self.as_staff()
        self.assertEqual(self.client.get(reverse("dashboard:candidate_remove", args=[self.cand.pk])).status_code, 405)
        self.assertEqual(self.client.get(reverse("dashboard:candidate_status", args=[self.cand.pk])).status_code, 405)
        self.assertTrue(get_user_model().objects.get(pk=self.cand.pk).is_active)

    def test_detail_page(self):
        self.as_staff()
        r = self.client.get(reverse("dashboard:candidate", args=[self.cand.pk]))
        self.assertContains(r, "Riya Menon")
        self.assertContains(r, "Suspend account")
        self.assertContains(r, "Remove candidate")


class WhatsAppApplyTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user("hrw", "hrw@example.com", "pw", is_staff=True)
        self.base = dict(title="Store Manager", work_mode="onsite", employment_type="full_time", openings=1,
                         status="open", email_subject="", email_body="")

    def post(self, **extra):
        self.client.force_login(self.staff)
        return self.client.post(reverse("dashboard:job_create"), {**self.base, **extra})

    def test_needs_at_least_one_option(self):
        r = self.post()
        self.assertContains(r, "Pick at least one way for candidates to apply.")

    def test_whatsapp_needs_a_valid_number(self):
        self.assertContains(self.post(apply_by_whatsapp="on"), "Add the WhatsApp number")
        self.assertContains(self.post(apply_by_whatsapp="on", apply_whatsapp_0="91", apply_whatsapp_1="123"),
                            "valid mobile number")

    def test_whatsapp_only_role_shows_whatsapp_button(self):
        r = self.post(apply_by_whatsapp="on", apply_whatsapp_0="91", apply_whatsapp_1="98765 43210")
        self.assertRedirects(r, reverse("dashboard:home"), fetch_redirect_response=False)
        job = Job.objects.get()
        self.assertTrue(job.accepts_whatsapp)
        self.assertFalse(job.accepts_email)
        self.assertEqual(job.whatsapp_digits, "919876543210")
        page = self.client.get(job.get_absolute_url())
        self.assertContains(page, "Send on WhatsApp")
        self.assertNotContains(page, "Open in Gmail")
        self.assertContains(page, '"whatsapp": "919876543210"')
        self.assertContains(self.client.get(reverse("dashboard:home")), "WhatsApp")

    def test_all_three_options(self):
        self.post(apply_by_email="on", apply_by_whatsapp="on", apply_whatsapp_0="971", apply_whatsapp_1="050 123 4567",
                  apply_by_link="on", apply_url="https://example.com/apply")
        page = self.client.get(Job.objects.get().get_absolute_url())
        for text in ("Open in Gmail", "Send on WhatsApp", "Apply on the company site"):
            self.assertContains(page, text)

    def test_whatsapp_apply_is_tracked(self):
        job = make_job(apply_by_email=False, apply_by_whatsapp=True, apply_whatsapp="+91 98765 43210")
        self.client.post(reverse("jobs:track", args=[job.slug]), json.dumps({"method": "whatsapp", "name": "Arun"}),
                         content_type="application/json")
        self.assertEqual(Application.objects.get().method, "whatsapp")


class PhoneNumberTests(TestCase):
    def test_split_and_join(self):
        from .phone import join_phone, split_phone
        self.assertEqual(split_phone("+971 50 123 4567"), ("971", "50 123 4567"))
        self.assertEqual(split_phone("+1 202 555 0123"), ("1", "202 555 0123"))
        self.assertEqual(split_phone("98765 43210"), ("91", "98765 43210"))  # no code: India
        self.assertEqual(join_phone("44", "07700 900123"), "+44 7700900123")  # trunk 0 dropped
        self.assertEqual(join_phone("39", "06 1234 5678"), "+39 0612345678")  # Italy keeps it

    def test_whatsapp_digits_respect_country_code(self):
        from .utils import whatsapp_number
        self.assertEqual(whatsapp_number("+65 8123 4567"), "6581234567")  # 10 digits, not India
        self.assertEqual(whatsapp_number("+971 501234567"), "971501234567")
        self.assertEqual(whatsapp_number("98765 43210"), "919876543210")
        self.assertEqual(whatsapp_number("12"), "")

    def test_profile_saves_number_with_country_code(self):
        user = get_user_model().objects.create_user("ph", "ph@example.com", "pw")
        self.client.force_login(user)
        self.client.post(reverse("jobs:profile"), {"full_name": "Arun", "phone_0": "971", "phone_1": "050 123 4567"})
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.phone, "+971 501234567")
        page = self.client.get(reverse("jobs:profile"))
        self.assertContains(page, '<option value="971" selected>')
        self.assertContains(page, 'value="501234567"')

    def test_profile_rejects_short_number(self):
        user = get_user_model().objects.create_user("ph2", "ph2@example.com", "pw")
        self.client.force_login(user)
        r = self.client.post(reverse("jobs:profile"), {"phone_0": "91", "phone_1": "123"})
        self.assertContains(r, "Enter a valid mobile number")

    def test_job_page_prefills_country_code_from_profile(self):
        user = get_user_model().objects.create_user("ph3", "ph3@example.com", "pw")
        user.profile.phone = "+966 512345678"
        user.profile.save()
        self.client.force_login(user)
        page = self.client.get(make_job().get_absolute_url())
        self.assertContains(page, "Phone: +966 512345678")  # filled from profile, with its code

    def test_quick_apply_shows_country_picker(self):
        page = self.client.get(make_job().get_absolute_url())
        self.assertContains(page, "data-phone-cc")
        self.assertContains(page, '<option value="91" selected>')


import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import override_settings  # noqa: E402

from .models import Resume  # noqa: E402

TMP_MEDIA = tempfile.mkdtemp(prefix="thr-test-media-")


def pdf(name="cv.pdf", size=100):
    return SimpleUploadedFile(name, b"%PDF-1.4\n" + b"x" * size, content_type="application/pdf")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ResumeTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        U = get_user_model()
        self.user = U.objects.create_user("cv", "cv@example.com", "pw")
        self.other = U.objects.create_user("cv2", "cv2@example.com", "pw")
        self.staff = U.objects.create_user("cvhr", "cvhr@example.com", "pw", is_staff=True)
        self.client.force_login(self.user)

    def upload(self, title="", f=None, follow=False, **extra):
        return self.client.post(reverse("jobs:resume_upload"), {"title": title, "file": f or pdf(), **extra},
                                follow=follow)

    def test_first_upload_becomes_active_and_others_can_be_picked(self):
        self.upload("Accounts resume")
        self.upload("Sales resume", pdf("sales.pdf"))
        self.user.profile.refresh_from_db()
        accounts, sales = Resume.objects.get(title="Accounts resume"), Resume.objects.get(title="Sales resume")
        self.assertEqual(self.user.profile.active_resume, accounts)
        self.client.post(reverse("jobs:resume_active", args=[sales.pk]))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.active_resume, sales)
        page = self.client.get(reverse("jobs:profile"))
        self.assertContains(page, "Accounts resume")
        self.assertContains(page, "Sales resume")
        self.assertContains(page, "Active")

    def test_title_defaults_to_file_name(self):
        self.upload("", pdf("Priya_Raman-CV.pdf"))
        self.assertEqual(Resume.objects.get().title, "Priya Raman CV")

    def test_rejects_wrong_type_and_big_files_and_too_many(self):
        self.upload("x", SimpleUploadedFile("cv.exe", b"MZ"))
        self.upload("x", pdf(size=5 * 1024 * 1024 + 1))
        self.assertFalse(Resume.objects.exists())
        for i in range(10):
            self.upload(f"r{i}", pdf(f"r{i}.pdf"))
        r = self.upload("one too many", follow=True)
        self.assertEqual(Resume.objects.count(), 10)
        self.assertContains(r, "up to 10 resumes")

    def test_owner_and_staff_can_open_others_cannot(self):
        self.upload("Mine")
        r = Resume.objects.get()
        own = self.client.get(reverse("jobs:resume_view", args=[r.pk]))
        self.assertEqual(own.status_code, 200)
        self.assertIn("inline", own["Content-Disposition"])  # PDFs open in the browser
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("jobs:resume_view", args=[r.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("dashboard:resume_file", args=[r.pk])).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("dashboard:resume_file", args=[r.pk])).status_code, 200)

    def test_delete_active_promotes_next_and_removes_file(self):
        self.upload("Old", pdf("old.pdf"))
        self.upload("New", pdf("new.pdf"), make_active="1")
        new = Resume.objects.get(title="New")
        path = new.file.path
        self.assertTrue(os.path.exists(path))
        self.client.post(reverse("jobs:resume_delete", args=[new.pk]))
        self.assertFalse(os.path.exists(path))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.active_resume.title, "Old")

    def test_rename(self):
        self.upload("Draft")
        r = Resume.objects.get()
        self.client.post(reverse("jobs:resume_rename", args=[r.pk]), {"title": "  Final   CV "})
        r.refresh_from_db()
        self.assertEqual(r.title, "Final CV")

    def test_job_page_offers_picker_and_application_records_choice(self):
        self.upload("Accounts resume")
        self.upload("Sales resume", pdf("s.pdf"))
        sales = Resume.objects.get(title="Sales resume")
        job = make_job()
        page = self.client.get(job.get_absolute_url())
        self.assertContains(page, "Resume to include")
        self.assertContains(page, "Accounts resume (active)")
        # Active resume's staff link is in the prefilled application.
        self.user.profile.refresh_from_db()
        self.assertContains(page, self.user.profile.active_resume.share_path())  # private share link, not an id
        self.client.post(reverse("jobs:track", args=[job.slug]),
                         json.dumps({"method": "gmail", "resume_id": sales.pk}), content_type="application/json")
        self.assertEqual(Application.objects.get().resume, sales)

    def test_cannot_attach_someone_elses_resume(self):
        self.client.force_login(self.other)
        self.upload("Theirs")
        theirs = Resume.objects.get()
        self.client.force_login(self.user)
        job = make_job()
        self.client.post(reverse("jobs:track", args=[job.slug]),
                         json.dumps({"method": "gmail", "resume_id": theirs.pk}), content_type="application/json")
        self.assertIsNone(Application.objects.get().resume)

    def test_removing_candidate_deletes_resume_files(self):
        self.upload("Mine")
        path = Resume.objects.get().file.path
        self.client.force_login(self.staff)
        self.client.post(reverse("dashboard:candidate_remove", args=[self.user.pk]))
        self.assertFalse(os.path.exists(path))


class SkillsTests(TestCase):
    def test_profile_skills_are_tidied(self):
        user = get_user_model().objects.create_user("sk", "sk@example.com", "pw")
        self.client.force_login(user)
        self.client.post(reverse("jobs:profile"), {"skills": " Tally ,GST, tally,  Excel   VBA ,,"})
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.skills, "Tally, GST, Excel VBA")

    def test_skill_box_has_suggestions(self):
        make_job(skills="Forklift, Warehouse")
        user = get_user_model().objects.create_user("sk2", "sk2@example.com", "pw")
        self.client.force_login(user)
        page = self.client.get(reverse("jobs:profile"))
        self.assertContains(page, "data-skills")
        self.assertContains(page, "Forklift")


class ErrorPageTests(TestCase):
    def test_404_page(self):
        r = self.client.get("/no-such-page/")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "We couldn't find that page", status_code=404)
        self.assertContains(r, "Search roles", status_code=404)

    def test_404_for_missing_job_suggests_open_roles(self):
        make_job(title="Warehouse Lead")
        r = self.client.get("/jobs/filled-role-chennai/")
        self.assertContains(r, "This role isn't available any more", status_code=404)
        self.assertContains(r, "Warehouse Lead", status_code=404)

    def test_dashboard_signed_out_goes_to_site_sign_in(self):
        r = self.client.get(reverse("dashboard:home"))
        self.assertRedirects(r, reverse("account_login") + "?next=%2Fdashboard%2F", fetch_redirect_response=False)

    def test_403_for_signed_in_candidate(self):
        self.client.force_login(get_user_model().objects.create_user("e1", "e1@example.com", "pw"))
        r = self.client.get(reverse("dashboard:home"))
        self.assertContains(r, "This page is for the Tharick HR team", status_code=403)
        self.assertContains(r, "e1@example.com", status_code=403)
        self.assertContains(r, "Sign in with another account", status_code=403)

    def test_csrf_failure_page(self):
        from django.test import Client
        r = Client(enforce_csrf_checks=True).post(reverse("account_login"), {"login": "x", "password": "y"})
        self.assertContains(r, "This form expired", status_code=403)

    def test_500_page_renders_without_request_context(self):
        from django.test import RequestFactory
        from .views import server_error
        r = server_error(RequestFactory().get("/"))
        self.assertEqual(r.status_code, 500)
        self.assertIn(b"Something went wrong on our side", r.content)
        self.assertIn(b"careers@tharickhr.com", r.content)


from .resume_parser import parse as parse_resume  # noqa: E402
from .testfiles import SAMPLE, make_docx, make_pdf  # noqa: E402


class ResumeParserTests(TestCase):
    def test_reads_contact_details_and_skills(self):
        r = parse_resume("\n".join(SAMPLE), ["Excel", "Tamil", "GST"])
        self.assertEqual(r["full_name"], "Priya Raman")
        self.assertEqual(r["email"], "priya.raman@example.com")
        self.assertEqual(r["phone"], "+91 9876543210")
        self.assertEqual(r["location"], "Chennai, Tamil Nadu")
        self.assertEqual(r["current_role"], "Senior Accountant")
        self.assertEqual(r["experience"], "6 years")
        self.assertEqual(r["notice_period"], "30 days")
        self.assertEqual(r["linkedin_url"], "https://www.linkedin.com/in/priya-raman-ca")
        self.assertIn("Tally Prime", r["skills"])
        self.assertNotIn("Tamil", r["skills"].split(", "))  # from "Tamil Nadu", not a skill
        self.assertEqual(r["skills"].split(", ").count("GST"), 0)  # covered by "GST Filing"

    def test_gulf_number_and_portfolio(self):
        r = parse_resume("Arun Kumar\narun.k@mail.com · +971 50 123 4567 · Dubai, UAE\n"
                         "Full Stack Developer with 4 years experience\nhttps://github.com/arunk")
        self.assertEqual(r["phone"], "+971 501234567")
        self.assertEqual(r["current_role"], "Full Stack Developer")
        self.assertEqual(r["portfolio_url"], "https://github.com/arunk")
        self.assertEqual(r["location"], "Dubai, UAE")

    def test_date_ranges_are_not_phone_numbers(self):
        self.assertEqual(parse_resume("Worked 2018 - 2021 and 2021 2024 at ABC")["phone"], "")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ResumeAutofillTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("af", "af@example.com", "pw")
        self.client.force_login(self.user)

    def upload(self, data, name="Priya_CV.pdf"):
        return self.client.post(reverse("jobs:resume_upload"),
                                {"title": "CV", "file": SimpleUploadedFile(name, data)}, follow=True)

    def test_upload_fills_empty_fields_only(self):
        self.user.profile.current_role = "Finance Lead"  # already typed: must stay
        self.user.profile.save()
        r = self.upload(make_pdf(SAMPLE))
        p = self.user.profile
        p.refresh_from_db()
        self.assertEqual(p.full_name, "Priya Raman")
        self.assertEqual(p.phone, "+91 9876543210")
        self.assertEqual(p.location, "Chennai, Tamil Nadu")
        self.assertEqual(p.current_role, "Finance Lead")
        self.assertIn("We filled in your", r.content.decode())

    def test_docx_upload_also_fills(self):
        self.upload(make_docx(SAMPLE), "cv.docx")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.notice_period, "30 days")

    def test_review_page_lets_you_replace_and_merges_skills(self):
        self.user.profile.current_role = "Finance Lead"
        self.user.profile.skills = "Leadership"
        self.user.profile.save()
        self.upload(make_pdf(SAMPLE))
        resume = self.user.resumes.get()
        page = self.client.get(reverse("jobs:resume_autofill", args=[resume.pk]))
        self.assertContains(page, "Senior Accountant")
        self.assertContains(page, "Finance Lead")
        self.client.post(reverse("jobs:resume_autofill", args=[resume.pk]), {"use": ["current_role", "skills"]})
        p = self.user.profile
        p.refresh_from_db()
        self.assertEqual(p.current_role, "Senior Accountant")
        self.assertTrue(p.skills.startswith("Leadership, Tally Prime"))

    def test_unreadable_file_is_explained(self):
        r = self.upload(b"%PDF-1.4 not really a pdf", "scan.pdf")
        self.assertContains(r, "read details from it automatically")
        self.assertTrue(self.user.resumes.exists())  # the upload itself still works

    def test_cannot_autofill_from_someone_elses_resume(self):
        other = get_user_model().objects.create_user("af2", "af2@example.com", "pw")
        self.client.force_login(other)
        self.upload(make_pdf(SAMPLE))
        theirs = other.resumes.get()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("jobs:resume_autofill", args=[theirs.pk])).status_code, 404)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class QuickApplyResumeReadTests(TestCase):
    url = "/resume/read/"

    def test_returns_details_without_storing_anything(self):
        before = sum(len(f) for _, _, f in os.walk(TMP_MEDIA))
        r = self.client.post(self.url, {"file": SimpleUploadedFile("cv.pdf", make_pdf(SAMPLE))})
        found = r.json()["found"]
        self.assertEqual(found["name"], "Priya Raman")
        self.assertEqual((found["phone_cc"], found["phone_local"]), ("91", "9876543210"))
        self.assertEqual(found["current_role"], "Senior Accountant")
        self.assertFalse(Resume.objects.exists())
        self.assertEqual(sum(len(f) for _, _, f in os.walk(TMP_MEDIA)), before)

    def test_rejects_other_file_types(self):
        r = self.client.post(self.url, {"file": SimpleUploadedFile("cv.exe", b"MZ")})
        self.assertEqual(r.status_code, 400)

    def test_rate_limited(self):
        import time
        s = self.client.session
        s["resume_reads"] = [time.time()] * 20
        s.save()
        r = self.client.post(self.url, {"file": SimpleUploadedFile("cv.pdf", make_pdf(SAMPLE))})
        self.assertEqual(r.status_code, 429)

    def test_job_page_offers_it(self):
        self.assertContains(self.client.get(make_job().get_absolute_url()), "Fill from my resume")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ResumeShareLinkTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.user = U.objects.create_user("sh", "sh@example.com", "pw")
        self.user.profile.full_name = "Priya Raman"
        self.user.profile.save()
        self.client.force_login(self.user)
        self.client.post(reverse("jobs:resume_upload"), {"title": "Accounts resume", "file": pdf("a.pdf")})
        self.client.post(reverse("jobs:resume_upload"), {"title": "Sales resume", "file": pdf("b.pdf")})
        self.r = Resume.objects.get(title="Accounts resume")
        self.anon = self.client_class()

    def test_token_is_a_long_unguessable_hash(self):
        tokens = list(Resume.objects.values_list("share_token", flat=True))
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{40}", t) for t in tokens))
        self.assertEqual(len(set(tokens)), 2)
        self.assertRegex(self.r.share_path(), r"^/priya-raman/cv-[a-z0-9]{6}$")  # short, readable, not an id
        self.assertNotEqual(self.r.short_code, Resume.objects.get(title="Sales resume").short_code)

    def test_anyone_with_the_link_can_open_it_privately(self):
        res = self.anon.get(self.r.share_path())
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "application/pdf")
        self.assertIn("no-store", res["Cache-Control"])
        self.assertIn("noindex", res["X-Robots-Tag"])
        self.assertEqual(res["Referrer-Policy"], "no-referrer")
        self.assertEqual(self.anon.get(f"/r/{self.r.share_token}/").status_code, 200)  # old long links still work
        self.assertEqual(self.anon.get(f"/someone-else/cv-{self.r.short_code}").status_code, 200)  # name is cosmetic

    def test_wrong_or_guessed_links_fail(self):
        self.assertEqual(self.anon.get("/r/" + "0" * 40 + "/x/").status_code, 404)
        self.assertEqual(self.anon.get(f"/r/{self.r.pk}/").status_code, 404)
        self.assertEqual(self.anon.get("/r/" + self.r.share_token[:-1] + "/").status_code, 404)
        self.assertEqual(self.anon.get("/priya-raman/cv").status_code, 404)
        self.assertEqual(self.anon.get("/priya-raman/cv-aaaaaa").status_code, 404)

    def test_new_link_stops_the_old_one(self):
        old = self.r.share_path()
        self.client.post(reverse("jobs:resume_reset_link", args=[self.r.pk]))
        self.r.refresh_from_db()
        self.assertNotEqual(old, self.r.share_path())
        self.assertEqual(self.anon.get(old).status_code, 404)
        self.assertEqual(self.anon.get(self.r.share_path()).status_code, 200)

    def test_only_owner_can_reset(self):
        other = get_user_model().objects.create_user("sh2", "sh2@example.com", "pw")
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse("jobs:resume_reset_link", args=[self.r.pk])).status_code, 404)

    def test_deleted_resume_or_suspended_account_closes_link(self):
        path = self.r.share_path()
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.anon.get(path).status_code, 404)
        self.user.is_active = True
        self.user.save()
        self.client.force_login(self.user)
        self.client.post(reverse("jobs:resume_delete", args=[self.r.pk]))
        self.assertEqual(self.anon.get(path).status_code, 404)

    def test_application_email_uses_share_link(self):
        page = self.client.get(make_job().get_absolute_url())
        self.assertContains(page, f"http://testserver/priya-raman/cv-{self.r.short_code}")
        self.assertNotContains(page, "/dashboard/resumes/")
        self.assertNotContains(page, self.r.share_token)  # the long hash isn't used in emails

    def test_profile_offers_copy_and_new_link(self):
        page = self.client.get(reverse("jobs:profile"))
        self.assertContains(page, self.r.share_path())
        self.assertContains(page, "Copy link")


@override_settings(JOB_ALERTS_ASYNC=False, JOB_ALERT_MIN_SCORE=60)
class JobAlertTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.staff = U.objects.create_user("hra", "hra@example.com", "pw", is_staff=True)

        def cand(username, **profile):
            u = U.objects.create_user(username, f"{username}@example.com", "pw")
            for k, v in profile.items():
                setattr(u.profile, k, v)
            u.profile.save()
            return u
        self.match = cand("pyfan", full_name="Arun", current_role="Python Developer", skills="Python, Django",
                          location="Kochi, Kerala", experience="3 years", alert_level="matches")
        self.nomatch = cand("chef", current_role="Chef", skills="Cooking", location="Delhi", alert_level="matches")
        self.everything = cand("all")  # new accounts default to every new role
        self.off = cand("quiet", current_role="Python Developer", skills="Python, Django",
                        location="Kochi, Kerala", alert_level="off")
        self.client.force_login(self.staff)

    def publish(self, **extra):
        data = dict(title="Python Developer", location="Kochi, Kerala", work_mode="hybrid",
                    employment_type="full_time", openings=1, experience="2 years", skills="Python, Django",
                    apply_by_email="on", status="open", email_subject="", email_body="")
        data.update(extra)
        return self.client.post(reverse("dashboard:job_create"), data, follow=True)

    def test_publishing_emails_matching_candidates_once(self):
        r = self.publish()
        to = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(to, ["all@example.com", "pyfan@example.com"])
        self.assertContains(r, "Emailing 2 candidates")
        msg = next(m for m in mail.outbox if m.to == ["pyfan@example.com"])
        self.assertIn("100% match", msg.subject)
        self.assertIn("/jobs/", msg.body)
        self.assertIn("Skills you have: Python, Django", msg.body)
        self.assertIn("List-Unsubscribe", msg.extra_headers)
        self.assertEqual(msg.alternatives[0][1], "text/html")
        # Saving again or re-publishing never re-sends.
        job = Job.objects.get()
        self.client.post(reverse("dashboard:job_status", args=[job.pk]), {"status": "closed"})
        self.client.post(reverse("dashboard:job_status", args=[job.pk]), {"status": "open"})
        self.assertEqual(len(mail.outbox), 2)

    def test_drafts_and_expired_roles_send_nothing(self):
        self.publish(status="draft")
        self.assertEqual(len(mail.outbox), 0)
        from datetime import date, timedelta
        self.publish(title="Late", closes_on=(date.today() - timedelta(days=1)).isoformat())
        self.assertEqual(len(mail.outbox), 0)

    def test_publishing_a_draft_later_sends_alerts(self):
        self.publish(status="draft")
        job = Job.objects.get()
        r = self.client.post(reverse("dashboard:job_status", args=[job.pk]), {"status": "open"}, follow=True)
        self.assertEqual(len(mail.outbox), 2)
        self.assertContains(r, "Emailing 2 candidates")

    def test_suspended_and_staff_are_skipped(self):
        self.match.is_active = False
        self.match.save()
        self.publish()
        self.assertEqual([m.to[0] for m in mail.outbox], ["all@example.com"])

    def test_unsubscribe_link_works_without_signing_in(self):
        self.publish()
        msg = next(m for m in mail.outbox if m.to == ["pyfan@example.com"])
        url = re.search(r"http://testserver(/alerts/off/[^\s]+/)", msg.body).group(1)
        anon = self.client_class()
        self.assertContains(anon.get(url), "Stop job alert emails?")
        self.assertContains(anon.post(url), "Job alerts are off")
        self.match.profile.refresh_from_db()
        self.assertEqual(self.match.profile.alert_level, "off")

    def test_forged_unsubscribe_link_fails(self):
        self.assertEqual(self.client_class().get("/alerts/off/not-a-real-token/").status_code, 404)

    def test_profile_choice_saves(self):
        self.client.force_login(self.nomatch)
        self.client.post(reverse("jobs:profile"), {"alert_level": "off"})
        self.nomatch.profile.refresh_from_db()
        self.assertEqual(self.nomatch.profile.alert_level, "off")
        self.client.post(reverse("jobs:profile"), {"full_name": "Chef"})  # missing choice keeps it
        self.nomatch.profile.refresh_from_db()
        self.assertEqual(self.nomatch.profile.alert_level, "off")

    def test_new_accounts_default_to_every_new_role(self):
        u = get_user_model().objects.create_user("fresh", "fresh@example.com", "pw")
        self.assertEqual(u.profile.alert_level, "all")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_not_marked_sent_while_email_is_not_connected(self):
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            r = self.publish()
        self.assertContains(r, "will get a job alert once email is connected")
        self.assertFalse(JobAlert.objects.exists())

    def test_pending_alerts_go_out_after_connecting(self):
        import io, contextlib
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish()
        self.assertEqual(len(mail.outbox), 0)
        page = self.client.get(reverse("dashboard:email"))
        self.assertContains(page, "Email is connected")  # tests use a real (in-memory) backend
        self.client.post(reverse("dashboard:email"), {"action": "pending"})
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["all@example.com", "pyfan@example.com"])
        self.assertEqual(mail.outbox[0].reply_to, ["careers@tharickhr.com"])

    def test_email_page_test_message(self):
        self.client.post(reverse("dashboard:email"), {"action": "test", "to": "me@example.com"})
        self.assertEqual(mail.outbox[-1].to, ["me@example.com"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_email_page_explains_when_not_connected(self):
        self.assertContains(self.client.get(reverse("dashboard:email")), "Email isn't connected yet")


class MatchScoreTests(TestCase):
    def test_scores(self):
        from .matching import match
        job = make_job(title="Python Developer", location="Kochi", skills="Python, Django, AWS", experience="2-4 years")
        u = get_user_model().objects.create_user("ms", "ms@example.com", "pw")
        u.profile.skills, u.profile.location, u.profile.experience = "Python, Django", "Kochi, Kerala", "3 years"
        r = match(job, u.profile)
        self.assertEqual(r["matched"], ["Python", "Django"])
        self.assertEqual(r["missing"], ["AWS"])
        self.assertEqual(r["score"], 80)  # 40 skills + 20 city + 20 experience
        self.assertIsNone(match(job, None)["score"])

    def test_home_deck_shows_best_match_first(self):
        make_job(title="Chef", location="Delhi")
        make_job(title="Python Developer", location="Kochi", skills="Python")
        u = get_user_model().objects.create_user("dk", "dk@example.com", "pw")
        u.profile.skills, u.profile.location = "Python", "Kochi"
        u.profile.save()
        self.client.force_login(u)
        page = self.client.get(reverse("jobs:list")).content.decode()
        self.assertIn("Your best matches", page)
        self.assertLess(page.index("Python Developer</a></h3>"), page.index("Chef</a></h3>"))


class ShareTests(TestCase):
    def setUp(self):
        self.job = make_job(title="Python Developer", company="hostlanetechnolab", location="Kochi",
                            summary="Build Django apps for clients.")

    def test_share_image_is_a_small_jpeg(self):
        from io import BytesIO
        from PIL import Image
        r = self.client.get(reverse("jobs:share_image", args=[self.job.slug]))
        self.assertEqual(r["Content-Type"], "image/jpeg")
        self.assertLess(len(r.content), 300 * 1024)  # WhatsApp ignores bigger previews
        self.assertEqual(Image.open(BytesIO(r.content)).size, (1200, 630))

    def test_draft_has_no_public_image(self):
        draft = make_job(title="Secret", status=Job.Status.DRAFT)
        self.assertEqual(self.client.get(reverse("jobs:share_image", args=[draft.slug])).status_code, 404)

    def test_job_page_has_preview_tags_and_share_button(self):
        page = self.client.get(self.job.get_absolute_url()).content.decode()
        self.assertIn('property="og:title" content="Python Developer at hostlanetechnolab, Kochi"', page)
        self.assertIn('property="og:description" content="Build Django apps for clients."', page)
        self.assertIn(f'/jobs/{self.job.slug}/share.jpg?v=', page)
        self.assertIn('name="twitter:card" content="summary_large_image"', page)
        self.assertIn('data-share', page)
        self.assertIn(f'data-url="http://testserver/jobs/{self.job.slug}/"', page)
        self.assertIn('data-text="Python Developer at hostlanetechnolab (Kochi). Apply here:"', page)

    def test_cards_and_home_preview(self):
        page = self.client.get(reverse("jobs:list")).content.decode()
        self.assertIn('aria-label="Share Python Developer"', page)
        self.assertIn('/share.jpg"', page)
        r = self.client.get(reverse("jobs:site_share_image"))
        self.assertEqual(r["Content-Type"], "image/jpeg")


class NoJobCodeInMessagesTests(TestCase):
    def test_application_and_question_texts_have_no_reference_code(self):
        job = make_job(title="Data Analyst", apply_by_whatsapp=True, apply_whatsapp="+91 98765 43210")
        page = self.client.get(job.get_absolute_url()).content.decode()
        self.assertNotIn(job.code, page)  # not in the email, WhatsApp text, question link or page
        self.assertIn("Application for Data Analyst", page)
        self.assertIn("Question%20about%20Data%20Analyst", page)
