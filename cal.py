#!/usr/bin/env python
"""Summarize solver logs and optional system time reports in a result directory."""

from __future__ import division, print_function

import argparse
from fractions import Fraction
from io import open
from math import isinf, isnan
from numbers import Integral
import os
import re
import sys


COUNT_METRICS = ("decisions", "conflicts", "propagations", "restarts")
METRICS = (
    ("par2", "PAR-2 (s)"),
    ("rss", "Peak RSS (MiB)"),
) + tuple((name, name.capitalize()) for name in COUNT_METRICS)
STATUS_LABELS = {"SATISFIABLE": "SAT", "UNSATISFIABLE": "UNSAT"}
DEFAULT_TIMEOUT = 5000.0
KISSAT_RSS_BUG_COMMIT = "8af8e56f174b778aef3aa45af9f739b2a5f492c2"
DECIMAL = r"[0-9]+(?:\.[0-9]+)?"
INTEGER = r"[0-9]+(?:,[0-9]{3})*"


def clock_seconds(value):
    seconds = 0.0
    for part in value.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def kib_to_bytes(value):
    return int(value) * 1024


STATUS_LINE = re.compile(r"^s\s+(\S+)$")
COUNT_LINE = re.compile(r"^c (%s):\s*(%s)(?:\s|$)" % ("|".join(COUNT_METRICS), INTEGER))
MEASUREMENT_LINES = (
    ("wall", re.compile(r"^c Wall time:\s*(%s)\s+s$" % DECIMAL), float),
    ("kissat_rss", re.compile(r"^c maximum-resident-set-size:\s*(%s)\s+bytes\b" % INTEGER), int),
    ("system_rss", re.compile(r"^(%s)\s+maximum resident set size$" % INTEGER), int),
    ("system_rss", re.compile(r"^Maximum resident set size \(kbytes\):\s*(%s)$" % INTEGER), kib_to_bytes),
    ("system_time", re.compile(r"^(%s)\s+real(?:\s|$)" % DECIMAL), float),
    ("system_time", re.compile(r"^real\s+(%s)$" % DECIMAL), float),
    ("system_time", re.compile(r"^Elapsed \(wall clock\) time \(h:mm:ss or m:ss\):\s*"
                               r"((?:[0-9]+:){1,2}%s)$" % DECIMAL), clock_seconds),
)


def read_result(log, timeout):
    values = {}
    measurements = {}
    status = "N/A"
    darwin_build = affected_commit = False

    # A same-stem .time file can hold system timing output kept off stdout.
    sources = [log]
    time_report = os.path.splitext(log)[0] + ".time"
    if os.path.isfile(time_report):
        sources.append(time_report)

    for source in sources:
        with open(source, encoding="utf-8", errors="replace") as stream:
            for line in stream:
                line = line.strip()
                if not line or line.startswith("v "):
                    continue
                match = STATUS_LINE.match(line)
                if match:
                    reported = match.group(1)
                    status = STATUS_LABELS.get(reported, reported)
                    continue
                match = COUNT_LINE.match(line)
                if match:
                    values[match.group(1)] = int(match.group(2).replace(",", ""))
                    continue
                if line.startswith("c Version "):
                    affected_commit = KISSAT_RSS_BUG_COMMIT in line.split()
                elif line.startswith("c ") and " Darwin " in line:
                    darwin_build = True
                else:
                    for field, pattern, convert in MEASUREMENT_LINES:
                        match = pattern.match(line)
                        if match:
                            measurements[field] = convert(match.group(1).replace(",", ""))
                            break

    elapsed = measurements.get("wall", measurements.get("system_time"))
    if status not in STATUS_LABELS.values():
        values["par2"] = 2 * timeout
    elif elapsed is not None:
        values["par2"] = elapsed if elapsed <= timeout else 2 * timeout
    system_rss = measurements.get("system_rss")
    kissat_rss = measurements.get("kissat_rss")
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
        if isinstance(value, Integral):
            return "{:,}".format(value)
        return "{:,.3f}".format(value).rstrip("0").rstrip(".")
    return "{:,.3f}".format(value)


def mean(values):
    average = sum(Fraction(value) for value in values) / len(values)
    return average.numerator if average.denominator == 1 else float(average)


def print_table(rows):
    widths = [max(map(len, column)) for column in zip(*rows)]
    for index, row in enumerate(rows):
        if index == 1:
            print("-+-".join("-" * width for width in widths))
        cells = [text.ljust(width) if i < 2 else text.rjust(width)
                 for i, (text, width) in enumerate(zip(row, widths))]
        line = u" | ".join(cells)
        if sys.version_info[0] == 2:
            line = line.encode(sys.stdout.encoding or "utf-8", "replace")
        print(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result_dir", help="directory containing per-instance .log files")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, metavar="SECONDS",
                        help="wall-clock limit used to score PAR-2 (default: %(default)g seconds)")
    args = parser.parse_args()
    penalty = 2 * args.timeout
    if args.timeout <= 0 or isinf(penalty) or isnan(penalty):
        parser.error("--timeout must be positive and have a finite PAR-2 penalty")
    if not os.path.isdir(args.result_dir):
        parser.error("not a directory: {}".format(args.result_dir))
    try:
        logs = sorted(os.path.join(args.result_dir, name) for name in os.listdir(args.result_dir)
                      if name.endswith(".log"))
    except OSError as error:
        parser.exit(1, "{}\n".format(error))
    logs = [log for log in logs if os.path.isfile(log)]
    if not logs:
        parser.error("no .log files found in {}".format(args.result_dir))

    rows = [["Instance", "Result"] + [label for _, label in METRICS]]
    samples = {metric: [] for metric, _ in METRICS}
    for log in logs:
        try:
            status, values = read_result(log, args.timeout)
        except (IOError, OSError) as error:
            parser.exit(1, "{}\n".format(error))
        name = os.path.splitext(os.path.basename(log))[0]
        if isinstance(name, bytes):
            name = name.decode(sys.getfilesystemencoding() or "utf-8", "replace")
        row = [name, status]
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
