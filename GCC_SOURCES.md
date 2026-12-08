# GCC public tender source directory

This is a maintained starting directory of official public procurement portals and
selected major public buyers, not a claim that it covers every government entity,
municipality, state-owned company, or notice in the GCC. Each country has many
separate purchasing authorities. The official portal remains the authoritative
location for updates, clarifications, tender documents, and submission.

## National procurement portals

| Country | Portal | Public portal/listing | Collector status in this app |
|---|---|---|---|
| Bahrain | Bahrain Tender Board | [Tender Search](https://www.tenderboard.gov.bh/TenderSearch/) and [eTendering](https://etendering.tenderboard.gov.bh/) | A public-listing adapter is configured; verify current access and run history on Coverage. |
| Kuwait | Central Agency for Public Tenders (CAPT) | [Opening tenders](https://capt.gov.kw/en/tenders/opening-tenders/) | Registered as a source lead; no supported live mapping is enabled. |
| Oman | Oman Tender Board / Esnad | [Public dashboard](https://etendering.tenderboard.gov.om/product/publicDash?CTRL_STRDIRECTION=LTR) | A source mapping is configured; use Import Runs to validate it remains compatible. |
| Qatar | Unified Website of State Procurement / Monaqasat | [Monaqasat](https://monaqasat.mof.gov.qa/) | Registered as a source lead; no supported live mapping is enabled. |
| Saudi Arabia | Etimad | [Etimad tenders](https://tenders.etimad.sa/) | Registered as a source lead; no supported public integration is enabled. Etimad access may require an approved integration. |
| United Arab Emirates | Ministry of Finance federal procurement | [Current business opportunities](https://mof.gov.ae/en/public-finance/government-procurement/current-business-opportunities/) | A public-listing adapter is configured for the federal opportunities page. |

## Major agency and emirate-level sources

These are examples, not exhaustive directories. They supplement rather than replace
national procurement portals.

| Country | Publisher/source | Public portal | Collector status |
|---|---|---|---|
| Bahrain | Bahrain Tender Board public tenders | [Tender Board](https://www.tenderboard.gov.bh/TenderSearch/) | Configured listing adapter. |
| Kuwait | Kuwait Public Authority for Housing Welfare | [PAHW tenders](https://www.pahw.gov.kw/Tenders_arabic) | Configured HTML mapping; confirm the public listing before relying on it. |
| Kuwait | Kuwait Oil Company | [KOC eBusiness](https://ebusiness.kockw.com/) | Configured mapping; sampled notices may be historical, not a live feed. |
| Oman | Dhofar University | [Tender board](https://www.du.edu.om/ar/du-tenders/) | Configured public table mapping. |
| Oman | Nama Water Services | [Supplier Hub](https://nws.nama.om/Supplier-Hub/Tenders/Tenders) | Source lead only. |
| Oman | Port of Duqm | [e-Tendering](https://portofduqm.om/e-tendering/) | Source lead only. |
| Qatar | Ashghal | [e-Tenders](https://www.ashghal.gov.qa/en/Tenders/Pages/ERPTenders.aspx) and [open prequalifications](https://www.ashghal.gov.qa/en/Tenders/pages/PreqShowAll.aspx?Status=Open) | Configured public-listing mappings; check individual Import Runs. |
| Qatar | QatarEnergy | [Tender announcements](https://www.qatarenergy.qa/en/SupplyManagement/Tenders/Pages/ViewTenders.aspx) | Source lead only. |
| Qatar | KAHRAMAA | [Tenders](https://km.qa/Business/Pages/Tenders.aspx) | Source lead only. |
| Saudi Arabia | Communications, Space & Technology Commission (CST) | [Public competitions](https://www.cst.gov.sa/en/about/public-competitions) | Configured adapter for CST notices only; this is not Etimad or nationwide coverage. |
| United Arab Emirates | Abu Dhabi Government Procurement Gate | [Supplier portal](https://supplier.adgpg.gov.ae/pages/tender-list.html) | Configured public-listing adapter. |
| United Arab Emirates | Dubai eSupply | [eSupply](https://esupply.dubai.gov.ae/) | Source lead only. |
| United Arab Emirates | Dubai Electricity and Water Authority (DEWA) | [Tender documents](https://dewa.gov.ae/en/supplier/services/list-of-tender-documents) | Configured HTML mapping; validate the publisher listing and import status. |

The repository also tracks other supplier and corporate leads. Private-company
opportunities are not government tenders and should be identified as such in the
portal.

## What “live” means here

The app does not fetch remote websites during each visitor's page request. That
would make pages depend on third-party uptime, increase publisher load, and can
violate access rules. Instead, the collector periodically checks enabled sources,
saves updates locally, and the website serves the latest successful imported data.
A watcher can run continuously and processes sources according to each source's
configured check interval. This is periodic polling, not a real-time push feed;
there is no universal GCC feed or verified public API for all of these portals.

Some portals require accounts for documents, bidding, or full details. Do not
bypass logins, CAPTCHAs, rate limits, or other access controls. Use only a
publisher-authorized public feed or a written-approved integration where required.
A portal being visible in a browser does not itself grant permission to automate
collection. Unverified sources are kept disabled until their listing, reuse terms,
field mapping, and reliability have been checked. A failed or changed source is
shown in Coverage/Import Runs; it must not be presented as complete coverage.

## Configure and run

After updating an existing installation, run migrations if required, then register
or refresh the source directory and configure the separately maintained mappings:

```sh
python manage.py migrate
python manage.py seed_sources
python manage.py configure_gcc_sources
python manage.py watch_tenders --refresh-now
```

Keep `watch_tenders` running as a supervised background process on the deployment
host. `--refresh-now` performs an initial check of enabled integrations; subsequent
checks follow their configured intervals. Review `/coverage/` and Import Runs in
admin before relying on any source. Automatic publication is opt-in and should
only be enabled for verified mappings after review:

```sh
python manage.py configure_gcc_sources --auto-publish
```

This does not turn the source leads above into working integrations. New mappings
should be implemented only after the publisher's listing and allowed access method
have been verified and covered with fixture-based tests. Do not promise complete
or instantaneous GCC-wide coverage.
