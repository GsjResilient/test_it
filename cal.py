#!/usr/bin/env python3
"""Summarize solver logs and optional macOS time reports in a result directory."""

import argparse
from math import isfinite
from pathlib import Path
import re
from statistics import mean


COUNT_METRICS = ("decisions", "conflicts", "propagations", "restarts")
METRICS = (
    ("par2", "PAR-2 (s)"),
    ("rss", "Peak RSS (MiB)"),
    *((name, name.capitalize()) for name in COUNT_METRICS),
)
STATUS_LABELS = {"SATISFIABLE": "SAT", "UNSATISFIABLE": "UNSAT"}
DEFAULT_TIMEOUT = 5000.0
KISSAT_RSS_BUG_COMMIT = "8af8e56f174b778aef3aa45af9f739b2a5f492c2"
DECIMAL = r"[0-9]+(?:\.[0-9]+)?"
INTEGER = r"[0-9]+(?:,[0-9]{3})*"

STATUS_LINE = re.compile(r"^s\s+(\S+)$")
COUNT_LINE = re.compile(rf"^c ({'|'.join(COUNT_METRICS)}):\s*({INTEGER})(?:\s|$)")
WALL_TIME = re.compile(rf"^c Wall time:\s*({DECIMAL})\s+s$")
KISSAT_RSS = re.compile(rf"^c maximum-resident-set-size:\s*({INTEGER})\s+bytes\b")
BSD_RSS = re.compile(rf"^({INTEGER})\s+maximum resident set size$")
BSD_REAL_TIME = re.compile(rf"^({DECIMAL})\s+real(?:\s|$)")
POSIX_REAL_TIME = re.compile(rf"^real\s+({DECIMAL})$")


def read_result(log: Path, timeout: float):
    values = {}
    status = "N/A"
    wall_time = system_time = None
    system_rss = kissat_rss = None
    darwin_build = affected_commit = False

    # A same-stem .time file can hold /usr/bin/time -l output kept off stdout.
    sources = [log]
    time_report = log.with_suffix(".time")
    if time_report.is_file():
        sources.append(time_report)

    for source in sources:
        with source.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                line = line.strip()
                if not line or line.startswith("v "):
                    continue
                if match := STATUS_LINE.match(line):
                    status = STATUS_LABELS.get(match[1], match[1])
                elif match := COUNT_LINE.match(line):
                    values[match[1]] = int(match[2].replace(",", ""))
                elif match := WALL_TIME.match(line):
                    wall_time = float(match[1])
                elif match := KISSAT_RSS.match(line):
                    kissat_rss = int(match[1].replace(",", ""))
                elif match := BSD_RSS.match(line):
                    system_rss = int(match[1].replace(",", ""))
                elif match := (BSD_REAL_TIME.match(line) or POSIX_REAL_TIME.match(line)):
                    system_time = float(match[1])
                elif line.startswith("c Version "):
                    affected_commit = KISSAT_RSS_BUG_COMMIT in line.split()
                elif line.startswith("c ") and " Darwin " in line:
                    darwin_build = True

    elapsed = wall_time if wall_time is not None else system_time
    if status not in STATUS_LABELS.values():
        values["par2"] = 2 * timeout
    elif elapsed is not None:
        values["par2"] = elapsed if elapsed <= timeout else 2 * timeout
    if system_rss is not None:
        values["rss"] = system_rss / (1 << 20)
    elif kissat_rss is not None:
        if darwin_build and affected_commit:
            # This Kissat build scales byte-valued macOS ru_maxrss as if it were KiB.
            kissat_rss //= 1024
        values["rss"] = kissat_rss / (1 << 20)

    return status, values


def format_value(metric, value):
    if value is None:
        return "N/A"
    if metric in COUNT_METRICS:
        if isinstance(value, int):
            return f"{value:,}"
        return f"{value:,.3f}".rstrip("0").rstrip(".")
    return f"{value:,.3f}"


def print_table(rows):
    widths = [max(map(len, column)) for column in zip(*rows)]
    for index, row in enumerate(rows):
        if index == 1:
            print("-+-".join("-" * width for width in widths))
        cells = [text.ljust(width) if i < 2 else text.rjust(width)
                 for i, (text, width) in enumerate(zip(row, widths))]
        print(" | ".join(cells))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result_dir", type=Path, help="directory containing per-instance .log files")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, metavar="SECONDS",
                        help="wall-clock limit used to score PAR-2 (default: %(default)g seconds)")
    args = parser.parse_args()
    if args.timeout <= 0 or not isfinite(2 * args.timeout):
        parser.error("--timeout must be positive and have a finite PAR-2 penalty")
    logs = sorted(path for path in args.result_dir.glob("*.log") if path.is_file())
    if not logs:
        parser.error(f"no .log files found in {args.result_dir}")

    rows = [["Instance", "Result", *(label for _, label in METRICS)]]
    samples = {metric: [] for metric, _ in METRICS}
    for log in logs:
        try:
            status, values = read_result(log, args.timeout)
        except OSError as error:
            parser.exit(1, f"{error}\n")
        row = [log.stem, status]
        for metric, _ in METRICS:
            value = values.get(metric)
            row.append(format_value(metric, value))
            if value is not None:
                samples[metric].append(value)
        rows.append(row)

    averages = ["Average", "-"]
    for metric, _ in METRICS:
        observed = samples[metric]
        averages.append(format_value(metric, mean(observed) if observed else None))
    rows.append(averages)
    print_table(rows)


if __name__ == "__main__":
    main()
