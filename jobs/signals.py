from allauth.socialaccount.signals import social_account_added, social_account_updated
from allauth.account.signals import user_signed_up
from django.conf import settings
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Profile, Resume


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.get_or_create(user=instance, defaults={"full_name": instance.get_full_name()})


def _fill_from_social(user, sociallogin):
    profile, _ = Profile.objects.get_or_create(user=user)
    data = sociallogin.account.extra_data or {}
    changed = False
    if not profile.full_name:
        name = user.get_full_name() or data.get("name") or ""
        if name:
            profile.full_name, changed = name, True
    if sociallogin.account.provider == "linkedin" and not profile.linkedin_url:
        url = data.get("profile") or data.get("publicProfileUrl")
        if url and url.startswith("http"):
            profile.linkedin_url, changed = url, True
    if changed:
        profile.save()


@receiver(user_signed_up)
def on_signed_up(request, user, sociallogin=None, **kwargs):
    if sociallogin is not None:
        _fill_from_social(user, sociallogin)


@receiver(social_account_added)
@receiver(social_account_updated)
def on_social_change(request, sociallogin, **kwargs):
    _fill_from_social(sociallogin.user, sociallogin)


@receiver(post_delete, sender=Resume)
def delete_resume_file(sender, instance, **kwargs):
    """Remove the stored file whenever a resume row goes (directly or via account removal)."""
    if instance.file:
        instance.file.delete(save=False)
