# blood-lldb 详细设计

## 重新定义的产品边界

项目提供两个相互独立的能力：

1. **LLDB formatter**
   - 纯 Python 标准库和 LLDB `lldb` 模块
   - `str`、`Vec<T>`、slice/view、基础 `Option` 的 summary 和 synthetic children
   - 不依赖某一个 VS Code 插件

2. **Linux DWARF compatibility prepare**
   - 只对用户明确指定的 ELF 副本操作
   - 将 Blood 的 `DW_AT_language=0xb100` 改成已被 LLDB 识别的 `DW_LANG_C11=0x001d`
   - 保留原始二进制，不覆盖输入
   - 任何签名、校验和、构建产物身份变化都必须显式告知用户

`prepare` 是当前 Linux LLDB 的 workaround，不是 Blood 编译器的替代实现。Blood 上游修复后应默认停用。

## 空白性结论

已发现的公开项目覆盖边界如下：

| 项目 | 已有能力 | 本项目仍可做的部分 |
| --- | --- | --- |
| `onurceri/bloodier` | CodeLLDB、`str` summary、释放后 `<not available>` | 独立脚本、复合类型、CLI/lldb-dap 复用、Linux language workaround |
| `dass-blood/stopframe` | Linux GDB、局部值解码、trap 诊断 | LLDB、CodeLLDB、macOS、synthetic children |
| Blood 官方仓库 | 编译器和 DWARF 生成 | 外部兼容层与调试器插件 |

因此当前不是“Blood `str` formatter 空白”，而是“独立的 Blood LLDB 复合类型与 language-code 兼容层尚未发现公开实现”。项目宣传必须使用这个更窄的表述。

## 版本与布局策略

- 每个 Blood 版本使用显式 `LayoutProfile`
- profile 必须绑定运行时符号指纹
- 未匹配 profile 时不解引用未知地址
- v0.0.28 先只启用 `str` 的已验证 24 字节布局
- `Vec`、slice 和 `Option` 先用探针确认，再进入 formatter

## `prepare` 安全约束

- 只接受 ELF64 little-endian
- 输出路径必须不同于输入路径
- 只修改 `.debug_info` 内的 `DW_AT_language` 字段
- 修改前后保存输入 SHA-256、输出 SHA-256 和修改数量
- 不处理 Mach-O 和 Windows PE/PDB
- 不自动集成到 `blood build`，不覆盖用户产物

## 阶段门禁

### A. 兼容层

- 原始 ELF：LLDB 变量不可见
- 修正 ELF：`GetVariables` 暴露变量
- `str` formatter 能显示短字符串、堆字符串和释放后错误

### B. 复合类型

- `Vec<T>` 能读 data/len/cap
- slice 能读 data/len
- `Option<T>` 只能在判别值布局得到验证后实现

### C. 平台

- Ubuntu x86_64 使用 `prepare` 后通过
- macOS `macos-15` 原始产物先测，不自动 patch
- CodeLLDB 和 `lldb-dap` 各跑一次 Variables 面板验证

## 主要风险

| 风险 | 处理 |
| --- | --- |
| Blood 上游改成注册语言码 | 运行时检测 `0xb100`，自动跳过 prepare |
| macOS 代码签名被 patch 破坏 | 不对 Mach-O 做二进制 patch |
| `str` 释放后内存不可读 | 捕获 `SBError`，返回 `<freed>` |
| 布局小版本变化 | 指纹 profile，不匹配就拒绝读取 |
| Bloodier 扩展继续增加类型支持 | 保持独立 CLI、lldb-dap 和复合类型优势 |

## 交付顺序

1. Linux `prepare` 稳定化和副本安全测试
2. `str` formatter 版本 profile
3. `Vec`/slice 探针与 synthetic children
4. macOS 原始产物验证
5. CodeLLDB/lldb-dap 配置
6. 向 Blood 提交语言码 Issue，等待上游决定长期修复方式
