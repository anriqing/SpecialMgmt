from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "display_name", "email", "is_ldap", "is_staff", "is_active")
    fieldsets = UserAdmin.fieldsets + (
        ("LDAP", {"fields": ("display_name", "is_ldap")}),
    )
