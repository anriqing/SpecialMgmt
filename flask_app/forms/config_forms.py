"""Dynamic form for editing config.ini sections."""

from importlib.util import find_spec

from markupsafe import Markup, escape

from flask_app.config_store import SECTIONS


def _is_true(raw) -> bool:
    if isinstance(raw, bool):
        return raw
    return str(raw or "").strip().lower() in ("1", "true", "yes", "on")


class FormField:
    def __init__(self, name, label, kind, value="", *, help_text="", spec=None):
        self.name = name
        self.label = label
        self.kind = kind
        self.value = value
        self.help_text = help_text
        self.spec = spec or {}
        self.errors = []

    @property
    def id_for_label(self):
        return f"id_{self.name}"

    def __call__(self, **kwargs):
        name = escape(self.name)
        field_id = escape(self.id_for_label)
        if self.kind == "bool":
            checked = " checked" if _is_true(self.value) else ""
            return Markup(
                f'<input type="checkbox" name="{name}" id="{field_id}"{checked}>'
            )
        if self.kind == "secret":
            placeholder = (
                "已设置，留空保持不变" if self.value else "未设置"
            )
            return Markup(
                f'<input type="password" name="{name}" id="{field_id}" value="" '
                f'placeholder="{escape(placeholder)}" autocomplete="new-password">'
            )
        if self.kind == "int":
            minimum = self.spec.get("min")
            maximum = self.spec.get("max")
            attrs = f'type="number" name="{name}" id="{field_id}" value="{escape(self.value)}"'
            if minimum is not None:
                attrs += f' min="{minimum}"'
            if maximum is not None:
                attrs += f' max="{maximum}"'
            return Markup(f"<input {attrs}>")
        return Markup(
            f'<input type="text" name="{name}" id="{field_id}" value="{escape(self.value)}">'
        )


def _field_specs():
    return [
        (section, field)
        for section in SECTIONS
        for field in section["fields"]
    ]


class ConfigForm:
    def __init__(self, formdata=None, existing=None):
        self.formdata = formdata
        self.existing = existing or {}
        self.fields = {}
        self.errors = {}
        self.non_field_errors = []
        self.cleaned_data = {}

        for section in SECTIONS:
            sec = section["key"]
            current = self.existing.get(sec, {})
            for spec in section["fields"]:
                key = spec["key"]
                kind = spec["kind"]
                existing_value = current.get(key, spec["default"])
                if kind == "bool":
                    value = (
                        _is_true(formdata.get(key))
                        if formdata is not None
                        else _is_true(existing_value)
                    )
                    self.fields[key] = FormField(
                        key,
                        spec["label"],
                        kind,
                        value=value,
                        help_text=spec.get("help", ""),
                        spec=spec,
                    )
                elif kind == "secret":
                    clear_name = "clear_" + key
                    if key != "SECRET_KEY" and existing_value:
                        clear_value = (
                            bool(formdata.get(clear_name))
                            if formdata is not None
                            else False
                        )
                        self.fields[clear_name] = FormField(
                            clear_name,
                            "清除已保存的值",
                            "bool",
                            value=clear_value,
                        )
                    self.fields[key] = FormField(
                        key,
                        spec["label"],
                        kind,
                        value=existing_value,
                        help_text=spec.get("help", ""),
                        spec=spec,
                    )
                else:
                    value = (
                        formdata.get(key, "")
                        if formdata is not None
                        else existing_value
                    )
                    self.fields[key] = FormField(
                        key,
                        spec["label"],
                        kind,
                        value=value,
                        help_text=spec.get("help", ""),
                        spec=spec,
                    )

    def __getitem__(self, key):
        return self.fields[key]

    def _add_error(self, key, message):
        self.fields[key].errors.append(message)
        self.errors.setdefault(key, []).append(message)

    def is_valid(self):
        self.errors = {}
        self.non_field_errors = []
        self.cleaned_data = {}
        for field in self.fields.values():
            field.errors = []
        for section in SECTIONS:
            for spec in section["fields"]:
                key = spec["key"]
                kind = spec["kind"]
                field = self.fields[key]
                if kind == "bool":
                    value = bool(self.formdata.get(key)) if self.formdata is not None else bool(field.value)
                    self.cleaned_data[key] = value
                elif kind == "int":
                    raw = (
                        self.formdata.get(key, "")
                        if self.formdata is not None
                        else field.value
                    )
                    try:
                        if isinstance(raw, str) and not raw.strip():
                            raise ValueError
                        value = int(raw)
                    except (TypeError, ValueError):
                        self._add_error(key, "请输入整数")
                    else:
                        minimum = spec.get("min")
                        maximum = spec.get("max")
                        if minimum is not None and value < minimum:
                            self._add_error(key, f"不能小于 {minimum}")
                        elif maximum is not None and value > maximum:
                            self._add_error(key, f"不能大于 {maximum}")
                        else:
                            self.cleaned_data[key] = value
                elif kind == "secret":
                    submitted = (
                        self.formdata.get(key, "")
                        if self.formdata is not None
                        else ""
                    )
                    if "\n" in submitted or "\r" in submitted:
                        self._add_error(key, "不能包含换行符")
                    self.cleaned_data[key] = submitted
                    if "clear_" + key in self.fields:
                        self.cleaned_data["clear_" + key] = (
                            bool(self.formdata.get("clear_" + key))
                            if self.formdata is not None
                            else False
                        )
                else:
                    raw = (
                        self.formdata.get(key, "")
                        if self.formdata is not None
                        else str(field.value or "")
                    )
                    if "\n" in raw or "\r" in raw:
                        if kind in ("text", "list"):
                            self._add_error(key, "不能包含换行符")
                    if kind == "list":
                        items = [item.strip() for item in raw.split(",") if item.strip()]
                        self.cleaned_data[key] = ",".join(items)
                    elif kind == "url":
                        if not raw:
                            self._add_error(key, "请输入站点地址")
                        elif not raw.startswith(("http://", "https://")):
                            self._add_error(key, "站点地址需以 http:// 或 https:// 开头")
                        self.cleaned_data[key] = raw
                    else:
                        self.cleaned_data[key] = raw
        if self.cleaned_data.get("EMAIL_USE_TLS") and self.cleaned_data.get("EMAIL_USE_SSL"):
            self._add_error("EMAIL_USE_SSL", "不能与「使用 TLS」同时开启")
        if self.cleaned_data.get("LDAP_ENABLED") and find_spec("ldap") is None:
            self._add_error(
                "LDAP_ENABLED",
                "当前环境未安装 LDAP 依赖（requirements-ldap.txt），启用后服务将无法启动",
            )
        return not self.errors

    def resolved_values(self):
        result = {}
        for section in SECTIONS:
            sec = section["key"]
            result[sec] = {}
            current = self.existing.get(sec, {})
            for spec in section["fields"]:
                key = spec["key"]
                kind = spec["kind"]
                if kind == "bool":
                    value = "true" if self.cleaned_data.get(key) else "false"
                elif kind == "int":
                    value = str(self.cleaned_data.get(key, spec["default"]))
                elif kind == "secret":
                    clear_name = "clear_" + key
                    if clear_name in self.fields and self.cleaned_data.get(clear_name):
                        value = ""
                    else:
                        submitted = self.cleaned_data.get(key, "")
                        value = (
                            submitted
                            if submitted
                            else current.get(key, spec["default"])
                        )
                else:
                    value = self.cleaned_data.get(key, "")
                result[sec][key] = value
        return result


def form_sections(form):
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
