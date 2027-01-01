from django.urls import path

from .views import attachments as attachment_views
from .views import goals as goal_views
from .views import initiatives as initiative_views
from .views import insights as insight_views
from .views import meetings as meeting_views
from .views import members as member_views
from .views import tasks as task_views

urlpatterns = [
    path("", initiative_views.initiative_list, name="initiative_list"),
    path("overview/", insight_views.overview, name="overview"),
    path("initiatives/new/", initiative_views.initiative_create, name="initiative_create"),
    path("initiatives/<int:pk>/", initiative_views.initiative_detail, name="initiative_detail"),
    path("initiatives/<int:pk>/edit/", initiative_views.initiative_edit, name="initiative_edit"),
    path("initiatives/<int:pk>/owners/", initiative_views.initiative_owners, name="initiative_owners"),
    path("initiatives/<int:pk>/archive/", initiative_views.initiative_archive, name="initiative_archive"),
    path("initiatives/<int:pk>/members/", member_views.member_list, name="member_list"),
    path("initiatives/<int:pk>/members/add/", member_views.member_add, name="member_add"),
    path(
        "initiatives/<int:pk>/members/<int:user_id>/remove/",
        member_views.member_remove,
        name="member_remove",
    ),
    path("initiatives/<int:pk>/goals/", goal_views.goal_list, name="goal_list"),
    path("initiatives/<int:pk>/goals/new/", goal_views.goal_create, name="goal_create"),
    path("goals/<int:pk>/edit/", goal_views.goal_edit, name="goal_edit"),
    path("goals/<int:pk>/delete/", goal_views.goal_delete, name="goal_delete"),
    path("initiatives/<int:pk>/subgoals/new/", goal_views.subgoal_create, name="subgoal_create"),
    path("subgoals/<int:pk>/delete/", goal_views.subgoal_delete, name="subgoal_delete"),
    path("initiatives/<int:pk>/tasks/", task_views.task_list, name="task_list"),
    path("initiatives/<int:pk>/tasks/export/", task_views.task_export, name="task_export"),
    path("tasks/<int:pk>/", task_views.task_detail, name="task_detail"),
    path("tasks/<int:pk>/drawer/", task_views.task_drawer, name="task_drawer"),
    path("tasks/<int:pk>/progress-feed/", task_views.task_progress_feed, name="task_progress_feed"),
    path("tasks/<int:pk>/comments/add/", task_views.task_comment_add, name="task_comment_add"),
    path("tasks/<int:pk>/watch/", task_views.task_watch_toggle, name="task_watch_toggle"),
    path("tasks/<int:pk>/reminders/add/", task_views.task_reminder_add, name="task_reminder_add"),
    path(
        "tasks/<int:pk>/reminders/<int:reminder_id>/delete/",
        task_views.task_reminder_delete,
        name="task_reminder_delete",
    ),
    path("tasks/<int:pk>/edit/", task_views.task_edit, name="task_edit"),
    path("initiatives/<int:pk>/tasks/new/", task_views.task_create, name="task_create"),
    path("tasks/<int:pk>/progress/", task_views.task_progress, name="task_progress"),
    path("my-tasks/", task_views.my_tasks, name="my_tasks"),
    path("initiatives/<int:pk>/meetings/", meeting_views.meeting_list, name="meeting_list"),
    path("initiatives/<int:pk>/meetings/new/", meeting_views.meeting_create, name="meeting_create"),
    path("meetings/<int:pk>/", meeting_views.meeting_detail, name="meeting_detail"),
    path("meetings/<int:pk>/edit/", meeting_views.meeting_edit, name="meeting_edit"),
    path(
        "attachments/<str:target_type>/<int:object_id>/upload/",
        attachment_views.attachment_upload,
        name="attachment_upload",
    ),
    path(
        "attachments/<int:pk>/download/",
        attachment_views.attachment_download,
        name="attachment_download",
    ),
    path(
        "attachments/<int:pk>/preview/",
        attachment_views.attachment_preview,
        name="attachment_preview",
    ),
    path(
        "attachments/<int:pk>/delete/",
        attachment_views.attachment_delete,
        name="attachment_delete",
    ),
]
