# blood-lldb-probe

> 当前状态：Linux 对照实验已定位并绕过 Blood 的 DWARF language code 阻塞，等待 macOS `CodeLLDB`/`lldb-dap` 实测。

阶段一技术探针，验证 Blood `v0.0.28` 的 `--dev --symbols` 产物能否被 LLDB Python API 安全读取。

## 验证环境

- 权威环境：Ubuntu 22.04/24.04 x86_64，使用 Linux Blood 和 `lldb`
- 第二环境：GitHub Actions `macos-15`
- Windows 仅用于编辑和版本控制，不作为 Go/No-Go 证据

## Go / No-Go

1. `frame.FindVariable` 能返回 `str`、`Vec<T>`、slice 和 `Option` 的稳定类型名。
2. `SBValue.GetData()` 或 `SBProcess.ReadMemory()` 能读出有效原始字节，并覆盖寄存器值和内联短字符串。
3. 能从目标模块符号中提取稳定的 v0.0.28 指纹，或明确记录无法提取的原因。
4. 变量最后一次使用后仍在 DWARF 作用域中时，读取失败必须返回 `<freed>` 或 `<not available>`，不能输出乱码或抛出异常。
5. 至少一个 Linux 或 macOS 端到端 fixture 通过。

任一核心条件失败，停止实现完整 formatter，先记录 Blood/DWARF 限制。

## 当前查重结论

`onurceri/bloodier` 已通过 MIT 许可的 `src/blood_str.py` 为 Blood `str` 注册 `SBTypeSummary`，覆盖短字符串、堆字符串和释放后安全退化。它没有发现 `Vec<T>`、slice/view、`Option` 或 synthetic children 实现。因此本探针把 `str` 作为兼容基线，把复合类型作为差异化目标。

## 运行

需要在 Linux 环境设置 `BLOOD_BIN` 和 `LLDB_BIN`，然后执行：

```bash
BLOOD_BIN=/path/to/blood LLDB_BIN=lldb ./run_probe.sh
```

当前已在 Ubuntu 22.04 WSL 完成 Linux LLDB 18 实测（发现 `frame variable` 返回空），`.github/workflows/probe.yml` 已配置为 `macos-15` 与 `ubuntu-latest` 双端验证工作流。

项目计划见 [`PROJECT_PLAN.md`](PROJECT_PLAN.md)。`blood_lldb.py` 当前采用 fail-closed 策略，未验证布局不会自动读取复合类型。Linux 原始 ELF 的局部变量无法通过 LLDB 暴露，修正 `DW_AT_language` 的副本可以正常显示变量。

### 调试信息一致性夹具

`conformance/` 夹具覆盖 `str`、`Vec`、tuple、slice、带数据 enum 和 `Option`。在 WSL 或 CI 中运行：

```bash
BLOOD_CC=/usr/bin/clang-18 \
  python3 scripts/run_conformance.py \
    --blood ~/.blood/bin/blood \
    --lldb lldb-18 \
    --dwarfdump llvm-dwarfdump-18 \
    --output conformance-report.json
```

结果摘要见 [`docs/CONFORMANCE_FINDINGS.md`](docs/CONFORMANCE_FINDINGS.md)。当前独立的 `DW_AT_language=0xb100` 报告是 [anomalyco/blood#13589](https://github.com/anomalyco/blood/issues/13589)。

### 准备调试副本

```bash
./blood-lldb prepare ./target/app ./target/app.lldb
```

该命令只修改副本中的 `DW_AT_language`，不会改写原始 Blood 输出。它是当前 LLDB 18 的兼容性 workaround，等待 Blood 上游修正 DWARF language code 后应停用。

Windows 上已下载并校验 Blood `v0.0.28`。`blood check` 通过，`blood build --dev --emit ir` 已成功生成 32 个 LLVM IR shard。生成可执行文件仍需要 Clang 16+ 以及 Windows SDK，因此 Windows 构建不作为 LLDB Go/No-Go 证据。
