# GCC Tender Portal

Self-hosted Django application for collecting first-party tender notices. SQLite is
the local default. Use PostgreSQL for a server. The portal includes public tender search, supplier accounts, bookmarks, saved searches,
email digests, staff review, and private RFQ intake. Collectors call publishers directly.

## Start locally

Use Python 3.10 or newer. On Termux, keep the project under your Termux home
directory, where SQLite and the virtual environment have normal file access.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_sources
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Open http://127.0.0.1:8000/admin/ to sign in. The homepage is at /, the catalogue is at /tenders/, and source coverage is at /coverage/. The searchable staff dashboard is at /staff/tenders/. The authenticated RFQ submission form is at /rfq/. Create a normal
Django user for a buyer after verifying the company and representative. Each
submission starts in Needs review. Staff can check it and update the status in
admin. Use the Public field or the Publish selected reviewed tenders action in admin to
release reviewed notices. Existing and newly imported records start unpublished.

## Try the mapped historical notice

The seed command adds disabled source leads for six GCC countries, additional
corporate leads, and a mapped historical cleaning-services PDF published by
Dhofar University. The PDF is a one-notice source for an end-to-end trial.
Enable that source in admin, run the command below with its ID, then disable it
after the trial. It should appear under Oman, Cleaning and facilities, and Closed.

```sh
python manage.py collect_tenders --source SOURCE_ID
python manage.py test
```

The other seed URLs are entry points. Replace each entry with the exact listing
or feed, confirm publisher access and reuse terms, and set its field mappings
before enabling the source. No continuously updating government connector is
pre-enabled. The collector handles direct HTTPS JSON, server-rendered HTML and
PDF. Choose the final canonical HTTPS URL. It does not follow HTTP redirects,
run JavaScript, or sign in to restricted portals. For such portals, use a
publisher-provided direct feed or an authorized manual entry.

## Configure a source

For HTML, the mapping below illustrates the configuration shape. Replace the
selectors with ones verified against the actual publisher page.

```json
{
  "rows": "table.tenders tbody tr",
  "fields": {
    "reference": ".reference",
    "title": ".title a",
    "url": ".title a @href",
    "buyer": ".buyer",
    "deadline": "time @datetime",
    "status": ".status"
  },
  "detail_fields": {"description": ".scope"},
  "next": "a.next",
  "max_pages": 15,
  "date_formats": ["%d/%m/%Y %H:%M"],
  "status_map": {"extended": "open", "cancelled": "cancelled", "ملغاة": "cancelled"}
}
```

For JSON, use dotted key paths. With a top-level array and matching field names,
an empty mapping works. With an object containing an array, specify the item
path and field names.

```json
{
  "items": "data.notices",
  "fields": {"reference": "id", "title": "name", "deadline": "dates.closing", "url": "official_url"},
  "next": "links.next",
  "max_pages": 15
}
```

For a direct PDF set format to PDF. Use the mapping's `patterns` object to
capture fields with one capture group per regex. For an HTML listing linking to
same-origin PDFs, use `pdf_patterns` alongside the row selectors. Core keys are
`reference`, `title`, `buyer`, `description`, `deadline`, `status`,
`notice_type`, and `url`. Optional `"ocr": true` enables local OCR for PDFs
without a text layer. Install Poppler and Tesseract with Arabic and English
language data. OCR results with an extracted ID and title enter Needs review.
Unusable records are counted as rejected. Regex mappings are staff-maintained.

Use the source's actual time zone. Include a time in any configured
date format. A missing or unrecognized deadline goes to review unless the
publisher reports an explicit closed, cancelled, or awarded status. A listing
vanishing from the source does not cancel the notice. HTML and JSON pagination
follow same-origin next links up to the configured page limit.

## Schedule on a Linux server

Run the command with a local lock, using your real absolute paths. This wakes
up every five minutes and imports sources whose own check intervals are due.

```cron
*/5 * * * * cd /srv/gcc-tenders && /usr/bin/flock -n /srv/gcc-tenders/collector.lock /srv/gcc-tenders/.venv/bin/python manage.py collect_tenders >> /srv/gcc-tenders/collector.log 2>&1
```

Use one scheduler per deployment. Keep the database and source configuration
backed up. Configure log rotation for the collector log. For PostgreSQL install
`psycopg[binary]` and set GCC_DB_NAME, GCC_DB_USER, GCC_DB_PASSWORD, GCC_DB_HOST,
and GCC_DB_PORT in the app and worker environments. Use a production WSGI server
behind HTTPS, set GCC_DEBUG=0, set GCC_HOSTS and a private GCC_SECRET_KEY,
serve collected static assets, and configure secure cookies at deployment.
Django runserver is for local testing.

This release covers registered-source monitoring, document intake, categorization,
staff review, and public discovery. The RFQ form accepts a document URL.
Internet-wide discovery, attachment uploads, payments, and WhatsApp delivery
are outside this release. Some GCC source entries still need mappings and
access validation.

## Oman Esnad live listing

After updating an existing installation, run `python manage.py migrate`. Then
run `python manage.py configure_esnad --enable` to apply the multi-page mapping
and print its source ID. Run `python manage.py collect_tenders --source ID` with
that ID. The current mapping follows the published listing up to 50 pages.
A date-only Oman deadline is recorded separately, while the original text and
unconfirmed time remain available for staff review. If source access fails or
the publisher changes the format, check Import Runs.

## Upgrade an existing installation

Stop the server and the import loop. Back up the SQLite database or PostgreSQL
instance, update the source code, and install dependencies and migrations:

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py test
```

An existing Termux ZIP installation can keep its database and virtual
environment. If switching to a Git clone, stop both processes before copying
the SQLite database to the clone. Never commit databases, local settings,
or credentials.

## Email digests

Configure GCC_SITE_URL, GCC_SMTP_HOST, GCC_SMTP_PORT, GCC_SMTP_USER,
GCC_SMTP_PASSWORD, GCC_FROM_EMAIL, and optionally GCC_SMTP_TLS. Then set
GCC_DIGEST_ENABLED=1 for the web process and the scheduler. Users opt in for
each saved search and confirm ownership of their email address before receiving
digests. Run `python manage.py send_tender_digests` from a single scheduler with
a process lock. Live delivery requires your SMTP server configuration.

## Enable automatic GCC imports

After migrating, run:

```sh
python manage.py configure_gcc_sources --auto-publish
python manage.py collect_tenders
python manage.py watch_tenders
```

The first command enables verified mappings for Oman Esnad, UAE DEWA, Qatar
Ashghal, Bahrain Tender Board, Kuwait Housing Authority, and Kuwait Oil Company. Kuwait Oil Company's
sampled RFP notices are historical. Other source records appear on Coverage
while they await working publisher listings. The initial import can take
several minutes. On Termux, keep the watcher running in a separate session;
use an always-on host for continuous operation.

Auto-publishing is configured only for mapped public sources, and applies to
open records with a confirmed future deadline or closing date. Records with an
unknown date, or a date-only deadline on the current day, stay in review if
they are returned again. The importer never invents a closing time. Private
submissions still require staff review. Run configure_gcc_sources without the
flag to disable new automatic publication for these sources. Already published
records can be removed from the public catalogue in admin.

The GCC configuration also enables **Saudi CST public competitions**. This reads
the official data asset used to render CST's public tender table and ignores
planned projects. The verified December 2026 sample contained only historical
notices. This source covers CST only. National Etimad coverage requires a
separate, approved integration with the Etimad developer service.

### Refresh Qatar and UAE without waiting for other sources

Stop the watcher before running a manual refresh. After updating the code:

```sh
python manage.py configure_gcc_sources --auto-publish
python manage.py collect_tenders --country QA --country AE
python manage.py watch_tenders
```

The UAE Ministry of Finance federal opportunities source follows the publisher's public
pagination endpoint, up to 50 pages. The Qatar Ashghal prequalification source is separate
from Ashghal e-Tenders. For an initial visibility check, use the catalogue
with the country selected and clear sector and keyword filters.

Abu Dhabi Government Procurement Gate and Dhofar University's tender board
are also enabled by `configure_gcc_sources`. Abu Dhabi uses the public
listing's offset pagination. Midnight placeholders there are represented as
closing dates without a confirmed time. Dhofar uses the university's published
table and its stable notice identifiers. Historical notices stay out of the
open catalogue. Nama Water Services, Port of Duqm, and Qatar KAHRAMAA are
tracked as leads. Their import mappings are not enabled.

Qatar Ashghal manual tenders are monitored separately. When the publisher
explicitly reports no open manual tenders, the import logs a successful
zero-notice check. Unexpected pages still count as import errors.

### Refresh every enabled source now

Stop the existing watcher first, then use:

```sh
python manage.py watch_tenders --refresh-now
```

The first pass runs every enabled source, even when its next scheduled check
is in the future. Up to four network fetches run concurrently by default and
database writes are serialized. The collector enables SQLite WAL for
parallel runs so the website can continue reading while imports are written.
Every completed source reports immediately. After the first pass, the watcher
resumes normal source schedules. Use `--workers 2` if the phone is low on
memory or the network is slow. Running a second manual collector alongside
the watcher is unnecessary. The command refreshes enabled integrations only.

### English translations and tender details

Run `python manage.py migrate` after upgrading. Reconfigure the source mappings
with `configure_gcc_sources --auto-publish` and refresh to populate additional
publisher fields on older records. Closing times on detail pages use the
notice's local time zone. Date-only notices retain a blank closing time.

Staff can edit English title, buyer, and description in Tender Admin without
replacing source text. English fields are searchable and shown alongside the
original notice. Changed publisher text clears the related English field so a
stale translation is not displayed.

To automate translation, run your own LibreTranslate-compatible Arabic-to-English
service and set `GCC_TRANSLATION_URL` to its `/translate` URL. Then run
`python manage.py translate_tenders --limit 30` in a separate process, or
schedule that command separately. It only sends public, open publisher
notices to the configured endpoint, skips existing translations, and labels
machine translations. Translation is never performed during a page request
or a tender import. Keep this endpoint under your control.
