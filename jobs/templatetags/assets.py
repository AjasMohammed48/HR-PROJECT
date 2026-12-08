"""{% asset 'css/app.css' %} -> /static/css/app.css?v=<last-modified>

Cloudflare tells browsers to keep static files for hours. Putting the file's
modification time in the URL makes every change a new address, so visitors get
the new CSS/JS immediately instead of a stale copy.
"""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def asset(path):
    url = static(path)
    found = finders.find(path)
    if isinstance(found, (list, tuple)):
        found = found[0] if found else None
    try:
        return f"{url}?v={int(os.path.getmtime(found))}" if found else url
    except OSError:
        return url
