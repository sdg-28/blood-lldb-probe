# Conformance findings for Blood 0.0.28

The first fixture was run on Ubuntu 22.04 x86_64 with Blood 0.0.28, clang-18 and LLDB 18.

## Reproduced

- 109 compile units contain `DW_AT_language = 0xb100`.
- The unmodified ELF stops at the Blood source line, but LLDB 18 returns no frame variables and reports an unknown language.
- GDB on the same unmodified ELF lists the local variables and prints `tuple_b = {0 = 1.5, 1 = 2}`. This makes the `0xb100` failure an LLDB language/type-system compatibility problem rather than a complete DWARF location failure.
- A copy with only `0xb100` changed to `DW_LANG_C11 (0x001d)` exposes the local variables to the same LLDB.
- `Vec_u64` and `Vec_Point` both display the inner pointer as `str *`, matching official issue [#12712](https://github.com/anomalyco/blood/issues/12712).
- Both tuples display their fields as unsigned integers, including the `f64` field, matching the tuple follow-up in [#12712](https://github.com/anomalyco/blood/issues/12712).
- `Shape` and `Option_u64` have opaque `{}` members, matching [#7629](https://github.com/anomalyco/blood/issues/7629).
- A variable whose last use precedes the breakpoint remains in the DWARF scope and is readable at the later breakpoint. This is a baseline for a future freed-object probe, not yet a new bug report.

## Reporting decision

The type collision and opaque-member observations are existing issues, so no duplicate report was opened. The `0xb100` failure is a separate earlier-stage failure affecting all local-variable enumeration on Linux LLDB 18. It was reported as [#13589](https://github.com/anomalyco/blood/issues/13589), with the fixture and byte-level control experiment linked from this repository.

## Scope of the next probe

The next fixture should test variables after their last use and run the same assertions on macOS LLDB. Any candidate report must remain distinct from #12712, #7629 and the generic behavior-difference coverage in [blood-anything](https://github.com/agnogad/blood-anything).
