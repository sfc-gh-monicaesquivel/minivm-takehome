#!/bin/sh
# Run ./evaluate against every mutant script in tests/mutants/ and report.
#
#   sh scripts/mutants.sh [NAME ...]     # all scripts, or just the named ones
#
# - A mutant (a broken optimizer) PASSES this check if ./evaluate catches it.
# - A control (docstring starts with "CONTROL", a correct rewrite) and the
#   identity optimizer PASS if ./evaluate does not flag them.
# - The identity run must also reach the "original errors -> skip" path.
# Exits 0 if every check passed, 1 otherwise. Extra ./evaluate arguments can be
# given in EVAL_ARGS (e.g. EVAL_ARGS="--seeds 5").
root=$(cd "$(dirname "$0")/.." && pwd)
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
pass=0
fail=0

ok()  { pass=$((pass + 1)); printf 'PASS  %-24s %-8s %s\n' "$1" "$2" "$3"; }
bad() { fail=$((fail + 1)); printf 'FAIL  %-24s %-8s %s\n' "$1" "$2" "$3"; }

# --- identity: must not be flagged, and must exercise the skip path ----------
if [ $# -eq 0 ]; then
  printf '#!/bin/sh\ncat "$1"\n' > "$dir/identity"
  chmod +x "$dir/identity"
  if "$root/evaluate" "$dir/identity" ${EVAL_ARGS:-} >/dev/null 2>"$dir/identity.log"; then
    summary=$(grep '^checked' "$dir/identity.log")
    skipped=$(printf '%s' "$summary" | sed -n 's/.*skipped \([0-9]*\).*/\1/p')
    if [ "${skipped:-0}" -gt 0 ]; then
      ok identity control "not flagged; $summary"
    else
      bad identity control "skip path never exercised; $summary"
    fi
  else
    bad identity control "FALSE POSITIVE: $(grep -m1 '^DEFECT' "$dir/identity.log")"
  fi
fi

# --- one line per mutant script ----------------------------------------------
if [ $# -gt 0 ]; then
  scripts=$(for n in "$@"; do printf '%s ' "$root/tests/mutants/$n.py"; done)
else
  scripts=$(ls "$root"/tests/mutants/[!_]*.py)
fi

for script in $scripts; do
  name=$(basename "$script" .py)
  if [ ! -f "$script" ]; then bad "$name" "?" "no such script"; continue; fi
  kind=mutant
  head -1 "$script" | grep -q '^"""CONTROL' && kind=control

  # wrap the script as an optimizer: OPTIMIZER program.mini schema.json
  printf '#!/bin/sh\nexec python3 "%s" "$@"\n' "$script" > "$dir/$name"
  chmod +x "$dir/$name"

  start=$(date +%s)
  "$root/evaluate" "$dir/$name" ${EVAL_ARGS:-} >/dev/null 2>"$dir/$name.log"
  status=$?
  secs=$(( $(date +%s) - start ))
  first=$(grep -m1 '^DEFECT' "$dir/$name.log" | cut -c8-110)

  if [ "$kind" = control ]; then
    if [ $status -eq 0 ]; then ok "$name" control "not flagged (${secs}s)"
    else bad "$name" control "FALSE POSITIVE (${secs}s): $first"; fi
  else
    if [ $status -ne 0 ]; then ok "$name" mutant "caught (${secs}s): $first"
    else bad "$name" mutant "SURVIVED (${secs}s)"; fi
  fi
done

echo
echo "$pass passed, $fail failed"
[ $fail -eq 0 ]
