from django import forms
from django.core.exceptions import ValidationError
from .models import Flat, Lead, Customer, Activity, Loan, Employee, Stage
from .security import admin, sites


class Date(forms.DateInput):
    input_type = "date"


class Timestamp(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self):
        super().__init__(format="%Y-%m-%dT%H:%M")


def custom_fields(form, schema, values):
    import hashlib

    custom = {}
    for name, kind in schema.items():
        key = "custom_" + hashlib.sha256(name.encode()).hexdigest()[:20]
        if isinstance(kind, list):
            field = forms.ChoiceField(choices=[("", "—")] + [(c, c) for c in kind])
        elif kind in ("number", "currency"):
            field = forms.DecimalField(
                max_digits=18, decimal_places=2 if kind == "currency" else 6
            )
        elif kind == "date":
            field = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
        elif kind == "boolean":
            field = forms.ChoiceField(choices=[("", "—"), ("Yes", "Yes"), ("No", "No")])
        else:
            field = forms.CharField(
                widget=forms.Textarea if kind == "long" else forms.TextInput
            )
        field.label = name
        field.required = False
        field.initial = values.get(name)
        form.fields[key] = field
        custom[key] = name
    return custom


class FlatForm(forms.ModelForm):
    def __init__(self, *args, floor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.fields["floor"].widget.attrs.update(
                {
                    "hx-get": "/inventory/fields/",
                    "hx-target": "#flat-fields",
                    "hx-trigger": "change",
                }
            )
        self.custom = {}
        if floor:
            schema = dict(floor.tower.site.project.flat_fields)
            for label in self.instance.features:
                schema.setdefault(label, "text")
            self.custom = custom_fields(self, schema, self.instance.features)

    def clean(self):
        data = super().clean()
        for key, name in self.custom.items():
            if key in self.data:
                value = data.get(key)
                self.instance.features[name] = "" if value is None else str(value)
        return data

    class Meta:
        model = Flat
        exclude = ("status", "reason", "features")


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = "__all__"

    def clean_mobile(self):
        digits = "".join(c for c in self.cleaned_data["mobile"] if c.isdigit())
        if len(digits) < 7:
            raise ValidationError("Enter a valid phone number.")
        return digits


class LeadForm(forms.ModelForm):
    class Meta:
        model = Lead
        exclude = ("customer",)
        widgets = {"enquiry_date": Date()}

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["site"].queryset = sites(user).filter(
            active=True, project__active=True
        )
        self.fields["stage"].queryset = Stage.objects.filter(active=True)
        self.fields["owner"].queryset = Employee.objects.filter(
            is_active=True, sales=True
        ) | Employee.objects.filter(is_active=True, is_superuser=True)
        if not admin(user):
            del self.fields["owner"]
        if self.instance.pk:
            self.fields["site"].disabled = True

    def clean(self):
        data = super().clean()
        stage = data.get("stage")
        if stage and stage.name == "Closed / lost" and not data.get("lost_reason"):
            self.add_error("lost_reason", "Give a reason for closing this lead.")
        if self.instance.pk and stage and self.instance.stage != stage:
            allowed = self.instance.stage.allowed_next.all()
            if allowed.exists() and not allowed.filter(pk=stage.pk).exists():
                self.add_error("stage", "This stage transition is restricted.")
        if (
            stage
            and stage.name == "Booked"
            and not (
                self.instance.pk
                and self.instance.booking_set.filter(
                    state__in=["Booked", "Sold"]
                ).exists()
            )
        ):
            self.add_error("stage", "A confirmed booking is required.")
        owner = data.get("owner")
        if (
            owner
            and data.get("site")
            and not sites(owner).filter(pk=data["site"].pk).exists()
        ):
            self.add_error("owner", "Grant access to this site first.")
        return data


class ActivityForm(forms.ModelForm):
    class Meta:
        model = Activity
        exclude = ("author", "lead")
        widgets = {"due": Timestamp()}

    def clean(self):
        data = super().clean()
        if data.get("status") in ("Scheduled", "Postponed") and not data.get("due"):
            self.add_error("due", "Set a follow-up time.")
        return data


class LoanForm(forms.ModelForm):
    class Meta:
        model = Loan
        exclude = ("booking",)
        widgets = {
            name: Date()
            for name in ("application_date", "sanction_date", "disbursement_date")
        }


class Draft(forms.Form):
    price = forms.DecimalField(
        required=False, max_digits=15, decimal_places=2, min_value=0
    )
    terms = forms.CharField(required=False, widget=forms.Textarea)
