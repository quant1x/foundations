# vscode_sync — VS Code 工作区配置分层同步

> 模块目录 `panshi/tool/vscode_sync/`，分发为 `panshi.tool.vscode_sync`（**仅 Python 标准库**，
> 不依赖 `panshi.mpr.base`）。
>
> 把「跨平台共享层 + 平台覆盖层」两份配置深合并，生成 VS Code 实际读取的
> `.vscode/`：平台相关的取值得以入库共享，而不必把整个 `.vscode/` 排除出版本控制。

## 背景

VS Code 只从工作区根目录的 `.vscode/` 读取工作区配置，而 `settings.json` 不具备
「按操作系统取值」的语法（官方仅支持按语言分块，如 `"[python]"`）。于是 vcpkg
路径、调试器类型、终端 profile 这类存在平台差异的配置无法共存于同一份
`.vscode/settings.json` —— 常见规避手段是把整个 `.vscode/` 排除出版本控制，代价
是团队失去可共享的开发配置。本工具用「分层目录 + 生成」替代：

```text
.vscode-default/    跨平台共享层（入库）
.vscode-windows/    Windows 覆盖层（入库）
.vscode-macos/      macOS 覆盖层（入库）
.vscode-linux/      Linux 覆盖层（入库）
       ↓ 按当前平台深合并（后者覆盖前者）
.vscode/            产物，VS Code 实际读取此目录（已被 .gitignore 忽略）
```

## 调用方式

```text
python -m panshi.tool.vscode_sync              # 安装为 panshi 包后，按当前平台生成 .vscode/
python -m panshi.tool.vscode_sync --check      # 只校验是否已同步，不写盘
python -m panshi.tool.vscode_sync --os macos   # 强制平台层（跨平台预览 / CI 校验）
python -m panshi.tool.vscode_sync --root DIR   # 对指定工作区根目录执行
labs-vscode-sync                              # console script 等价入口
python -m tools.vscode_sync                   # 源码树（未安装），从仓库根执行
```

| 选项 | 语义 |
| --- | --- |
| `--root DIR` | 工作区根目录；缺省由项目布局推演（见下），全不命中退回当前目录并报缺失 |
| `--os {windows,macos,linux}` | 强制平台层；缺省取当前操作系统，未收录的平台或该平台层缺失时仅应用共享层（均打 `[WARN]`，不会静默少一层） |
| `--check` | 只比对产物与分层源是否一致，不写盘；有差异退出码 1 |

### 根目录定位（`--root` 缺省）

两级判定，由本工具的 `layers.find_upward` 实现（不在工具内引用 `panshi.mpr.base`）：

1. **项目根**：`pyproject.toml` → `LICENSE` → `.git`（首个命中且该目录下确有
   `.vscode-default/`）—— 绝大多数场景即此，故在仓库子目录执行同样有效；
2. **共享层持有者**：以 `.vscode-default/` 自身为标记向上找 —— 覆盖项目根标记缺失
   的工作区（裸目录 / 非 python 仓库），以及分层配置在上层、代码在子项目这类布局；
3. 都没有：退回当前工作目录，由 `[FAIL] 未找到任何配置层` 提示改用 `--root`。

### 依赖边界：为何不复用 `panshi.mpr.base.environment`

工具只依赖标准库（因此**不需要 pandas / loguru 等运行时依赖**）：根目录推演
与 `panshi.mpr.base.environment.find_upward` 语义相同，但只做 JSON 合并的工具不必
绑定到 base 的加载链上。取舍结果是在本工具保留一份 ~10 行的向上查找，
`PROJECT_MARKERS`（`pyproject.toml` → `LICENSE` → `.git`）与 `MAX_UP_LEVELS` 按
`panshi/mpr/base/environment.py` 的同名常量对齐并在源码注释登记——**语义若变，两处须同步**。

退出码：`0` 已同步或无变化；`1` 缺少分层源 / JSON 非法 / `--check` 下存在差异。

## 合并语义

对齐 VS Code 自身的设置合并规则（该规则与具体字段无关，故可直接用于任何分层
JSON 配置）：

- 对象**递归**合并，标量由高层覆盖；
- 数组**整体替换**；
- 例外（省样板）：`tasks.json` 的 `tasks`（按 `label`）与 `launch.json` 的
  `configurations` / `compounds`（按 `name`）先按名字配对再递归合并 —— 平台层只需
  写差异字段，不必重复整条任务或调试配置；新名字追加到末尾；
- 非 JSON 文件由高层整体覆盖同名文件。

幂等：内容未变则不写盘（`[SKIP]`），避免触发 VS Code 的文件监听反复重载。

## 分层源按 JSONC 解析（注释照写）

VS Code 自身的 `settings.json` / `tasks.json` / `launch.json` 按 **JSONC** 读取：
允许 `//` 行注释、`/* */` 块注释与尾逗号。分层源是给人读的入库文本，故本工具同样
按 JSONC 解析（`jsonc.py`） —— 注释照写，不会再因注释解析失败：

```jsonc
{
    // 共享层：构建目录（平台层只需写差异字段）
    "cmake.buildDirectory": "build/debug-dynamic",  // 行尾注释
    /* 块注释
       跨行 */
    "java.diagnostic.filter": [
        "**/base/*.java",
    ],
}
```

- 只处理**字符串字面量之外**的注释：`"http://x"` 这类 URL 不受影响；
- 注释与尾逗号被替换为**等量空白**（保留换行与列位），故报错行列仍指向分层源原文；
  块注释未闭合以 `[FAIL] JSON 解析失败: <path> (块注释未闭合 (缺少 */))` 报出；
- 产物 `.vscode/*.json` 输出**严格 JSON** —— 注释只服务于入库的分层源，生成物
  不带注释（便于 VS Code 直读与 diff 比对）；
- 口径止于 **JSONC，不放宽到 JSON5**：裸键 `{a: 1}`、单引号 `'x'`、`NaN` /
  `Infinity` 等 VS Code 同样不认的写法照旧报错（标准库 `json` 默认接受 `NaN`，
  此处显式拒收）。因此不引第三方 `json5`：那是 JSONC 的超集，会放过这批写法，
  把错误从同步阶段推到编辑器里；本工具保持零第三方依赖（见上「依赖边界」）。

## 目录结构

```text
panshi/tool/vscode_sync/
├── __init__.py     # 包级文档与对外 API (main / sync / 合并原语 / 常量)
├── __main__.py     # python -m panshi.tool.vscode_sync 入口，委托 cli.main
├── cli.py          # 总入口: 参数解析 + 根目录定位 + 平台判定 → layers.sync
├── jsonc.py        # JSONC 读取 (去注释 + 容忍尾逗号, 对齐 VS Code 口径, 非 JSON5)
├── jsonc_test.py   # JSONC 读取单元测试 (python -m panshi.tool.vscode_sync.jsonc_test)
├── layers.py       # 分层合并引擎 (共享层 → 平台层深合并 + 幂等写盘)
└── layers_test.py  # 分层合并引擎单元测试 (python -m panshi.tool.vscode_sync.layers_test)
```

`layers.py` 是**与成品无关**的内核：层目录名由 `default_layer` / `output_layer` /
`prefix` 三个参数给出，`.vscode-default` / `.vscode` / `.vscode-` 只是默认值；换一套
前缀即可服务于别的目标（凡是「共享层 + 覆盖层 → 单产物目录」的布局都适用）。
`named_lists` 同理可由调用方覆盖，故其它成品不必共用 VS Code 的 tasks/launch
配对规则。

## License

本工具随 panshi 以 **MIT** 协议授权（[LICENSE](../../../LICENSE)）。
