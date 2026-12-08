from django.core.management import call_command
from django.core.management.base import BaseCommand

from tenders.models import Source


CONFIGURATIONS = [
    ("Abu Dhabi Government Procurement Gate", "AE", "government", "Asia/Dubai",
     "https://supplier.adgpg.gov.ae/pages/tender-list.html", {
         "adapter": "abu_dhabi_public",
         "closing_date": {"pattern": r"^(\d{4}-\d{2}-\d{2})$", "format": "%Y-%m-%d"},
     }),
    ("Dhofar University tender board", "OM", "private", "Asia/Muscat",
     "https://www.du.edu.om/ar/du-tenders/", {
         "rows": "table.listtable tr:has(a.paoc-popup-click)",
         "fields": {
             "reference": "a.paoc-popup-click @class",
             "title": ":scope > td:nth-of-type(2)",
             "deadline": ":scope > td:nth-of-type(3)",
         },
         "reference_pattern": r"paoc-popup-cust-(\d+)",
         "closing_date": {"pattern": r"^(\d{1,2}/\d{1,2}/\d{4})$", "format": "%m/%d/%Y"},
     }),
    ("UAE Ministry of Finance federal opportunities", "AE", "government", "Asia/Dubai",
     "https://mof.gov.ae/en/public-finance/government-procurement/current-business-opportunities/", {
         "adapter": "uae_federal_public",
         "rows": "tr.mof-table__row:has(a[href*='procurement.gov.ae/'])",
         "fields": {
             "reference": ":scope > td:nth-of-type(1)",
             "buyer": ":scope > td:nth-of-type(2)",
             "title": ":scope > td:nth-of-type(3)",
             "deadline": ":scope > td:nth-of-type(5)",
             "published_date": ":scope > td:nth-of-type(4)",
             "url": 'a[href*="procurement.gov.ae/"] @href',
         },
         "notice_type": "RFQ",
         "date_formats": ["%d/%m/%Y %I:%M:%S %p"],
     }),
    ("Qatar Ashghal manual tenders", "QA", "government", "Asia/Qatar",
     "https://www.ashghal.gov.qa/en/Tenders/Pages/Tenderdefault.aspx", {
         "rows": 'table[id*="_OpenTenderGrid_"] tr:has(a[href*="TenderID="])',
         "fields": {
             "reference": 'a[id$="_lnkbtnTenderNo"]',
             "title": 'span[id$="_lblTile"]',
             "deadline": 'span[id$="_lblClosingDate"]',
             "published_date": 'span[id$="_lblIssuingDate"]',
             "publisher_category": 'span[id$="_lblTenderCategory"]',
             "url": 'a[id$="_lnkbtnTenderNo"] @href',
         },
         "closing_date": {"pattern": r"^(\d{1,2} [A-Za-z]+ \d{4})$", "format": "%d %B %Y"},
         "empty_listing": {
             "selector": 'table[id*="_OpenTenderGrid_"] td[colspan="7"] center',
             "text": "No search results found",
         },
     }),
    ("Qatar Ashghal open prequalifications", "QA", "government", "Asia/Qatar",
     "https://www.ashghal.gov.qa/en/Tenders/pages/PreqShowAll.aspx?Status=Open", {
         "rows": 'table[id$="_grdOpenTenders"] tr:has(a[href*="TenderID="])',
         "fields": {
             "reference": 'a[id$="_lnkbtnTenderNo"]',
             "title": 'span[id$="_lblTile"]',
             "deadline": 'span[id$="_lblClosingDate"]',
             "published_date": 'span[id$="_lblIssuingDate"]',
             "publisher_category": 'span[id$="_lblTenderCategory"]',
             "url": 'a[id$="_lnkbtnTenderNo"] @href',
         },
         "notice_type": "Prequalification",
         "closing_date": {"pattern": r"^(\d{1,2} [A-Za-z]+ \d{4})$", "format": "%d %B %Y"},
     }),
    ("DEWA open tenders", "AE", "state", "Asia/Dubai",
     "https://dewa.gov.ae/en/supplier/services/list-of-tender-documents", {
         "rows": ".tender-result:has(a[data-tender])",
         "fields": {
             "reference": "a[data-tender] @data-tender",
             "title": ":scope > dl > dd:nth-of-type(2)",
             "status": ":scope > dl > dd:nth-of-type(3)",
             "deadline": 'dt:-soup-contains("Closing Date:") + dd',
             "published_date": 'dt:-soup-contains("Floating Date:") + dd',
             "tender_fee": 'dt:-soup-contains("Tender Fee") + dd',
         },
         "status_map": {"active": "open"},
         "closing_date": {"pattern": r"^(\d{1,2}-[A-Za-z]{3}-\d{4})$", "format": "%d-%b-%Y"},
     }),
    ("Qatar Ashghal e-Tenders", "QA", "government", "Asia/Qatar",
     "https://www.ashghal.gov.qa/en/Tenders/pages/ERPTenders.aspx", {
         "rows": 'table[id*="_OpenTenderGrid_"] tr:has(a[href*="TenderID="])',
         "fields": {
             "reference": 'a[id$="_lnkbtnTenderNo"]',
             "title": 'span[id$="_lblTile"]',
             "deadline": 'span[id$="_lblClosingDate"]',
             "published_date": 'span[id$="_lblIssuingDate"]',
             "publisher_category": 'span[id$="_lblTenderCategory"]',
             "url": 'a[id$="_lnkbtnTenderNo"] @href',
         },
         "closing_date": {"pattern": r"^(\d{1,2} [A-Za-z]+ \d{4})$", "format": "%d %B %Y"},
     }),
    ("Bahrain Tender Board", "BH", "government", "Asia/Bahrain",
     "https://tenderboard.gov.bh/Tenders/PublicTenders/", {
         "adapter": "bahrain_public",
         "closing_date": {"pattern": r"^(\d{1,2} [A-Za-z]{3},\s*\d{4})$", "format": "%d %b,%Y"},
     }),
    ("Saudi CST public competitions", "SA", "government", "Asia/Riyadh",
     "https://www.cst.gov.sa/en/about/public-competitions", {
         "adapter": "saudi_cst_public",
         "date_formats": ["%d/%m/%Y %I:%M %p"],
         "closing_date": {"pattern": r"^(\d{1,2}/\d{1,2}/\d{4})$", "format": "%d/%m/%Y"},
     }),
    ("Kuwait Housing Authority", "KW", "government", "Asia/Kuwait",
     "https://www.pahw.gov.kw/Tenders_arabic", {
         "rows": ".tenderContainer:has(.tender_status)",
         "fields": {
             "reference": ".cell h2 span",
             "title": ".cell p",
             "status": ".tender_status",
             "deadline": ".evalRow.row1 .bcol3",
         },
         "status_map": {"تم الإعلان": "open", "تم الالغاء": "cancelled", "تم الإلغاء": "cancelled"},
         "closing_date": {"pattern": r"تاريخ الإقفال\s*:\s*(\d{1,2}/\d{1,2}/\d{4})", "format": "%d/%m/%Y"},
     }),
    ("Kuwait Oil Company", "KW", "state", "Asia/Kuwait",
     "https://ebusiness.kockw.com/", {
         "rows": 'table tr:has(i[data-tendernum])',
         "fields": {
             "reference": ":scope > td:nth-of-type(1)",
             "title": ":scope > td:nth-of-type(2)",
             "deadline": ":scope > td:nth-of-type(4)",
         },
         "closing_date": {"pattern": r"^(\d{4}/\d{2}/\d{2})$", "format": "%Y/%m/%d"},
     }),
]


class Command(BaseCommand):
    help = "Register GCC source leads and enable verified first-party collector mappings."

    def add_arguments(self, parser):
        parser.add_argument("--auto-publish", action="store_true", help="Publish qualifying open imports from these sources.")

    def handle(self, *args, **options):
        call_command("seed_sources", stdout=self.stdout)
        call_command("configure_esnad", enable=True, stdout=self.stdout)
        esnad = Source.objects.get(name="Oman Esnad")
        esnad.mapping.update(trust_future_closing_date=True, auto_publish=options["auto_publish"])
        esnad.next_check = None
        esnad.save(update_fields=["mapping", "next_check"])
        for name, country, buyer_type, zone, url, mapping in CONFIGURATIONS:
            historical = name == "Kuwait Oil Company"
            Source.objects.update_or_create(name=name, defaults={
                "country": country, "buyer_type": buyer_type, "time_zone": zone,
                "url": url, "format": "html", "enabled": True, "next_check": None,
                "interval_minutes": 720 if historical else 360,
                "mapping": {**mapping, "trust_future_closing_date": True,
                            "auto_publish": options["auto_publish"] and not historical},
            })
            self.stdout.write(self.style.SUCCESS(f"Enabled {name}"))
        self.stdout.write("Saudi Etimad, Kuwait CAPT, Qatar Monaqasat, and Dubai eSupply remain source leads.")
