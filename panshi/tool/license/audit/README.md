# audit — 第三方依赖许可证审计与归档生成

> 模块目录 `panshi/tool/license/audit/`，分发为 `panshi.tool.license.audit`（仅 Python 标准库，仓库根执行）。
>
> 随发行物引入的第三方组件（C++ 的 conan 依赖、Rust 的 cargo 依赖、Go 的
> 模块依赖、Python 的 pip 依赖、Java 的 maven 依赖）需按各自许可证要求附带声明与
> 全文；本工具按语言扫描本机缓存中的依赖，自动刷新仓库根 `THIRD-PARTY-NOTICES.md`
> 的机器区段（组件表格与依赖闭包，人工信息原样保留），并把许可证全文归档到
> `third_party/licenses/<lang>/`。扫描中所有机器无法自动确定的事项（缺许可证
> 文本、版权/主页缺失、许可证类型未标注、源码 import 未声明等）统一写入仓库根
> `THIRD-PARTY-TODO.md` 待办清单，人工处理完成后自动消失（无待办时文件不落盘）。

## 定位与边界

- 数据来源优先取本机缓存（site-packages / conan 缓存 / cargo registry 源码缓存 /
  go 模块缓存 / `~/.m2/repository`）；Go 缺源码时从 pkg.go.dev 补取，Python /
  C++ / Java 缺许可证文本时、Rust 缺缓存时（下载 `.crate` 经 sha256 校验后仍
  无文本）取 SPDX 官方文本（GitHub 来源走代理），其余全程离线；
- 源码 import 交叉核对（python / java）跳过 vendor 引入的第三方源码：目录名为
  `third_party` / `3rdparty` / `vendor` / `vendored` / `external` / `extern`
  或目录内含 `.git`（submodule、整仓 clone）即整枝剪掉（判定见
  [`vendored.py`](../../vendored.py)，与 `header` 同一份约定）—— 上游代码
  import 什么包是上游自己的依赖，不算本仓未声明依赖；
- 输出两类仓库级合规物：`THIRD-PARTY-NOTICES.md`（组件清单，仓库根；仓库里没有该文件时
  按同目录的 `notices-template.md` 生成骨架 —— 该文件随包发行，是骨架的唯一来源，
  六个围栏区段与四列表头齐备；骨架里的项目名 / 版权持有人 / 许可取自生成目标仓库的
  标准项目配置，取不到时退化为中性表述）与 `third_party/licenses/<lang>/`（许可证全文归档），
  随发行产物附带；
- `THIRD-PARTY-NOTICES.md` 的带围栏机器区段（Python 表格、C++ 表格、Rust 直接依赖
  表格与完整依赖闭包、Go 表格、Java 表格）由本工具每次运行自动刷新：
  表格「版权 / 主页」列与闭包
  分组履行注文按组件名/许可证表达式从旧文件继承，升级换版本自动延续，不因刷新
  丢失；围栏外内容（头部说明、表外注记、归档目录与更新流程段等）一律保持人工
  维护，工具绝不触碰（不删改格式、不增减信息）；
- 新增组件若旧文件无版权/主页等人工信息，工具将其入表（该格留空）并在根
  `THIRD-PARTY-TODO.md` 给出待办，人工在 md 表格补录后重跑自动消除——不存在
  「不确定却被静默放行」的模糊地带；
- **每个库只留最新版本**：同一组件库在依赖图里出现多个版本时（cargo 闭包常见），
  声明表、闭包表、待办与 `third_party/licenses/<lang>/` 归档一律只针对版本最高
  的一条（版本比较规则见 [report.py](report.py) 的 `version_key`）；被淘汰版本的
  归档目录在刷新时删除，`third_party/licenses/` 与本文件因此一一对应；
- **归档与声明的一致性审计**：刷新收尾按语言校验归档目录（[archive.py](archive.py)
  的 `check_archives`）——声明为已归档却缺 `<name>-<version>/`、同一语言同一库存在
  多个版本目录、目录版本与声明版本不符，三类都写入根 `THIRD-PARTY-TODO.md` 待办，
  人工确认后清理；机器只自动删除「低于声明版本」的目录，高出版本或来源不明的目录
  不动手（扫描失败的语言本次不校验其归档）。依赖移除或改名后，其归档目录按**声明面**
  自动删除（`prune_undeclared`，名字比较忽略大小写与 `-` / `_` / `.` 差异；声明面为空
  时不动手 —— 声明了但本机没装的库不会被当成残留）。待办文案按成因给动作：归档版本高于声明
  说明本次扫描所用环境比归档时旧，先在发布所用环境重跑（低于声明的目录会被自动清
  理）；库已不在声明里则确认不再随产物分发后删除全部目录；
- Python 运行时依赖（`holidays`、`requests`）与非运行时可选依赖（`[legacy]` / `[full]`）
  均正常声明、审计并归档许可证全文；Java 扫描器按 Maven 布局（`pom.xml` + `base/` /
  `runtime/` / `distributed/` / `benchmark/` / `tests/`）设计，本仓当前没有 Java 源码，
  java 子命令按「无声明依赖」通过；Maven 插件、setuptools 等构建期工具不随产物分发，不归档。

## 调用方式

```text
labs-license-audit <lang>...                    # console script（pip install -e . 后）
python -m panshi.tool.license.audit <lang>...   # 模块入口（安装为 panshi 包后）
```

- `<lang>` 取 `python` / `cpp` / `rust` / `go` / `java`；缺省（不带参数）按
  **python → c++ → rust → go → java** 依次运行全部；
- 退出码：`0` 全部指定语言成功且无待办；`1` 任一语言报缺失 / 存在待人工处理项
  （写入根 `THIRD-PARTY-TODO.md`）或有工具链错误（其余语言继续执行）。

## 各语言扫描器

| 语言（子命令） | 扫描与归档内容 | 数据来源 |
| --- | --- | --- |
| `python` | 解析 `pyproject.toml` 的 `dependencies` / `optional-dependencies`，把各组件 dist-info 的许可证文件复制到 `third_party/licenses/python/<name>-<version>/`（dist-info 无文本时按元数据声明的 SPDX 类型取官方文本补录）；AST 扫描源码 import 交叉核对（防漏声明；`sklearn` → `scikit-learn` 等 import 名经 `packages_distributions` 映射，`build-system.requires` 视为已声明；扫描目录按**目标仓库** pyproject 的 setuptools 包配置推导，无配置时兜底顶层 `__init__.py` 目录），声明侧取 `[project].dependencies` 与 `optional-dependencies`；版权行取许可证正文、主页取元数据 `Project-URL` 自动填入组件表 | 当前解释器 site-packages（依赖需已 `pip install`）；缺文本时访问 SPDX 官方文本（GitHub 走代理） |
| `cpp` | `conan graph info` 解析依赖图（含 `tool_requires` 等闭包节点），导出各组件许可证到 `third_party/licenses/cpp/<name>-<version>/`；缓存缺文本时按配方的 `license` 字段取 SPDX 官方文本，版权行取许可证正文、主页取配方 `homepage` 自动填入组件表 | 本机 conan 缓存（依赖需已解析 / 缓存）；缺文本时访问 SPDX 官方文本（GitHub 走代理） |
| `rust` | 基于 `Cargo.lock` 解析完整依赖闭包（含传递依赖），按许可证分组自动刷新 `THIRD-PARTY-NOTICES.md` 的直接依赖表与闭包机器区段（履行注文按表达式自动生成，只有 copyleft 选项的 OR 组才留待办），并把各 crate 许可证复制到 `third_party/licenses/rust/<crate>-<version>/` | 本地 cargo registry 源码缓存（先 `cargo build` / `cargo fetch` 即有）；本地无缓存时下载 `.crate`（按 `Cargo.lock` sha256 校验），仍无文本则取 SPDX 官方文本 |
| `go` | 读 `go list -mod=readonly -deps -test -json ./...` 的包依赖（主模块各包含测试实际引用的模块），从本机模块缓存取各模块根目录的 `LICENSE` / `LICENCE` / `COPYING` / `UNLICENSE`，按正文识别 SPDX 类型（缓存缺源码或缺文件时改用 pkg.go.dev licenses 页的类型与全文，模块页取不到时退到包页、带版本取不到时退到无版本页）并把全文归档到 `third_party/licenses/go/<模块路径>/`；版权行从正文提取、主页取 pkg.go.dev 模块页自动填入组件表 | Go 工具链 + 本机模块缓存（依赖需已 `go mod download`），缺口时访问 pkg.go.dev；`-mod=readonly` 保证不改写目标项目的 go.mod / go.sum |
| `java` | 解析 `pom.xml` 的 `<dependencies>`（Maven property 已展开），按源码引用证据推定角色（主代码引用 → direct；test/provided scope 或 `tests/`、`benchmark/` 引用 → dev/test；扫描目录按根目录实际含 `.java` 的目录推导，项目内包前缀按源码 `package` 声明推导），从各构件 jar 内提取 LICENSE / COPYING / NOTICE 条目归档到 `third_party/licenses/java/<artifactId>-<version>/`；jar 内无文本时按 POM `<licenses>` 取 SPDX 官方文本，版权行取许可证正文、主页取 POM `<url>` 自动填表；扫描主代码与测试代码 import 提示未声明的第三方引用 | 本机 maven 仓库 `~/.m2/repository`（依赖需已 `mvn dependency:resolve` 落地）；缺文本时访问 SPDX 官方文本（GitHub 走代理） |

各扫描器取到同一库的多条版本记录时，归档前统一收敛为最高版本（`report.latest_index` /
`report.latest_components`），再刷新声明与待办，因此表格行、归档目录与待办条目始终指向同一版本。

## 缺失与待办（THIRD-PARTY-TODO.md）

两类「机器无法自动确定」情形都会让审计退出码为 1：

- **声明文件缺失**：仓库根没有 `THIRD-PARTY-NOTICES.md` 时，先按 `notices-template.md`
  生成骨架并记一条待办，提示人工补充头部说明与各组件表「版权 / 主页」列；骨架的项目名 /
  版权持有人 / 许可按目标仓库的标准项目配置填充（见 `header.project_meta`），缺配置时为
  中性表述，需人工补全头部；
- **许可证文本缺失**：本机缓存取不到该组件的许可证文本（上游不随包分发、或本地
  从未下载），此时不生成该归档。发布前**必须补齐**（可参照既有做法人工补录，
  如 Rust 侧占位子 crate 按 MIT 文本补录），补录到
  `third_party/licenses/<lang>/<name>-<version>/` 后重跑即消失；取回上游全文用
  `python -m panshi.tool.license.audit.fetch <url> <落盘路径>`（GitHub 来源自动加
  `gh-proxy` 前缀，落盘后按响应 `Last-Modified` 对齐文件时间，见下文「全文补录」）；
- **人工信息待补录**：新增组件缺少版权/主页、许可证类型未标注（如 go 侧
  csv `Unknown`）、闭包出现新的许可证表达式组等，同样写入根 `THIRD-PARTY-TODO.md`
  待办清单；人工在 `THIRD-PARTY-NOTICES.md` 表格对应行补录后重跑自动消除。

每次运行收尾时把全部待办写入根 `THIRD-PARTY-TODO.md`（每项可勾选）；无待办时自动
删除该文件（不随版本控制，见根 `.gitignore`）。

## 全文补录（fetch.py）

审计报「许可证文本缺失」时，从上游取回全文的动作由 `fetch.py` 承担，守两条规范：

1. **GitHub 来源走代理**：`github.com` / `raw.githubusercontent.com` 的 URL 自动加
   `https://v4.gh-proxy.org/` 前缀（内地直连不稳，超时 / 404 频发）；非 GitHub 来源
   与已带前缀的 URL 不再叠加；确需直连时用 `--no-proxy`；
2. **文件时间对齐上游**：取响应的 `Last-Modified`，落盘后把文件 mtime 设为该时刻 ——
   归档文件的修改时间因此可追溯到网络资源本身，而不是下载那一刻。`raw.githubusercontent.com`
   不透传 `Last-Modified`，此时退取该文件的 **GitHub 末次提交时间**（`/commits?path=<文件>` 的
   committer 时间）；两者都取不到才留下载时刻并打 `[warn]`。

```text
python -m panshi.tool.license.audit.fetch \
    https://raw.githubusercontent.com/spdx/license-list-data/main/text/MIT.txt \
    third_party/licenses/rust/unsafe-any-ors-1.0.0/LICENSE-MIT
```

URL 与落盘路径成对给出，一次可给多对；退出码 0 表示全部成功，任一失败为 1，已成功
落盘的不回滚（便于断点续补）。

## 更新流程与发布

- 新增 / 升级第三方依赖：更新对应清单文件（`Cargo.toml` / `go.mod` /
  `conanfile.py` / `pyproject.toml` / `pom.xml`）→ 运行对应语言子命令
  （自动刷新 `THIRD-PARTY-NOTICES.md` 机器区段并生成待办清单）→ 处理根
  `THIRD-PARTY-TODO.md` 中的待办（补录许可证全文 / 版权主页 / 确认类型）→ 重跑至
  退出码 0 且无待办 → `THIRD-PARTY-NOTICES.md` 与 `third_party/licenses/` 变更随提交入库；
- 版本发布前按各语言对应小节刷新并清零待办（C++ 见 `BUILDING.md` 2.8、Rust
  见 3.2、Go 见 5.3；总则与运行示例见 6「第三方声明与许可证归档」）；
- 各语言包体按各自打包白名单控制内容，默认不含上述合规物；发行物如需附带请在
  打包清单中显式纳入（`THIRD-PARTY-NOTICES.md` 与 `third_party/licenses/` 随发行产物附带）。

## 目录结构

```
panshi/tool/license/audit/
├── __init__.py        # 包级文档与对外入口 (main)
├── __main__.py        # python -m panshi.tool.license.audit 入口，委托 cli.main
├── cli.py             # 总入口: 语言名分派到 handlers → 刷新 md 机器区段 → 落待办清单
├── report.py          # 扫描结果容器 (Component/Report): 组件记录 + 待办 + 语言成功状态
├── notices.py         # THIRD-PARTY-NOTICES.md 机器区段刷新器 (缺失时生成模板骨架, 人工列继承, 不确定项进待办)
├── archive.py         # third_party/licenses/<lang>/ 版本收敛与一致性校验 (删除淘汰版本, 记待办)
├── notices-template.md # 声明文件骨架 (随包发行; 改骨架即改此文件)
├── todo.py            # 仓库根 THIRD-PARTY-TODO.md 待办清单落盘 (无待办自动删除)
├── fetch.py           # 许可证全文补录下载器 (仅人工补录用, 不参与自动扫描)
└── handlers/          # 各语言扫描实现 (注册表 + 语言实现)
    ├── __init__.py    # 语言名 -> 实现 注册 (顺序即缺省运行顺序)
    ├── python.py      # python: pyproject 声明 + site-packages dist-info + import 核对
    ├── cpp.py         # c++: conan graph info 依赖图
    ├── rust.py        # rust: Cargo.lock 依赖闭包
    ├── go.py          # go: 包依赖 + 模块缓存许可证
    └── java.py        # java: pom.xml 声明 + import 角色推定 + jar 内条目归档
```

每个 handler 暴露统一 `run(root, report=None) -> int`（`root` 为仓库根 `Path`，
`report` 为扫描结果容器；语言扫描成功与否由 cli 记录，失败语言的 md 区段保持
原样不刷新），由 `handlers/__init__.py` 的 `run_language(lang, root, report)`
按语言名分派。

## License

本工具随 panshi 以 **MIT** 协议授权（[LICENSE](../../../../LICENSE)）。
