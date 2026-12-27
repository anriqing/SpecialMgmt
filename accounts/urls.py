from django.contrib.auth import views as auth_views
from django.urls import path

from accounts import views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("manage/users/", views.user_list, name="user_list"),
    path("manage/users/add-ldap/", views.ldap_user_add, name="ldap_user_add"),
    path("manage/users/sync-ldap/", views.ldap_user_sync, name="ldap_user_sync"),
]
