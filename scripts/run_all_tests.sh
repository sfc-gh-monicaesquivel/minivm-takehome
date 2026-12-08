#!/bin/sh
# Run every check in one go and print a summary:
#   1. unit tests          python3 -m unittest discover tests
#   2. benchmark           python3 scripts/bench.py          (all programs, example data)
#   3. evaluator           ./evaluate ./optimize             (all programs, ~4,400 runs)
#   4. mutant suite        sh scripts/mutants.sh             (every broken optimizer caught)
# Exits 0 only if all four pass. Takes about 6-8 minutes; most of it is step 4.
#   sh scripts/run_all_tests.sh            # everything
#   QUICK=1 sh scripts/run_all_tests.sh    # skip the mutant suite (about 1-2 minutes)
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root" || exit 1
log=$(mktemp -d)
status=0
result() {  # result NAME EXIT DETAIL
  if [ "$2" -eq 0 ]; then printf 'PASS  %-12s %s\n' "$1" "$3"; else printf 'FAIL  %-12s %s\n' "$1" "$3"; status=1; fi
}

echo "== 1/4 unit tests"
python3 -m unittest discover tests > "$log/unit.txt" 2>&1; s=$?
tail -3 "$log/unit.txt"
result "unit tests" $s "$(grep -E '^Ran ' "$log/unit.txt")"

echo "== 2/4 benchmark (scripts/bench.py)"
python3 scripts/bench.py > "$log/bench.txt" 2>&1; s=$?
cat "$log/bench.txt"
result "benchmark" $s "$(tail -1 "$log/bench.txt" | cut -c1-90)"

echo "== 3/4 evaluator (./evaluate ./optimize)"
./evaluate ./optimize > "$log/eval.txt" 2>&1; s=$?
grep -E '^(checked|tiers run|DEFECT)' "$log/eval.txt"
result "evaluator" $s "$(grep '^checked' "$log/eval.txt" | cut -c1-90)"

if [ -z "$QUICK" ]; then
  echo "== 4/4 mutant suite (scripts/mutants.sh)"
  sh scripts/mutants.sh > "$log/mutants.txt" 2>&1; s=$?
  grep -E '^FAIL|passed' "$log/mutants.txt"
  result "mutants" $s "$(tail -1 "$log/mutants.txt")"
else
  echo "== 4/4 mutant suite skipped (QUICK=1)"
fi

echo
[ $status -eq 0 ] && echo "ALL CHECKS PASSED" || echo "SOME CHECKS FAILED (logs: $log)"
[ $status -eq 0 ] && rm -rf "$log"
exit $status
