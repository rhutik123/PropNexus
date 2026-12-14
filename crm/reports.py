import csv
import hashlib
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django import forms
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Audit, Day, Payroll, Loan, Activity
from .security import admin, require, bookings, leads, flats, bills, personnel
from .reservations import expire_due


class Period(forms.Form):
    start = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    end = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["end"] < data["start"]:
            raise forms.ValidationError("Choose an end date on or after the start.")
        return data

    def apply(self, queryset, field):
        for name, lookup in (("start", "gte"), ("end", "lte")):
            value = self.cleaned_data[name]
            if value:
                if field == "month":
                    value = value.replace(day=1)
                queryset = queryset.filter(**{field + "__" + lookup: value})
        return queryset


def data_sets(user, period):
    data = {}
    if admin(user) or user.sales:
        data["leads"] = period.apply(leads(user), "enquiry_date")
        data["inventory"] = flats(user)
        data["bookings"] = period.apply(
            bookings(user, include_reviews=False), "created__date"
        )
    if admin(user) or user.accounts:
        data["bills"] = period.apply(bills(user), "created__date")
    if admin(user) or user.manage_payroll:
        data["payroll"] = period.apply(
            Payroll.objects.filter(employee__in=personnel(user, "manage_payroll")),
            "month",
        )
    return data


@dataclass
class ReportSection:
    icon: str
    heading: str
    rows: list
    total: int | None = None


def summary(user, period, data):
    sections = []

    def counts(icon, label, rows, *fields):
        grouped = rows.values(*fields).annotate(total=Count("id")).order_by(*fields)
        items = [
            (" · ".join(str(row[f] or "Company") for f in fields), row["total"])
            for row in grouped
        ]
        sections.append(ReportSection(icon, label, items, sum(n for _, n in items)))

    if "leads" in data:
        counts(
            "inventory",
            "Current inventory",
            data["inventory"],
            "floor__tower__site__project__name",
            "status",
        )
        counts(
            "leads",
            "Pipeline by enquiry date",
            data["leads"],
            "site__project__name",
            "owner__username",
            "stage__name",
        )
        counts(
            "bookings",
            "Reservations created",
            data["bookings"],
            "lead__site__project__name",
            "state",
        )
        visits = Activity.objects.filter(lead__in=leads(user), kind="Site visit")
        counts("visits", "Site visits logged", period.apply(visits, "created__date"), "status")
        if admin(user) or user.see_loans:
            loans = Loan.objects.filter(
                booking__in=bookings(user, include_reviews=False)
            )
            counts(
                "loans",
                "Loans by application date",
                period.apply(loans, "application_date"),
                "status",
            )
    if "bills" in data:
        counts(
            "bills",
            "Bills uploaded",
            data["bills"].filter(archived=False),
            "project__name",
            "category__name",
        )
    if admin(user) or user.review_attendance:
        days = Day.objects.filter(employee__in=personnel(user, "review_attendance"))
        counts("attendance", "Attendance", period.apply(days, "date"), "status")
    if "payroll" in data:
        items = [
            (
                f"{r.month:%b %Y} · {r.employee} · "
                + ("Final" if r.final else "Draft"),
                f"INR {r.amount}",
            )
            for r in data["payroll"]
            .select_related("employee")
            .order_by("-month", "employee_id")
        ]
        sections.append(ReportSection("payroll", "Payroll by month", items))
    return sections


def reports(request):
    expire_due()
    period = Period(request.GET)
    today = timezone.localdate()
    context = {
        "period": period,
        "token": uuid.uuid4(),
        "today": today,
        "month_start": today.replace(day=1),
        "week_start": today - timedelta(days=6),
    }
    if period.is_valid():
        data = data_sets(request.user, period)
        context.update(sections=summary(request.user, period, data), exports=data)
    return render(request, "reports.html", context)


def export_pdf(sections, period):
    import pymupdf

    html = render_to_string(
        "report_pdf.html", {"sections": sections, "period": period.cleaned_data}
    )
    story = pymupdf.Story(html=html)
    paper = pymupdf.paper_rect("a4")

    def frame(number, filled):
        return paper, paper + (40, 42, -40, -42), None

    with story.write_with_links(frame) as document:
        for page in document:
            page.insert_text(
                (42, 820),
                f"PropNexus   /   Internal report                                     {page.number + 1} of {len(document)}",
                fontsize=9,
            )
        response = HttpResponse(
            document.tobytes(deflate=True), content_type="application/pdf"
        )
    response["Content-Disposition"] = 'attachment; filename="PropNexus-report.pdf"'
    return response


def export_csv(user, kind, rows):
    fields = {
        "leads": [
            "site__project__name",
            "customer__name",
            "customer__mobile",
            "owner__username",
            "stage__name",
        ],
        "inventory": [
            "floor__tower__site__project__name",
            "floor__tower__name",
            "floor__name",
            "number",
            "layout",
            "status",
        ],
        "bookings": [
            "lead__site__project__name",
            "flat__number",
            "lead__customer__name",
            "state",
            "deadline",
        ],
        "bills": [
            "project__name",
            "vendor",
            "reference",
            "category__name",
            "date",
            "archived",
        ],
        "payroll": ["employee__username", "month", "amount", "final"],
    }[kind]
    if kind == "inventory" and (admin(user) or user.see_prices):
        fields.append("price")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{kind}.csv"'
    writer = csv.writer(response)
    writer.writerow(fields)

    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    for row in rows.values_list(*fields):
        writer.writerow([safe(v) for v in row])
    return response


@require_http_methods(["GET", "HEAD", "POST"])
def export(request, kind):
    user = request.user
    require(admin(user) or user.export)
    period = Period(request.GET)
    if not period.is_valid():
        return reports(request)
    expire_due()
    data = data_sets(user, period)
    require(kind in data or (kind == "pdf" and data))
    if request.method == "HEAD":
        return HttpResponse(
            content_type="application/pdf" if kind == "pdf" else "text/csv"
        )
    if kind == "pdf":
        response = export_pdf(summary(user, period, data), period)
    else:
        response = export_csv(user, kind, data[kind])
    token = request.POST.get("token", "")
    key = hashlib.sha256(
        f"{user.pk}:{kind}:{request.GET.urlencode()}:{token}".encode()
    ).hexdigest()
    # Only collapse a browser retry. A new click generates a fresh token.
    from django.db import transaction
    from .models import Employee

    with transaction.atomic():
        Employee.objects.select_for_update().get(pk=user.pk)
        if not Audit.objects.filter(
            export_key=key, at__gte=timezone.now() - timedelta(seconds=3)
        ).exists():
            Audit.objects.create(
                export_key=key,
                actor=user,
                entity=kind,
                record="PDF" if kind == "pdf" else "CSV",
                action="Export",
                reason=str(period.cleaned_data),
            )
    return response
