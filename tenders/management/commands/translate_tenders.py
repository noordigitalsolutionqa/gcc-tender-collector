import os

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from tenders.models import Tender
from tenders.translation import contains_arabic, translate


class Command(BaseCommand):
    help = "Translate missing fields on public publisher notices using a configured LibreTranslate service."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=30)

    def handle(self, *args, **options):
        endpoint = os.environ.get("GCC_TRANSLATION_URL", "")
        if not endpoint:
            raise CommandError("Set GCC_TRANSLATION_URL to your translator's /translate endpoint.")
        limit = options["limit"]
        if limit < 1:
            raise CommandError("Limit must be at least 1.")
        notices = Tender.objects.filter(public=True, status="open", source__isnull=False).filter(
            Q(english_title="") | Q(english_buyer="") | Q(english_description="")
        ).order_by("-first_seen", "-pk")
        completed = 0
        cache = {}
        for notice in notices.iterator(chunk_size=100):
            updates = {}
            expected = {}
            for field, maximum in (("title", 350), ("buyer", 200), ("description", 30000)):
                target = f"english_{field}"
                text = getattr(notice, field)
                if getattr(notice, target) or not contains_arabic(text):
                    continue
                expected[field] = text
                expected[target] = ""
                try:
                    if text not in cache:
                        cache[text] = translate(endpoint, text)
                    updates[target] = cache[text][:maximum]
                except (OSError, ValueError, KeyError, AttributeError) as exc:
                    raise CommandError(f"Translation paused after {completed} notices: {exc}") from exc
            if updates:
                completed += Tender.objects.filter(pk=notice.pk, **expected).update(
                    **updates, translation_machine=True,
                )
            if completed >= limit:
                break
        self.stdout.write(f"Translated {completed} tender(s).")
