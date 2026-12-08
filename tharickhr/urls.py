from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from jobs.urls import dashboard_patterns

admin.site.site_header = f"{settings.COMPANY_NAME} admin"
admin.site.site_title = settings.COMPANY_NAME

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("dashboard/", include(dashboard_patterns)),
    path("", include("jobs.urls")),
]
# MEDIA (uploaded resumes) is intentionally not served publicly; staff download
# resumes through dashboard:resume.

handler404 = "jobs.views.page_not_found"
handler500 = "jobs.views.server_error"
