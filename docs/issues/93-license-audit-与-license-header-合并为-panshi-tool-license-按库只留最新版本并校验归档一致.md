# #93 特性[tool]:license_audit 与 license_header 合并为 panshi.tool.license，按库只留最新版本并校验归档一致

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-17T01:13:52+01:00 |
| 关闭 | 2026-11-17T01:21:48+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/93 |

## 正文

## 背景

`panshi/tool` 下的两个许可证工具各自成包: `license_audit`(审计)与 `license_header`(写头)。二者同属「许可证合规」这一件事, 却平铺在两个 `license_` 前缀的蛇形目录里, 包名重复了领域前缀, 工具层的目录语义被拉平——`license` 这个领域在路径上找不到对应的一层。

审计侧的组件表按「同名不同版本各占一行」渲染, 依赖闭包里同名多版本(cargo 闭包常见)会把表格撑成噪声: 同一库的多个版本反复出现, 最新版本的版本号、许可证、checksum 反而被淹没。声明侧只列一行, 归档侧 `third_party/licenses/<lang>/` 却可能同时存在同库多个版本目录, 两边没有任何校验, 漂移无人发现。

## 需求

1. 目录归并: `panshi/tool/license_audit` 与 `panshi/tool/license_header` 合并进 `panshi/tool/license`, 去掉 `license_` 包前缀
   - `panshi/tool/license/audit`(原 `license_audit`)、`panshi/tool/license/header`(原 `license_header`);
   - 模块入口改为 `python -m panshi.tool.license.audit` / `python -m panshi.tool.license.header`, console script 名 `labs-license-audit` / `labs-license-header` 不变;
   - `pyproject.toml` 的入口点与 package-data 同步, 包内相对导入层级随之调整。
2. 审计只保留每个第三方库的最新版本
   - 组件记录按「同语言同名」收敛为一条, 版本取最高(数字段按数值比, 预发布标记低于同号正式版);
   - 表格、闭包、待办、归档目录一律只针对该版本生成; 同一批输入重跑产物一致。
3. 归档与声明版本严格对齐, 且审计过程自校验
   - `third_party/licenses/<lang>/` 同一语言同一库只允许一个版本目录, 且版本必须与声明表(THIRD-PARTY-NOTICES.md 机器区段)一致;
   - 刷新时删除低于声明版本的归档目录; 高出版本与来源不明的目录不擅自删除;
   - 审计收尾新增一致性校验: 声明为已归档却缺 `<name>-<version>/`、同一库存在多个版本目录、目录版本与声明不符, 三类写入根 `THIRD-PARTY-TODO.md` 待办, 退出码 1; 扫描失败的语言本次不校验其归档; go 侧归档以模块路径落盘(无版本段)且每次整体重建, 不参与版本收敛。

## 不在本次范围

- 不改各语言扫描器的数据来源与判定规则(仍全离线、仍取本机缓存);
- 不改 `THIRD-PARTY-NOTICES.md` 的围栏区段名与人工列继承规则;
- 不改 console script 的命令名与参数;
- 不改 `notices-template.md` 的六区段结构;
- 不改 go 归档目录布局(模块路径而非 `<name>-<version>`)。

## 验收

- `python -m panshi.tool.license.audit --help` 与 `labs-license-audit --help` 正常, 旧路径 `panshi.tool.license_audit` 不再存在;
- 同名多版本组件(如 cargo 闭包里同一 crate 的两个版本)在声明表、闭包表、待办里只出现最高版本一行, 归档目录只剩该版本; 本仓实跑 `labs-license-audit rust`: 直接依赖与闭包由 41 行收敛为 39 行(syn 2.0.119 / 3.0.9 合并为 3.0.10), 归档清掉 bumpalo-3.20.3 / cc-1.10.0 / syn-2.0.119 / syn-3.0.9;
- 造出「同库多版本」「目录版本高于声明」「声明已归档却缺目录」三种漂移, 审计分别给出待办且退出码 1, 人工清理后重跑消失;
- `python -m panshi.tool.license.audit.audit_test`、`python -m panshi.tool.license.header.header_test`、`python -m panshi.tool.vendored_test` 全部通过;
- 文档(工具层 README、新增 `license/README.md`、两个子工具 README、handlers README、声明模板与根声明文件)与 `pyproject.toml` 的路径/口径一致, 无陈旧引用; ruff / pyright 无报错。

## 评论（0）
