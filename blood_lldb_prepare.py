#!/usr/bin/env python3
"""Prepare a Blood ELF debug copy for upstream LLDB."""

import argparse
import hashlib
import pathlib
import shutil

from scripts.patch_dwarf_lang import patch_elf_dwarf_language


def main():
    parser = argparse.ArgumentParser(prog="blood-lldb prepare")
    parser.add_argument("input", type=pathlib.Path)
    parser.add_argument("output", type=pathlib.Path)
    args = parser.parse_args()

    if args.input.resolve() == args.output.resolve():
        raise SystemExit("refusing to overwrite input ELF in place; specify a separate output path")

    offsets = patch_elf_dwarf_language(args.input, args.output)
    if not offsets:
        raise SystemExit("no Blood DW_AT_language=0xb100 attributes found")

    shutil.copymode(args.input, args.output)
    def sha256(path):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    print(f"prepared {args.output} ({len(offsets)} compile units)")
    print(f"input_sha256={sha256(args.input)}")
    print(f"output_sha256={sha256(args.output)}")


if __name__ == "__main__":
    main()
