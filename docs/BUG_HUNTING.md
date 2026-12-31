# Blood Bug Hunting 计划

## 查重结论

通用的 Blood 端到端差分验证已经有 [`agnogad/blood-anything`](https://github.com/agnogad/blood-anything)。它可以记录原程序输出、构建 Blood port、diff、fuzz、shrink 和 gate。因此本项目不再重复开发通用 fuzz CLI。

当前更窄、也更有证据价值的空白是 **debug-info conformance**。

## 目标

为每个 Blood 版本生成相同的最小 fixture，比较：

- `llvm-dwarfdump` 中的 DIE、类型名、位置表达式和 `DW_AT_language`
- LLDB `frame variable`、`SBFrame.GetVariables`、`FindVariable`
- GDB `info locals` 和打印结果
- CodeLLDB / `lldb-dap` 的 Variables 请求
- Linux x86_64、Linux arm64、macOS arm64

## 首批回归类别

1. `DW_AT_language` 未注册值导致整个 Compile Unit 的局部变量消失
2. `str` 和带数据 enum 没有成员
3. `Vec<T>` 的 `buf<T>` 类型名碰撞
4. tuple 和 slice 的元素类型错配
5. 变量最后一次使用后的释放和 stale pointer
6. `--dev` 与 `--release` 的局部变量保留差异
7. VM/native 输出或 trap 栈不一致
8. `BLOOD_RT_GUARD=1` 下可读性和安全退化不一致

## 每个 fixture 的证据包

```text
fixture.blood
package.blood
build-command.txt
compiler-version.txt
llvm-dwarfdump.txt
lldb.log
gdb.log
probe.json
sha256sums.txt
```

只有同时具备最小源码、编译命令、工具版本和对照输出，才提交上游 Issue。

## 自动化流程

```text
generate fixture
  -> blood check
  -> blood build --dev --symbols
  -> dwarfdump assertions
  -> lldb/gdb batch probes
  -> normalize JSON
  -> compare expected invariants
  -> shrink fixture if mismatch
  -> search official issues
  -> attach evidence or open a new issue
```

## 不重复已有项目

- `blood-anything` 负责程序行为差分和 Blood port 验证
- `stopframe` 负责 Linux GDB trap 诊断
- `bloodier` 负责 VS Code 内 `str` CodeLLDB 显示
- 本项目负责调试信息跨工具链一致性和可复现回归

## 选 Bug 的门槛

- 至少两个调试器或一个调试器加 `llvm-dwarfdump` 形成矛盾证据
- 能在 20 行以内的 Blood fixture 中复现
- 能明确区分 Blood 生成错误、LLDB 解析错误和 formatter 缺失
- 搜索官方 Issue、PR 和社区目录后没有同一根因
- 不把已知问题换一种措辞重新提交

## 近期执行顺序

1. 将 `0xb100` fixture 固化为回归测试
2. 加入 `str`/enum/Vec/slice/tuple fixture
3. 在 Linux x86_64 和 macOS arm64 workflow 中运行
4. 对每个失败生成单独证据包
5. 优先报告编译器生成的错误，formatter 只作为临时兼容层
