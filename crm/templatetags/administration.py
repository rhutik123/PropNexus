from django import template

register = template.Library()

# URLs and available actions always come from Django's permission-filtered app list.
GROUPS = {
    "Property structure": [
        ("crm.Project", "Projects", "inventory"),
        ("crm.Site", "Sites", "visits"),
        ("crm.Tower", "Towers", "inventory"),
        ("crm.Floor", "Floors", "home"),
    ],
    "People and access": [
        ("crm.Employee", "Employees", "leads"),
        ("auth.Group", "Permission groups", "shield"),
        ("otp_totp.TOTPDevice", "Authenticator devices", "lock"),
    ],
    "Business rules": [
        ("crm.Stage", "Sales stages", "reports"),
        ("crm.Category", "Bill categories", "bills"),
        ("crm.Policy", "Payroll policies", "payroll"),
    ],
    "Security and activity": [
        ("crm.Audit", "Audit log", "audit_log"),
        ("axes.AccessAttempt", "Access attempts", "review"),
        ("axes.AccessLog", "Access logs", "attendance"),
        ("axes.AccessFailureLog", "Failed sign-ins", "lock"),
    ],
}


@register.filter
def admin_groups(apps):
    visible = {
        model["model"]._meta.label: model
        for app in apps for model in app["models"]
        if model["admin_url"] or model["add_url"]
    }
    result = {}
    for group, entries in GROUPS.items():
        for key, label, icon in entries:
            model = visible.pop(key, None)
            if model:
                result.setdefault(group, []).append((model, label, icon))
    for model in visible.values():
        result.setdefault("Other tools", []).append((model, model["name"], "settings_home"))
    return result.items()
