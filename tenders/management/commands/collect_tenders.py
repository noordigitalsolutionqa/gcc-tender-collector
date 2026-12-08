from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, connections
from django.db.models import Case, IntegerField, Q, Value, When
from django.utils import timezone

from tenders.importer import collect
from tenders.models import COUNTRIES, Source, Tender


def collect_in_worker(source, stop_event):
    try:
        return collect(source, stop_event=stop_event)
    finally:
        connections.close_all()


class Command(BaseCommand):
    help = "Collect notices from enabled sources that are due."

    def add_arguments(self, parser):
        target = parser.add_mutually_exclusive_group()
        target.add_argument("--all", action="store_true", help="Refresh every enabled source now.")
        parser.add_argument("--workers", type=int, choices=range(1, 7), default=1)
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
        elif not options["all"]:
            sources = sources.filter(Q(next_check__isnull=True) | Q(next_check__lte=timezone.now()))
        sources = sources.order_by(Case(
            When(country__in=["AE", "QA"], then=Value(0)),
            When(country="OM", then=Value(2)),
            default=Value(1), output_field=IntegerField(),
        ), "pk")
        sources = list(sources)
        workers = min(options["workers"], len(sources))
        if workers > 1 and connection.vendor == "sqlite" and not connection.in_atomic_block:
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA journal_mode=WAL")
        if workers > 1:
            errors = self.parallel(sources, workers)
        else:
            errors = 0
            for source in sources:
                self.stdout.write(f"Fetching {source}…")
                self.stdout.flush()
                errors += self.report(source, collect(source))
        Tender.objects.filter(status="open", deadline__lte=timezone.now()).update(status="closed")
        now = timezone.now()
        for source in Source.objects.filter(mapping__trust_future_closing_date=True):
            Tender.objects.filter(
                source=source, status="open", deadline__isnull=True,
                closing_date__lt=now.astimezone(ZoneInfo(source.time_zone)).date(),
            ).update(status="closed")
        if errors:
            raise CommandError(f"{errors} source import(s) had issues.")

    def report(self, source, run):
        self.stdout.write(f"{source}: {run.counts}")
        self.stdout.flush()
        if run.error:
            self.stderr.write(f"{source}: {run.error}")
            return 1
        return 0

    def parallel(self, sources, workers):
        errors = 0
        stop_event = Event()
        executor = ThreadPoolExecutor(max_workers=workers)
        try:
            self.stdout.write(f"Refreshing {len(sources)} sources with up to {workers} parallel fetches.")
            self.stdout.flush()
            tasks = {executor.submit(collect_in_worker, source, stop_event): source for source in sources}
            for task in as_completed(tasks):
                source = tasks[task]
                try:
                    run = task.result()
                except Exception as exc:
                    self.stderr.write(f"{source}: {exc}")
                    errors += 1
                else:
                    errors += self.report(source, run)
        except KeyboardInterrupt:
            stop_event.set()
            raise
        finally:
            executor.shutdown(wait=True, cancel_futures=stop_event.is_set())
        return errors
