from django.urls import path

from . import candidates_views, messaging_views, resume_views, views

app_name = "jobs"

urlpatterns = [
    path("", views.job_list, name="list"),
    path("profile/", views.profile_edit, name="profile"),
    path("profile/resumes/upload/", resume_views.upload, name="resume_upload"),
    path("profile/resumes/<int:pk>/", resume_views.view_own, name="resume_view"),
    path("profile/resumes/<int:pk>/active/", resume_views.make_active, name="resume_active"),
    path("profile/resumes/<int:pk>/rename/", resume_views.rename, name="resume_rename"),
    path("profile/resumes/<int:pk>/delete/", resume_views.delete, name="resume_delete"),
    path("profile/resumes/<int:pk>/autofill/", resume_views.autofill, name="resume_autofill"),
    path("resume/read/", resume_views.read_for_quick_apply, name="resume_read"),
    path("alerts/off/<str:token>/", views.alerts_off, name="alerts_off"),
    path("profile/resumes/<int:pk>/new-link/", resume_views.reset_link, name="resume_reset_link"),
    path("r/<str:token>/", resume_views.shared, name="resume_share_short"),
    path("r/<str:token>/<slug:slug>/", resume_views.shared, name="resume_share"),
    # short resume link in emails, e.g. /shameer-shajahan/cv-k7p2qx (keep last: matches /<name>/cv-<code>)
    path("<slug:name>/cv-<str:code>", resume_views.shared_short, name="resume_short"),
    path("<slug:name>/cv-<str:code>/", resume_views.shared_short),
    path("saved/", views.saved_jobs, name="saved"),
    path("messages/", messaging_views.candidate_thread, name="messages"),
    path("messages/poll/", messaging_views.candidate_poll, name="messages_poll"),
    path("jobs/<slug:slug>/save/", views.toggle_save, name="save"),
    path("jobs/<slug:slug>/share.jpg", views.job_share_image, name="share_image"),
    path("share.jpg", views.site_share_image, name="site_share_image"),
    path("jobs/<slug:slug>/", views.job_detail, name="detail"),
    path("jobs/<slug:slug>/track/", views.track_apply, name="track"),
    path("jobs/<slug:slug>/apply/", views.apply_link, name="apply_link"),
]

dashboard_patterns = ([
    path("", views.dashboard, name="home"),
    path("jobs/new/", views.job_create, name="job_create"),
    path("jobs/<int:pk>/edit/", views.job_edit, name="job_edit"),
    path("jobs/<int:pk>/status/", views.job_status, name="job_status"),
    path("jobs/<int:pk>/duplicate/", views.job_duplicate, name="job_duplicate"),
    path("jobs/<int:pk>/delete/", views.job_delete, name="job_delete"),
    path("applications/", views.applications, name="applications"),
    path("candidates/", candidates_views.candidate_list, name="candidates"),
    path("candidates/<int:pk>/", candidates_views.candidate_detail, name="candidate"),
    path("candidates/<int:pk>/status/", candidates_views.candidate_status, name="candidate_status"),
    path("candidates/<int:pk>/remove/", candidates_views.candidate_remove, name="candidate_remove"),
    path("email/", views.email_settings, name="email"),
    path("messages/", messaging_views.inbox, name="inbox"),
    path("messages/<int:user_id>/", messaging_views.staff_thread, name="thread"),
    path("messages/<int:user_id>/poll/", messaging_views.staff_poll, name="thread_poll"),
    path("candidates/<int:pk>/resume/", views.resume, name="resume"),  # active resume, by profile (old links)
    path("resumes/<int:pk>/", resume_views.staff_view, name="resume_file"),
], "dashboard")
