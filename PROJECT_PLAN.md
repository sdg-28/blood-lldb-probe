# blood-lldb 项目计划

## 目标

提供独立于编辑器的 Blood LLDB Python 扩展，优先覆盖复合值展开和释放后安全退化。项目不修改 Blood 编译器源码，也不复制 VS Code 插件的调试启动逻辑。

## 分阶段交付

### 阶段一：探针

- 固定 Blood `v0.0.28`
- Linux x86_64 作为失败对照环境
- `macos-15` 作为当前唯一继续验证的平台
- 验证 `str`、`Vec<T>`、slice、`Option` 的类型名、字节读取和生命周期边界
- 记录 DWARF 缺失信息，不以猜测偏移作为通过条件

### 阶段二：调试副本准备与只读 formatter

- `blood-lldb prepare INPUT OUTPUT` 只复制 ELF 并修正 `DW_AT_language`
- 纯 Python 标准库与 LLDB `lldb` 模块
- 版本指纹和显式 Layout Profile
- `str` 兼容 Bloodier 的安全行为
- `Vec<T>` / slice 的实验性 Synthetic Children
- 不匹配布局时返回清晰状态，不解引用未知地址

### 阶段三：编辑器接入

- CodeLLDB `initCommands`
- `lldb-dap` 配置样例
- CLI `lldb` 回归测试
- 不把任何单一编辑器插件作为运行时依赖

## 已验证的新前置

Ubuntu WSL 对照实验已证明 `DW_AT_language=0xb100` 是 LLDB 变量不可见的决定性原因。原始 Blood ELF 中变量不可见，修正副本中变量数量为 2，并能显示两个 `str` 文本。

## 放弃条件

- 无法稳定取得变量地址或原始字节
- `SBFrame.FindVariable` 在目标平台无法暴露 Blood 局部变量
- 释放后读取无法可靠返回错误
- v0.0.28 需要未验证的隐式偏移
- 连续三个 Blood 小版本无法由 profile 探针定位变化

## 当前状态

项目骨架已建立。`str` 读取层参考 Bloodier 的 MIT 实现并保持独立。Linux 已通过 language-code 对照实验，macOS 仍需 CI 实测。

## 可执行入口

- 本机探针：`run_probe.sh`
- LLVM IR 指纹：`python scripts/extract_ir_fingerprint.py <ir-dir>`
- CodeLLDB 配置：`examples/launch.json`
- CLI LLDB 配置：`examples/lldbinit`
- Bug hunting 计划：`docs/BUG_HUNTING.md`
