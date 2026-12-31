#!/usr/bin/env bash
set -euo pipefail

: "${BLOOD_BIN:?Set BLOOD_BIN to the Blood binary (e.g. ~/.blood/bin/blood)}"
: "${LLDB_BIN:=lldb}"
: "${DWARFDUMP_BIN:=}"
: "${BREAKPOINT_REGEX:=blood_lldb_breakpoint}"

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fixture_dir="$root/fixtures"
out="$fixture_dir/probe.out"

if [[ -z "$DWARFDUMP_BIN" ]]; then
  DWARFDUMP_BIN="$(command -v llvm-dwarfdump-18 || command -v llvm-dwarfdump || command -v dwarfdump || true)"
fi

cd "$fixture_dir"
"$BLOOD_BIN" --version
"$BLOOD_BIN" check
"$BLOOD_BIN" build --dev --symbols -o "$out"

if [[ -n "$DWARFDUMP_BIN" ]]; then
  echo "=== DWARF Language & Local Variable DIEs ==="
  "$DWARFDUMP_BIN" --debug-info "$out" \
    | grep -E "DW_AT_language|DW_TAG_subprogram|DW_TAG_formal_parameter|DW_TAG_variable|DW_AT_name|DW_AT_location|DW_AT_low_pc" \
    | head -n 80 || true
else
  echo "=== DWARF dump skipped (llvm-dwarfdump / dwarfdump not found) ==="
fi

echo "=== LLDB Batch Probe (BLOOD_RT_GUARD=1) ==="
BLOOD_RT_GUARD=1 "$LLDB_BIN" --batch "$out" \
  -o "command script import $root/probe_lldb.py" \
  -o "breakpoint set -r $BREAKPOINT_REGEX" \
  -o "run" \
  -o "frame info" \
  -o "frame variable" \
  -o "script probe_lldb.inspect(lldb.frame, ('short_text', 'long_text'))" \
  -o "quit"
