#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf 'Usage: %s [both|kissat|pSAT-ATPG]\n' "${0##*/}"
    printf '%s\n' 'Default: run both solvers and compare their results.'
}

if (( $# > 1 )); then
    usage >&2
    exit 2
fi
mode=${1-both}
case "$mode" in
    both) solvers=(kissat pSAT-ATPG) ;;
    kissat|pSAT-ATPG) solvers=("$mode") ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

script_path=${BASH_SOURCE[0]}
if [[ -L "$script_path" ]]; then
    printf 'Run the original script inside experiment: %s\n' "$script_path" >&2
    exit 1
fi
CDPATH= cd -P -- "$(dirname -- "$script_path")"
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

result_dirs=(results)
for solver in "${solvers[@]}"; do
    if [[ ! -f "./$solver" || ! -x "./$solver" ]]; then
        printf 'Missing executable: ./%s\n' "$solver" >&2
        exit 1
    fi
    result_dirs+=("results/$solver")
done

check_result_dirs() {
    local dir
    for dir in "${result_dirs[@]}"; do
        if [[ -L "$dir" || ( -e "$dir" && ! -d "$dir" ) ]]; then
            printf 'Expected a local results directory: %s\n' "$dir" >&2
            return 1
        fi
    done
}

check_result_dirs
mkdir -p -- "${result_dirs[@]}"

trap 'exit 130' INT
trap 'exit 143' TERM
TIMEFORMAT='c Wall time: %3R s'

read_status() {
    awk '$1 == "s" { print $2 }' "$1"
}

check_log_target() {
    local log=$1
    check_result_dirs
    if [[ -L "$log" || ( -e "$log" && ! -f "$log" ) ]]; then
        printf 'Expected a local regular log file: %s\n' "$log" >&2
        return 1
    fi
    if [[ -f "$log" && -z "$(find "$log" -type f -links 1 -print)" ]]; then
        printf 'Expected a log file without hard links: %s\n' "$log" >&2
        return 1
    fi
}

run_solver() {
    local log=$1 sat_code=$2 unsat_code=$3
    local status exit_code
    shift 3

    check_log_target "$log"
    printf 'Running %s -> %s\n' "$1" "$log"
    {
        printf 'c Command:'
        printf ' %q' "$@"
        printf '\n'

        if { time "$@"; } 2>&1; then
            exit_code=0
        else
            exit_code=$?
        fi
        printf 'c Exit code: %d\n' "$exit_code"
    } > "$log"

    check_log_target "$log"
    status=$(read_status "$log")
    case "$status:$exit_code" in
        "SATISFIABLE:$sat_code"|"UNSATISFIABLE:$unsat_code") ;;
        *)
            printf 'Invalid solver result for %s\n' "$log" >&2
            tail -n 20 "$log" >&2
            return 1
            ;;
    esac
}

for input in "${inputs[@]}"; do
    name=${input##*/}
    stem=${name%.cnf}
    for solver in "${solvers[@]}"; do
        log="results/$solver/$stem.log"
        case "$solver" in
            kissat) run_solver "$log" 10 20 ./kissat "$input" ;;
            pSAT-ATPG) run_solver "$log" 0 0 ./pSAT-ATPG --threads=1 "$input" ;;
        esac
    done

    if [[ "$mode" != both ]]; then
        status=$(read_status "results/$mode/$stem.log")
        printf '%s: %s (%s)\n' "$name" "$status" "$mode"
        continue
    fi

    kissat_status=$(read_status "results/kissat/$stem.log")
    psat_status=$(read_status "results/pSAT-ATPG/$stem.log")
    if [[ "$kissat_status" != "$psat_status" ]]; then
        printf '%s disagrees: kissat=%s, pSAT-ATPG=%s\n' \
            "$name" "$kissat_status" "$psat_status" >&2
        exit 1
    fi
    printf '%s: %s (both solvers)\n' "$name" "$kissat_status"
done
