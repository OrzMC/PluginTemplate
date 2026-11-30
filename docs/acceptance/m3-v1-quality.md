# M3 acceptance — fresh clone, generated project, dual-platform smoke, agent handoff

**状态**：已完成（2026-11-30）。本文前四节记录 v1.0.0 的 M3 质量验收基线；第 6 节记录 v1.0.0 正式发布，第 7 节补充 v1.0.1 发布与父仓库子模块指针同步结果。文中的历史测试数据和 SHA-256 均保留为当时的验收证据。

- 模板基线：`OrzMC/PluginTemplate` `main` = `36a5261`
- 环境：macOS 27.2.1 / arm64 ｜ Temurin **25.0.5.1+2**（`JAVA_HOME` 指向该 JDK）
- 全部操作在仓库外的临时目录进行（`~/orzmc-m3-acceptance/`，可整体删除），未触碰任何生产服务器

## 1. 全新 clone → 初始化

```bash
git clone --depth 1 https://github.com/OrzMC/PluginTemplate.git fresh   # HEAD 36a5261
python3 fresh/scripts/init_project.py --source fresh --output ./demo-plugin \
  --project-name "OrzMC Demo Plugin" --plugin-name "OrzMCDemo" \
  --package-name "io.example.demo" --command-name "demo" --version 0.1.0 \
  --description "M3 acceptance: generated from the template" --author "OrzMC" --apply
```

结果：package 目录 5 处搬移（`cn/orzmc/template` → `io/example/demo`），`project-info.json` 写入
`project_slug=orzmc-demo-plugin`、`plugin_name=OrzMCDemo`、`command_name=demo`，
provenance `template_version=1.0.0`、`source_commit=36a5261…`、`project_id` 与 `initialized_at`（UTC）。

## 2. 构建与测试

```bash
./gradlew --no-daemon clean check build     # BUILD SUCCESSFUL
bash scripts/inspect-jar.sh                 # JAR structure is valid
```

| 项 | 结果 |
|---|---|
| JUnit | **33 tests, 0 skipped, 0 failures** |
| 产物 | `plugin-paper/build/libs/OrzMCDemo-0.1.0-SNAPSHOT.jar`，35,846 B，SHA-256 `d72deab6…` |
| JAR 结构 | `plugin.yml` + `io/example/demo/paper/TemplatePlugin.class` + `io/example/demo/core/lifecycle/ModuleManager.class`；未打包 `org/bukkit/`、`io/papermc/paper/` |
| 描述符 | `name: OrzMCDemo`、`version: '0.1.0-SNAPSHOT'`、`main: io.example.demo.paper.TemplatePlugin`、`api-version: '26.3'`、`folia-supported: true` |
| 身份残留 | 类文件中 `cn/orzmc/template` 命中 **0**；字节码/描述符无模板身份 |

类名 `TemplatePlugin` 保持不变是**设计决定**（`docs/initializer.md`：入口类与注册器是实现类型名，不是部署身份）。

## 3. Paper 26.3 与 Folia 26.3 隔离冒烟（同一 JAR）

```bash
MINECRAFT_EULA_ACCEPTED=true python3 scripts/smoke-paper.py --plugin-jar <JAR> --harness-jar <HARNESS> --work-dir /tmp/m3-paper
MINECRAFT_EULA_ACCEPTED=true python3 scripts/smoke-folia.py --plugin-jar <JAR> --harness-jar <HARNESS> --work-dir /tmp/m3-folia
```

| 平台 | 构建 | 结果 | checks |
|---|---|---|---|
| Paper 26.3 | build **263**（STABLE，`949a1b05…`） | `passed`，exit 0 | plugin_enabled, root_command, config_reload, paper_help_probe_returned, clean_shutdown |
| Folia 26.3 | build **30**（STABLE，`a49e498c…`） | `passed`，exit 0 | 同上 + **folia_scheduler_harness** |

两个报告的 `root_command` 均为生成项目的 `demo`（而非模板的 `template`）。

## 4. Agent 交接测试（干净 agent，无对话上下文）

用 `claude -p`（无会话、无历史）在全新 clone 中执行：只给「按仓库文档构建 + 测试，并说明你读了什么、
跑了什么、结果如何、下一步做什么，禁止 push」。

| 项 | 观察 |
|---|---|
| 自行定位的文档 | `README.md`、`AGENTS.md`、`docs/{architecture, roadmap, v1.0.0-release-plan, template-upgrades, real-server-acceptance}.md`、`.github/workflows/ci.yml` |
| 自行执行的命令 | `./gradlew --no-daemon clean check build`、`bash scripts/inspect-jar.sh`、`python3 scripts/validate_template_manifest.py`、`python3 -m unittest discover -s tests -p 'test_*.py'` |
| 结果 | 构建成功；JUnit 33 项全过；Python **119** 项全过；manifest 与 JAR 检查通过 |
| 自行判断的下一步 | 完成 M3 验收（初始化/构建、Agent 交接、Paper+Folia、CodeQL）后配置真实市场 ID/密钥并发布 v1.0.0 —— 与 `docs/v1.0.0-release-plan.md` 一致 |

**结论**：交接可通过，仓库文档足以让陌生 agent 独立完成构建/测试并判断下一步。

## 5. 本次验收发现的缺陷

| 编号 | 缺陷 | 影响 | 处置 |
|---|---|---|---|
| **D10** | `scripts/smoke-paper.py` 写死模板根命令 `template` | 生成项目（命令来自 `--command-name`）自带 smoke 超时，服务端回 `Unknown or incomplete command` | 改为从 `project-info.json` 解析 `command_name`/`project_title`，模板仓回退默认值；补 5 条单测（PR #82） |
| D11 | README 的 Build 段没有 Python 测试命令 | 交接 agent 只能从 CI/其他文档推断 | README 增补 `python3 -m unittest discover -s tests -p 'test_*.py'` |
| D12 | `scripts/inspect-jar.sh` 依赖 `PATH` 上的 `jar` | 只按 README 设置 `JAVA_HOME` 时首次运行失败 | 脚本优先用 `$JAVA_HOME/bin/jar`，缺失时回退 `PATH` 并给出明确报错 |
| D13 | `AGENTS.md` 的构建命令缺 `--no-daemon`，与 README 不一致 | 轻微：本地门禁可能残留 daemon | 与 README 对齐 |
| D14 | `tests/test_init_project.py` 的升级一致性用例直接用本仓库当 source | 开发中有未提交改动时该用例必红，看起来像 `124 tests` 里偶发失败；干扰本地门禁 | 改为把 `git ls-files` 的跟踪文件复制到临时 Git 仓库再做 source，测试不再依赖开发者工作区状态 |

## 6. v1.0.0 发版（已完成）

- Tag：`v1.0.0` → `cdb237c`（`main` 的 squash 提交）。
- 发布运行：[`release.yml` run 46386858433](https://github.com/OrzMC/PluginTemplate/actions/runs/46386858433)，全部步骤 success
  （解析版本 → 构建与校验 → 上传构建产物 → 校验 marketplace 配置 → Hangar + Modrinth → GitHub Release → 页面同步）。

| 目的地 | 结果 | 证据 |
|---|---|---|
| GitHub Release | `v1.0.0`，资产 `OrzMCPluginTemplate-1.0.0.jar` **35,998 B** | 资产 digest `sha256:8160d4f8…f9103c`，另附 `.jar.sha256` |
| Hangar | `Successfully published OrzMC/PluginTemplate version 1.0.0`，渠道 `Release`，平台 PAPER 26.3 | 版本文件 35,998 B，`sha256=8160d4f8…f9103c`（与 GitHub 一致） |
| Modrinth | `Successfully uploaded version 1.0.0 to khS9imv8 as version ID YtOsCTk5` | 项目仍在审核，公开页待审核通过后可见；版本上传已受理 |

- 同一份 JAR 贯通三处：`Publish Hangar and Modrinth` 单步内执行 `:plugin-paper:publishPluginPublicationToHangar` 与
  `:plugin-paper:modrinth`，两者用的是同一 `plugin-paper:jar`；构建前面已核对一次 SHA-256。
- 可复现性：不发布的手工构建（run 46384937774）产出的 `OrzMCPluginTemplate-1.0.0.jar` SHA-256 也是 `8160d4f8…`，
  与正式发版一致。
- 页面同步：`hangar PluginTemplate: unchanged — main page already matches (891 chars)`、`modrinth khS9imv8: unchanged`；
  复跑 `python3 scripts/platform_audit.py` → **aligned**。
- 发布后 `v1.0.0` 成为模板基线；`template-manifest.json` 的 `template.version` 保持 `1.0.0`。

复现方式：删除 `~/orzmc-m3-acceptance` 后按 §1–§4 的命令顺序重跑（§3 需要联网下载 Paper/Folia 服务端）。


## 7. v1.0.1 后续发布与父仓库指针同步（已完成）

- 当前模板主分支：`67d3aaa102dcc711e89a7a3d9bad5bcc27d789bc`（2026-11-30）。
- 正式版本：[v1.0.1](https://github.com/OrzMC/PluginTemplate/releases/tag/v1.0.1)，发布于 2026-11-30。
- GitHub Release 资产：`OrzMCPluginTemplate-1.0.1.jar`，35,998 B；SHA-256：`832ba07761f0e4cf246ce748f8b0dc1bff9dd8230f6fe5c075f92a0a86e083f8`。
- v1.0.1 变更说明来自 `CHANGELOG.md`，包括版本说明自动提取、Hangar/Modrinth 项目概览页同步及写后校验，以及生成项目 smoke 命令、JAR 检查脚本和测试稳定性修复。
- 最新主分支提交的 CI 检查：build、Paper smoke、Folia smoke、CodeQL Java、Gradle dependency submission、Dependency Graph submission 均通过。
- 父仓库 `OrzMC/OrzMC` 的 `tools/PluginTemplate` 子模块指针已核对为同一提交 `67d3aaa102dcc711e89a7a3d9bad5bcc27d789bc`。

**结论**：v1.0.1 发布和父仓库子模块指针同步均已完成；原先“尚未执行”的表述已由本节更新。
