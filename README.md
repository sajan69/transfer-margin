# TransferMargin

Check a scheduled change using times you supply. With Python 3.12, run this synthetic example offline:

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

Run [tests](test_margin.py) with `python -m unittest -v`. CI also runs Ruff 0.17.8 (`ruff format --check .`, `ruff check .`), Prettier 3.10.3 on Markdown and workflow YAML, and Lychee 0.24.2 on README links.
