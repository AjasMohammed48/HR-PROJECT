from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from jobs.models import Job

SAMPLES = [
    dict(
        title="Senior Accountant", department="Finance", location="Chennai",
        work_mode=Job.WorkMode.ONSITE, employment_type=Job.EmploymentType.FULL_TIME,
        experience="4-6 years", salary="6-9 LPA", openings=2, is_featured=True,
        summary="Own month-end close, GST filings and MIS reporting for a growing distribution business.",
        description="Our client, a 300-person distribution company, is strengthening its finance team. "
                    "You'll run the books end to end and work directly with the finance head.",
        responsibilities="Close the books every month on time\nPrepare and file GST and TDS returns\n"
                         "Build monthly MIS reports for management\nCoordinate with statutory auditors",
        requirements="B.Com or M.Com; CA Inter is a plus\n4+ years in a similar role\nStrong Tally Prime and Excel skills",
        skills="Tally Prime, GST, TDS, Excel, MIS",
        apply_by_email=True,
    ),
    dict(
        title="HR Executive", department="Human Resources", location="Coimbatore",
        work_mode=Job.WorkMode.HYBRID, employment_type=Job.EmploymentType.FULL_TIME,
        experience="1-3 years", salary="3-4.5 LPA", openings=1,
        summary="Handle hiring, onboarding and employee records for a manufacturing unit.",
        description="A good first or second HR role with exposure to the full employee lifecycle.",
        responsibilities="Source and screen candidates\nRun onboarding and induction\nMaintain attendance and leave records",
        requirements="MBA HR or equivalent\nComfortable speaking Tamil and English",
        skills="Recruitment, Onboarding, Excel, Payroll basics",
        apply_by_email=True, apply_by_link=True, apply_url="https://example.com/careers/hr-executive",
    ),
    dict(
        title="Customer Support Associate", company="BrightCart Retail", department="Support",
        location="Remote (India)", work_mode=Job.WorkMode.REMOTE, employment_type=Job.EmploymentType.CONTRACT,
        experience="0-2 years", openings=6,
        summary="Answer customer chats and emails for an online grocery brand. Freshers welcome.",
        description="Six-month contract with a path to a permanent role. Training is provided.",
        responsibilities="Resolve customer queries over chat and email\nLog issues and follow up until closed",
        requirements="Clear written English\nReliable internet and a laptop",
        skills="Communication, Zendesk, Typing",
        apply_by_email=False, apply_by_link=True, apply_url="https://example.com/brightcart/apply",
    ),
]


class Command(BaseCommand):
    help = "Create a few sample job openings for local testing."

    def handle(self, *args, **options):
        created = 0
        for i, data in enumerate(SAMPLES):
            if Job.objects.filter(title=data["title"]).exists():
                continue
            data = {**data, "apply_email": settings.COMPANY_EMAIL,
                    "closes_on": timezone.localdate() + timedelta(days=30 + 10 * i)}
            Job.objects.create(**data)
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Created {created} sample job(s)."))
