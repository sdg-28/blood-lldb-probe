#!/usr/bin/env python3
"""Create a reviewable fingerprint from Blood LLVM IR runtime symbols."""

import hashlib
import pathlib
import re
import sys


SYMBOL = re.compile(r"@(?:blood\$)?std\.rt\.([A-Za-z0-9_]+)")


def main(directory):
    symbols = set()
    for path in pathlib.Path(directory).glob("*.ll"):
        symbols.update(SYMBOL.findall(path.read_text(encoding="utf-8", errors="ignore")))
    canonical = "\n".join(sorted(symbols)).encode()
    print("symbols=" + str(len(symbols)))
    print("sha256=" + hashlib.sha256(canonical).hexdigest())
    for name in sorted(symbols):
        print(name)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: extract_ir_fingerprint.py IR_DIRECTORY")
    main(sys.argv[1])
