from django.db import migrations, models


def forwards(apps, schema_editor):
    Job = apps.get_model("jobs", "Job")
    for job in Job.objects.all():
        job.apply_by_email = job.apply_method in ("email", "both")
        job.apply_by_link = job.apply_method in ("link", "both")
        job.save(update_fields=["apply_by_email", "apply_by_link"])


def backwards(apps, schema_editor):
    Job = apps.get_model("jobs", "Job")
    for job in Job.objects.all():
        job.apply_method = ("both" if job.apply_by_email and job.apply_by_link
                            else "link" if job.apply_by_link else "email")
        job.save(update_fields=["apply_method"])


class Migration(migrations.Migration):
    dependencies = [("jobs", "0003_profile_suspension")]

    operations = [
        migrations.AddField("job", "apply_by_email", models.BooleanField("Email", default=True)),
        migrations.AddField("job", "apply_by_whatsapp", models.BooleanField("WhatsApp", default=False)),
        migrations.AddField("job", "apply_by_link", models.BooleanField("Company link", default=False)),
        migrations.AddField("job", "apply_whatsapp", models.CharField(
            "WhatsApp number", max_length=20, blank=True, help_text="With country code, e.g. +91 98765 43210.")),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField("job", "apply_method"),
        migrations.AlterField("application", "method", models.CharField(max_length=8, choices=[
            ("gmail", "Gmail"), ("outlook", "Outlook"), ("mailto", "Mail app"), ("whatsapp", "WhatsApp"),
            ("copy", "Copied email"), ("link", "Company link")])),
    ]
