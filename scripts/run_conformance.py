#!/usr/bin/env python3
"""Run the debug-info fixture and emit a small machine-readable report."""

import argparse
import json
import os
import pathlib
import subprocess
import sys
import re

from patch_dwarf_lang import patch_elf_dwarf_language


def run(command, cwd, *, max_output=120000):
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    return {
        "command": command,
        "returncode": completed.returncode,
        "stdout": completed.stdout[-max_output:],
        "stderr": completed.stderr[-max_output:],
    }


def summarize_dwarfdump(output):
    needles = ("DW_AT_language", "DW_AT_name", "DW_AT_type", "DW_TAG_variable",
               "DW_TAG_structure_type", "DW_TAG_enumeration_type", "DW_TAG_array_type")
    return "\n".join(line for line in output.splitlines()
                       if any(needle in line for needle in needles))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--blood", required=True)
    parser.add_argument("--lldb", default="lldb")
    parser.add_argument("--dwarfdump", default="llvm-dwarfdump")
    parser.add_argument("--gdb", default=None)
    parser.add_argument("--output", type=pathlib.Path, default=pathlib.Path("conformance-report.json"))
    args = parser.parse_args()
    root = pathlib.Path(__file__).resolve().parents[1] / "conformance"
    binary = root / "conformance.out"
    report = {"fixture": str(root), "steps": []}
    def named(name, result):
        result["name"] = name
        return result
    report["steps"].append(named("blood_check", run([args.blood, "check"], root)))
    report["steps"].append(named("blood_dev_build", run([args.blood, "build", "--dev", "--symbols", "-o", str(binary)], root)))
    if binary.exists():
        dwarfdump = run([args.dwarfdump, "--debug-info", str(binary)], root)
        dwarfdump["stdout"] = summarize_dwarfdump(dwarfdump["stdout"])
        report["steps"].append(named("dwarfdump", dwarfdump))
        lldb_commands = [
            args.lldb, "--batch", str(binary),
            "-o", "breakpoint set --file main.blood --line 20",
            "-o", "run",
            "-o", "frame variable",
            "-o", "quit",
        ]
        report["steps"].append(named("lldb_raw", run(lldb_commands, root)))
        if args.gdb:
            gdb_commands = [
                args.gdb, "-q", "-batch", str(binary),
                "-ex", "break main.blood:20",
                "-ex", "run",
                "-ex", "info locals",
                "-ex", "print tuple_b",
                "-ex", "quit",
            ]
            report["steps"].append(named("gdb_raw", run(gdb_commands, root)))
        is_elf = binary.read_bytes()[:4] == b"\x7fELF"
        if is_elf:
            prepared = root / "conformance.prepared.out"
            patched = patch_elf_dwarf_language(binary, prepared)
            report["prepared_compile_units"] = len(patched)
            prepared_commands = [
                args.lldb, "--batch", str(prepared),
                "-o", "breakpoint set --file main.blood --line 20",
                "-o", "run",
                "-o", "frame variable",
                "-o", "quit",
            ]
            report["steps"].append(named("lldb_prepared", run(prepared_commands, root)))
            lifetime_commands = [
                args.lldb, "--batch", str(prepared),
                "-o", "breakpoint set --file main.blood --line 40",
                "-o", "run",
                "-o", "frame variable",
                "-o", "quit",
            ]
            report["steps"].append(named("lldb_lifetime", run(lifetime_commands, root)))
        release = root / "conformance.release.out"
        release_prepared = root / "conformance.release.prepared.out"
        report["steps"].append(named("blood_release_build", run([args.blood, "build", "--release", "--symbols", "-o", str(release)], root)))
        if release.exists() and release.read_bytes()[:4] == b"\x7fELF":
            patch_elf_dwarf_language(release, release_prepared)
            release_commands = [
                args.lldb, "--batch", str(release_prepared),
                "-o", "breakpoint set --file main.blood --line 20",
                "-o", "run",
                "-o", "frame variable",
                "-o", "quit",
            ]
            report["steps"].append(named("lldb_release_prepared", run(release_commands, root)))
    prepared_step = next((step for step in report["steps"]
                          if "conformance.prepared.out" in " ".join(step.get("command", []))), None)
    report["invariants"] = {
        "raw_language_unknown": bool(re.search(r"DW_AT_language\s*\(0xb100\)", next((s.get("stdout", "") for s in report["steps"] if s.get("name") == "dwarfdump"), ""))),
        "raw_frame_has_no_variables": not bool(re.search(r"\(Vec_|\(tuple\)|\(Shape\)|\(Option_", next((s.get("stdout", "") for s in report["steps"] if s.get("name") == "lldb_raw"), ""))),
        "prepared_frame_has_vec": bool(prepared_step and "(Vec_u64) nums" in prepared_step.get("stdout", "")),
        "prepared_frame_has_tuple": bool(prepared_step and "(tuple) tuple_b" in prepared_step.get("stdout", "")),
        "prepared_frame_has_opaque_enum": bool(prepared_step and "(Shape) shape = {}" in prepared_step.get("stdout", "")),
        "prepared_frame_has_opaque_option": bool(prepared_step and "(Option_u64) maybe = {}" in prepared_step.get("stdout", "")),
        "release_build_passed": any("--release" in step.get("command", []) and step.get("returncode") == 0 for step in report["steps"]),
        "release_frame_has_variables": any("conformance.release.prepared.out" in " ".join(step.get("command", [])) and "(Vec_u64) nums" in step.get("stdout", "") for step in report["steps"]),
        "gdb_frame_has_variables": any(step.get("command", [None])[0] == args.gdb and "words =" in step.get("stdout", "") for step in report["steps"] if args.gdb),
        "gdb_tuple_preserves_f64": any(step.get("command", [None])[0] == args.gdb and "tuple_b = {0 = 1.5, 1 = 2}" in step.get("stdout", "") for step in report["steps"] if args.gdb),
        "lifetime_frame_keeps_text_in_scope": any("main.blood --line 40" in " ".join(step.get("command", [])) and "(str) text" in step.get("stdout", "") for step in report["steps"]),
    }
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(args.output)
    if any(step["returncode"] != 0 for step in report["steps"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
