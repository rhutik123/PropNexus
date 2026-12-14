import csv
from django.http import HttpResponse
from django.db.models import Count
from django.utils import timezone
from .models import Audit, Day, Payroll, Loan, Activity
from .security import admin, require, bookings, leads, flats, bills
from .views import page
from .reservations import expire_due


def reports(request):
    u = request.user
    expire_due()
    context = {}
    if admin(u) or u.sales:
        context.update(
            inventory=flats(u)
            .values("floor__tower__site__project__name", "status")
            .annotate(total=Count("id"))
            .order_by("floor__tower__site__project__name", "status"),
            pipeline=leads(u)
            .values("site__project__name", "owner__username", "stage__name")
            .annotate(total=Count("id")),
            visits=Activity.objects.filter(lead__in=leads(u), kind="Site visit")
            .values("status")
            .annotate(total=Count("id")),
        )
        if admin(u) or u.see_loans:
            context["loans"] = (
                Loan.objects.filter(booking__in=bookings(u))
                .values("status")
                .annotate(total=Count("id"))
            )
    if admin(u) or u.accounts:
        context["categories"] = (
            bills(u)
            .filter(archived=False)
            .values("project__name", "category__name")
            .annotate(total=Count("id"))
        )
    if admin(u):
        context.update(
            attendance=Day.objects.filter(date=timezone.localdate())
            .values("status")
            .annotate(total=Count("id")),
            salaries=Payroll.objects.order_by("-month")[:30],
        )
    return page(request, "reports", **context)


def export(request, kind):
    user = request.user
    require(admin(user) or user.export)
    expire_due()
    if kind == "leads":
        qs, fields = (
            leads(user),
            [
                "site__project__name",
                "customer__name",
                "customer__mobile",
                "owner__username",
                "stage__name",
            ],
        )
    elif kind == "inventory":
        qs, fields = (
            flats(user),
            [
                "floor__tower__site__project__name",
                "floor__tower__name",
                "floor__name",
                "number",
                "layout",
                "status",
            ],
        )
        if admin(user) or user.see_prices:
            fields.append("price")
    elif kind == "bookings":
        qs, fields = (
            bookings(user),
            [
                "lead__site__project__name",
                "flat__number",
                "lead__customer__name",
                "state",
                "deadline",
            ],
        )
    elif kind == "bills":
        qs, fields = (
            bills(user),
            [
                "project__name",
                "vendor",
                "reference",
                "category__name",
                "date",
                "archived",
            ],
        )
    else:
        require(admin(user) and kind == "payroll")
        qs, fields = (
            Payroll.objects.all(),
            ["employee__username", "month", "amount", "final"],
        )
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{kind}.csv"'
    writer = csv.writer(response)
    writer.writerow(fields)

    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    for row in qs.values_list(*fields):
        writer.writerow([safe(v) for v in row])
    Audit.objects.create(actor=user, entity=kind, record="CSV", action="Export")
    return response
