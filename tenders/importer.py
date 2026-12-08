import io
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from threading import Lock
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from django.db import transaction
from django.utils import timezone
from pypdf import PdfReader

from .classify import classify
from .models import ImportRun, Revision, Tender

FIELDS = ("reference", "title", "buyer", "description", "deadline", "status", "notice_type", "url")
LIMIT = 8 * 1024 * 1024
IMPORT_WRITES = Lock()


class NoOpenNotices(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, payload=None, *, form=None):
    if urlsplit(url).scheme != "https":
        raise ValueError("Collection requires an HTTPS source URL.")
    headers = {"User-Agent": "GCCTenderCollector/1.0"}
    if payload is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    data = json.dumps(payload).encode() if payload is not None else None
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urlencode(form).encode()
    request = Request(url, headers=headers, data=data)
    opener = build_opener(NoRedirect())
    for attempt in range(2):
        try:
            with opener.open(request, timeout=20) as response:
                data = response.read(LIMIT + 1)
            break
        except HTTPError as exc:
            if attempt or exc.code not in {502, 503, 504}:
                raise
            retry_after = exc.headers.get("Retry-After")
            if retry_after and (not retry_after.isdecimal() or int(retry_after) > 5):
                raise
            exc.close()
            time.sleep(max(2, int(retry_after or "0")))
    if len(data) > LIMIT:
        raise ValueError("Source response exceeds 8 MB.")
    return data


def safe_link(base, value):
    url = urljoin(base, str(value or ""))
    parts = urlsplit(url)
    return url if parts.scheme == "https" and parts.netloc and not parts.username else base


def same_origin(base, target):
    return urlsplit(base)[:2] == urlsplit(target)[:2]


def json_field(item, path):
    for field in path.split("."):
        if not isinstance(item, dict):
            return None
        item = item.get(field)
    return item


def html_fields(node, fields):
    result = {}
    for field, rule in fields.items():
        selector, separator, attribute = rule.partition(" @")
        element = node.select_one(selector) if selector else node
        if element:
            result[field] = element.get(attribute) if separator else element.get_text(" ", strip=True)
    return result


def ocr_pdf(data, pages):
    if pages > 10:
        raise ValueError("Scanned PDF exceeds the 10-page OCR limit.")
    if not shutil.which("pdftoppm") or not shutil.which("tesseract"):
        raise ValueError("Install Poppler and Tesseract with Arabic and English language data.")
    with tempfile.TemporaryDirectory() as directory:
        pdf = Path(directory) / "notice.pdf"
        pdf.write_bytes(data)
        subprocess.run(
            ["pdftoppm", "-r", "150", "-png", str(pdf), str(Path(directory) / "page")],
            check=True, capture_output=True, timeout=30,
        )
        text = []
        for page in sorted(Path(directory).glob("page-*.png")):
            result = subprocess.run(
                ["tesseract", str(page), "stdout", "-l", "ara+eng"],
                check=True, capture_output=True, timeout=15, text=True,
            )
            text.append(result.stdout)
        return "\n".join(text)


def pdf_record(data, mapping):
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > 50:
        raise ValueError("PDF exceeds 50 pages.")
    content = "\n".join(page.extract_text() or "" for page in reader.pages)
    used_ocr = not content.strip() and mapping.get("ocr", False)
    if used_ocr:
        content = ocr_pdf(data, len(reader.pages))
    if not content.strip():
        raise ValueError("PDF has no text layer. Transcribe via the review workflow or supply a searchable PDF.")
    result = {"description": content}
    for field, pattern in mapping.get("patterns", {}).items():
        match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
        if match:
            result[field] = match.group(1).strip()
    if used_ocr:
        result["status"] = "review"
    return result


def bahrain_records(source, read):
    # The public listing calls a read-only ASP.NET endpoint using JSON POST.
    endpoint = "/Templates/TenderBoardWebService.aspx/GetCurrentPublicTender"
    filters = {
        "tenderNumber": "", "ministry": "0", "category": "0", "tendertype": "0",
        "closingDate_filter": "", "publicTenderOnly": "true", "prequalificationOnly": "false",
        "auctionOnly": "false", "sortingType": "0", "listPage": "mainList",
        "smeTendersOnly": "false", "sectionName": "",
    }
    page_count = int(json.loads(read(urljoin(source.url, endpoint + "PageCount"), {**filters, "Page": "-1"}))["d"])
    seen = set()
    for page in range(1, min(page_count, 50) + 1):
        if page > 1:
            time.sleep(1)
        result = json.loads(read(urljoin(source.url, endpoint + "ByPage"), {**filters, "Page": str(page)}))
        document = BeautifulSoup(result["d"], "html.parser")
        rows = document.select(".rows:has(a[href])")
        if not rows:
            raise ValueError(f"Bahrain returned no tender rows on page {page}.")
        for row in rows:
            link = row.select_one('a[href*="/TenderDetails/"]')
            if not link:
                continue
            label = link.select_one("span")
            reference = label.get_text(" ", strip=True) if label else ""
            if not reference or reference in seen:
                continue
            seen.add(reference)
            label.extract()
            item = html_fields(row, {
                "buyer": '[data-label="Purchasing Authority"]',
                "deadline": '[data-label="Closing Date"]',
                "published_date": '[data-label="Publish Date"]',
                "purchase_before": '[data-label="Purchase Before"]',
            })
            yield {**item, "reference": reference, "title": link.get_text(" ", strip=True), "url": link["href"]}, source.url
    if page_count > 50:
        raise ValueError("Bahrain listing exceeded the 50-page limit.")


def saudi_cst_records(source, read):
    document = BeautifulSoup(read(source.url), "html.parser")
    script = document.select_one('script[src*="/Public-competitions/PublicCompetitionsScript.js"]')
    if not script:
        raise ValueError("CST listing no longer links its data script.")
    data_url = urljoin(source.url, script["src"])
    if not same_origin(source.url, data_url):
        raise ValueError("CST data script left the publisher origin.")
    text = read(data_url).decode("utf-8-sig")
    array = re.search(r"\bconst\s+DATA_EN\s*=\s*\[(.*?)^\s*\];", text, re.DOTALL | re.MULTILINE)
    if not array:
        raise ValueError("CST English tender dataset could not be located.")
    # Read the public data literals used by the publisher's table. Never execute the script.
    string_literal = r'"(?:[^"\\]|\\.)*"'
    for item in re.finditer(r"\{((?:" + string_literal + r'|[^{}"])*?)\}', array.group(1)):
        fields = {
            key: json.loads(value)
            for key, value in re.findall(r"\b(id|desc|date|note|type)\s*:\s*(" + string_literal + r")", item.group(1))
        }
        if fields.get("type") == "current":
            yield {
                "reference": fields.get("id"), "title": fields.get("desc"),
                "deadline": fields.get("date"), "description": fields.get("note"),
            }, source.url


def uae_federal_records(source, read):
    listing = BeautifulSoup(read(source.url), "html.parser")
    seen = set()
    for page in range(1, 51):
        rows = listing.select(source.mapping["rows"])
        pager = listing.select_one(".mof-dpp-pagination .active-page")
        next_page = listing.select_one(f'.mof-dpp-pagination .page-link[data-page="{page + 1}"]')
        if not rows:
            if page > 1 and pager and pager.get_text(strip=True) == str(page) and not next_page and listing.select_one(".mof-dpp-table table"):
                return
            raise ValueError(f"UAE federal listing returned no rows on page {page}.")
        if pager and pager.get_text(strip=True) != str(page):
            raise ValueError("UAE federal listing returned an unexpected page.")
        for row in rows:
            data = html_fields(row, source.mapping["fields"])
            reference = data.get("reference")
            if reference and reference in seen:
                continue
            if reference:
                seen.add(reference)
            yield data, source.url
        if not next_page:
            return
        if page == 50:
            raise ValueError("UAE federal listing exceeded the 50-page limit.")
        time.sleep(1)
        response = read(urljoin(source.url, "/wp-admin/admin-ajax.php"), form={
            "action": "mof_dpp_fetch", "language": "en", "page": page + 1,
            "search": "", "ministry": "", "order": "", "order_by": "",
        })
        listing = BeautifulSoup(response, "html.parser")
        if not listing.select_one(".mof-dpp-pagination .active-page"):
            raise ValueError("UAE federal endpoint did not provide a page marker.")


def abu_dhabi_records(source, read):
    endpoint = "https://www.adgpg.gov.ae/SCAPI/ADGEs/AlMaqtaa/Tender/List"
    limit = 10
    seen = set()
    for offset in range(0, 1000, limit):
        if offset:
            time.sleep(1)
        result = json.loads(read(endpoint, form={
            "status": "OPEN", "offset": offset, "limit": limit,
            "Category": "", "Entity": "", "Sorting": "", "DueDate": "", "Name": "",
        }))
        rows = result.get("TenderList")
        if not isinstance(rows, list) or result.get("ResponseStatus") != 200:
            raise ValueError("Abu Dhabi procurement portal returned an invalid listing.")
        if not rows and offset < int(result["TenderCount"]):
            raise ValueError("Abu Dhabi returned an empty page before the end of the listing.")
        new = 0
        for item in rows:
            reference = str(item.get("TenderID") or "")
            if not reference.isdecimal() or reference in seen:
                continue
            seen.add(reference)
            new += 1
            title = item.get("TenderName") or ""
            number = item.get("TenderNumber") or reference
            detail = item.get("TenderDetails") or ""
            deadline = str(item.get("DueDate") or "")
            yield {
                "reference": reference, "title": title, "buyer": item.get("EntityName"),
                "description": f"Publisher tender number: {number}\n{detail}",
                "status": item.get("InternalStatus"),
                "deadline": deadline.split("T", 1)[0] if deadline.endswith("T00:00:00Z") else deadline,
                "url": f"/pages/tender-detail.html?tenderid={reference}",
            }, source.url
        if offset + limit >= int(result["TenderCount"]):
            return
        if not new:
            raise ValueError("Abu Dhabi pagination repeated existing notices.")
    raise ValueError("Abu Dhabi listing exceeded the 1,000-notice limit.")


def records(source, read=fetch):
    mapping = source.mapping
    if mapping.get("adapter") == "bahrain_public":
        yield from bahrain_records(source, read)
        return
    if mapping.get("adapter") == "abu_dhabi_public":
        yield from abu_dhabi_records(source, read)
        return
    if mapping.get("adapter") == "uae_federal_public":
        yield from uae_federal_records(source, read)
        return
    if mapping.get("adapter") == "saudi_cst_public":
        yield from saudi_cst_records(source, read)
        return
    url = source.url
    seen = set()
    page_limit = min(int(mapping.get("max_pages", 1)), 50)
    for page_number in range(1, page_limit + 1):
        if url in seen or not same_origin(source.url, url):
            raise ValueError("Pagination repeated a page or left the source origin.")
        seen.add(url)
        if page_number > 1 and mapping.get("page_delay_seconds"):
            time.sleep(float(mapping["page_delay_seconds"]))
        data = read(url)
        if source.format == "pdf":
            yield pdf_record(data, mapping), url
            return
        if source.format == "json":
            payload = json.loads(data)
            items = json_field(payload, mapping["items"]) if mapping.get("items") else payload
            if not isinstance(items, list):
                raise ValueError("JSON item path did not resolve to an array.")
            fields = mapping.get("fields", {field: field for field in FIELDS})
            for item in items:
                yield {field: json_field(item, path) for field, path in fields.items()}, url
            next_url = json_field(payload, mapping["next"]) if mapping.get("next") else None
        else:
            soup = BeautifulSoup(data, "html.parser")
            rows = soup.select(mapping["rows"])
            empty = mapping.get("empty_listing")
            if page_number == 1 and not rows and empty:
                marker = soup.select_one(empty["selector"])
                if marker and marker.get_text(" ", strip=True) == empty["text"]:
                    raise NoOpenNotices
            for row in rows:
                record = html_fields(row, mapping["fields"])
                if (mapping.get("detail_fields") or mapping.get("pdf_patterns")) and record.get("url"):
                    detail_url = safe_link(url, record["url"])
                    if detail_url != url and same_origin(source.url, detail_url):
                        detail = read(detail_url)
                        if mapping.get("pdf_patterns") and urlsplit(detail_url).path.lower().endswith(".pdf"):
                            extra = pdf_record(detail, {"patterns": mapping["pdf_patterns"], "ocr": mapping.get("ocr", False)})
                        else:
                            extra = html_fields(BeautifulSoup(detail, "html.parser"), mapping.get("detail_fields", {}))
                        record.update({field: value for field, value in extra.items() if value})
                yield record, url
            pagination = mapping.get("query_pagination")
            if pagination:
                current = soup.select_one(pagination["current"])
                last = soup.select_one(pagination["last"])
                if not current or not last or int(current["value"]) != page_number:
                    raise ValueError("Publisher did not return the expected page number.")
                parts = urlsplit(url)
                query = dict(parse_qsl(parts.query, keep_blank_values=True))
                query[pagination["parameter"]] = page_number + 1
                next_url = parts._replace(query=urlencode(query)).geturl() if page_number < int(last["value"]) else None
            else:
                link = soup.select_one(mapping["next"]) if mapping.get("next") else None
                next_url = link.get("href") if link else None
        if not next_url:
            return
        url = urljoin(url, next_url)
    if mapping.get("next") or mapping.get("query_pagination"):
        raise ValueError("Page limit reached before the end of the listing.")


def deadline_for(value, source):
    if not value:
        return None
    value = " ".join(value.split())
    formats = source.mapping.get("date_formats", [])
    for pattern in formats:
        try:
            parsed = datetime.strptime(value, pattern)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=ZoneInfo(source.time_zone))
        except ValueError:
            continue
    if "T" in value or " " in value:
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo or ":" in value:
                return parsed if parsed.tzinfo else parsed.replace(tzinfo=ZoneInfo(source.time_zone))
        except ValueError:
            pass
    return None


def save_record(source, raw, base):
    def field(key, limit):
        return str(raw.get(key) or "").strip()[:limit]

    reference = field("reference", 180)
    reference_pattern = source.mapping.get("reference_pattern")
    if reference_pattern:
        match = re.search(reference_pattern, reference)
        reference = match.group(1) if match else ""
    title = field("title", 350)
    title_pattern = source.mapping.get("full_title_pattern")
    if title_pattern and (match := re.search(title_pattern, str(raw.get("full_title") or ""))):
        title = match.group(1).strip()[:350] or title
    if not reference or not title:
        return "rejected"

    original_deadline = field("deadline", 200)
    deadline = deadline_for(original_deadline, source)
    closing_date = deadline.astimezone(ZoneInfo(source.time_zone)).date() if deadline else None
    date_rule = source.mapping.get("closing_date")
    if not closing_date and date_rule:
        match = re.search(date_rule["pattern"], original_deadline, re.IGNORECASE)
        if match:
            try:
                closing_date = datetime.strptime(match.group(1), date_rule["format"]).date()
            except ValueError:
                pass
    raw_status = field("status", 60).casefold()
    status = source.mapping.get("status_map", {}).get(raw_status, raw_status)
    if status == "open" or not status:
        status = "open" if deadline and deadline > timezone.now() else ("closed" if deadline else "review")
    local_today = timezone.now().astimezone(ZoneInfo(source.time_zone)).date()
    if status == "review" and closing_date:
        if closing_date < local_today:
            status = "closed"
        elif closing_date > local_today and source.mapping.get("trust_future_closing_date"):
            status = "open"
    if status not in {"open", "closed", "awarded", "cancelled"}:
        status = "review"
    description = field("description", 30000)
    category, tags = classify(title, description)
    publisher_details = {
        key: field(key, 300)
        for key in ("published_date", "purchase_before", "tender_fee", "bid_bond", "eligibility", "publisher_category")
        if field(key, 300)
    }
    values = {
        "publisher_details": publisher_details,
        "title": title, "buyer": field("buyer", 200) or source.name,
        "country": source.country, "buyer_type": source.buyer_type,
        "description": description, "notice_type": field("notice_type", 40) or source.mapping.get("notice_type", "Tender"),
        "official_url": safe_link(base, raw.get("url"))[:1000],
        "deadline": deadline, "closing_date": closing_date, "original_deadline": original_deadline,
        "category": category, "tags": tags, "status": status,
    }
    if source.mapping.get("auto_publish") and status == "open":
        values["public"] = True
    with transaction.atomic():
        tender, created = Tender.objects.select_for_update().get_or_create(
            source=source, reference=reference, defaults=values,
        )
        if not created:
            if not deadline and tender.deadline and status == "review":
                values["deadline"] = tender.deadline
            existing = {key: getattr(tender, key) for key in values}
            if existing == values:
                return "unchanged"
            for field_name in ("title", "buyer", "description"):
                if getattr(tender, field_name) != values[field_name]:
                    setattr(tender, f"english_{field_name}", "")
            for key, value in values.items():
                setattr(tender, key, value)
            tender.save()
        Revision.objects.create(tender=tender, snapshot={
            **values, "deadline": values["deadline"].isoformat() if values["deadline"] else None,
            "closing_date": closing_date.isoformat() if closing_date else None,
        })
    return "added" if created else "changed"


def collect(source, read=fetch, stop_event=None):
    def read_page(url, *args, **kwargs):
        if stop_event is not None and stop_event.is_set():
            raise InterruptedError("Refresh stopped before the next page.")
        return read(url, *args, **kwargs)

    started = timezone.now()
    with IMPORT_WRITES:
        run = ImportRun.objects.create(source=source)
    counts = {key: 0 for key in ("added", "changed", "unchanged", "rejected")}
    try:
        for raw, page in records(source, read_page):
            if stop_event is not None and stop_event.is_set():
                raise InterruptedError("Refresh stopped before the next notice.")
            with IMPORT_WRITES:
                counts[save_record(source, raw, page)] += 1
        if sum(counts.values()) == counts["rejected"]:
            run.error = "No usable notices found. Check the listing, mapping, and source availability."
    except NoOpenNotices:
        pass
    except Exception as exc:
        run.error = f"{type(exc).__name__}: {exc}"[:1500]
    finally:
        run.finished = timezone.now()
        run.counts = counts
        with IMPORT_WRITES:
            run.save()
            if stop_event is None or not stop_event.is_set():
                source.next_check = started + timedelta(minutes=max(source.interval_minutes, 1))
                source.save(update_fields=["next_check"])
    return run
