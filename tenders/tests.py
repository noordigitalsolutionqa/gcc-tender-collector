import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from .importer import collect
from .models import Revision, Source, Tender


class CollectorTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(
            name="Example board", country="BH", buyer_type="government",
            format="json", url="https://example.org/tenders", time_zone="Asia/Bahrain",
        )

    def test_import_repeat_extension_and_failed_listing(self):
        notice = {
            "reference": "B-12", "title": "Supply and maintenance of chillers",
            "deadline": "2090-05-01T12:00:00+03:00", "url": "/tenders/B-12",
        }

        def load(url):
            return json.dumps([notice]).encode()

        self.assertEqual(collect(self.source, load).counts["added"], 1)
        self.assertEqual(collect(self.source, load).counts["unchanged"], 1)
        notice["deadline"] = "2090-05-07T12:00:00+03:00"
        self.assertEqual(collect(self.source, load).counts["changed"], 1)
        self.assertEqual(Tender.objects.count(), 1)
        self.assertEqual(Revision.objects.count(), 2)
        self.assertEqual(Tender.objects.get().category, "HVAC and MEP")
        self.assertTrue(collect(self.source, lambda url: b"[]").error)
        self.assertEqual(Tender.objects.get().status, "open")

    def test_html_listing_enriches_tender_from_detail_page(self):
        self.source.format = "html"
        self.source.mapping = {
            "rows": "article", "fields": {"title": "a", "url": "a @href", "reference": " @data-ref"},
            "detail_fields": {"deadline": "time @datetime", "description": "p"},
        }
        pages = {
            self.source.url: b'<article data-ref="A1"><a href="/detail">Cleaning</a></article>',
            "https://example.org/detail": b'<time datetime="2090-01-01T13:00:00+03:00"></time><p>Office cleaning</p>',
        }
        self.assertEqual(collect(self.source, pages.__getitem__).counts["added"], 1)
        self.assertEqual(Tender.objects.get().category, "Cleaning and facilities")

    def test_private_form_requires_login_and_creates_review_record(self):
        self.assertEqual(self.client.get("/rfq/").status_code, 302)
        buyer = get_user_model().objects.create_user(username="buyer")
        self.client.force_login(buyer)
        response = self.client.post("/rfq/", {
            "reference": "RFQ-1", "title": "خدمات النظافة", "buyer": "Example buyer",
            "country": "AE", "deadline": "2090-05-08T12:00",
        })
        self.assertRedirects(response, "/rfq/submitted/")
        tender = Tender.objects.get()
        self.assertEqual(tender.status, "review")
        self.assertEqual(tender.deadline.hour, 8)
        self.assertEqual(tender.category, "Cleaning and facilities")
        self.assertEqual(self.client.get("/staff/tenders/").status_code, 302)
        buyer.is_staff = True
        buyer.save()
        response = self.client.get("/staff/tenders/?buyer=private&country=AE")
        self.assertContains(response, "RFQ-1")
        self.assertNotContains(self.client.get("/staff/tenders/?country=SA"), "RFQ-1")


class PortalTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="supplier", email="supplier@example.com")
        self.notice = Tender.objects.create(
            reference="P-1", title="Cleaning contract", country="AE",
            buyer_type="private", buyer="Example buyer", status="open",
            public=True, category="Cleaning and facilities",
        )

    def test_catalogue_and_account(self):
        self.assertContains(self.client.get("/tenders/?keyword=cleaning"), "Cleaning contract")
        self.assertNotContains(self.client.get("/tenders/?country=OM"), "Cleaning contract")
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(f"/tenders/{self.notice.pk}/save/").status_code, 302)
        self.assertContains(self.client.get("/account/"), "Cleaning contract")
        response = self.client.post("/account/search/new/", {"name":"UAE cleaning", "country":"AE", "email_enabled":"on"})
        self.assertRedirects(response, "/account/")
        self.assertContains(self.client.get("/account/"), "UAE cleaning")

    def test_unpublished_and_review_notices_are_hidden(self):
        for values in ({"public": False, "status": "open"}, {"public": True, "status": "review"}):
            Tender.objects.filter(pk=self.notice.pk).update(**values)
            self.assertNotContains(self.client.get("/tenders/?status=all"), "Cleaning contract")
            self.assertEqual(self.client.get(f"/tenders/{self.notice.pk}/").status_code, 404)

    def test_digest_sends_once_and_respects_preference(self):
        from django.core import mail
        from django.core.management import call_command
        from tenders.models import SavedSearch, VerifiedEmail

        VerifiedEmail.objects.create(user=self.user, email=self.user.email)
        search = SavedSearch.objects.create(user=self.user, name="Cleaning", keyword="cleaning", email_enabled=True)
        SavedSearch.objects.create(user=self.user, name="Disabled", email_enabled=False)
        with self.settings(GCC_DIGEST_ENABLED=True, GCC_SITE_URL="https://example.com"):
            call_command("send_tender_digests")
            call_command("send_tender_digests")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Cleaning contract", mail.outbox[0].body)
        search.refresh_from_db()
        self.assertIsNotNone(search.last_digest)

    def test_home_countries_and_coverage(self):
        self.assertContains(self.client.get("/"), "Browse by country")
        self.assertContains(self.client.get("/"), "Cleaning contract")
        Source.objects.create(name="Example authority", country="OM", buyer_type="government",
                              format="html", url="https://example.com", time_zone="Asia/Muscat")
        response = self.client.get("/coverage/")
        self.assertContains(response, "Example authority")
        self.assertContains(response, "Inactive")
        self.assertContains(response, "United Arab Emirates")


class AutomaticPublicationTests(TestCase):
    def test_verified_future_date_can_publish_without_inventing_time(self):
        from tenders.importer import save_record
        source = Source.objects.create(
            name="First-party listing", country="OM", buyer_type="government",
            format="html", url="https://example.org/notice", time_zone="Asia/Muscat",
            mapping={
                "auto_publish": True, "trust_future_closing_date": True,
                "closing_date": {"pattern": r"Closing: ([0-9-]+)", "format": "%d-%m-%Y"},
            },
        )
        for reference, date in (("OPEN", "21-12-2090"), ("PAST", "21-12-2000"), ("UNKNOWN", "tbc")):
            save_record(source, {"reference": reference, "title": "Tender", "deadline": f"Closing: {date}"}, source.url)
        opened = Tender.objects.get(reference="OPEN")
        self.assertTrue(opened.public)
        self.assertEqual(opened.status, "open")
        self.assertIsNone(opened.deadline)
        self.assertEqual(opened.closing_date.isoformat(), "2090-12-21")
        self.assertFalse(Tender.objects.get(reference="PAST").public)
        self.assertFalse(Tender.objects.get(reference="UNKNOWN").public)

    def test_cst_reads_official_data_literals_and_skips_project_plans(self):
        source = Source.objects.create(
            name="CST", country="SA", buyer_type="government", format="html",
            url="https://www.cst.gov.sa/en/about/public-competitions", time_zone="Asia/Riyadh",
            mapping={"adapter": "saudi_cst_public", "date_formats": ["%d/%m/%Y %I:%M %p"],
                     "auto_publish": True},
        )
        pages = {
            source.url: b'<script src="/Public-competitions/PublicCompetitionsScript.js"></script>',
            "https://www.cst.gov.sa/Public-competitions/PublicCompetitionsScript.js": b"""
const DATA_EN = [
    {id: "NEG-1", desc: "Maintenance", date: "03/12/2090 11:00 PM", type: "current",},
    {id: "PLAN-1", desc: "Future project", date: "Q2", type: "planned",},
];
""",
        }
        self.assertEqual(collect(source, pages.__getitem__).counts["added"], 1)
        self.assertTrue(Tender.objects.get(reference="NEG-1").public)

    def test_targeted_collection_runs_only_selected_enabled_countries(self):
        from io import StringIO
        from types import SimpleNamespace
        from unittest.mock import patch
        from django.core.management import call_command

        for code, enabled in (("AE", True), ("QA", True), ("OM", True), ("QA", False)):
            Source.objects.create(
                name=f"{code}-{enabled}", country=code, enabled=enabled,
                buyer_type="government", format="html", url="https://example.org/",
                time_zone="UTC",
            )
        with patch("tenders.management.commands.collect_tenders.collect", return_value=SimpleNamespace(counts={}, error="")) as fetcher:
            call_command("collect_tenders", country=["AE", "QA"], stdout=StringIO())
        self.assertEqual([call.args[0].country for call in fetcher.call_args_list], ["AE", "QA"])

    def test_uae_federal_uses_public_pager_and_deduplicates_repeated_references(self):
        from unittest.mock import patch
        from tenders.importer import records

        source = Source(
            url="https://example.org/opportunities", format="html",
            mapping={"adapter": "uae_federal_public", "rows": "tr",
                     "fields": {"reference": ":scope > td:first-child"}},
        )
        first = b'<table><tr><td>1</td></tr></table><div class="mof-dpp-pagination"><b class="active-page">1</b><a class="page-link" data-page="2">2</a></div>'
        second = b'<table><tr><td>1</td></tr><tr><td>2</td></tr></table><div class="mof-dpp-pagination"><b class="active-page">2</b></div>'

        def read(url, *, form=None):
            if form:
                self.assertEqual(url, "https://example.org/wp-admin/admin-ajax.php")
                self.assertEqual(form["page"], 2)
                return second
            return first

        with patch("tenders.importer.time.sleep"):
            self.assertEqual([item["reference"] for item, _ in records(source, read)], ["1", "2"])

    def test_abu_dhabi_uses_publisher_ids_and_preserves_date_only_semantics(self):
        from unittest.mock import patch
        source = Source.objects.create(
            name="Abu Dhabi fixture", country="AE", buyer_type="government",
            format="html", url="https://supplier.adgpg.gov.ae/pages/tender-list.html",
            time_zone="Asia/Dubai",
            mapping={"adapter": "abu_dhabi_public", "auto_publish": True,
                     "trust_future_closing_date": True,
                     "closing_date": {"pattern": r"^(\d{4}-\d{2}-\d{2})$", "format": "%Y-%m-%d"}},
        )

        def fetch(url, *, form):
            self.assertEqual(url, "https://www.adgpg.gov.ae/SCAPI/ADGEs/AlMaqtaa/Tender/List")
            offset = form["offset"]
            return json.dumps({
                "ResponseStatus": 200, "TenderCount": 11,
                "TenderList": [{
                    "TenderID": 100 + offset + i, "TenderName": "Road maintenance",
                    "TenderNumber": "EX-1", "EntityName": "Example", "InternalStatus": "OPEN",
                    "DueDate": "2090-12-21T00:00:00Z",
                } for i in range(10 if not offset else 1)],
            }).encode()

        with patch("tenders.importer.time.sleep"):
            self.assertEqual(collect(source, fetch).counts["added"], 11)
        tender = Tender.objects.get(reference="100")
        self.assertTrue(tender.public)
        self.assertIsNone(tender.deadline)
        self.assertEqual(tender.closing_date.isoformat(), "2090-12-21")

    def test_explicit_empty_listing_succeeds_but_missing_markup_stays_an_error(self):
        source = Source.objects.create(
            name="Manual tenders example", country="QA", buyer_type="government",
            format="html", url="https://example.org/manual", time_zone="Asia/Qatar",
            mapping={"rows": ".open .notice", "fields": {"title": "p"},
                     "empty_listing": {"selector": ".open .no-results", "text": "No search results found"}},
        )
        empty = b'<div class="open"><p class="no-results">No search results found</p></div>'
        self.assertFalse(collect(source, lambda url: empty).error)
        self.assertTrue(collect(source, lambda url: b"<h1>Unrelated page</h1>").error)

    def test_force_refresh_includes_future_checks_and_overlaps_slow_sources(self):
        from datetime import timedelta
        from io import StringIO
        from threading import Barrier
        from types import SimpleNamespace
        from unittest.mock import patch
        from django.core.management import call_command
        from django.utils import timezone

        for code in ("AE", "QA"):
            Source.objects.create(
                name=code, country=code, enabled=True, buyer_type="government",
                format="html", url="https://example.org/", time_zone="UTC",
                next_check=timezone.now() + timedelta(hours=5),
            )
        overlap = Barrier(2)

        def fake_import(source, stop_event):
            overlap.wait(timeout=3)
            return SimpleNamespace(counts={"added": 1}, error="")

        output = StringIO()
        with patch("tenders.management.commands.collect_tenders.collect", side_effect=fake_import):
            call_command("collect_tenders", all=True, workers=2, stdout=output)
        self.assertIn("AE: {'added': 1}", output.getvalue())
        self.assertIn("QA: {'added': 1}", output.getvalue())

    def test_fetch_retries_503_once_but_does_not_retry_forbidden(self):
        from email.message import Message
        from unittest.mock import MagicMock, patch
        from urllib.error import HTTPError
        from tenders.importer import fetch

        url = "https://example.org/tenders"
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"listing"
        with patch("tenders.importer.build_opener") as factory, patch("tenders.importer.time.sleep"):
            opener = factory.return_value
            opener.open.side_effect = [HTTPError(url, 503, "Temporary", Message(), None), response]
            self.assertEqual(fetch(url), b"listing")
            self.assertEqual(opener.open.call_count, 2)
            opener.open.reset_mock()
            opener.open.side_effect = HTTPError(url, 403, "Forbidden", Message(), None)
            with self.assertRaises(HTTPError):
                fetch(url)
            self.assertEqual(opener.open.call_count, 1)

    def test_english_search_and_bilingual_notice(self):
        source = Source.objects.create(
            name="Published source", country="OM", buyer_type="government",
            format="html", url="https://example.org/tenders", time_zone="Asia/Muscat",
        )
        item = Tender.objects.create(
            source=source, reference="OM-5", title="خدمات النظافة", buyer="البلدية",
            country="OM", buyer_type="government", status="open", public=True,
            description="أعمال النظافة", english_title="Cleaning services",
            english_buyer="Municipality", english_description="Cleaning work",
            publisher_details={"tender_fee": "50 OMR"},
        )
        listing = self.client.get("/tenders/?keyword=cleaning")
        self.assertContains(listing, "Cleaning services")
        self.assertContains(listing, "خدمات النظافة")
        detail = self.client.get(f"/tenders/{item.pk}/")
        self.assertContains(detail, "English")
        self.assertContains(detail, "50 OMR")
        self.assertContains(detail, "أعمال النظافة")

    def test_translation_command_skips_private_records_and_preserves_original_fields(self):
        from unittest.mock import patch
        from django.core.management import call_command

        source = Source.objects.create(
            name="Published board", country="OM", buyer_type="government",
            format="html", url="https://example.org/tenders", time_zone="Asia/Muscat",
        )
        common = {"reference": "1", "title": "خدمات النظافة", "buyer": "Buyer",
                  "country": "OM", "status": "open", "public": True}
        published = Tender.objects.create(source=source, buyer_type="government", **common)
        Tender.objects.create(buyer_type="private", **common)
        with patch.dict("os.environ", {"GCC_TRANSLATION_URL": "http://localhost:5000/translate"}), patch(
            "tenders.management.commands.translate_tenders.translate", return_value="Cleaning services"
        ) as translator:
            call_command("translate_tenders")
        published.refresh_from_db()
        self.assertEqual(published.title, "خدمات النظافة")
        self.assertEqual(published.english_title, "Cleaning services")
        self.assertTrue(published.translation_machine)
        self.assertEqual(translator.call_count, 1)
