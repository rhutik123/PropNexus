import json

from django import forms
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_safe

from .models import Audit
from .security import admin, require
from .views import page


class LogFilters(forms.Form):
    q = forms.CharField(required=False, widget=forms.SearchInput(
        attrs={"placeholder": "Action, user or record", "aria-label": "Search audit log"}
    ), label="Search")
    entity = forms.ChoiceField(required=False, label="Record type")
    action = forms.ChoiceField(required=False)
    actor = forms.ChoiceField(required=False, label="Performed by")
    start = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, label in (("entity", "All types"), ("action", "All actions")):
            values = Audit.objects.order_by(key).values_list(key, flat=True).distinct()
            self.fields[key].choices = [("", label), *((v, v) for v in values)]
        actors = Audit.objects.exclude(actor=None).order_by("actor__username")
        self.fields["actor"].choices = [
            ("", "Everyone"), ("system", "System"),
            *((str(pk), name) for pk, name in actors.values_list("actor_id", "actor__username").distinct()),
        ]

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["end"] < data["start"]:
            raise forms.ValidationError("Choose an end date on or after the start.")
        return data


@require_safe
def index(request):
    require(admin(request.user))
    form = LogFilters(request.GET)
    rows = Audit.objects.select_related("actor").defer("before", "after").order_by("-at", "-pk")
    if form.is_valid():
        data = form.cleaned_data
        q = data["q"]
        if q:
            rows = rows.filter(
                Q(record__icontains=q) | Q(action__icontains=q)
                | Q(reason__icontains=q) | Q(actor__username__icontains=q)
                | Q(entity__icontains=q)
            )
        for key, lookup in (
            ("entity", "entity"), ("action", "action"),
            ("start", "at__date__gte"), ("end", "at__date__lte"),
        ):
            if data[key]:
                rows = rows.filter(**{lookup: data[key]})
        if data["actor"]:
            rows = rows.filter(actor_id=None if data["actor"] == "system" else data["actor"])
    else:
        rows = rows.none()
    return page(
        request, "audit_log", filters=form,
        actor_label=dict(form.fields["actor"].choices).get(request.GET.get("actor"), ""),
        entries=Paginator(rows, 25).get_page(request.GET.get("page")),
        filtered=any(v for k, v in request.GET.items() if k != "page"),
    )


def display_value(snapshot, name):
    if name not in snapshot:
        return "—"
    value = snapshot[name]
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True)


@require_safe
def detail(request, pk):
    require(admin(request.user))
    event = get_object_or_404(Audit.objects.select_related("actor"), pk=pk)
    fields = []
    for name in sorted(event.before.keys() | event.after.keys()):
        before = display_value(event.before, name)
        after = display_value(event.after, name)
        label = name.replace("_", " ").capitalize()
        fields.append((label, name, before, after, before != after))
    fields.sort(key=lambda row: not row[4])
    differences = sum(row[4] for row in fields)
    return page(
        request, "audit_detail", event=event, fields=fields,
        can_compare=0 < differences < len(fields), differences=differences,
    )
