"""配置管理页的表单：按 config_store.SECTIONS 动态生成字段并校验。"""

from importlib.util import find_spec

from django import forms

from specialmgmt.config_store import SECTIONS


def _is_true(raw: str) -> bool:
    return raw.strip().lower() in ("1", "true", "yes", "on")


class ConfigForm(forms.Form):
    def __init__(self, *args, existing=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing = existing or {}
        for section in SECTIONS:
            sec = section["key"]
            current = self.existing.get(sec, {})
            for field in section["fields"]:
                key = field["key"]
                kind = field["kind"]
                value = current.get(key, field["default"])
                if kind == "bool":
                    bound = forms.BooleanField(
                        label=field["label"],
                        required=False,
                        help_text=field["help"],
                    )
                    bound.initial = _is_true(value)
                    self.fields[key] = bound
                elif kind == "int":
                    bound = forms.IntegerField(
                        label=field["label"],
                        required=True,
                        min_value=field.get("min"),
                        max_value=field.get("max"),
                        help_text=field["help"],
                        error_messages={
                            "required": "请输入整数",
                            "invalid": "请输入整数",
                            "min_value": f"不能小于 {field.get('min')}",
                            "max_value": f"不能大于 {field.get('max')}",
                        },
                    )
                    try:
                        bound.initial = int(value)
                    except (TypeError, ValueError):
                        bound.initial = int(field["default"])
                    self.fields[key] = bound
                elif kind == "secret":
                    placeholder = "已设置，留空保持不变" if value else "未设置"
                    bound = forms.CharField(
                        label=field["label"],
                        required=False,
                        help_text=field["help"],
                        widget=forms.PasswordInput(
                            render_value=False,
                            attrs={"autocomplete": "new-password", "placeholder": placeholder},
                        ),
                    )
                    self.fields[key] = bound
                    if key != "SECRET_KEY" and value:
                        self.fields["clear_" + key] = forms.BooleanField(
                            label="清除已保存的值",
                            required=False,
                        )
                else:
                    bound = forms.CharField(
                        label=field["label"],
                        required=False,
                        help_text=field["help"],
                    )
                    bound.initial = value
                    self.fields[key] = bound

    def clean(self):
        data = super().clean()
        for section in SECTIONS:
            for field in section["fields"]:
                key = field["key"]
                kind = field["kind"]
                value = data.get(key)
                if kind == "bool":
                    continue
                if kind == "int":
                    continue
                if not isinstance(value, str):
                    continue
                if kind == "list":
                    items = [item.strip() for item in value.split(",") if item.strip()]
                    data[key] = ",".join(items)
                elif kind == "url":
                    if not value:
                        self.add_error(key, "请输入站点地址")
                    elif not value.startswith(("http://", "https://")):
                        self.add_error(key, "站点地址需以 http:// 或 https:// 开头")
                if kind in ("text", "secret", "list") and ("\n" in value or "\r" in value):
                    self.add_error(key, "不能包含换行符")
        if data.get("EMAIL_USE_TLS") and data.get("EMAIL_USE_SSL"):
            self.add_error("EMAIL_USE_SSL", "不能与「使用 TLS」同时开启")
        if data.get("LDAP_ENABLED") and (
            find_spec("ldap") is None or find_spec("django_auth_ldap") is None
        ):
            self.add_error(
                "LDAP_ENABLED",
                "当前环境未安装 LDAP 依赖（requirements-ldap.txt），启用后服务将无法启动",
            )
        return data

    def resolved_values(self) -> dict[str, dict[str, str]]:
        """校验通过后要写入 config.ini 的完整值；密码类留空表示保持原值。"""
        data = self.cleaned_data
        result: dict[str, dict[str, str]] = {}
        for section in SECTIONS:
            sec = section["key"]
            result[sec] = {}
            current = self.existing.get(sec, {})
            for field in section["fields"]:
                key = field["key"]
                kind = field["kind"]
                if kind == "bool":
                    value = "true" if data.get(key) else "false"
                elif kind == "int":
                    value = str(data[key])
                elif kind == "secret":
                    clear_name = "clear_" + key
                    if clear_name in self.fields and data.get(clear_name):
                        value = ""
                    else:
                        submitted = data.get(key, "")
                        value = submitted if submitted else current.get(key, field["default"])
                else:
                    value = data.get(key, "")
                result[sec][key] = value
        return result


def form_sections(form: ConfigForm) -> list[dict]:
    """把表单整理成模板可直接遍历的分段结构。"""
    sections = []
    for section in SECTIONS:
        rows = []
        for spec in section["fields"]:
            key = spec["key"]
            clear_name = "clear_" + key
            rows.append(
                {
                    "spec": spec,
                    "bound": form[key],
                    "clear": form[clear_name] if clear_name in form.fields else None,
                    "is_checkbox": spec["kind"] == "bool",
                    "wide": spec.get("wide", False),
                }
            )
        sections.append({**section, "fields": rows})
    return sections
