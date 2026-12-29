"""Compare scheduled departures on one GTFS service-day clock."""

import argparse
import re
from bisect import bisect_left


def seconds(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]:[0-5][0-9]", value):
        raise ValueError("expected H:MM:SS or HH:MM:SS (hours 0–99)")
    hour, minute, second = map(int, value.split(":"))
    return hour * 3600 + minute * 60 + second


def clock(total: int) -> str:
    hour, rest = divmod(total, 3600)
    return f"{hour:02}:{rest // 60:02}:{rest % 60:02}"


def compare(
    arrival: str, departures: list[str], walk: int, minimum: int = 0
) -> list[str]:
    if min(walk, minimum) < 0:
        raise ValueError("allowances must be non-negative seconds")
    start = seconds(arrival)
    ready = start + max(walk, minimum)
    times = sorted({seconds(t) for t in departures})
    first = bisect_left(times, start)
    if first == len(times):
        return ["No departure listed at or after arrival"]

    target = times[first]
    lines = [f"{clock(target)}: margin {target - ready:+d} s"]
    # A fallback must be both reachable and strictly later than the target.
    backup = bisect_left(times, ready, lo=first + 1)
    if backup < len(times):
        lines.append(
            f"Alternative {clock(times[backup])}: wait {times[backup] - start} s from arrival"
        )
    else:
        lines.append("No later feasible departure listed")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arrival")
    parser.add_argument("departures", nargs="+")
    parser.add_argument(
        "--walk", type=int, required=True, help="walking time in seconds"
    )
    parser.add_argument(
        "--minimum", type=int, default=0, help="transfer minimum in seconds"
    )
    args = parser.parse_args()
    try:
        print(
            *compare(args.arrival, args.departures, args.walk, args.minimum), sep="\n"
        )
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
