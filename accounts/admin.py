from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "name", "department", "display_name", "email", "is_ldap", "is_staff", "is_active")
    fieldsets = UserAdmin.fieldsets + (
        ("LDAP / 用户信息", {"fields": ("display_name", "name", "department", "is_ldap")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("用户信息", {"fields": ("display_name", "name", "department", "email")}),
    )
