import csv
import io
from datetime import timedelta
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST
from .forms import ActivityForm, CustomerForm, Draft, FlatForm, LeadForm, LoanForm
from .models import (
    Activity,
    Audit,
    Booking,
    Customer,
    Flat,
    Floor,
    Lead,
    Loan,
    Project,
    Stage,
    SavedView,
    Day,
    Payroll,
)
from .reservations import expire_due, hold, transition, correct_status
from .security import (
    admin,
    audit,
    bookings,
    can_decide,
    flats,
    leads,
    require,
    sites,
    snapshot,
    bills,
)


@require_POST
def save_view(request, module):
    from django.http import QueryDict
    from django.urls import reverse

    require(module in ("leads", "inventory", "bookings", "bills"))
    saved = SavedView.objects.filter(employee=request.user, module=module)
    if request.POST.get("remove"):
        get_object_or_404(saved, pk=request.POST["remove"]).delete()
    else:
        query = QueryDict(request.POST.get("query", "")).urlencode()
        name = request.POST.get("name", "").strip()
        if not name or len(name) > 64 or len(query) > 2000:
            raise ValidationError("Enter a short name and use fewer filters.")
        SavedView.objects.update_or_create(
            employee=request.user, module=module, name=name, defaults={"query": query}
        )
        return redirect(reverse(module) + "?" + query)
    return redirect(module)


def page(request, template, **context):
    return render(
        request,
        template + ".html",
        context,
        status=400 if context.get("errors") else 200,
    )


def editable(user):
    require(admin(user) or (user.sales and user.edit_sales))


def history(obj):
    return Audit.objects.filter(
        entity=obj._meta.model_name, record=str(obj.pk)
    ).select_related("actor")


def home(request):
    u = request.user
    if not (admin(u) or u.sales):
        if u.approve_bookings:
            return redirect("bookings")
        if u.review_attendance:
            return redirect("review")
        if u.manage_payroll:
            return redirect("payroll")
        return redirect(
            "bills" if u.accounts else "attendance" if u.attendance else "password"
        )
    expire_due()
    projects = Project.objects.filter(site__in=sites(u)).distinct()
    records = bookings(u)
    enquiries = leads(u)
    inventory = flats(u)
    chosen = request.GET.get("project", "")
    if chosen:
        project = get_object_or_404(projects, code=chosen)
        records = records.filter(lead__site__project=project)
        enquiries = enquiries.filter(site__project=project)
        inventory = inventory.filter(floor__tower__site__project=project)
    now = timezone.now()
    pending = records.filter(state="Pending approval").order_by("deadline")
    today = pending.filter(deadline__date=timezone.localdate())
    holds = records.filter(state="On hold").order_by("deadline")
    if not admin(u):
        holds = holds.filter(deadline__lte=now + timedelta(days=1))
    summary = {}
    if admin(u):
        doc_rows = bills(u).filter(archived=False)
        if chosen:
            doc_rows = doc_rows.filter(project=project)
        summary = dict(
            project_total=projects.filter(active=True).count(),
            recent=doc_rows.order_by("-created")[:4],
            pending_days=Day.objects.filter(
                date=timezone.localdate(), reviewer=None
            ).count(),
            open_payroll=Payroll.objects.filter(final=False).count(),
        )
    due = (
        Activity.objects.filter(
            lead__in=enquiries, status__in=["Scheduled", "Postponed", "Missed"]
        )
        .select_related("lead__customer")
        .order_by("due")
    )
    return page(
        request,
        "dashboard",
        projects=projects,
        chosen=chosen,
        pending=pending,
        today=today,
        holds=holds,
        due=due,
        new=enquiries.filter(stage__name="New lead"),
        now=now,
        available=inventory.filter(status="Available").count(),
        reviews=today if request.GET.get("today") else pending,
        **summary,
    )


def sales_list(request, template, rows, field, **context):
    """Count each state within the user's current search, before selecting a tab."""
    key = "stage" if template == "leads" else "status"
    current = request.GET.get(key, "")
    counts = dict(
        rows.order_by().values(field).annotate(n=Count("pk")).values_list(field, "n")
    )
    if current:
        counts.setdefault(current, 0)
        rows = rows.filter(**{field: current})
    priority = ["Available", "On hold", "Pending approval", "Booked", "Sold"]
    labels = [state for state in priority if state in counts]
    labels.extend(sorted(set(counts) - set(priority)))
    if template == "leads":
        stages = list(dict.fromkeys(Stage.objects.values_list("name", flat=True)))
        if current and current not in stages:
            stages.append(current)
        context["stages"] = stages
        labels = [name for name in stages if name in counts]
    filters = context.get("filters", request.GET)
    fields = {"project": "Project", "owner": "Owner"} if template == "leads" else {}
    if template == "inventory":
        fields = {
            "project": "Project", "site": "Site", "tower": "Tower",
            "floor": "Floor", "layout": "Layout", "min": "Min ₹", "max": "Max ₹",
        }
    active_filters = [
        (title, filters[name]) for name, title in fields.items() if filters.get(name)
    ]
    tabs = []
    for label in ["", *labels]:
        params = request.GET.copy()
        params.pop(key, None)
        if label:
            params[key] = label
        tabs.append({
            "label": label or "All",
            "count": counts[label] if label else sum(counts.values()),
            "active": label == current,
            "url": request.path + ("?" + params.urlencode() if params else ""),
        })
    return page(
        request,
        template,
        rows=rows,
        tabs=tabs,
        tab_key=key,
        current=current,
        active_filters=active_filters,
        filtered=any(value for name, value in request.GET.items() if name != "lead"),
        **context,
    )


def lead_list(request):
    qs = leads(request.user)
    query = request.GET.get("q", "").strip()
    if query:
        qs = qs.filter(
            Q(customer__name__icontains=query)
            | Q(customer__mobile__icontains=query)
            | Q(customer__email__icontains=query)
        )
    for field, key in (
        ("site__project__code", "project"),
        ("owner__username", "owner"),
    ):
        if request.GET.get(key):
            qs = qs.filter(**{field: request.GET[key]})
    return sales_list(
        request,
        "leads",
        qs.order_by("-pk"),
        "stage__name",
        projects=Project.objects.filter(site__in=sites(request.user)).distinct(),
    )


@transaction.atomic
def lead_form(request, pk=None):
    u = request.user
    editable(u)
    require(pk or admin(u) or u.create_leads)
    item = get_object_or_404(leads(u), pk=pk) if pk else Lead(owner=u)
    before = snapshot(item) if pk else {}
    accessible = Customer.objects.filter(lead__in=leads(u)).distinct()
    customer = item.customer if pk else None
    if not pk and request.GET.get("customer"):
        customer = get_object_or_404(accessible, pk=request.GET["customer"])
    contact = CustomerForm(request.POST or None) if not customer else None
    form = LeadForm(
        u,
        request.POST or None,
        instance=item,
        initial={} if pk else {"owner": u, "stage": Stage.objects.first()},
    )
    if form.is_valid() and (not contact or contact.is_valid()):
        if contact:
            data = contact.cleaned_data
            match = Q(mobile=data["mobile"])
            if data.get("email"):
                match |= Q(email__iexact=data["email"])
            duplicates = accessible.filter(match)
            if request.POST.get("link_customer"):
                customer = get_object_or_404(
                    duplicates, pk=request.POST["link_customer"]
                )
            elif duplicates.exists() and not request.POST.get("distinct"):
                return page(
                    request,
                    "form",
                    form=form,
                    contact=contact,
                    duplicates=duplicates,
                    title="Possible duplicate",
                )
            else:
                customer = contact.save()
                audit(u, customer, "Created")
        item.customer = customer
        form.save()
        audit(u, item, "Updated" if pk else "Created", before=before)
        return redirect("lead", item.pk)
    return page(
        request,
        "form",
        title="Edit enquiry" if pk else "New enquiry",
        form=form,
        contact=contact,
        subtitle=customer,
    )


def lead_detail(request, pk):
    expire_due()
    item = get_object_or_404(leads(request.user), pk=pk)
    related = leads(request.user).filter(customer=item.customer)
    similar = Q(mobile=item.customer.mobile)
    if item.customer.email:
        similar |= Q(email__iexact=item.customer.email)
    candidates = (
        Customer.objects.filter(similar, lead__isnull=False)
        .exclude(pk=item.customer_id)
        .distinct()
        if admin(request.user)
        else []
    )
    return page(
        request,
        "lead",
        item=item,
        candidates=candidates,
        related=related,
        activities=Activity.objects.filter(lead__in=related)
        .select_related("lead__site", "author")
        .order_by("-created"),
        records=bookings(request.user).filter(lead__in=related).order_by("-created"),
    )


@require_POST
@transaction.atomic
def merge_customer(request, pk):
    require(admin(request.user))
    target = get_object_or_404(Lead, pk=pk).customer_id
    source = int(request.POST.get("source", 0))
    reason = request.POST.get("reason", "").strip()
    matches = list(
        Customer.objects.select_for_update()
        .filter(pk__in=[source, target])
        .order_by("pk")
    )
    if len(matches) != 2 or not reason:
        raise ValidationError("Select a duplicate profile and give a reason.")
    a, b = matches
    if a.mobile != b.mobile and not (a.email and a.email.lower() == b.email.lower()):
        raise ValidationError("Contact details no longer match.")
    for lead in Lead.objects.select_for_update().filter(customer_id=source):
        old = snapshot(lead)
        lead.customer_id = target
        lead.save(update_fields=["customer"])
        audit(request.user, lead, "Linked duplicate profile", reason, old)
    audit(
        request.user,
        Customer.objects.get(pk=source),
        "Merged into customer " + str(target),
        reason,
    )
    return redirect("lead", pk)


@transaction.atomic
def edit_related(request, pk, kind, child=None):
    user = request.user
    editable(user)
    if kind == "loan":
        require(admin(user) or user.see_loans)
        parent = get_object_or_404(bookings(user, include_reviews=False), pk=pk)
        obj = (
            get_object_or_404(parent.loan_set, pk=child)
            if child
            else Loan(booking=parent)
        )
        cls = LoanForm
        target = "booking"
    else:
        parent = get_object_or_404(leads(user), pk=pk)
        target = "lead"
        if kind == "contact":
            require(
                admin(user)
                or not parent.customer.lead_set.exclude(pk__in=leads(user)).exists()
            )
            obj, cls = parent.customer, CustomerForm
        else:
            obj = (
                get_object_or_404(parent.activity_set, pk=child)
                if child
                else Activity(lead=parent, author=user)
            )
            cls = ActivityForm
    before = snapshot(obj) if obj.pk else {}
    form = cls(request.POST or None, instance=obj)
    if form.is_valid():
        form.save()
        audit(user, obj, "Saved", before=before)
        return redirect(target, pk)
    return page(request, "form", title=kind.title(), form=form, subtitle=parent)


def inventory(request):
    expire_due()
    u = request.user
    rows = flats(u)
    lead = None
    if request.GET.get("lead"):
        lead = get_object_or_404(leads(u), pk=request.GET["lead"])
        rows = rows.filter(floor__tower__site=lead.site)
    filters = request.GET.dict()
    if lead:
        filters.setdefault("layout", lead.layout)
        if admin(u) or u.see_prices:
            filters.setdefault("max", lead.budget)
    for key, field in (
        ("q", "number__icontains"),
        ("layout", "layout__icontains"),
        ("tower", "floor__tower__name__icontains"),
        ("floor", "floor__name"),
        ("site", "floor__tower__site__name"),
        ("project", "floor__tower__site__project__code"),
        ("min", "price__gte"),
        ("max", "price__lte"),
    ):
        if filters.get(key):
            if key in ("max", "min"):
                require(admin(u) or u.see_prices)
            rows = rows.filter(**{field: filters[key]})
    return sales_list(
        request,
        "inventory",
        rows.order_by("floor__tower__site__project__name", "floor__tower_id", "floor_id", "number"),
        "status",
        lead=lead,
        filters=filters,
        states=Flat.STATES,
        projects=Project.objects.filter(site__in=sites(u)).distinct(),
    )


@transaction.atomic
def edit_flat(request, pk=None):
    require(admin(request.user))
    obj = get_object_or_404(Flat.objects.select_for_update(), pk=pk) if pk else Flat()
    before = snapshot(obj) if pk else {}
    floor = (
        obj.floor
        if pk
        else Floor.objects.filter(pk=request.POST.get("floor") or None).first()
    )
    form = FlatForm(request.POST or None, instance=obj, floor=floor)
    if pk:
        form.fields["floor"].disabled = True
    if form.is_valid():
        form.save()
        audit(request.user, obj, "Saved", before=before)
        return redirect("flat", obj.pk)
    return page(request, "flat_form", form=form)


def flat_fields(request):
    require(admin(request.user))
    floor = Floor.objects.filter(pk=request.GET.get("floor") or None).first()
    return page(request, "flat_fields", form=FlatForm(floor=floor))


def flat_detail(request, pk):
    expire_due()
    u = request.user
    obj = get_object_or_404(flats(u), pk=pk)
    if request.method == "POST":
        if request.POST.get("lead"):
            result = hold(u, request.POST["lead"], pk)
            return redirect("booking", result.pk)
        require(admin(u))
        with transaction.atomic():
            obj = Flat.objects.select_for_update().get(pk=pk)
            correct_status(
                u,
                obj,
                request.POST.get("target"),
                request.POST.get("reason", "").strip(),
                request.POST.get("expected"),
                request.POST.get("booking_id"),
            )
        return redirect("flat", pk)
    return page(
        request,
        "flat",
        item=obj,
        leads=leads(u).filter(site=obj.site),
        expiry=timezone.now() + timedelta(hours=obj.site.project.hold_hours),
        current=obj.booking_set.filter(state__in=Booking.LIVE).first(),
        records=bookings(u).filter(flat=obj),
        events=history(obj),
    )


def booking_list(request):
    expire_due()
    rows = bookings(request.user).order_by("-created")
    q = request.GET.get("q", "")
    if q:
        rows = rows.filter(
            Q(flat__number__icontains=q)
            | Q(lead__customer__name__icontains=q)
            | Q(state__icontains=q)
        )
    return sales_list(request, "bookings", rows, "state")


def booking(request, pk):
    expire_due()
    u = request.user
    obj = get_object_or_404(bookings(u), pk=pk)
    form = Draft(request.POST or None, initial={"price": obj.price, "terms": obj.terms})
    if not admin(u) and not u.see_prices:
        del form.fields["price"]
    if request.method == "POST" and form.is_valid():
        action = request.POST.get("action", "")
        try:
            result = transition(
                u, pk, action, request.POST.get("reason", ""), **form.cleaned_data
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, result)
            if not bookings(u).filter(pk=pk).exists():
                return redirect("bookings")
            return redirect("booking", pk)
    loans = []
    own_scope = bookings(u, include_reviews=False).filter(pk=pk).exists()
    if own_scope and (admin(u) or u.see_loans):
        for loan in obj.loan_set.all():
            loan.changes = history(loan)
            loans.append(loan)
    return page(
        request,
        "booking",
        item=obj,
        form=form,
        events=history(obj),
        own_scope=own_scope,
        can_decide=can_decide(u, obj),
        docs=obj.document_set.all(),
        errors=form.non_field_errors(),
        loans=loans,
    )


@require_POST
@transaction.atomic
def import_flats(request):
    require(admin(request.user))
    file = request.FILES.get("csv")
    if not file or file.size > 2000000:
        raise ValidationError("Choose a UTF-8 CSV under 2 MB.")
    try:
        rows = csv.DictReader(io.StringIO(file.read().decode("utf-8-sig")), strict=True)
        for i, row in enumerate(rows, 2):
            if i > 5001:
                raise ValidationError("Import up to 5,000 flats at a time.")
            floor = Floor.objects.get(
                tower__site__project__code=row["project"],
                tower__site__name=row["site"],
                tower__name=row["tower"],
                name=row["floor"],
            )
            item = Flat(
                floor=floor,
                number=row["number"],
                layout=row["layout"],
                area=row["area"],
                price=row["price"],
                base_price=row["base_price"],
            )
            item.full_clean()
            item.save()
            audit(request.user, item, "CSV import")
    except (UnicodeError, KeyError, Floor.DoesNotExist, csv.Error, TypeError):
        raise ValidationError(
            "Check the CSV headers, encoding and project hierarchy. No rows saved."
        )
    messages.success(request, "Inventory imported.")
    return redirect("inventory")
