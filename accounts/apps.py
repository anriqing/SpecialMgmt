from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'
    verbose_name = '账号管理'

    def ready(self):
        try:
            from django_auth_ldap.backend import populate_user
        except ImportError:
            return
        from .signals import populate_user_handler

        populate_user.connect(populate_user_handler, dispatch_uid="accounts.populate_user")
