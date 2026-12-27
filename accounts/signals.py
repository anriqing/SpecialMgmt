def populate_user_handler(sender, user, ldap_user, **kwargs):
    user.is_ldap = True
    user.set_unusable_password()
    if user.pk is None:
        # 真实 LDAP 登录时用户已存在；测试/边界场景下用户尚未保存。
        user.save()
    else:
        user.save(update_fields=["is_ldap", "password"])
