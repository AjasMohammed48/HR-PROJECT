from django.contrib import admin

from .models import Application, Job, Profile


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "location", "status", "apply_channels", "created_at")
    list_filter = ("status", "work_mode", "employment_type", "apply_by_email", "apply_by_whatsapp", "apply_by_link")
    search_fields = ("title", "company", "location", "skills")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "phone", "location", "current_role", "updated_at")
    search_fields = ("full_name", "user__email", "phone", "skills")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("job", "name", "email", "method", "created_at")
    list_filter = ("method", "job")
    search_fields = ("name", "email", "job__title")
