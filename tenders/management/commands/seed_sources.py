from django.core.management.base import BaseCommand

from tenders.models import Source

# These are source leads, not proof of an authorized API or a stable public feed.
# Keep unverified portals disabled until their listings, access terms, and mappings
# have been checked. configure_gcc_sources enables only its separately maintained
# first-party mappings.
SOURCES = [
    ("Qatar KAHRAMAA", "QA", "state", "https://km.qa/Business/Pages/Tenders.aspx", "Asia/Qatar"),
    ("Oman Nama Water Services", "OM", "state", "https://nws.nama.om/Supplier-Hub/Tenders/Tenders", "Asia/Muscat"),
    ("Port of Duqm", "OM", "state", "https://portofduqm.om/e-tendering/", "Asia/Muscat"),
    ("Dubai eSupply", "AE", "government", "https://esupply.dubai.gov.ae/", "Asia/Dubai"),
    ("Saudi Etimad", "SA", "government", "https://tenders.etimad.sa/", "Asia/Riyadh"),
    ("Qatar Monaqasat", "QA", "government", "https://monaqasat.mof.gov.qa/", "Asia/Qatar"),
    ("Oman Esnad", "OM", "government", "https://etendering.tenderboard.gov.om/product/publicDash?CTRL_STRDIRECTION=LTR", "Asia/Muscat"),
    ("Kuwait CAPT", "KW", "government", "https://capt.gov.kw/en/tenders/opening-tenders/", "Asia/Kuwait"),
    ("Bahrain Tender Board", "BH", "government", "https://www.tenderboard.gov.bh/TenderSearch/", "Asia/Bahrain"),
    ("QatarEnergy tender announcements", "QA", "state", "https://www.qatarenergy.qa/en/SupplyManagement/Tenders/Pages/ViewTenders.aspx", "Asia/Qatar"),
    ("Kuwait Oil Company", "KW", "state", "https://ebusiness.kockw.com/", "Asia/Kuwait"),
    ("HADCO Petroleum Services", "OM", "private", "https://www.hadcooman.com/business", "Asia/Muscat"),
]
PDF_URL = "https://www.du.edu.om/wp-content/uploads/2026/02/Tender-no-12.pdf"


class Command(BaseCommand):
    help = "Register official GCC tender portal leads and a mapped historical tender PDF."

    def handle(self, *args, **options):
        for name, country, buyer_type, url, time_zone in SOURCES:
            # Refresh the canonical directory metadata on existing installations
            # without changing a staff member's enabled flag or custom mapping.
            Source.objects.update_or_create(name=name, defaults={
                "country": country, "buyer_type": buyer_type, "url": url,
                "time_zone": time_zone, "format": "html",
            })
        source, _ = Source.objects.get_or_create(name="Dhofar University", defaults={
            "country": "OM", "buyer_type": "private", "url": PDF_URL,
            "time_zone": "Asia/Muscat", "format": "pdf", "mapping": {
                "patterns": {
                    "reference": r"TENDER NO:\s*\(([^)]+)\)",
                    "title": r"ANNOUNCEMENT OF TENDER:\s*([^\n]+)",
                    "deadline": r"(\d{1,2} [A-Za-z]+ \d{4}\s+At\s+\d{1,2}:\d{2} [AP]M)",
                },
                "date_formats": ["%d %B %Y At %I:%M %p"],
            },
        })
        self.stdout.write(f"Source leads registered. Historical PDF source ID: {source.pk}")
