from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Case, IntegerField, Q, Value, When
from django.utils import timezone

from tenders.importer import collect
from tenders.models import COUNTRIES, Source, Tender


class Command(BaseCommand):
    help = "Collect notices from enabled sources that are due."

    def add_arguments(self, parser):
        target = parser.add_mutually_exclusive_group()
        target.add_argument("--source", type=int, help="Run one enabled source immediately by ID.")
        target.add_argument("--country", action="append", choices=[code for code, _ in COUNTRIES],
                            help="Run enabled sources for this country now. Repeat to include more countries.")

    def handle(self, *args, **options):
        sources = Source.objects.filter(enabled=True)
        if options["source"] is not None:
            sources = sources.filter(pk=options["source"])
            if not sources.exists():
                raise CommandError("No enabled source with that ID.")
        elif options["country"]:
            sources = sources.filter(country__in=options["country"])
            if not sources.exists():
                raise CommandError("No enabled sources for the selected countries.")
        else:
            sources = sources.filter(Q(next_check__isnull=True) | Q(next_check__lte=timezone.now()))
        sources = sources.order_by(Case(
            When(country__in=["AE", "QA"], then=Value(0)),
            When(country="OM", then=Value(2)),
            default=Value(1), output_field=IntegerField(),
        ), "pk")
        errors = 0
        for source in sources:
            self.stdout.write(f"Fetching {source}…")
            self.stdout.flush()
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
