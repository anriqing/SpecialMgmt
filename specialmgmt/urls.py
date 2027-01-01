from django.contrib import admin
from django.urls import include, path

from specialmgmt import config_views

admin.site.site_header = "专项管理后台"
admin.site.site_title = "专项管理后台"
admin.site.index_title = "后台管理"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("manage/config/", config_views.config_edit, name="config_edit"),
    path("", include("accounts.urls")),
    path("", include("initiatives.urls")),
]
