# Changelog

本文件是**发版时面向用户**的版本说明来源：`release.yml` 会在打 tag 时取出对应版本小节，
同时写入 GitHub Release notes、Hangar 版本 changelog 和 Modrinth 版本 changelog。
缺少对应小节会让发版**直接失败**（fail-closed），避免发出"没有说明"的版本。

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)；版本号遵循语义化版本。
写的时候以"用户拿到这一版需要知道什么"为准：新增/变更/修复/**升级须知**（需要用户手动做什么）。

## [Unreleased]

## [1.0.2] - 2026-11-30

安全修复版：把 7 个受安全公告影响的传递依赖钉到已修复版本。

### 安全

- **7 个依赖升到修复版本**：`guava 33.7.2-jre`、`log4j-api 2.26.1`、`plexus-utils 3.6.1`、
  `commons-lang3 3.18.0`（`paper-api` / `mockbukkit` 传递依赖），以及 `httpclient5 5.6.3`、
  `httpcore5 5.4.3`、`httpcore5-h2 5.4.3`（Hangar 发布插件的构建类路径）。
  覆盖范围、缘由与移除条件见 [`docs/security.md`](docs/security.md) 的「Dependency security overrides」。
- 仓库自身的 `ci.yml` 补上 `permissions: contents: read`，修复 CodeQL 的
  `actions/missing-workflow-permissions` 告警，构建与校验步骤所需的权限不变。
- 文档新增 [`docs/security.md`](docs/security.md) 的「Secret scanning tiers」：
  validity checks 与 generic patterns 属付费产品 GitHub Secret Protection，本模板**只用免费能力**，
  因此明确不启用，也不再按“仅需在设置里打开”的做法尝试。

### 升级须知

- 上述依赖**不随插件 JAR 分发**：`paper-api` 的传递依赖由服务端在运行时提供，HTTP 客户端只存在于
  发布插件的构建类路径。升级后**无需**改动服务器或插件运行配置。
- 若你曾在本模板生成的项目里手工锁定过这些依赖的版本，请确认不低于上表版本，否则本地构建仍可能
  解析到受影响版本。
- 从旧模板升级的项目，本次会更新 `build.gradle.kts` / `plugin-paper/build.gradle.kts` / `.github/workflows/ci.yml`；
  这是模板托管路径，三向合并时若你自己改过同几处需按冲突提示处理。

## [1.0.1] - 2026-11-30

发版流程补全：现在每次发版都会把"这一版改了什么"和"项目是什么"同时推到三个平台。

### 新增

- **发版自动带版本说明**：`CHANGELOG.md` 的版本小节由 `scripts/release_notes.py` 提取，写入 GitHub Release 正文、
  Hangar 版本 changelog 与 Modrinth 版本 changelog；小节缺失或为空时**发版直接失败**，不会再出现"没有说明的版本"。
- **发版时刷新并校验项目概览页**：Hangar 主页与 Modrinth 项目描述/正文在打 tag 时从
  `docs/platform-listings.md` 同步，写完立刻复读两平台；仍与文档不一致即视为发版失败（此前是 `continue-on-error`）。

### 修复

- 从本模板生成的项目自带冒烟脚本会把模板命令 `template` 写死，导致新项目自身 smoke 超时；现在读取项目的实际命令
  （`project-info.json`）。
- 只设置 `JAVA_HOME` 时 `scripts/inspect-jar.sh` 找不到 `jar`；现在优先使用 `$JAVA_HOME/bin/jar`。
- `tests/test_init_project.py` 的升级一致性用例以本仓库当 source，开发者有未提交改动时该用例必红；改为复制
  `git ls-files` 到临时 Git 仓库，测试不再依赖工作区状态。
- README 的构建段补上 Python 测试命令，`AGENTS.md` 的构建命令补 `--no-daemon`，与文档保持一致。

### 升级须知

- 无配置或数据变更，直接用新 JAR 替换旧 JAR 即可（Paper 26.3 / Folia 26.3 通用）。
- 用本模板生成过的项目，可用模板升级规划（只读）查看 `scripts/`、`tests/` 与文档的差异，按报告决定是否合入。

## [1.0.0] - 2026-11-30

首个正式版本：同一份 JAR 支持 Paper 26.3 与 Folia 26.3，并打通三平台发版。

### 新增

- **Paper 26.3 + Folia 26.3 双平台支持**：`folia-supported: true` 是在同一 JAR 双端运行验收通过后才声明的，
  调度器统一抽象为 Global / Region / Entity / Async 四类，任务归属到模块作用域并在关闭时回收。
- **项目初始化器** `scripts/init_project.py`：从本模板生成独立插件项目（改名、改包、改命令、改权限前缀），
  默认干跑，`--apply` 才写盘，并把模板来源（版本 + 提交）写入 `project-info.json`。
- **模板升级规划器**（只读）：列出受管文件的三方差异，绝不自动改写项目；自动合并仍然**关闭**。
- **三平台发版**：tag 触发构建 → 校验 → Hangar + Modrinth + GitHub Release，三处使用同一 JAR 与同一 SHA-256。

### 变更

- 构建基线为 Java 25 + Gradle Kotlin DSL；`plugin-core` 不依赖 Bukkit/Paper，平台集成集中在 `plugin-paper`。
- 发版说明改为从本文件提取（不再使用 GitHub 自动生成的 commit 列表），项目概览页仍由
  `docs/platform-listings.md` 在发版时同步到 Hangar / Modrinth。

### 修复

- 生成的项目里自带冒烟脚本会把模板命令 `template` 写死，导致新项目自身 smoke 超时；现在改为读取项目的
  实际命令（`project-info.json`）。
- 只设置 `JAVA_HOME` 时 `scripts/inspect-jar.sh` 找不到 `jar`；现在优先使用 `$JAVA_HOME/bin/jar`。

### 升级须知

- 从 `0.0.1` 升级：无需改动配置，直接替换 JAR。
- 若你从本模板生成过项目，请拉取本版本的模板升级规划（只读），按报告决定是否合入；不会被自动改写。

## [0.0.1] - 2026-11-30

验收版（pre-release 性质的第一个 tag）：验证 tag → 三平台发布链路，包含 Folia 支持声明与市场页面/图标同步。

[Unreleased]: https://github.com/OrzMC/PluginTemplate/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/OrzMC/PluginTemplate/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/OrzMC/PluginTemplate/compare/v0.0.1...v1.0.0
[0.0.1]: https://github.com/OrzMC/PluginTemplate/releases/tag/v0.0.1
