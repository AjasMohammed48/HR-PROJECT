import re
from urllib.parse import quote

from django.conf import settings
from django.utils.functional import SimpleLazyObject


def site(request):
    instagram = settings.COMPANY_INSTAGRAM.strip().lstrip("@")
    whatsapp = re.sub(r"\D", "", settings.COMPANY_WHATSAPP)
    from .messaging_views import unread_counts

    return {
        # Lazy so pages that never show the badge don't pay for the query.
        "UNREAD_MESSAGES": SimpleLazyObject(lambda: unread_counts(request.user)),
        "EMAIL_CONNECTED": "console" not in settings.EMAIL_BACKEND,
        "COMPANY_NAME": settings.COMPANY_NAME,
        "COMPANY_EMAIL": settings.COMPANY_EMAIL,
        "CONTACT": {
            "email": settings.COMPANY_EMAIL,
            "linkedin": settings.COMPANY_LINKEDIN,
            "instagram": f"https://www.instagram.com/{instagram}/" if instagram else "",
            # ig.me opens a direct message thread with the account.
            "instagram_dm": f"https://ig.me/m/{instagram}" if instagram else "",
            "instagram_handle": instagram,
            "whatsapp": f"https://wa.me/{whatsapp}?text={quote('Hi ' + settings.COMPANY_NAME + ', I have a question about a job opening.')}" if whatsapp else "",
        },
    }
