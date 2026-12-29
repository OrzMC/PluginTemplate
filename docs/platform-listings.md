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
| 版本 changelog | 来源是仓库 [`CHANGELOG.md`](../CHANGELOG.md) 的对应版本小节：发版时 `scripts/release_notes.py` 提取后交给两个发布器（Hangar 版本 `changelog`、Minotaur 版本 `changelog`），并作为 GitHub Release 正文；缺小节即发版失败。已发布版本可用 `scripts/sync_version_changelog.py --version <x.y.z> --apply` 回填（Hangar 无版本编辑 API，脚本会打印待粘贴文本） |
| 图标 | `assets/branding/icon.png`（512 × 512，透明 PNG，源自 Bootstrap Icons v1.0.0（MIT）；维护规则见 [`assets/branding/README.md`](../assets/branding/README.md)）；平台侧由网页上传，`platform_audit.py` 校验图标是否存在 |
| 只能网页改 | Hangar：名称、一句话简介、分类、关键词、链接、图标；Modrinth：名称、slug、图标、画廊、审核状态 |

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
| 2026-11-30 | `python3 scripts/platform_audit.py` | 首次执行：Hangar 名称/分类/许可/简介/链接与本文不一致（项目创建时的占位文案）；Modrinth 项目审核中，公开 API 不可读 |
| 2026-11-30 | 维护者手工修正 Hangar 网页字段后复跑审计 | 名称、分类 `dev_tools`、许可证 MIT、一句话简介、关键词、源码/Issue、`PAPER` 26.3、版本渠道 `Release` **全部对齐**；仅主页仍为默认占位（47 字符），改由发版同步写入 |
| 2026-11-30 | 维护者上传图标后核对 | **Hangar** 图标已生效：`https://hangarcdn.papermc.io/avatars/project/7932.webp`（256×256，内容为 `icon.png` 的方块汇聚徽标，已人工比对）。**Modrinth** 项目仍在审核（公开 API 404），图标待审核完成后核对 |
| 2026-11-30 | `v1.0.0` 发版内容核对 | GitHub Release 已用 `CHANGELOG.md` 的 1.0.0 小节重写正文（`gh release edit --notes-file`）。Hangar 版本说明无法通过 API 写入（版本写入路由 405），需在网页版本编辑里粘贴；Modrinth 项目审核中，`GET/PATCH /v2/version/{id}` 均 404（带 token 亦然），审核通过后再回填。后续发版由 `release.yml` 自动带上版本说明 |
| 2026-11-30 | 图标入库（子仓库 PR #77，`6004afe`） | `assets/branding/icon.png`（1254 × 1254，单一高分辨率资产，已剥离 `caBX` 内容凭证）；README 顶部展示。**Hangar 图标已生效**；Modrinth 图标仍需在审核通过后复核（两平台无图标 API） |
| 2026-11-30 | `gh workflow run marketplace-pages.yml -f apply=true` | **Modrinth**：`description` + `body` 同步成功（HTTP 200）；**Hangar**：`PATCH /pages/editmain` 返回 **401**（当时误判为缺少 `edit_page`，实际是鉴权方式错误，见下一行） |
| 2026-11-30 | 对照 `OrzMC/RealTime` 的 `scripts/hangar-page.sh` 后修正鉴权并重跑 | **Hangar 主页同步成功**（891 字符）：先 `POST /api/v1/authenticate?apiKey=…` 换 JWT，再用 `Authorization: Bearer <jwt>` 调 `PATCH /pages/editmain/PluginTemplate`。同一轮 Modrinth 为 `unchanged`（内容已一致）。复跑 `python3 scripts/platform_audit.py` → **aligned（exit 0）**：图标、`SUPPORTS_FOLIA`、主页、版本渠道全部通过；Modrinth 仍显示 `unavailable`（审核中） |

## 同步机制（发版时自动 + 手动工作流）

`scripts/sync_platform_pages.py` 以**本文件**为准同步两个"长文本"字段：

| 平台 | 字段 | API | 需要的凭据 scope |
|---|---|---|---|
| Hangar | 项目主页（Main Page） | 先 `POST /api/v1/authenticate?apiKey=…` 换 JWT，再 `PATCH /api/v1/pages/editmain/{slug}`（`Authorization: Bearer <jwt>`） | `HANGAR_API_TOKEN` 需 **`edit_page`** |
| Modrinth | `description`（一句话简介）+ `body`（长描述） | `PATCH /v2/project/{id}` | `MODRINTH_TOKEN` 需 **`WRITE_PROJECT`** |

- 触发方式一：`release.yml` 在 tag 发布时执行 `--apply`，随后执行只读复核；同步或复核失败会使发布工作流失败（fail-closed）。
- 触发方式二：手工工作流 **Marketplace pages**（`gh workflow run marketplace-pages.yml`，默认 dry-run；`-f apply=true` 才写入）。
- 本地等价命令：`python3 scripts/sync_platform_pages.py`（dry-run）/ `--apply`（写入）。
- 幂等：内容一致时不做任何写操作；Modrinth 项目在审核中（匿名读 404）时，`--apply` 仍会尝试写入，dry-run 只报 `unavailable`。
- **Hangar 鉴权要点**：API key 不能直接当 bearer 用（带错头连公开路由都会 401），必须先 `POST /api/v1/authenticate?apiKey=<key>` 换取短期 JWT，再用 `Authorization: Bearer <jwt>` 调用页面接口（与 `OrzMC/RealTime` 的 `scripts/hangar-page.sh` 一致）。

> 其余字段（名称/分类/关键词/许可/链接/slug 等）只能网页改，由维护者维护；`scripts/platform_audit.py` 负责证明"现在是什么"。


## v1.0.1 状态复核（2026-11-30）

- GitHub Release `v1.0.1` 已发布；发布工作流从 `CHANGELOG.md` 提取版本说明，并在发布时同步、复核项目概览页。
- Hangar 图标已确认生效；Modrinth 项目此前处于审核状态，公开页面和图标仍需在审核通过后复核。
- 历史图标的元数据清理不代表来源改变；该图标已在仓库中被新的授权素材替代。平台图标实际状态需单独核验。

## 图标更新（2026-12-30）

- 仓库图标替换为 2020 年发布的 Bootstrap Icons v1.0.0 `file-earmark-code-fill`，保持上游矢量几何不变，按常规渲染导出透明 PNG。保留原始 SVG 和 MIT 许可，详情见 [品牌资产说明](../assets/branding/README.md)。
- 新 PNG 为 512 × 512、7,116 字节，供维护者核对及网页上传。Hangar / Modrinth 的图标更新、审核和项目级 AI 披露状态均未被本次仓库修改改变。
