import hashlib
import io
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.utils import timezone
from .models import Bill, Category, Document, Flat, Project, Punch
from .security import admin, audit, bills, bookings, require, sites, snapshot
from .views import page, editable


def validate_photo(data, selfie=False):
    try:
        with Image.open(io.BytesIO(data)) as image:
            if (
                image.format not in (["JPEG"] if selfie else ["JPEG", "PNG"])
                or image.width * image.height > 24000000
            ):
                raise ValidationError("Choose a smaller JPEG or PNG.")
            image.verify()
            return image.format
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ):
        raise ValidationError("Unreadable image.")


def store_file(request, parent, title):
    upload = request.FILES.get("file")
    if (
        not upload
        or upload.size > 20 * 1024 * 1024
        or not title.strip()
        or len(title) > 130
    ):
        raise ValidationError(
            "Enter a title and choose a PDF, JPEG or PNG up to 20 MB."
        )
    data = upload.read()
    if data.startswith(b"%PDF-"):
        if b"%%EOF" not in data[-4096:]:
            raise ValidationError(
                "The PDF appears incomplete. Check the original and retry."
            )
        extension = ".pdf"
    else:
        extension = ".jpg" if validate_photo(data) == "JPEG" else ".png"
    digest = hashlib.sha256(data).hexdigest()
    if (
        isinstance(parent, Bill)
        and Document.objects.filter(
            bill__in=bills(request.user), digest=digest
        ).exists()
    ):
        messages.warning(
            request, "A matching bill file already exists. Both copies are retained."
        )
    upload.seek(0)
    document = Document.objects.create(
        **{parent._meta.model_name: parent},
        title=title.strip(),
        filename=Path(upload.name).stem[:210] + extension,
        file=upload,
        uploader=request.user,
        digest=digest,
    )
    audit(request.user, document, "Uploaded")
    return document


def document_access(user, doc):
    if doc.bill_id:
        require(bills(user).filter(pk=doc.bill_id).exists())
    else:
        if doc.loan_id:
            require(admin(user) or user.see_loans)
        require(
            bookings(user).filter(pk=doc.booking_id or doc.loan.booking_id).exists()
        )


def download(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    document_access(request.user, doc)
    audit(request.user, doc, "Accessed")
    response = FileResponse(
        doc.file.open(), as_attachment="download" in request.GET, filename=doc.filename
    )
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


def evidence(request, pk):
    require(admin(request.user))
    punch = get_object_or_404(Punch, pk=pk)
    audit(request.user, punch, "Viewed evidence")
    return FileResponse(punch.photo.open(), content_type="image/jpeg")


@require_POST
@transaction.atomic
def attach(request, pk, kind):
    user = request.user
    editable(user)
    booking = get_object_or_404(bookings(user), pk=pk)
    Flat.objects.select_for_update().get(pk=booking.flat_id)
    booking.refresh_from_db()
    if kind == "loan":
        require(admin(user) or user.see_loans)
        parent = get_object_or_404(booking.loan_set, pk=request.POST.get("loan"))
    else:
        require(kind == "booking" and (admin(user) or user.submit_bookings))
        if booking.state != "On hold" or booking.deadline <= timezone.now():
            raise ValidationError("The hold is no longer active.")
        parent = booking
    store_file(request, parent, request.POST.get("title", ""))
    return redirect("booking", pk)


class BillForm(forms.ModelForm):
    class Meta:
        model = Bill
        fields = ["project", "site", "vendor", "reference", "date", "tags"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, user, category, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.category = category
        self.fields["project"].queryset = (
            Project.objects.filter(site__in=sites(user)).distinct()
            if not admin(user)
            else Project.objects.all()
        )
        self.fields["site"].queryset = sites(user)
        self.custom = {}
        for i, (name, kind) in enumerate(category.fields.items()):
            key = f"custom_{i}"
            if isinstance(kind, list):
                field = forms.ChoiceField(choices=[("", "—")] + [(c, c) for c in kind])
            elif kind in ("number", "currency"):
                field = forms.DecimalField(
                    max_digits=18, decimal_places=2 if kind == "currency" else 6
                )
            elif kind == "date":
                field = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
            elif kind == "boolean":
                field = forms.ChoiceField(
                    choices=[("", "—"), ("Yes", "Yes"), ("No", "No")]
                )
            else:
                field = forms.CharField(
                    widget=forms.Textarea if kind == "long" else forms.TextInput
                )
            field.label = name
            field.required = False
            field.initial = self.instance.metadata.get(name)
            self.fields[key] = field
            self.custom[key] = name

    def clean(self):
        data = super().clean()
        site, project = data.get("site"), data.get("project")
        if site and site.project != project:
            raise ValidationError("Choose the matching project for this site.")
        if not site and not admin(self.user):
            require(
                self.user.projects.filter(pk=project.pk).exists()
                if project
                else self.user.company_bills
            )
        for key, name in self.custom.items():
            value = data.get(key)
            self.instance.metadata[name] = "" if value is None else str(value)
        return data


def repository(request):
    rows = (
        bills(request.user)
        .select_related("category", "site", "project")
        .filter(archived="archived" in request.GET)
    )
    q = request.GET.get("q", "")
    if q:
        rows = rows.filter(
            Q(vendor__icontains=q)
            | Q(reference__icontains=q)
            | Q(tags__icontains=q)
            | Q(metadata__icontains=q)
            | Q(document__filename__icontains=q)
            | Q(project__name__icontains=q)
            | Q(site__name__icontains=q)
        ).distinct()
    for key, lookup in (
        ("category", "category_id"),
        ("from", "date__gte"),
        ("to", "date__lte"),
    ):
        if request.GET.get(key):
            rows = rows.filter(**{lookup: request.GET[key]})
    return page(
        request,
        "bills",
        rows=rows.order_by("-created"),
        categories=Category.objects.filter(active=True),
    )


@transaction.atomic
def bill_form(request, pk=None):
    user = request.user
    require(admin(user) or (user.accounts and user.edit_bills))
    item = get_object_or_404(bills(user).select_for_update(), pk=pk) if pk else Bill()
    category = (
        item.category
        if pk
        else get_object_or_404(Category, pk=request.GET.get("category"), active=True)
    )
    before = snapshot(item) if pk else {}
    if pk and request.POST.get("archive"):
        require(admin(user) or user.archive_bills)
        item.archived = not item.archived
        item.save()
        audit(user, item, "Archived" if item.archived else "Restored", before=before)
        return redirect("bills")
    form = BillForm(user, category, request.POST or None, instance=item)
    if form.is_valid():
        item.category = category
        form.save()
        if not pk or request.FILES:
            store_file(request, item, category.name)
        audit(user, item, "Saved", before=before)
        return redirect("bill", item.pk)
    return page(
        request,
        "form",
        form=form,
        title=category.name + " bill",
        upload=True,
        optional=bool(pk),
    )


def bill(request, pk):
    item = get_object_or_404(bills(request.user), pk=pk)
    return page(request, "bill", item=item, docs=item.document_set.order_by("-created"))


@require_POST
def extract(request, pk):
    user = request.user
    require(admin(user) or (user.accounts and user.edit_bills))
    doc = get_object_or_404(Document, pk=pk, bill__in=bills(user))
    try:
        import pymupdf
        from rapidocr import RapidOCR

        engine = RapidOCR()

        def recognize(image):
            result = engine(image)
            return chr(10).join(result.txts or [])

        if doc.filename.endswith(".pdf"):
            with pymupdf.open(doc.file.path, filetype="pdf") as pdf:
                pages = []
                for i in range(min(5, len(pdf))):
                    sheet = pdf[i]
                    content = sheet.get_text().strip()
                    if not content:
                        scale = min(2, 1800 / max(sheet.rect.width, sheet.rect.height))
                        content = recognize(
                            sheet.get_pixmap(
                                matrix=pymupdf.Matrix(scale, scale)
                            ).tobytes("png")
                        )
                    pages.append(content)
                text = chr(10).join(pages)
        else:
            text = recognize(doc.file.path)
        if not text.strip():
            raise ValueError
        doc.extracted = text[:30000]
        doc.save(update_fields=["extracted"])
        audit(user, doc, "Extracted text")
    except Exception:
        messages.warning(
            request,
            "Extraction unavailable. Original saved. Enter the fields manually.",
        )
    return redirect("bill", doc.bill_id)
