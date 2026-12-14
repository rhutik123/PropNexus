from django.core.management.base import BaseCommand
from crm.reservations import expire_due


class Command(BaseCommand):
    def handle(self, **options):
        expire_due()
