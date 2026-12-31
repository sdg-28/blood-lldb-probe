# 自我审查记录

## 仍然成立的判断

- Godbolt 方向已有上游工作，不再作为独立项目。
- GDB 方向已有 `stopframe`。
- Bloodier 已经覆盖 `str` 的 CodeLLDB 显示，因此 `str` 不能作为独立卖点。
- 公开查重没有发现独立的 `blood-lldb`、Blood LLDB composite formatter 或 `DW_AT_language=0xb100` workaround。

## 新发现的相关上游 Issue

- [Blood #7629](https://github.com/anomalyco/blood/issues/7629) 已记录 `str` 和带数据 enum 在 GDB 中没有成员。
- [Blood #12712](https://github.com/anomalyco/blood/issues/12712) 已记录 macOS/Linux LLDB 下 `Vec`、tuple 和 slice 的 DWARF 类型错配。
- 未发现 Issue 直接记录 `DW_AT_language=0xb100` 导致 Linux LLDB 丢失全部局部变量。

因此不应新开一个重复的“LLDB formatter”Issue。`0xb100` 根因已经作为补充评论发布在 #12712，项目仓库和复现实验链接已附上。

## 已纠正的判断

- “Linux LLDB 不可行”过早。实验表明失败由未知 `DW_AT_language` 引起，改写副本后变量和 `str` 都能被 LLDB 识别。
- “跨平台自动 patch”不成立。当前 patcher 只支持 ELF64，Mach-O 还涉及签名与调试产物身份问题。
- “100% 空白”不应继续使用。准确说法是尚未发现公开的独立复合类型 formatter 和 language-code 兼容层。

## 不能忽略的竞争与上游风险

- Bloodier 可能继续把 `Vec` 或其他类型加进内置脚本。
- Blood 官方可能修正 DWARF language code，届时 `prepare` 的需求会下降。
- LLDB 版本、CodeLLDB 自带 Python 和系统 lldb-dap 的行为可能不同。

## 当前结论

项目值得继续，但产品应定位为“Blood LLDB 复合类型 formatter 与 Linux DWARF 兼容层”。在 macOS 原始产物验证前，不发布跨平台承诺。
