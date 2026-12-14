import json
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django_otp.plugins.otp_totp.models import TOTPDevice
from .models import Audit, Bill, Booking, Flat, Lead, Site, SavedView, Employee


def require(condition):
    if not condition:
        raise PermissionDenied


def revoke_sessions(employee, keep=None):
    from django.contrib.sessions.models import Session
    from django.utils import timezone

    for session in Session.objects.filter(expire_date__gt=timezone.now()).exclude(
        session_key=keep
    ):
        if session.get_decoded().get("_auth_user_id") == str(employee.pk):
            session.delete()


def admin(user):
    return user.is_superuser


def sites(user):
    qs = Site.objects.select_related("project")
    if admin(user):
        return qs
    return qs.filter(Q(project__in=user.projects.all()) | Q(pk__in=user.sites.all()))


def leads(user):
    require(admin(user) or user.sales)
    qs = Lead.objects.select_related(
        "customer", "owner", "site__project", "stage"
    ).filter(site__in=sites(user))
    return qs if admin(user) or user.team_access else qs.filter(owner=user)


def flats(user):
    require(admin(user) or user.sales)
    return Flat.objects.select_related("floor__tower__site__project").filter(
        floor__tower__site__in=sites(user)
    )


def personnel(user, grant):
    if admin(user):
        return Employee.objects.all()
    require(getattr(user, grant))
    return user.managed_people.exclude(pk=user.pk).filter(is_superuser=False)


def can_decide(user, record):
    return admin(user) or (
        user.approve_bookings
        and record.creator_id != user.pk
        and record.lead.owner_id != user.pk
        and sites(user).filter(pk=record.lead.site_id).exists()
    )


def bookings(user, include_reviews=True):
    scope = Q(lead__in=leads(user)) if admin(user) or user.sales else Q(pk__in=[])
    require(admin(user) or user.sales or user.approve_bookings)
    if include_reviews and user.approve_bookings:
        scope |= Q(lead__site__in=sites(user), state="Pending approval")

    return Booking.objects.select_related(
        "flat", "lead__site__project", "lead__customer", "lead__owner"
    ).filter(scope)


def bills(user):
    require(admin(user) or user.accounts)
    if admin(user):
        return Bill.objects.all()
    scope = Q(site__in=sites(user)) | Q(site=None, project__in=user.projects.all())
    if user.company_bills:
        scope |= Q(project=None, site=None)
    return Bill.objects.filter(scope)


def snapshot(obj):
    fields = {
        field.attname: getattr(obj, field.attname)
        for field in obj._meta.concrete_fields
        if field.name
        not in ("password", "key", "extracted", "photo", "file", "last_login")
    }
    for field in obj._meta.local_many_to_many:
        fields[field.name] = list(getattr(obj, field.name).values_list("pk", flat=True))
    return json.loads(json.dumps(fields, cls=DjangoJSONEncoder))


def audit(actor, obj, action, reason="", before=None):
    Audit.objects.create(
        actor=actor,
        entity=obj._meta.model_name,
        record=str(obj.pk),
        action=action,
        reason=reason,
        before=before or {},
        after=snapshot(obj),
    )


def navigation(request):
    u = request.user
    if not u.is_authenticated:
        return {}
    module = request.resolver_match.url_name if request.resolver_match else None
    saved = (
        SavedView.objects.filter(employee=u, module=module)
        if module in ("leads", "inventory", "bookings", "bills")
        else None
    )
    access = dict(
        saved_views=saved,
        is_admin=admin(u),
        reviewer=admin(u) or u.review_attendance,
        pay_manager=admin(u) or u.manage_payroll,
        booking_access=admin(u) or u.sales or u.approve_bookings,
        sales=admin(u) or u.sales,
        finance=admin(u) or u.accounts,
        write_sales=admin(u) or (u.sales and u.edit_sales),
        pricing=admin(u) or u.see_prices,
        loan_access=admin(u) or u.see_loans,
        write_bills=admin(u) or u.edit_bills,
        export_allowed=admin(u) or u.export,
        can_extend=admin(u) or u.manage_holds,
    )


    groups = {
        "Workspace": [
            ("home", "Dashboard", access["sales"]),
            ("reports", "Reports", True),
        ],
        "Sales": [
            ("leads", "Leads", access["sales"]),
            ("inventory", "Flat inventory", access["sales"]),
            ("bookings", "Bookings", access["booking_access"]),
        ],
        "People": [
            ("attendance", "My attendance", admin(u) or u.attendance),
            ("review", "Attendance review", access["reviewer"]),
            ("payroll", "Payroll", access["pay_manager"]),
        ],
        "Finance": [("bills", "Bills", access["finance"])],
        "Administration": [
            ("settings_home", "Company settings", admin(u)),
            ("admin:crm_audit_changelist", "Audit log", admin(u)),
        ],
    }
    nav_groups = {}
    for group, items in groups.items():
        for name, label, visible in items:
            if not visible:
                continue
            url = reverse(name)
            current = request.path == url or (url != "/" and request.path.startswith(url))
            item = dict(name=name, label=label, url=url, current=current)
            nav_groups.setdefault(group, []).append(item)
            if current:
                access.update(section=group, destination=item)
    return dict(access, nav_groups=nav_groups)


class AccessMiddleware:
    def process_exception(self, request, exception):
        from django.shortcuts import render
        from django.http import HttpResponseBadRequest

        if isinstance(exception, ValidationError):
            from . import workforce

            route = request.resolver_match.url_name
            if route in ("decide", "bulk_review"):
                return workforce.review(request, exception.messages)
            if route == "payroll":
                return workforce.payroll(request, exception.messages)
            destinations = {"import_flats": "/inventory/", "extract": "/bills/"}
            url = destinations.get(route, request.get_full_path())
            if route == "attach":
                url = "/bookings/%s/" % request.resolver_match.kwargs["pk"]
            if route == "merge":
                url = "/leads/%s/" % request.resolver_match.kwargs["pk"]
            return render(
                request,
                "invalid.html",
                {"errors": exception.messages, "return_url": url},
                status=400,
            )
        if isinstance(exception, (ValueError, OverflowError)):
            return HttpResponseBadRequest("Invalid number, date or record ID.")
        return None

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = request.user
        if not request.path.startswith("/login/"):
            if not u.is_authenticated:
                return redirect("login")
            if request.path != "/logout/":
                if (
                    admin(u)
                    and not u.is_verified()
                    and TOTPDevice.objects.filter(user=u, confirmed=True).exists()
                    and request.path != "/mfa/"
                ):
                    return redirect("mfa")
                if u.change_password and request.path not in ("/password/", "/mfa/"):
                    return redirect("password")
                if request.path.startswith("/setup/") and not admin(u):
                    raise PermissionDenied
        response = self.get_response(request)
        add_never_cache_headers(response)
        response["Permissions-Policy"] = (
            "camera=(self), geolocation=(self), microphone=()"
        )
        if (
            not request.path.startswith("/setup/")
            and "Content-Security-Policy" not in response
        ):
            response["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            )
        return response
