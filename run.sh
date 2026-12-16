#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
shopt -s nullglob dotglob

inputs=()
for input in data/*.cnf; do
    if [[ -f "$input" ]]; then
        inputs+=("$input")
    fi
done
if (( ${#inputs[@]} == 0 )); then
    printf 'No CNF files found in data/\n' >&2
    exit 1
fi

for solver in kissat pSAT-ATPG; do
    if [[ ! -f "./$solver" || ! -x "./$solver" ]]; then
        printf 'Missing executable: ./%s\n' "$solver" >&2
        exit 1
    fi
done
mkdir -p results/kissat results/pSAT-ATPG

pending_log=''
trap 'if [[ -n "$pending_log" ]]; then rm -f -- "$pending_log"; fi' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
TIMEFORMAT='c Wall time: %3R s'

read_status() {
    awk '$1 == "s" { print $2 }' "$1"
}

run_solver() {
    local log=$1 sat_code=$2 unsat_code=$3
    local status exit_code
    shift 3

    printf 'Running %s -> %s\n' "$1" "$log"
    pending_log=$(mktemp "${log%/*}/.run.XXXXXX")
    {
        printf 'c Command:'
        printf ' %q' "$@"
        printf '\n'
    } > "$pending_log"

    if { time "$@"; } >> "$pending_log" 2>&1; then
        exit_code=0
    else
        exit_code=$?
    fi
    printf 'c Exit code: %d\n' "$exit_code" >> "$pending_log"

    status=$(read_status "$pending_log")
    case "$status:$exit_code" in
        "SATISFIABLE:$sat_code"|"UNSATISFIABLE:$unsat_code") ;;
        *)
            printf 'Invalid solver result for %s\n' "$log" >&2
            tail -n 20 "$pending_log" >&2
            return 1
            ;;
    esac

    mv -f -- "$pending_log" "$log"
    pending_log=''
}

for input in "${inputs[@]}"; do
    name=${input##*/}
    kissat_log="results/kissat/${name%.cnf}.log"
    psat_log="results/pSAT-ATPG/${name%.cnf}.log"

    run_solver "$kissat_log" 10 20 ./kissat "$input"
    run_solver "$psat_log" 0 0 ./pSAT-ATPG --threads=1 "$input"

    kissat_status=$(read_status "$kissat_log")
    psat_status=$(read_status "$psat_log")
    if [[ "$kissat_status" != "$psat_status" ]]; then
        printf '%s disagrees: kissat=%s, pSAT-ATPG=%s\n' \
            "$name" "$kissat_status" "$psat_status" >&2
        exit 1
    fi
    printf '%s: %s (both solvers)\n' "$name" "$kissat_status"
done
