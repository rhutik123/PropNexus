from django.db.models import Sum, Max
from axes.models import AccessAttempt
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import UserCreationForm
from .security import revoke_sessions
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from django_otp.plugins.otp_totp.models import TOTPDevice

from .models import Employee, Project, Site, Category, Tower, Floor, Audit
from .security import admin, require, audit, snapshot
from .views import page
from .forms import Date


class Lines(forms.CharField):
    def __init__(self, **kwargs):
        super().__init__(widget=forms.Textarea, required=False, **kwargs)

    def prepare_value(self, value):
        return chr(10).join(value) if isinstance(value, list) else value

    def clean(self, value):
        return [s.strip() for s in super().clean(value).splitlines() if s.strip()]


class Schema(Lines):
    def __init__(self):
        super().__init__(
            help_text="One field per line. Examples include Facing = East | West, Parking = number and Balcony = boolean. Other types include text, long, date and currency."
        )

    def prepare_value(self, value):
        if isinstance(value, dict):
            return chr(10).join(
                name + " = " + (" | ".join(kind) if isinstance(kind, list) else kind)
                for name, kind in value.items()
            )
        return value

    def clean(self, value):
        result = {}
        for line in super().clean(value):
            name, _, kind = line.partition("=")
            name, kind = name.strip(), kind.strip() or "text"
            if name in result or not name:
                raise forms.ValidationError("Each field needs a unique label.")
            result[name] = [v.strip() for v in kind.split("|")] if "|" in kind else kind
        return result


class ProjectForm(forms.ModelForm):
    holidays = Lines(help_text="One date per line, YYYY-MM-DD.")
    required_documents = Lines(help_text="One document name per line.")
    flat_fields = Schema()

    class Meta:
        model = Project
        fields = "__all__"
        widgets = {"start": Date(), "completion": Date()}


class CategoryForm(forms.ModelForm):
    fields = Schema()

    class Meta:
        model = Category
        fields = "__all__"


class AccessForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "is_active",
            "change_password",
            "sales",
            "accounts",
            "attendance",
            "projects",
            "sites",
            "team_access",
            "edit_sales",
            "create_leads",
            "see_prices",
            "reserve_flats",
            "manage_holds",
            "submit_bookings",
            "see_loans",
            "edit_bills",
            "archive_bills",
            "company_bills",
            "export",
            "approve_bookings",
            "review_attendance",
            "manage_payroll",
            "managed_people",
        )
        widgets = {
            key: forms.CheckboxSelectMultiple
            for key in ("projects", "sites", "managed_people")
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["managed_people"].queryset = Employee.objects.filter(
            is_superuser=False
        ).exclude(pk=self.instance.pk)


class NewEmployee(AccessForm, UserCreationForm):
    class Meta(AccessForm.Meta):
        pass


FORMS = {
    "projects": ProjectForm,
    "sites": forms.modelform_factory(Site, fields="__all__"),
    "towers": forms.modelform_factory(Tower, fields="__all__"),
    "floors": forms.modelform_factory(Floor, fields="__all__"),
    "employees": AccessForm,
    "categories": CategoryForm,
}


def locks():
    return AccessAttempt.objects.filter(
        attempt_time__gt=timezone.now() - settings.AXES_COOLOFF_TIME
    )


def settings_home(request):
    require(admin(request.user))
    attempts = []
    for dimension in ("username", "ip_address"):
        groups = (
            locks()
            .exclude(**{dimension: None})
            .values(dimension)
            .annotate(
                failures=Sum("failures_since_start"),
                latest=Max("attempt_time"),
                pk_value=Max("pk"),
            )
            .filter(failures__gte=settings.AXES_FAILURE_LIMIT)
        )
        for row in groups:
            attempts.append(
                dict(
                    pk=row["pk_value"],
                    dimension=dimension,
                    identity=row[dimension],
                    time=row["latest"],
                )
            )
    return page(
        request,
        "settings",
        totals={key: cls._meta.model.objects.count() for key, cls in FORMS.items()},
        attempts=attempts,
        backup=Employee.objects.filter(is_active=True, is_superuser=True)
        .exclude(pk=request.user.pk)
        .exists(),
        enrolled=TOTPDevice.objects.filter(user=request.user, confirmed=True).exists(),
    )


@require_POST
@transaction.atomic
def unlock(request, pk):
    require(admin(request.user))
    dimension = request.POST.get("dimension")
    require(dimension in ("username", "ip_address"))
    attempt = get_object_or_404(locks().select_for_update(), pk=pk)
    value = getattr(attempt, dimension)
    require(value)
    selected = locks().filter(**{dimension: value})
    failures = selected.aggregate(total=Sum("failures_since_start"))["total"]
    if failures < settings.AXES_FAILURE_LIMIT:
        return redirect("settings_home")
    Audit.objects.create(
        actor=request.user,
        entity="lockout",
        record=str(pk),
        action="Unlock",
        before={dimension: value, "failures": failures},
    )
    selected.delete()
    messages.success(request, "Lockout cleared.")
    return redirect("settings_home")


@transaction.atomic
def configure(request, module, pk=None):
    require(admin(request.user) and module in FORMS)
    cls = FORMS[module]
    model = cls._meta.model
    if pk is None:
        return page(
            request,
            "setup_list",
            module=module,
            rows=model.objects.all().order_by("pk"),
        )
    obj = get_object_or_404(model.objects.select_for_update(), pk=pk) if pk else model()
    before = snapshot(obj) if pk else {}
    if model == Employee:
        if obj.is_superuser:
            return redirect("admin:crm_employee_change", pk)
        if not pk:
            cls = NewEmployee
    form = cls(request.POST or None, instance=obj)
    if pk and model in (Site, Tower, Floor):
        for field in model._meta.fields:
            if field.is_relation:
                form.fields[field.name].disabled = True
    if form.is_valid():
        form.save()
        audit(request.user, obj, "Update" if pk else "Create", before=before)
        if model == Employee and pk:
            revoke_sessions(obj)
        messages.success(request, "Saved " + str(obj))
        return redirect("configure", module)
    headings = {
        "username": "Profile", "is_active": "Account and modules",
        "projects": "Assigned properties", "team_access": "Sales permissions",
        "edit_bills": "Bills and exports", "approve_bookings": "Approvals and payroll",
        "password1": "Sign-in credentials", "hold_hours": "Scheduling and bookings",
        "holidays": "Calendar and required documents", "flat_fields": "Flat specifications",
    }
    groups = {}
    heading = "Details"
    for field in form:
        heading = headings.get(field.name, heading)
        groups.setdefault(heading, []).append(field)
    return page(
        request,
        "editor",
        groups=groups,
        module=module,
        form=form,
        title=("Edit " if pk else "New ") + model._meta.verbose_name,
    )
