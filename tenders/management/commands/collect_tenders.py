from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from tenders.importer import collect
from tenders.models import Source, Tender


class Command(BaseCommand):
    help = "Collect notices from enabled sources that are due."

    def add_arguments(self, parser):
        parser.add_argument("--source", type=int, help="Run one enabled source immediately by ID.")

    def handle(self, *args, **options):
        sources = Source.objects.filter(enabled=True)
        if options["source"] is not None:
            sources = sources.filter(pk=options["source"])
            if not sources.exists():
                raise CommandError("No enabled source with that ID.")
        else:
            sources = sources.filter(Q(next_check__isnull=True) | Q(next_check__lte=timezone.now()))
        errors = 0
        for source in sources:
            run = collect(source)
            self.stdout.write(f"{source}: {run.counts}")
            if run.error:
                self.stderr.write(run.error)
                errors += 1
        Tender.objects.filter(status="open", deadline__lte=timezone.now()).update(status="closed")
        now = timezone.now()
        for source in Source.objects.filter(mapping__trust_future_closing_date=True):
            Tender.objects.filter(
                source=source, status="open", deadline__isnull=True,
                closing_date__lt=now.astimezone(ZoneInfo(source.time_zone)).date(),
            ).update(status="closed")
        if errors:
            raise CommandError(f"{errors} source import(s) had issues.")
