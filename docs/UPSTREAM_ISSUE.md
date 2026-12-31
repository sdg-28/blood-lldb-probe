# Blood upstream issue draft

## Title

LLDB 18 returns zero local variables for `--dev --symbols` ELF (`DW_AT_language = 0xb100`)

## Environment

- Blood version: `blood 0.0.28`
- OS / Arch: Ubuntu 22.04 LTS (x86_64, WSL2)
- Toolchain: Clang 18, LLDB 18, `llvm-dwarfdump` 18

## Minimal Reproduction

`package.blood`:

```blood
Package {
    name: "blood_lldb_probe"
    version: "0.1.0"
    entry: "blood_lldb_probe.main"
}
```

`main.blood`:

```blood
namespace blood_lldb_probe

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    let short_text = "short"
    let long_text = "this string is longer than the inline representation"
    blood_lldb_breakpoint(short_text, long_text)?
}

fn blood_lldb_breakpoint(short_text: str, long_text: str) needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out(short_text)?
    std.sys.Stdio.write_out(long_text)?
}
```

Commands:

```bash
blood build --dev --symbols -o probe.out
lldb-18 --batch probe.out \
  -o "breakpoint set -r blood_lldb_breakpoint" \
  -o "run" \
  -o "frame variable" \
  -o "quit"
```

## Observed Behavior

- `llvm-dwarfdump-18 --debug-info probe.out` confirms DIEs exist for `short_text`, `long_text`, and the 24-byte `str` type, and every compile unit sets `DW_AT_language = 0xb100` (109 compile units).
- LLDB 18 stops at `blood_lldb_breakpoint` with valid source line info, but reports unknown language (`45312`) and `frame variable` / `SBFrame.GetVariables` return 0 variables. Setting `settings set target.language c` has no effect.

## Controlled Verification

Copying `probe.out` and changing only `DW_AT_language` from `0xb100` to `0x001d` (`DW_LANG_C11`) in the copy's `.debug_info` causes the same LLDB 18 binary to immediately expose both `short_text` and `long_text` with their 24-byte `str` contents.

`DW_AT_language` is the DWARF compile-unit source-language attribute. The
language-code registry is maintained by the DWARF standards project, not by
the ELF file-format specification. See https://dwarfstd.org/languages.html.
