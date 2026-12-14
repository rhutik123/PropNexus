from django.contrib import admin
from django.shortcuts import redirect
from django.contrib.auth.admin import UserAdmin
from .security import revoke_sessions
from .models import (
    Employee,
    Project,
    Site,
    Tower,
    Floor,
    Stage,
    Policy,
    Category,
    Audit,
)
from .security import snapshot, audit

admin.site.site_header = "PropNexus / Administration"
admin.site.site_title = "PropNexus"
admin.site.index_title = "Advanced administration"
admin.site.enable_nav_sidebar = False
admin.site.has_permission = lambda request: (
    request.user.is_active and request.user.is_superuser
)


class LoggedAdmin(admin.ModelAdmin):
    actions = None

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        self_before = snapshot(type(obj).objects.get(pk=obj.pk)) if change else {}
        form.audit_before = self_before
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        for formset in formsets:
            for added in formset.new_objects:
                audit(request.user, added, "Create")
        obj = form.instance
        audit(
            request.user,
            obj,
            "Update" if change else "Create",
            before=form.audit_before,
        )
        if isinstance(obj, Employee):
            revoke_sessions(obj, request.session.session_key)

    def get_readonly_fields(self, request, obj=None):
        if obj and isinstance(obj, (Site, Tower, Floor)):
            return tuple(field.name for field in obj._meta.fields if field.is_relation)
        return super().get_readonly_fields(request, obj)


class PolicyInline(admin.StackedInline):
    model = Policy
    extra = 0
    can_delete = False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Employee)
class StaffAdmin(LoggedAdmin, UserAdmin):
    def get_readonly_fields(self, request, obj=None):
        if obj and obj.pk == request.user.pk:
            return ("is_active", "is_superuser")
        return super().get_readonly_fields(request, obj)

    def log_change(self, request, obj, message):
        if request.path.endswith("/password/"):
            if request.user.pk != obj.pk:
                obj.change_password = True
                obj.save(update_fields=["change_password"])
            audit(request.user, obj, "Administrator password reset")
        return super().log_change(request, obj, message)

    inlines = [PolicyInline]
    list_display = (
        "username",
        "email",
        "is_active",
        "sales",
        "accounts",
        "attendance",
        "is_superuser",
    )
    list_filter = (*UserAdmin.list_filter, "sales", "accounts", "attendance")
    access = (
        ("Account and workspaces", {"fields": (
            "is_superuser", "is_active", "change_password", "sales", "accounts", "attendance",
        )}),
        ("Assigned properties", {"fields": ("projects", "sites")}),
        ("Sales and bookings", {"fields": (
            "team_access", "edit_sales", "create_leads", "see_prices", "reserve_flats",
            "manage_holds", "see_loans", "submit_bookings", "approve_bookings",
        )}),
        ("Bills and exports", {"fields": (
            "edit_bills", "archive_bills", "company_bills", "export",
        )}),
        ("Attendance and payroll", {"fields": (
            "review_attendance", "manage_payroll", "managed_people",
        )}),
    )
    fieldsets = (*UserAdmin.fieldsets[:2], *access)
    add_fieldsets = (
        *UserAdmin.add_fieldsets,
        ("Profile", {"fields": ("first_name", "last_name", "email")}),
        *access,
    )
    filter_horizontal = ("projects", "sites", "managed_people")

    def save_model(self, request, obj, form, change):
        obj.is_staff = obj.is_superuser
        super().save_model(request, obj, form, change)


@admin.register(Policy)
class PolicyAdmin(LoggedAdmin):
    list_display = ("employee", "effective", "basis", "rate", "start", "end")
    search_fields = ("employee__username", "employee__first_name", "employee__last_name")
    list_filter = ("basis", "effective")

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Audit)
class AuditAdmin(admin.ModelAdmin):
    def changelist_view(self, request, extra_context=None):
        # Preserve existing Django admin filter bookmarks.
        if request.method == "GET" and not request.GET:
            return redirect("audit_log")
        return super().changelist_view(request, extra_context)


    list_display = ("at", "actor", "entity", "record", "action", "reason")
    list_filter = ("entity", "action", "actor", "at")
    search_fields = ("record", "reason", "action")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class NamedAdmin(LoggedAdmin):
    list_display = ("name", "active")
    search_fields = ("name",)
    list_filter = ("active",)


@admin.register(Project)
class ProjectAdmin(NamedAdmin):
    list_display = ("name", "code", "status", "hold_hours", "active")
    search_fields = ("name", "code", "address")


@admin.register(Site)
class SiteAdmin(NamedAdmin):
    list_display = ("name", "project", "active")
    search_fields = ("name", "project__name")


@admin.register(Tower)
class TowerAdmin(NamedAdmin):
    list_display = ("name", "site", "active")
    search_fields = ("name", "site__name", "site__project__name")
    list_select_related = ("site__project",)


@admin.register(Floor)
class FloorAdmin(NamedAdmin):
    list_display = ("name", "tower", "active")
    search_fields = ("name", "tower__name", "tower__site__name", "tower__site__project__name")
    list_select_related = ("tower__site__project",)


@admin.register(Stage)
class StageAdmin(NamedAdmin):
    list_display = ("name", "position", "active")


admin.site.register(Category, NamedAdmin)
