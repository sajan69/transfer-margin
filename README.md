# TransferMargin

Compare a scheduled transfer across two dates in the [local viewer](#local-timetable-viewer), or check times you supply without a timetable. With Python 3.12, run this synthetic example offline:

```sh
python margin.py 23:58:00 23:59:00 24:01:00 24:07:00 --walk 240
```

```text
23:59:00: margin -180 s
Alternative 24:07:00: wait 540 s from arrival
```

You arrive at 23:58 and need four minutes to walk. The first departure leaves three minutes too soon. Even the 00:01 service is too early. The 00:07 service leaves nine minutes after arrival.

Enter eligible departures in one direction on the same [GTFS service day](https://gtfs.org/documentation/schedule/reference/). Use 24:07:00 for 00:07 the following morning. The calculator accepts hours 0–99, sorts distinct times and ignores departures before arrival. It subtracts the larger of your walking time and the optional timetable minimum (`--minimum`, both in seconds). Zero margin meets the threshold with no spare time. The alternative is the first strictly later departure that meets it.

The [calculator](margin.py) does not import schedules, determine transfer permissions or account for delays. Check dates, platform access and applicable restrictions separately.

Install Flask with `python -m pip install Flask==3.1.3` for the viewer and test suite. Run [tests](test_margin.py) with `python -m unittest -v`. CI also runs Ruff 0.17.8 (`ruff format --check .`, `ruff check .`), Prettier 3.10.3 on CSS, Markdown and workflow YAML, and Lychee 0.24.2 on README links.

## Local timetable viewer

In a fresh checkout with Flask installed, create a synthetic timetable or replace `demo.zip` with your local feed:

```sh
python -c "from test_transfers import fixture; fixture('demo.zip', 'X,Y,2,240,')"
python web.py demo.zip
```

Open `http://127.0.0.1:8765/` after import. Enter City → 07 → East and West → 09 → Bay in field order. Compare 2026-12-30 and 2026-12-31 from 23:58:00 with a 120-second walk. Both first departures fall short by 60 seconds under the four-minute minimum. Only the first date has a 24:06 fallback.

Use names or IDs. For ambiguous matches choose an ID from the field suggestions and submit again. Download JSON to save the comparison. The [viewer](web.py) loads one archive in memory for a trusted local user. Keep the development server on loopback. Results describe schedules, not live conditions.

### How the viewer works

The server imports the selected ZIP once into in-memory SQLite. Each submission resolves names to IDs and calls the same [comparison function](connections.py) as the CLI. HTML keeps the original search terms editable; the JSON download records resolved IDs and the archive digest. Restart the server to change feeds. There is no account isolation or live update service.

### Reproduce the browser check

With Flask installed, run these commands from the repository root on Ubuntu as in [CI](.github/workflows/check.yml). The browser installation downloads Chromium and may require permission to install system packages.

```sh
python -m pip install playwright==1.66.1
python -m playwright install --with-deps chromium
python browser_check.py
```

The [browser check](browser_check.py) starts a temporary loopback server with synthetic data. It exercises keyboard focus, correcting duplicate dates, retained labels, overnight results and the JSON download. Inspect `screens/board-375.png` and `screens/board-1280.png` after the run. These are Chromium viewports with reduced motion requested, not physical device or cross-browser tests.

## Compare service calendars

Run `python services.py timetable.zip 2026-12-28 2026-12-29` with a local GTFS ZIP and dates within its coverage. The [calendar reader](services.py) returns JSON with the archive SHA-256 and sorted active service IDs by date. The hash identifies bytes, not their publisher. For example, a synthetic Monday service cancelled on the 28th and a Tuesday addition give `"services": {"2026-12-28": [], "2026-12-29": ["holiday"]}`.

SQLite applies weekly flags within inclusive dates, adds exception type 1 and removes type 2. An exceptions-only calendar also works. Dates outside declared feed_info.txt bounds are rejected. Without bounds, empty results can mean missing coverage. These IDs identify schedules, not routes or confirmed departures. The manual calculator still requires eligible times.

Use trusted local feeds up to 96 MiB with at most 128 unique entries. Calendar mode reads root-level calendar.txt, calendar_dates.txt and optional feed_info.txt (UTF-8, stored or deflated, up to 16 MiB each). No extraction or persistent database. Duplicate keys and invalid dates abort the transaction. Other members are not validated. [Synthetic tests](test_services.py) cover boundaries, exceptions and rollback.

## Compare stop departures

Run `python services.py timetable.zip 2026-12-30 2026-12-31 --board 01 R` using a stop ID and route ID from your feed. In the [synthetic example](test_timetable.py), trip T leaves City at 24:01:00 on the first service day and has no entry for the second. Use IDs exactly, including leading zeros. The route label 07 is distinct from ID R.

Board mode additionally loads stops, routes, trips and stop times in one transaction. The [query](timetable.py) lists regular pickups with a later stop, across both directions. Check the headsign. Empty lists can also mean unknown IDs. This is a departure list, not a transfer eligibility check.

Use fixed schedules with explicit arrival and departure times throughout. Frequency feeds are rejected. Times are shown as supplied without distinguishing estimates. Uncompressed limits are 16 MiB each for stops and routes, 64 MiB for trips and 512 MiB for stop times. Allow extra memory for SQLite tables and indexes. Transfer rules are not applied.

## Audit a snapshot

Run `python audit.py timetable.zip` to print the ZIP digest, table counts, overnight count, environment and import nanoseconds. The [audit](audit.py) times one load into fresh in-memory SQLite including reading, hashing, parsing, indexing and commit. It excludes download, interpreter startup and subsequent count queries.

On 30 December 2026 the [Queensland archive](https://www.data.qld.gov.au/dataset/general-transit-feed-specification-gtfs-translink/resource/e43b6b9f-fc2b-4630-a7c9-86dd5483552b) supplied a historical SEQ schedule covering 3 September to 2 November 2026. Source: Department of Transport and Main Roads, Translink Division, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Derived counts only; the download can change. ZIP SHA-256: `d9153a9158b53aa7f1d7dc4ffbb43b63e5e7cb2f3c190a7b91c27f6395fb8c57`.

One Linux x86_64 run (Python 3.12.16, SQLite 3.55.0) took 34,801,153,053 ns. It loaded 175 weekly rows, 330 exceptions, 13,120 stops, 1,472 routes, 146,438 trips and 3,855,290 stop calls. Of those calls, 39,069 had departure times at or beyond 24:00, including terminals. This measures one import, not boarding opportunities or typical runtime. The ZIP had no transfers.txt; it cannot establish transfer permissions.

## Choose a direction by stop

Use `python services.py timetable.zip 2026-12-30 --arrivals 02 R --origin 01` to find trips that allow regular boarding at 01 before regular drop-off at 02. The synthetic example returns Bay at 24:08:00. For the other end, `python services.py timetable.zip 2026-12-30 --board 01 R --destination 02` returns City at 24:01:00.

The optional second stop filters by actual stop order on each trip. A loop can visit a stop more than once. Without an origin, arrivals require a prior stop but do not check boarding there. Without a destination, departures require a later stop but do not check drop-off there. Neither query checks transfers between trips.

## Compare a connection on two dates

Try the [synthetic timetable](test_transfers.py) in a directory without an existing demo.zip:

```sh
python -c "from test_transfers import fixture; fixture('demo.zip', 'X,Y,2,240,')"
python connections.py demo.zip 2026-12-30 2026-12-31 --inbound A R X --outbound Y Q Z --arrival-from 23:58:00 --walk 120
```

Take route R from A to X, walk to Y and board Q toward Z. The [comparison](connections.py) selects the first arrival at X at or after the threshold on each service day, breaking ties by trip ID and stop sequence. It excludes that same trip from departures. The 23:58 arrival leaves three minutes before 24:01. The four-minute minimum exceeds the two-minute walk, so the margin is −60 seconds. Only the first date offers the 24:06 alternative. Redirect stdout to save JSON with inputs and ZIP hash.

[Transfer rules](transfers.py) apply in one direction. Types 0 and 1 report recommended and timed connections without assuming a vehicle will wait. Type 2 requires a minimum; any supplied minimum (up to nine digits in seconds) applies alongside the walk using the larger value. Type 3 suppresses comparison. Missing rules report unspecified: walking time alone is a scenario, not confirmation of permission or a walkable path. A null arrival means no matching inbound call after applying the threshold. No adjacent service days are combined.

Comparison mode rejects station, route, trip and linked-trip rules rather than guessing precedence. Use direct stop pairs in a root-level transfers.txt up to 16 MiB, or omit the file. The separate boards do not check transfer rules.

## Look up IDs

Run `python lookup.py demo.zip stops City` or `python lookup.py demo.zip routes 07` on the example above to find stop A or route R. [Lookup](lookup.py) searches IDs and labels by literal substring (ASCII case insensitive), prioritises exact IDs and returns up to 20 matches. Refine the query if `more` is true. Keep leading zeros when copying IDs.

Lookup reads the calendar, stops and routes without indexing trips or stop times. A match does not establish service on a particular date. Compare the ZIP hash with the connection report to confirm both used the same snapshot.

## Historical example: Caloundra to Noosa Heads

Using the Queensland ZIP identified above (Translink, CC BY 4.0), compare route 600 into Maroochydore station platform 2 and route 620 from that platform to Noosa Heads station platform 1. Use the same snapshot saved as SEQ_GTFS.zip; later feeds may change IDs and times.

```sh
python connections.py SEQ_GTFS.zip 2026-09-11 2026-09-12 --inbound 301491 600-5079 320837 --outbound 320837 620-5079 320840 --arrival-from 08:00:00 --walk 240
```

| Service day | Arrival | First departure | Margin  | Alternative | Wait from arrival |
| ----------- | ------- | --------------- | ------- | ----------- | ----------------- |
| Fri 11 Sep  | 08:15   | 08:30           | +11 min | 09:00       | 45 min            |
| Sat 12 Sep  | 08:00   | 08:00           | −4 min  | 08:30       | 30 min            |

Both mornings list the same 08:00, 08:30 and 09:00 departures. The earlier Saturday arrival puts the simultaneous departure in the comparison, but the first departure meeting the four-minute allowance is **08:30 on both days**. The threshold applies at the interchange, not at Caloundra.

These derived results were cross-checked in Python 3.12.16 by reading the ZIP CSVs directly: apply weekday ranges and date exceptions, filter trips by route and ordered endpoint calls with regular pickup and drop-off, then sort distinct times at the interchange. The feed has no transfer rule for this pair. Four minutes is an assumed buffer; these two dates cannot establish reliability or current service.
