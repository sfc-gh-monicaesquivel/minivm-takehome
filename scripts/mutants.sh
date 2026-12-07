#!/bin/sh
# Check that ./evaluate catches every broken optimizer in tests/mutants/.
# Exits non-zero if any mutant survives or if the identity optimizer is flagged.
root=$(cd "$(dirname "$0")/.." && pwd)
dir=$(mktemp -d)
names=$(python3 -c "import sys; sys.path.insert(0, '$root/tests/mutants'); import mutate; print(' '.join(mutate.MUTANTS))")
status=0

printf '#!/bin/sh\ncat "$1"\n' > "$dir/identity"
chmod +x "$dir/identity"
if "$root/evaluate" "$dir/identity" ${EVAL_ARGS:-} >/dev/null 2>"$dir/identity.log"; then
  printf '%-22s %s\n' identity "ok (no defects, as expected)"
else
  printf '%-22s %s\n' identity "FALSE POSITIVE"; tail -3 "$dir/identity.log"; status=1
fi

for m in $names; do
  printf '#!/bin/sh\nexec python3 "%s/tests/mutants/mutate.py" %s "$@"\n' "$root" "$m" > "$dir/$m"
  chmod +x "$dir/$m"
  start=$(date +%s)
  if "$root/evaluate" "$dir/$m" ${EVAL_ARGS:-} >/dev/null 2>"$dir/$m.log"; then
    printf '%-22s %s\n' "$m" "SURVIVED"; status=1
  else
    printf '%-22s caught in %ss: %s\n' "$m" "$(( $(date +%s) - start ))" \
      "$(grep -m1 '^DEFECT' "$dir/$m.log" | cut -c1-110)"
  fi
done
rm -rf "$dir"
exit $status
