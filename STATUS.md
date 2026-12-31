# 执行状态

更新时间：2026-12-31

## 已执行

- 下载并校验 Blood `v0.0.28` Windows x86_64 archive（`blood check` 与 `blood build --dev --emit ir` 通过，提取 389 个运行时符号，指纹 `473d4146a89b3bb345299d46ad700931a69bf28221c619ecbc1215661bf44963`）
- 在 Ubuntu 22.04 WSL 中安装 Clang 18、LLDB 18 与 Blood `v0.0.28`，成功通过 `blood build --dev --symbols` 生成带 DWARF 的 ELF
- 确认 ELF 的 DWARF 中包含 `short_text`、`long_text` 与 24 字节 `str` 类型，LLDB 18 可定位函数与源码行
- 修复探针脚本（`probe_lldb.py` 改为自动枚举全帧变量并输出语言码/PC/符号指纹；`run_probe.sh` 修正路径、断点与 `llvm-dwarfdump` 诊断；`.github/workflows/probe.yml` 升级为 `macos-15` + `ubuntu-latest` 双端实测工作流；新增 `tests/test_probe_lldb.py` 单元测试）

## 当前阻塞与待验证项

- **Ubuntu 原始 ELF**：LLDB 18 将 Blood `DW_AT_language=0xb100` 标记为未知语言，原始 ELF 的 `frame variable` 与 `SBFrame.FindVariable` 均未返回局部变量。
- **macOS `macos-15` 待实测**：推送更新后的 `.github/workflows/probe.yml` 后，分别以 `0.0.28` 和 `0.0.26` 触发 `workflow_dispatch`，验证 Apple LLDB 下 `SBFrame.GetVariables` / `FindVariable` 是否可用。
- **Windows 非权威环境**：本机缺少 Clang 16+ 与 Windows SDK，且 Blood `windows-x64` 为实验性支持，不作为阶段一 Go/No-Go 依据。

## 最新复测

- `probe_lldb.py` 的变量枚举、语言值和运行时符号指纹输出已修复
- Python `unittest`：2 个测试通过
- Ubuntu WSL + Clang 18 + LLDB 18：构建通过，探针运行通过
- DWARF `DW_AT_language`：`0xb100`，LLDB 报告为未知语言
- `variable_count`：`0`
- `SBFrame.FindVariable("short_text")`：无效
- runtime symbol count：`255`
- runtime fingerprint：`2ad19111cc28383727b6b4dc20dfc64d362fc4fdcb1dbb0c66f3bc206caf57b8`

这次复测确认阻塞不是探针变量名错误，而是 LLDB 对 Blood 自定义 DWARF 语言的变量暴露问题。

## 对照实验结论

- `patch_dwarf_lang.py` 只在 ELF 副本中将 109 个编译单元的 `DW_AT_language` 从 `0xb100` 改为 `0x001d`
- 同一个 Ubuntu LLDB 18 立即显示两个变量
- `short_text` 和 `long_text` 均为 24 字节 `str`
- `blood_lldb.py` formatter 显示出准确文本
- `blood-lldb prepare` 已封装该副本修正流程

这证明 `0xb100` 是 Linux LLDB 变量不可见的决定性原因。原始 Blood ELF 仍保持不变，修正命令是调试兼容性 workaround。

## 方向自审结论

项目不再宣称 `str` formatter 空白，也不再宣称自动跨平台 patch。Bloodier 已覆盖 `str`，当前差异化定位是独立的复合类型 formatter、CLI/lldb-dap 复用，以及 Linux ELF 的显式 DWARF language workaround。公开查重暂未发现同类独立项目，但该判断仍应随 Bloodier、Blood 官方和 GitHub 上游更新复核。

已核对官方相关 Issue。#7629 覆盖 `str`/带数据 enum 无成员，#12712 覆盖 `Vec`/tuple/slice 的 DWARF 类型错配。没有发现 `DW_AT_language=0xb100` 的直接报告，已将根因作为补充评论发布到 [#12712](https://github.com/anomalyco/blood/issues/12712)。

## 决策门禁

- 若 `macos-15` 可稳定暴露局部变量并读出原始字节，项目收窄并进入阶段二（macOS + CodeLLDB / `lldb-dap` 复合类型 formatter）；
- 若 `macos-15` 也能在原始 ELF 上暴露局部变量，项目可进入阶段二并把 `prepare` 作为 Linux workaround；若 macOS 也失败，则保留 `prepare` 和上游 issue 草稿后停止 formatter 扩展。
