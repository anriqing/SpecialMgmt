from django import forms
from django.apps import apps
from django.contrib import admin
from django.contrib.admin.widgets import FilteredSelectMultiple
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.contrib.auth.models import Permission

from .models import User

_PERMISSION_ACTIONS = {
    "add": "新增",
    "change": "修改",
    "delete": "删除",
    "view": "查看",
}


class ChinesePermissionChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        action = obj.codename.split("_", 1)[0]
        action_label = _PERMISSION_ACTIONS.get(action, obj.name)
        model = obj.content_type.model_class()
        model_name = str(model._meta.verbose_name) if model is not None else obj.content_type.name
        try:
            app_name = str(apps.get_app_config(obj.content_type.app_label).verbose_name)
        except LookupError:
            app_name = obj.content_type.app_label
        return f"{app_name}｜{model_name}｜{action_label}"


class ChineseUserChangeForm(UserChangeForm):
    user_permissions = ChinesePermissionChoiceField(
        queryset=Permission.objects.select_related("content_type"),
        required=False,
        label="用户权限",
        widget=FilteredSelectMultiple("用户权限", is_stacked=False),
    )


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    form = ChineseUserChangeForm
    list_display = ("username", "name", "department", "display_name", "email", "is_ldap", "is_staff", "is_active")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("个人信息", {"fields": ("first_name", "last_name", "email", "display_name", "name", "department", "is_ldap")}),
        ("权限", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("重要日期", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "password1", "password2")}),
        ("用户信息", {"fields": ("display_name", "name", "department", "email")}),
    )
