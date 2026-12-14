from datetime import datetime, timedelta
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from .models import Booking, Flat, Stage, Lead
from .security import (
    admin,
    audit,
    bookings,
    flats,
    leads,
    require,
    snapshot,
    can_decide,
)


def next_close(project, timestamp):
    day = timezone.localtime(timestamp).date()
    for _ in range(366):
        day += timedelta(days=1)
        if (
            str(day.isoweekday()) in project.working_days
            and day.isoformat() not in project.holidays
        ):
            return timezone.make_aware(datetime.combine(day, project.close_time))
    raise ValidationError("Check the project calendar.")


def set_state(actor, booking, flat, state, reason, before):
    old_flat = snapshot(flat)
    booking.state = state
    booking.reason = reason
    if state not in ("On hold", "Pending approval"):
        booking.deadline = None
    booking.save()
    flat.status = state if state in Booking.LIVE else "Available"
    flat.reason = reason
    flat.save()
    audit(actor, booking, state, reason, before)
    audit(actor, flat, flat.status, reason, old_flat)
    if state in (
        "Pending approval",
        "Booked",
        "Rejected",
        "Withdrawn",
        "Expired",
        "Cancelled",
        "On hold",
    ):
        lead = Lead.objects.select_for_update().get(pk=booking.lead_id)
        if lead.booking_set.filter(state__in=["Sold", "Booked"]).exists():
            target = "Booked"
        elif lead.booking_set.filter(state="Pending approval").exists():
            target = "Booking initiated"
        elif lead.stage.name in ("Booked", "Booking initiated"):
            target = "Negotiation"
        else:
            return
        stage = Stage.objects.filter(name=target, active=True).first()
        if stage and stage.pk != lead.stage_id:
            old = snapshot(lead)
            lead.stage = stage
            lead.save(update_fields=["stage"])
            audit(actor, lead, "Booking stage", before=old)


def correct_status(user, flat, target, reason, expected, booking_id):
    require(admin(user))
    current = Booking.objects.filter(flat=flat, state__in=Booking.LIVE).first()
    if expected != flat.status or str(current.pk if current else "") != booking_id:
        raise ValidationError("The reservation changed. Check the flat again.")
    if not reason or target == flat.status:
        raise ValidationError("Choose a different status and give a reason.")
    if current and target in ("Available", "Blocked"):
        set_state(user, current, flat, "Cancelled", reason, snapshot(current))
        if target == "Available":
            return
    if target in ("Available", "Blocked"):
        before = snapshot(flat)
        flat.status, flat.reason = target, reason
        flat.save()
        audit(user, flat, "Status correction", reason, before)
    elif current and (current.state, target) in (
        ("Sold", "Booked"),
        ("Booked", "Sold"),
        ("Pending approval", "On hold"),
        ("Booked", "Pending approval"),
    ):
        before = snapshot(current)
        if target == "On hold":
            current.submitted = None
            current.deadline = timezone.now() + timedelta(
                hours=flat.site.project.hold_hours
            )
        if target == "Pending approval":
            current.deadline = next_close(flat.site.project, timezone.now())
        set_state(user, current, flat, target, reason, before)
    else:
        raise ValidationError(
            "Use the booking workflow to create or approve a reservation."
        )


def expire_locked(flat):
    current = Booking.objects.filter(
        flat=flat,
        state__in=["On hold", "Pending approval"],
        deadline__lte=timezone.now(),
    ).first()
    if current:
        set_state(
            None,
            current,
            flat,
            "Expired",
            current.state + " deadline passed",
            snapshot(current),
        )
    return bool(current)


def expire_due():
    ids = Booking.objects.filter(
        deadline__lte=timezone.now(), state__in=["On hold", "Pending approval"]
    ).values_list("flat_id", flat=True)
    for pk in list(ids):
        with transaction.atomic():
            expire_locked(Flat.objects.select_for_update().get(pk=pk))


@transaction.atomic
def hold(user, lead_id, flat_id):
    require(admin(user) or (user.edit_sales and user.reserve_flats))
    lead = get_object_or_404(leads(user), pk=lead_id)
    flat = get_object_or_404(flats(user).select_for_update(of=("self",)), pk=flat_id)
    expire_locked(flat)
    if (
        flat.site != lead.site
        or flat.status != "Available"
        or not all(
            item.active
            for item in (flat.floor, flat.floor.tower, flat.site, flat.site.project)
        )
    ):
        raise ValidationError(
            "Flat unavailable or outside the enquiry site. Choose another flat."
        )
    record = Booking(
        flat=flat,
        lead=lead,
        creator=user,
        price=flat.price,
        deadline=timezone.now() + timedelta(hours=flat.site.project.hold_hours),
    )
    set_state(user, record, flat, "On hold", "", {})
    return record


@transaction.atomic
def transition(user, pk, action, reason="", price=None, terms=""):
    record = get_object_or_404(bookings(user), pk=pk)
    flat = Flat.objects.select_for_update().get(pk=record.flat_id)
    if expire_locked(flat):
        return "Deadline passed. Check availability again."
    record = get_object_or_404(bookings(user), pk=pk)
    if action in ("approve", "reject") or (
        action == "extend" and record.state == "Pending approval"
    ):
        require(can_decide(user, record))
    elif not admin(user):
        require(
            user.sales
            and user.edit_sales
            and leads(user).filter(pk=record.lead_id).exists()
        )
    before = snapshot(record)
    reason = reason.strip()
    if action in ("cancel", "sold"):
        require(admin(user))
    if action in ("extend", "release") and record.state == "On hold":
        require(admin(user) or user.manage_holds)
    if (
        action in ("reject", "extend", "cancel", "sold", "release", "withdraw")
        and not reason
    ):
        raise ValidationError("Enter a reason.")
    if record.state == "On hold" and action in ("save", "submit"):
        require(admin(user) or user.submit_bookings)
        if price is not None:
            require(admin(user) or user.see_prices)
            record.price = price
        record.terms = terms.strip()
        if action == "save":
            record.save()
            audit(user, record, "Draft saved", before=before)
            return "Draft saved. Hold deadline unchanged."
        project = flat.site.project
        missing = set(project.required_documents) - set(
            record.document_set.values_list("title", flat=True)
        )
        if missing or not record.terms or record.price is None:
            raise ValidationError(
                "Add terms, price and required files. Missing documents: "
                + ", ".join(sorted(missing))
            )
        record.submitted = timezone.now()
        record.deadline = next_close(project, record.submitted)
        state = "Pending approval"
    elif action == "extend" and record.state in ("On hold", "Pending approval"):
        project = flat.site.project
        if record.state == "On hold":
            record.deadline += timedelta(hours=project.hold_hours)
        else:
            record.deadline = next_close(project, record.deadline)
        record.reason = reason
        record.save()
        audit(user, record, "Extended", reason, before)
        return "Deadline extended."
    else:
        state = {
            ("On hold", "release"): "Released",
            ("Pending approval", "withdraw"): "Withdrawn",
            ("Pending approval", "approve"): "Booked",
            ("Pending approval", "reject"): "Rejected",
            ("Booked", "cancel"): "Cancelled",
            ("Booked", "sold"): "Sold",
        }.get((record.state, action))
        if not state:
            raise ValidationError("This action no longer applies. Refresh the booking.")
    set_state(user, record, flat, state, reason, before)
    return state
