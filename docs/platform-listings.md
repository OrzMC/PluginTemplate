# Platform listings (Hangar / Modrinth)

> 状态：生效中｜最后更新：2026-11-30
>
> 本文保存 **Hangar** 与 **Modrinth** 项目页的权威元数据与文案。改文案先改这里，再同步到平台页面，
> 避免两个平台各写一版、与仓库实际身份漂移。校验：`python3 scripts/platform_audit.py`（只读）。
> 发布流程见 [`release.md`](release.md)。

## 两个平台的元数据（应保持一致）

| 项 | 值 |
|---|---|
| 名称 | `PluginTemplate` |
| 一句话简介 | Reusable Paper and Folia plugin template with region-safe schedulers, typed config and tag-only releases. |
| Hangar 分类 | `dev_tools` |
| Hangar 关键词 | `template, paper, folia, gradle, java` |
| Modrinth 分类 | `library, utility` |
| 许可证 | MIT |
| 源码 | <https://github.com/OrzMC/PluginTemplate> |
| 问题追踪 | <https://github.com/OrzMC/PluginTemplate/issues> |
| 文档 | <https://github.com/OrzMC/PluginTemplate/blob/main/README.md> |
| 服务端 | Paper 26.3 / Folia 26.3（`folia-supported: true`，同 JAR 双端验收通过） |
| 发布渠道 | Hangar `Release`；标签只接受稳定语义版本 `vX.Y.Z` |
| 平台版本 | `PAPER` 26.3；Modrinth loaders `paper` + `folia`，game version `26.3` |
| 只能网页改 | Hangar：名称、一句话简介、分类、关键词、链接；Modrinth：名称、slug、图标、画廊、审核状态 |

Hangar 的项目信息没有可用 API（`PATCH/PUT /api/v1/projects/{slug}` 均为 405），Modrinth 的项目字段需要
`WRITE_PROJECT` 且一句话简介字段名是 `description`（`summary` 会被静默忽略）。

## 长描述（项目主页）

```markdown
Reusable, Agent-friendly Paper/Folia plugin template.

- Java 25, Gradle Kotlin DSL, `plugin-core` (platform-independent) + `plugin-paper` (adapter)
- Region-safe scheduler layer: Global / Region / Entity / Async, module-owned cancellation,
  async config reload with sender-context replies
- Typed immutable configuration with schema migration and transactional reload
- Paper Lifecycle API + Brigadier commands; no Folia-unsafe scheduler usage
- JUnit 5 + MockBukkit tests, EULA-gated disposable Paper and Folia smoke on every CI run
- CodeQL static analysis, dependency graph submission, weekly Dependabot updates
- Tag-driven releases (`vX.Y.Z`) that publish the same JAR to GitHub Releases, Hangar and Modrinth

Verified on Paper 26.3 and Folia 26.3 with the identical release artifact (SHA-256 match).
Template upgrades for generated projects are PR-only and never merge automatically.
```

## 核对记录

| 日期 | 命令 | 结果 |
|---|---|---|
| 2026-11-30 | `python3 scripts/platform_audit.py` | 首次执行：Hangar 名称/分类/许可/简介/链接与本文不一致（项目创建时的占位文案），见审计输出；Modrinth 项目仍在审核，公开 API 不可读 |

> 平台侧字段改动由维护者在网页完成；本文件只记录"应该是什么"，`scripts/platform_audit.py` 负责证明"现在是什么"。
