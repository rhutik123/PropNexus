from django.core.management.base import BaseCommand
from crm.models import Document
from crm.documents import extract_document


class Command(BaseCommand):
    help = "Process up to ten queued bill files."

    def handle(self, **options):
        for doc in Document.objects.filter(
            ocr_requested=True, bill__isnull=False
        ).order_by("created")[:10]:
            extract_document(doc, None)
