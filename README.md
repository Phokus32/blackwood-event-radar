# Blackwood Event Radar v1.0
A mobile-first PWA for concerts, theater, dinner shows and comedy. The public GitHub Pages site uses a generated public venue/event feed; personal statuses, bookings, regions, backups, alerts, custom venue entries and Ticketmaster key are browser-local and never committed.

## How to use
Open the site on iPhone, choose Share → Add to Home Screen. Home starts with a 75-mile radius around Hartford, WI, and excludes locations south of Chicago. Change region or save travel areas (US ZIP lookup or coordinates; optional date window). Use Discover filters, Watch, Book once tickets have been purchased, and Hide. Booked records store actual quantity, amount and notes. Select specific performances for booking or calendar export. Calendar exports include a one-day reminder. Source counts and "needs review" reflect actual parsing, not a guarantee of exhaustive local coverage. For date-range-only listings, confirm exact performances with the official site.

## Data collection
`venues.json` is the public venue directory (approximate geographic positions). `scan.py` reads published calendar pages using Python/LXML and source-specific parsers or schema.org Event markup, with request timeouts and bounded concurrency; the scheduled run respects robots rules. No paid APIs/LLMs. A source returning no parsed future events is flagged for review (prior future records preserved as stale instead of erased). Public data may have missing times/prices or limited pagination; unknowns are not invented. Details enrich selected venue records with explicitly listed price/time when possible; official links control real availability and fees. Closed/blocked/changed pages require adapter maintenance. Daily public GitHub Actions refresh writes the public feed to main; the app fetches the latest public raw feed, falling back to its deployed snapshot. Check Actions for scans. Run `python scan.py --enrich 18` locally; optional `--probes` allows testing using previously retrieved public pages. `python tests_scan.py` and `node --check app.js` verify parsers and syntax.

## Notifications
Open-app change/artist alerts and calendar reminders work without a backend. Native closed-app push requires a server-side push subscription and verified iPhone permissions; it is not connected yet. Local data is not synced across devices; use backup export/import. User-added travel sources are stored locally for review; adding them to the shared directory and connecting a parser enables scheduled scanning.

## Cost
Static GitHub Pages on existing public repo and standard GitHub Actions public-runner workflow; no added paid service. Ticketmaster is optional, using user's free public Discovery Consumer Key, not a secret. Ticket checkout opens the official source; the app does not make purchases.

Previous v0.4 prototype is preserved as `legacy.html`, and existing same-origin local events/favorites/venues are migrated without deleting legacy records.
