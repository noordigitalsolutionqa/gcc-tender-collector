import fcntl
import time
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections


class Command(BaseCommand):
    help = "Continuously fetch due sources until stopped."

    def add_arguments(self, parser):
        parser.add_argument("--seconds", type=int, default=300)
        parser.add_argument("--workers", type=int, choices=range(1, 7), default=4)
        parser.add_argument("--refresh-now", action="store_true", help="Refresh all enabled sources on startup.")

    def handle(self, *args, **options):
        interval = options["seconds"]
        if interval < 30:
            raise CommandError("Use a watcher interval of at least 30 seconds.")
        lock_path = Path(settings.BASE_DIR) / ".collector.lock"
        with lock_path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise CommandError("A tender watcher is already running.") from exc
            self.stdout.write(f"Checking for due sources every {interval} seconds.")
            refresh_now = options["refresh_now"]
            try:
                while True:
                    close_old_connections()
                    try:
                        call_command("collect_tenders", all=refresh_now, workers=options["workers"], stdout=self.stdout, stderr=self.stderr)
                    except CommandError as exc:
                        self.stderr.write(str(exc))
                    refresh_now = False
                    time.sleep(interval)
            except KeyboardInterrupt:
                self.stdout.write("Tender watcher stopped.")
