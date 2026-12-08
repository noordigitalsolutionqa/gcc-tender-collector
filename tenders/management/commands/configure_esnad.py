from django.core.management.base import BaseCommand

from tenders.models import Source


class Command(BaseCommand):
    help = "Configure the Oman Esnad published-notices importer."

    def add_arguments(self, parser):
        parser.add_argument("--enable", action="store_true")

    def handle(self, *args, **options):
        source, _ = Source.objects.update_or_create(name="Oman Esnad", defaults={
            "country": "OM",
            "buyer_type": "government",
            "url": "https://etendering.tenderboard.gov.om/product/publicDash?viewFlag=NewTenders",
            "format": "html", "time_zone": "Asia/Muscat",
            "enabled": options["enable"], "interval_minutes": 120,
            "mapping": {
                "rows": "table.display tr:has(> td.table_icon)",
                "fields": {
                    "reference": ":scope > td:nth-of-type(2) span",
                    "title": ":scope > td:nth-of-type(3)",
                    "buyer": ":scope > td:nth-of-type(4)",
                    "deadline": ":scope > td:nth-of-type(7)",
                },
                "closing_date": {
                    "pattern": r"Bid\s+Closing\s+Date\s*:\s*(\d{1,2}-\d{1,2}-\d{4})",
                    "format": "%d-%m-%Y",
                },
                "max_pages": 50, "page_delay_seconds": 1,
                "query_pagination": {
                    "current": "input[name=pnoVal]",
                    "last": "input[name=hidMax]",
                    "parameter": "pageNo",
                },
            },
        })
        self.stdout.write(str(source.pk))
