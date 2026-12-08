## GCC source directory and live refresh

See [GCC_SOURCES.md](GCC_SOURCES.md) for a country-by-country directory of official
procurement portals, major public buyers, the current connector status, and access
limitations. The directory includes both live configured integrations and disabled
source leads; a registered portal is not necessarily a working collector.

To refresh enabled sources, register/update the source directory, configure the
verified mappings, and run the collector watcher in the background:

```sh
python manage.py seed_sources
python manage.py configure_gcc_sources
python manage.py watch_tenders --refresh-now
```

The portal serves the latest successfully imported notices from its database. It
does not contact every publisher during a visitor's page request, and polling is
periodic rather than real-time. Review Coverage and Import Runs for source health.
