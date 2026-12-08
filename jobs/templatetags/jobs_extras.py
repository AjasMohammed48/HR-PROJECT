from django import template
from django.utils import timezone
from django.utils.timesince import timesince

register = template.Library()


@register.filter
def posted(value):
    """'today', 'yesterday' or '3 days ago' style posting age."""
    if not value:
        return ""
    days = (timezone.localdate() - timezone.localtime(value).date()).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{timesince(value, depth=1)} ago"


@register.filter
def is_in(value, container):
    return bool(container) and value in container


@register.filter
def whatsapp(phone):
    from jobs.utils import whatsapp_number
    return whatsapp_number(phone)


@register.filter
def get(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None
