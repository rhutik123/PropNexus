import uuid
from datetime import time
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone


def money(**kwargs):
    return models.DecimalField(
        max_digits=15, decimal_places=2, validators=[MinValueValidator(0)], **kwargs
    )


def private_path(instance, filename):
    return f"{instance._meta.model_name}/{uuid.uuid4().hex}"


class Named(models.Model):
    name = models.CharField(max_length=120)
    active = models.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name


def validate_schema(fields):
    if not isinstance(fields, dict):
        raise ValidationError("Enter a set of named fields.")
    for name, kind in fields.items():
        choices = (
            isinstance(kind, list)
            and kind
            and all(isinstance(c, str) and c.strip() for c in kind)
        )
        if not name.strip() or not (
            choices or kind in ("text", "long", "number", "date", "currency", "boolean")
        ):
            raise ValidationError("Check field names and types.")


class Project(Named):
    flat_fields = models.JSONField(
        default=dict, blank=True, validators=[validate_schema]
    )
    code = models.SlugField(unique=True)
    address = models.TextField(blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=32, default="Active")
    start = models.DateField(null=True, blank=True)
    completion = models.DateField(null=True, blank=True)
    hold_hours = models.PositiveIntegerField(
        default=24, validators=[MinValueValidator(1), MaxValueValidator(8760)]
    )
    close_time = models.TimeField(default=time(18))
    working_days = models.CharField(
        default="12345",
        max_length=7,
        help_text="ISO weekdays, Monday 1 through Sunday 7",
    )
    holidays = models.JSONField(
        default=list, blank=True, help_text="List of YYYY-MM-DD strings"
    )
    required_documents = models.JSONField(
        default=list, blank=True, help_text="List of document names"
    )

    def clean(self):
        if not set(self.working_days) <= set("1234567") or not self.working_days:
            raise ValidationError("Use weekday digits 1–7.")
        for values in (self.holidays, self.required_documents):
            if not isinstance(values, list) or not all(
                isinstance(v, str) and v.strip() for v in values
            ):
                raise ValidationError("Enter lists of text values.")
        from datetime import date

        for day in self.holidays:
            try:
                if date.fromisoformat(day).isoformat() != day:
                    raise ValueError
            except ValueError:
                raise ValidationError("Enter holidays as YYYY-MM-DD.")
        if self.completion and self.start and self.completion < self.start:
            raise ValidationError("Completion precedes the start date.")


class Site(Named):
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    address = models.TextField(blank=True)

    class Meta:
        unique_together = ("project", "name")

    def __str__(self):
        return f"{self.project} / {self.name}"


class Tower(Named):
    site = models.ForeignKey(Site, on_delete=models.PROTECT)

    class Meta:
        unique_together = ("site", "name")

    def __str__(self):
        return f"{self.site} / {self.name}"


class Floor(Named):
    tower = models.ForeignKey(Tower, on_delete=models.PROTECT)

    class Meta:
        unique_together = ("tower", "name")

    def __str__(self):
        return f"{self.tower} / {self.name}"


class Employee(AbstractUser):
    approve_bookings = models.BooleanField(
        default=False,
        help_text="Decide other employees’ pending requests at assigned sites.",
    )
    review_attendance = models.BooleanField(default=False)
    manage_payroll = models.BooleanField(default=False)
    managed_people = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        help_text="Employees covered by attendance review and payroll permissions.",
    )
    sales = models.BooleanField(default=False)
    accounts = models.BooleanField(default=False)
    attendance = models.BooleanField(default=False)
    projects = models.ManyToManyField(
        Project, blank=True, help_text="Grants access to all sites in these projects"
    )
    sites = models.ManyToManyField(
        Site, blank=True, help_text="Additional individual sites"
    )
    team_access = models.BooleanField(default=False)
    edit_sales = models.BooleanField(default=True)
    create_leads = models.BooleanField(default=True)
    reserve_flats = models.BooleanField(default=True)
    submit_bookings = models.BooleanField(default=True)
    archive_bills = models.BooleanField(default=False)
    see_prices = models.BooleanField(default=True)
    manage_holds = models.BooleanField(default=False)
    see_loans = models.BooleanField(default=False)
    edit_bills = models.BooleanField(default=True)
    company_bills = models.BooleanField(default=False)
    export = models.BooleanField(default=False)
    change_password = models.BooleanField(default=True)


class Audit(models.Model):
    export_key = models.CharField(
        max_length=64, null=True, db_index=True, editable=False
    )
    at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(Employee, on_delete=models.PROTECT, null=True)
    entity = models.CharField(max_length=64)
    record = models.CharField(max_length=80)
    action = models.CharField(max_length=80)
    reason = models.TextField(blank=True)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)

    class Meta:
        ordering = ["-at"]


class Flat(models.Model):
    STATES = [
        (v, v)
        for v in (
            "Available",
            "On hold",
            "Pending approval",
            "Booked",
            "Sold",
            "Blocked",
        )
    ]
    floor = models.ForeignKey(Floor, on_delete=models.PROTECT)
    number = models.CharField(max_length=40)
    layout = models.CharField(max_length=60)
    area = money()
    unit = models.CharField(max_length=20, default="sq ft")
    base_price = money()
    price = money()
    notes = models.TextField(blank=True)
    features = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=32, choices=STATES, default="Available")
    reason = models.TextField(blank=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("floor", "number")
        ordering = ["number"]

    def __str__(self):
        return f"{self.floor} / {self.number}"

    @property
    def site(self):
        return self.floor.tower.site


class Stage(Named):
    position = models.PositiveSmallIntegerField(default=0)
    allowed_next = models.ManyToManyField("self", symmetrical=False, blank=True)

    class Meta:
        ordering = ["position"]


class Customer(models.Model):
    name = models.CharField(max_length=140)
    mobile = models.CharField(max_length=22, db_index=True)
    alternate = models.CharField(max_length=22, blank=True)
    email = models.EmailField(blank=True)

    def __str__(self):
        return f"{self.name} · {self.mobile}"


class Lead(models.Model):
    site = models.ForeignKey(Site, on_delete=models.PROTECT)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    owner = models.ForeignKey(Employee, on_delete=models.PROTECT)
    enquiry_date = models.DateField(default=timezone.localdate)
    source = models.CharField(max_length=80)
    layout = models.CharField(max_length=60, blank=True)
    budget = money(null=True, blank=True)
    preferences = models.TextField(blank=True)
    stage = models.ForeignKey(Stage, on_delete=models.PROTECT)
    lost_reason = models.CharField(max_length=250, blank=True)

    def __str__(self):
        return f"{self.customer.name} · {self.site}"


class Activity(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.PROTECT)
    author = models.ForeignKey(Employee, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)
    kind = models.CharField(
        max_length=32,
        choices=[
            (k, k)
            for k in (
                "Call",
                "Meeting",
                "Site visit",
                "Negotiation",
                "Follow-up",
                "Note",
            )
        ],
    )
    notes = models.TextField()
    due = models.DateTimeField(blank=True, null=True)
    status = models.CharField(
        max_length=20,
        choices=[(k, k) for k in ("Scheduled", "Completed", "Postponed", "Missed")],
    )


class Booking(models.Model):
    LIVE = ("On hold", "Pending approval", "Booked", "Sold")
    lead = models.ForeignKey(Lead, on_delete=models.PROTECT)
    flat = models.ForeignKey(Flat, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)
    submitted = models.DateTimeField(blank=True, null=True)
    deadline = models.DateTimeField(null=True)
    state = models.CharField(max_length=32, default="On hold")
    price = money(null=True)
    terms = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    creator = models.ForeignKey(Employee, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["flat"],
                condition=models.Q(
                    state__in=("On hold", "Pending approval", "Booked", "Sold")
                ),
                name="one_live_reservation",
            )
        ]

    def __str__(self):
        return f"{self.flat.number} · {self.lead.customer.name} · {self.state}"


class Loan(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT)
    lender = models.CharField(max_length=120)
    reference = models.CharField(max_length=120, blank=True)
    applied = money()
    sanctioned = money(null=True, blank=True)
    application_date = models.DateField(null=True, blank=True)
    sanction_date = models.DateField(null=True, blank=True)
    disbursement_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=60, default="Applied")
    notes = models.TextField(blank=True)


class Policy(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    effective = models.DateField(default=timezone.localdate)
    basis = models.CharField(
        max_length=12, choices=[(v, v) for v in ("Monthly", "Daily", "Hourly")]
    )
    rate = money()
    start = models.TimeField(default=time(9))
    end = models.TimeField(default=time(18))
    weekdays = models.CharField(max_length=7, default="12345")
    grace_minutes = models.PositiveIntegerField(default=10)
    break_minutes = models.PositiveIntegerField(default=60)
    overtime_multiplier = models.DecimalField(
        max_digits=5, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    late_deduction = money(default=0)
    early_deduction = money(default=0)

    class Meta:
        verbose_name_plural = "Payroll policies"
        unique_together = ("employee", "effective")
        ordering = ["-effective"]

    def clean(self):
        if not self.weekdays or not set(self.weekdays) <= set("1234567"):
            raise ValidationError("Choose weekdays 1–7.")
        if self.start and self.end and self.break_minutes is not None:
            if self.minutes <= 0:
                raise ValidationError("Choose a same-day shift longer than the break.")

    @property
    def minutes(self):
        return (
            (self.end.hour - self.start.hour) * 60
            + self.end.minute
            - self.start.minute
            - self.break_minutes
        )

    def __str__(self):
        return f"{self.employee} from {self.effective}"


class Day(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    date = models.DateField()
    site = models.ForeignKey(Site, on_delete=models.PROTECT, null=True)
    status = models.CharField(max_length=40, default="Pending verification")
    reviewer = models.ForeignKey(
        Employee, on_delete=models.PROTECT, null=True, related_name="+"
    )
    reason = models.TextField(blank=True)
    overtime_minutes = models.PositiveIntegerField(
        default=0, validators=[MaxValueValidator(1440)]
    )
    corrected_minutes = models.PositiveIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(1440)]
    )

    class Meta:
        unique_together = ("employee", "date")


class Punch(models.Model):
    day = models.ForeignKey(Day, on_delete=models.PROTECT)
    kind = models.CharField(max_length=4)
    at = models.DateTimeField(auto_now_add=True)
    photo = models.FileField(upload_to=private_path)
    latitude = models.DecimalField(max_digits=10, decimal_places=7)
    longitude = models.DecimalField(max_digits=10, decimal_places=7)
    accuracy = models.FloatField()

    class Meta:
        unique_together = ("day", "kind")


class Payroll(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    month = models.DateField()
    inputs = models.JSONField()
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    adjustment = models.DecimalField(
        max_digits=15, decimal_places=2, default=Decimal("0")
    )
    reason = models.TextField(blank=True)
    final = models.BooleanField(default=False)

    class Meta:
        unique_together = ("employee", "month")


class Category(Named):
    class Meta(Named.Meta):
        verbose_name_plural = "Bill categories"

    fields = models.JSONField(
        default=dict,
        blank=True,
        help_text='Example {"Vendor":"text","Units":"number","Invoice date":"date","Amount":"currency","Verified":"boolean","Type":["A","B"]}',
    )

    def clean(self):
        validate_schema(self.fields)


class Bill(models.Model):
    project = models.ForeignKey(
        Project, null=True, blank=True, on_delete=models.PROTECT
    )
    site = models.ForeignKey(Site, null=True, blank=True, on_delete=models.PROTECT)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    vendor = models.CharField(max_length=150, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    date = models.DateField(null=True, blank=True)
    tags = models.CharField(max_length=250, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    archived = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)


class SavedView(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE)
    name = models.CharField(max_length=64)
    module = models.CharField(max_length=24)
    query = models.TextField()

    class Meta:
        unique_together = ("employee", "module", "name")


class Document(models.Model):
    booking = models.ForeignKey(Booking, null=True, on_delete=models.PROTECT)
    loan = models.ForeignKey(Loan, null=True, on_delete=models.PROTECT)
    bill = models.ForeignKey(Bill, null=True, on_delete=models.PROTECT)
    title = models.CharField(max_length=130)
    filename = models.CharField(max_length=240)
    file = models.FileField(upload_to=private_path)
    digest = models.CharField(max_length=64)
    uploader = models.ForeignKey(Employee, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)
    extracted = models.TextField(blank=True)
    ocr_requested = models.BooleanField(default=False)
