# M3 acceptance — fresh clone, generated project, dual-platform smoke, agent handoff

**状态**：已完成（2026-11-30）。本文是 `M3 — v1.0.0 quality and release` 前四项的证据记录；
**发版与指针同步（第 5–8 项）尚未执行**，见文末「剩余项」。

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

## 6. M3 未完成项（不在此文档声称通过）

- [ ] 版本标签 `v1.0.0` 把同一 JAR 发布到 GitHub Releases / Hangar / Modrinth（含 SHA-256 一致性核对）。
- [ ] 父仓库 `tools/PluginTemplate` 指针更新到验收提交。
- [ ] `README` / `docs/roadmap.md` / `docs/release.md` / 本文 / `HANDOFF` 的最终一致性复核。

复现方式：删除 `~/orzmc-m3-acceptance` 后按 §1–§4 的命令顺序重跑（§3 需要联网下载 Paper/Folia 服务端）。
