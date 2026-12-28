from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "专项管理后台"
admin.site.site_title = "专项管理后台"
admin.site.index_title = "后台管理"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("initiatives.urls")),
]
