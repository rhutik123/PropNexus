import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal
from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from .documents import validate_photo
from .models import Day, Employee, Payroll, Punch
from .security import admin, audit, require, sites, snapshot, personnel
from .views import page, history

DECISIONS = (
    "Approved present",
    "Admin present",
    "Absent",
    "Rejected",
    "Half day",
    "Paid leave",
    "Unpaid leave",
    "Holiday",
)


def policy_for(employee, on):
    return employee.policy_set.filter(effective__lte=on).first()


def month_start(day):
    return day.replace(day=1)


def lock_employee(pk, day):
    employee = get_object_or_404(Employee.objects.select_for_update(), pk=pk)
    if employee.payroll_set.filter(month=month_start(day), final=True).exists():
        raise ValidationError("Reopen the closed payroll before changing attendance.")
    return employee


class Location(forms.Form):
    latitude = forms.DecimalField(min_value=-90, max_value=90, decimal_places=7)
    longitude = forms.DecimalField(min_value=-180, max_value=180, decimal_places=7)
    accuracy = forms.FloatField(min_value=0)
    photo = forms.FileField()


@transaction.atomic
def attendance(request):
    u = request.user
    require(admin(u) or u.attendance)
    today = timezone.localdate()
    employee = lock_employee(u.pk, today) if request.method == "POST" else u
    record = employee.day_set.filter(date=today).first()
    action = "out" if record else "in"
    complete = record and (
        record.reviewer_id or record.punch_set.filter(kind="out").exists()
    )
    if request.method == "POST":
        if complete or action != request.POST.get("kind"):
            audit(u, u, "Duplicate attendance attempt")
            messages.warning(
                request, "Attendance already updated. Check the recorded times."
            )
            return redirect("attendance")
        location = Location(request.POST, request.FILES)
        if not location.is_valid() or request.FILES["photo"].size > 2500000:
            raise ValidationError(
                "A camera photo and valid location are required. Retry or contact Admin."
            )
        validate_photo(request.FILES["photo"].read(), selfie=True)
        request.FILES["photo"].seek(0)
        if not record:
            site = (
                get_object_or_404(sites(u), pk=request.POST["site"])
                if request.POST.get("site")
                else None
            )
            record = Day.objects.create(
                employee=u, date=today, site=site, status="Incomplete day"
            )
        else:
            record.status = "Pending verification"
            record.save()
        event = Punch.objects.create(day=record, kind=action, **location.cleaned_data)
        audit(u, event, "Check " + action)
        return redirect("attendance")
    return page(
        request,
        "attendance",
        record=record,
        kind=action,
        complete=complete,
        sites=sites(u),
        today=today,
        punches={p.kind: p.at for p in record.punch_set.all()} if record else {},
        days=u.day_set.prefetch_related("punch_set").order_by("-date")[:30],
        closed=u.payroll_set.filter(month=month_start(today), final=True).exists(),
        policy=policy_for(u, today),
    )


def times(day, policy):
    punches = (
        {event.kind: timezone.localtime(event.at) for event in day.punch_set.all()}
        if day
        else {}
    )
    if not policy or "in" not in punches:
        return 0, False, False
    start, end = punches["in"], punches.get("out")
    planned = datetime.combine(day.date, policy.start)
    late = start.replace(tzinfo=None) > planned + timedelta(
        minutes=policy.grace_minutes
    )
    early = bool(end and end.time() < policy.end)
    minutes = (
        max(0, int((end - start).total_seconds() / 60) - policy.break_minutes)
        if end
        else 0
    )
    return minutes, late, early


def paid_holidays(employee):
    from .models import Project
    from django.db.models import Q

    calendars = Project.objects.filter(
        Q(pk__in=employee.projects.all()) | Q(site__in=employee.sites.all())
    ).distinct()
    # Only shared dates are unambiguous when a worker has multiple calendars.
    sets = [set(p.holidays) for p in calendars]
    return set.intersection(*sets) if sets else set()


def review(request, errors=None):
    allowed = personnel(request.user, "review_attendance")
    on = (
        date.fromisoformat(request.POST["date"])
        if errors
        else date.fromisoformat(request.GET["date"])
        if request.GET.get("date")
        else timezone.localdate()
    )
    employees = Employee.objects.filter(
        attendance=True, is_active=True
    ) | Employee.objects.filter(day__date=on)
    team = []
    counts = {}
    closed = set(
        Payroll.objects.filter(
            employee__in=allowed, month=month_start(on), final=True
        ).values_list("employee_id", flat=True)
    )
    future = on > timezone.localdate()
    for employee in employees.filter(pk__in=allowed).distinct().order_by("username"):
        day = (
            employee.day_set.select_related("site__project")
            .prefetch_related("punch_set")
            .filter(date=on)
            .first()
        )
        policy = policy_for(employee, on)
        status = day.status if day else "No submission"
        if not day and policy and str(on.isoweekday()) not in policy.weekdays:
            status = "Weekly off"
        elif not day and on.isoformat() in paid_holidays(employee):
            status = "Project holiday"
        if request.GET.get("site"):
            if day and day.site_id:
                if str(day.site_id) != request.GET["site"]:
                    continue
            elif not sites(employee).filter(pk=request.GET["site"]).exists():
                continue
        if request.GET.get("q", "").lower() not in employee.username.lower():
            continue
        role = request.GET.get("role")
        if role in ("sales", "accounts", "is_superuser") and not getattr(
            employee, role
        ):
            continue
        counts[status] = counts.get(status, 0) + 1
        if request.GET.get("status") and request.GET["status"] != status:
            continue
        minutes, late, early = times(day, policy)
        team.append(
            dict(
                employee=employee,
                day=day,
                status=status,
                policy=policy,
                closed=employee.pk in closed,
                selectable=(
                    not future
                    and employee.pk not in closed
                    and status == "Pending verification"
                    and not day.reviewer_id
                    and len(day.punch_set.all()) == 2
                ),
                late=late,
                early=early,
                events=history(day) if day else [],
            )
        )
    return page(
        request,
        "review",
        team=team,
        errors=errors,
        failed_id=request.resolver_match.kwargs.get("pk"),
        on=on,
        counts=counts,
        total=sum(counts.values()),
        future=future,
        can_bulk=any(row["selectable"] for row in team),
        choices=DECISIONS,
        sites=sites(request.user),
    )


@require_POST
@transaction.atomic
def bulk_review(request):
    allowed = personnel(request.user, "review_attendance")
    on = date.fromisoformat(request.POST["date"])
    selected = sorted(set(int(pk) for pk in request.POST.getlist("employee")))
    if not selected or on > timezone.localdate():
        raise ValidationError("Select completed submissions for one day.")
    for pk in selected:
        get_object_or_404(allowed, pk=pk)
        employee = lock_employee(pk, on)
        day = get_object_or_404(Day, employee=employee, date=on)
        if day.reviewer_id or day.punch_set.count() != 2:
            raise ValidationError(
                "Review selection changed. Check the daily list again."
            )
        before = snapshot(day)
        day.status = "Approved present"
        day.reviewer = request.user
        day.save()
        audit(request.user, day, "Bulk approval", before=before)
    params = request.GET.copy()
    params["date"] = on.isoformat()
    return redirect("/review/?" + params.urlencode())


@require_POST
@transaction.atomic
def decide(request, pk):
    allowed = personnel(request.user, "review_attendance")
    on = date.fromisoformat(request.POST["date"])
    require(on <= timezone.localdate())
    get_object_or_404(allowed, pk=pk)
    employee = lock_employee(pk, on)
    day = Day.objects.filter(employee=employee, date=on).first()
    before = snapshot(day) if day else {}
    status = request.POST["status"]
    reason = request.POST.get("reason", "").strip()
    require(status in DECISIONS)
    if status == "Approved present" and (not day or day.punch_set.count() != 2):
        raise ValidationError(
            "Both events are required. Use Admin present with a reason for exceptions."
        )
    if not reason and (
        status != "Approved present"
        or day.reviewer_id
        or request.POST.get("corrected_minutes")
    ):
        raise ValidationError("Give a reason for this decision.")
    day = day or Day(employee=employee, date=on)
    day.status, day.reviewer, day.reason = status, request.user, reason
    day.corrected_minutes = request.POST.get("corrected_minutes") or None
    day.overtime_minutes = request.POST.get("overtime_minutes") or 0
    day.full_clean(exclude=["site"])
    day.save()
    audit(request.user, day, status, reason, before)
    params = request.GET.copy()
    params["date"] = on.isoformat()
    return redirect("/review/?" + params.urlencode())


def calculate(employee, month):
    days = [
        month.replace(day=i)
        for i in range(1, calendar.monthrange(month.year, month.month)[1] + 1)
    ]
    inputs = []
    total = Decimal(0)
    policies = list(employee.policy_set.filter(effective__lte=days[-1]))
    holidays = paid_holidays(employee)
    for on in days:
        policy = next((p for p in policies if p.effective <= on), None)
        day = employee.day_set.filter(date=on).first()
        if not policy:
            if day or not policies:
                raise ValidationError(
                    "Add an effective payroll policy for this period."
                )
            continue
        if not day and str(on.isoweekday()) not in policy.weekdays:
            continue
        line = dict(
            date=on.isoformat(),
            policy=snapshot(policy),
            attendance=snapshot(day) if day else {},
            status=day.status if day else "No submission",
            pay="0.00",
        )
        inputs.append(line)
        if not day and on.isoformat() in holidays:
            line["status"] = "Project holiday"
            day = Day(employee=employee, date=on, status="Holiday")
        elif not day or not day.reviewer_id or day.status == "Rejected":
            line["pending"] = True
            continue
        if day.status in ("Absent", "Unpaid leave"):
            continue
        minutes, late, early = times(day, policy) if day.pk else (0, False, False)
        if day.corrected_minutes is not None:
            minutes = day.corrected_minutes
        fraction = Decimal("0.5") if day.status == "Half day" else Decimal(1)
        hours = Decimal(policy.minutes) / 60
        if policy.basis == "Monthly":
            divisor = sum(str(d.isoweekday()) in policy.weekdays for d in days)
            rate = policy.rate / divisor
        elif policy.basis == "Daily":
            rate = policy.rate
        else:
            rate = policy.rate * hours
            if day.status == "Approved present" or day.corrected_minutes is not None:
                fraction = min(fraction, Decimal(minutes) / policy.minutes)
        overtime = (
            rate * policy.overtime_multiplier * day.overtime_minutes / policy.minutes
        )
        amount = (
            rate * fraction
            + overtime
            - (policy.late_deduction if late else 0)
            - (policy.early_deduction if early else 0)
        )
        line.update(
            minutes=minutes,
            late=late,
            early=early,
            pay=str(amount.quantize(Decimal("0.01"))),
        )
        total += amount
    return inputs, total.quantize(Decimal("0.01"))


@transaction.atomic
def payroll(request, errors=None):
    employees = personnel(request.user, "manage_payroll").order_by("username")
    employee = None
    record = None
    month = (
        date.fromisoformat(request.GET["month"] + "-01")
        if request.GET.get("month")
        else month_start(timezone.localdate())
    )
    if request.GET.get("employee"):
        employee = get_object_or_404(
            employees.select_for_update(), pk=request.GET["employee"]
        )
        record = employee.payroll_set.filter(month=month).first()
        if request.method == "POST" and not errors:
            action = request.POST.get("action")
            reason = request.POST.get("reason", "").strip()
            before = snapshot(record) if record else {}
            if record and record.final:
                if action != "reopen" or not reason:
                    raise ValidationError("A reason is required to reopen payroll.")
                record.final = False
            else:
                require(action in ("draft", "final"))
                inputs, amount = calculate(employee, month)
                adjustment = forms.DecimalField(max_digits=13, decimal_places=2).clean(
                    request.POST.get("adjustment") or "0"
                )
                if adjustment and not reason:
                    raise ValidationError("Explain the adjustment.")
                if action == "final":
                    if any(line.get("pending") for line in inputs):
                        raise ValidationError(
                            "Resolve outstanding days before finalizing."
                        )
                    if (
                        not record
                        or inputs != record.inputs
                        or record.adjustment != adjustment
                    ):
                        raise ValidationError(
                            "Save and review the updated draft first."
                        )
                record = record or Payroll(employee=employee, month=month)
                record.inputs = inputs
                record.amount = amount + adjustment
                record.adjustment = adjustment
                record.final = action == "final"
            record.reason = reason
            record.save()
            audit(request.user, record, action, reason, before)
            return redirect(request.get_full_path())
    roster = []
    if not employee:
        periods = {
            pay.employee_id: pay
            for pay in Payroll.objects.filter(employee__in=employees, month=month)
            .only("employee_id", "amount", "final")
        }
        roster = [(person, periods.get(person.pk)) for person in employees]
    return page(
        request,
        "payroll",
        roster=roster,
        today_iso=timezone.localdate().isoformat(),
        can_review_employee=bool(
            employee and (
                admin(request.user) or (
                    request.user.review_attendance
                    and personnel(request.user, "review_attendance").filter(pk=employee.pk).exists()
                )
            )
        ),
        pending=sum(1 for line in record.inputs if line.get("pending")) if record else 0,
        subtotal=record.amount - record.adjustment if record else None,
        errors=errors,
        employees=employees,
        employee=employee,
        record=record,
        month=month,
    )
