# GitHub 安全设置人工核验交接

> 目的：由本地智能体使用有仓库管理权限的 GitHub CLI / 浏览器会话，核验仓库高级安全配置。
>
> 本任务仅做读取、记录和差异报告。**未经仓库所有者明确批准，不得修改任何 GitHub 设置。**

## 1. 核验范围

请分别检查以下仓库：

- `OrzMC/PluginTemplate`
- `OrzMC/OrzMC`

重点核验：

1. Secret Scanning
2. Push Protection
3. Dependabot Alerts
4. Dependabot Security Updates
5. Code Scanning / CodeQL 默认设置（与仓库现有 CodeQL workflow 区分）
6. 仓库默认分支 Rulesets 与相关绕过配置

## 2. 已由 ChatGPT GitHub 连接器确认的事实

核验时间：2026-11-30（北京时间）。

### 2.1 PluginTemplate Ruleset

仓库：`OrzMC/PluginTemplate`

规则集：[`main`](https://github.com/OrzMC/PluginTemplate/rules/28388372)

- Enforcement：`active`
- 作用范围：`~DEFAULT_BRANCH`
- 禁止删除（`deletion`）
- 禁止非快进更新（`non_fast_forward`）
- 要求通过 PR 合并（`pull_request`）
- 要求以下状态检查通过：
  - `build`
  - `paper-smoke`
  - `folia-smoke`
  - `Analyze Java`
- 所需审批人数：0
- `current_user_can_bypass=never`，未配置 bypass actors
- `strict_required_status_checks_policy=false`：没有要求 PR 分支必须先更新到最新目标分支。

注意：这是 Rulesets API 返回的规则。Branches API 的传统 branch protection 字段显示 `protection.enabled=false`，不能据此认定 Rulesets 未生效；应以 Rulesets 详情为准。

### 2.2 OrzMC 主仓库 Ruleset

仓库：`OrzMC/OrzMC`

规则集：[`ai-gate`](https://github.com/OrzMC/OrzMC/rules/26910337)

- Enforcement：`active`
- 作用范围：`~DEFAULT_BRANCH`
- 必需状态检查：`verify`
- 未在此规则集中配置 PR 审批要求或强制 PR 规则
- 未配置 bypass actors，当前用户不可绕过。

### 2.3 已确认的自动化安全工作流

PluginTemplate 仓库此前已确认：

- CodeQL workflow 已存在，分析 Java/Kotlin，配置 JDK 25；在 main push、PR、定时任务和手动触发时运行。
- Dependabot `gradle` 与 `github-actions` 更新检查已配置为每周运行。
- Dependency Graph 提交工作流/检查已存在。
- 以上只能证明仓库工作流和更新配置存在，不等于 Secret Scanning、Push Protection、Dependabot Alerts 等 GitHub Advanced Security 开关已开启。

### 2.4 当前连接器无法确认的项目

ChatGPT 当前 GitHub 连接器对以下高级安全配置读取受限，之前相关 API 调用遭遇权限拒绝或 endpoint 限制。因此这些项目目前状态均为**未知 / 待本地核验**，不得写成已开启或已关闭：

- Secret Scanning
- Push Protection
- Dependabot Alerts
- Dependabot Security Updates
- Code Scanning default setup

## 3. 本地智能体核验步骤

### 3.1 检查身份和权限

使用本地已授权的 GitHub CLI：

```bash
gh auth status
gh api user --jq '{login: .login}'
```

确认当前身份确实对两个仓库有管理设置的权限。若没有权限，停止并报告，不要尝试绕过权限。

### 3.2 读取仓库安全配置总览

分别执行：

```bash
gh api repos/OrzMC/PluginTemplate --jq '{
  full_name,
  default_branch,
  visibility,
  security_and_analysis
}'

gh api repos/OrzMC/OrzMC --jq '{
  full_name,
  default_branch,
  visibility,
  security_and_analysis
}'
```

重点记录 `security_and_analysis` 中以下字段（若 API 返回）：

- `secret_scanning.status`
- `secret_scanning_push_protection.status`
- `advanced_security.status`

字段缺失、`null` 或 API 报错都不能直接解释为 disabled；结合权限、仓库类型和 GitHub UI 继续判断。

### 3.3 单独读取 Dependabot Alerts / Security Updates

```bash
for repo in OrzMC/PluginTemplate OrzMC/OrzMC; do
  echo "===== $repo: vulnerability alerts ====="
  gh api -i "repos/$repo/vulnerability-alerts" || true

  echo "===== $repo: automated security fixes ====="
  gh api -i "repos/$repo/automated-security-fixes" || true
done
```

按 GitHub REST API 语义记录 HTTP 状态：

- `204`：该功能已启用。
- `404`：通常表示未启用；仍需排除仓库不存在、权限或 API 响应异常。
- `403`：权限不足或策略限制，状态未知，不能记为关闭。
- 其他状态：保留状态码和错误摘要，进一步核对。

不要输出或保存认证 token。

### 3.4 读取 Code Scanning default setup

对两个仓库分别尝试：

```bash
gh api "repos/OrzMC/PluginTemplate/code-scanning/default-setup"
gh api "repos/OrzMC/OrzMC/code-scanning/default-setup"
```

记录是否启用、分析语言、配置模式及 API 返回的状态。若 403 或 endpoint 不可用，转 GitHub 仓库 Settings → Code security and analysis → Code scanning 检查。

注意区分：
- 仓库内的 `.github/workflows/codeql.yml` 自定义 CodeQL workflow；
- GitHub 的 Code Scanning default setup。

两者不是同一个设置，不要因为自定义 workflow 运行成功就推断 default setup 已开启。

### 3.5 在 GitHub UI 交叉确认

分别打开：

- https://github.com/OrzMC/PluginTemplate/settings/security_analysis
- https://github.com/OrzMC/OrzMC/settings/security_analysis

核对页面上的：

- Dependency graph
- Dependabot alerts
- Dependabot security updates
- Secret scanning
- Push protection
- Code scanning

如果页面展示因套餐、仓库可见性或组织策略而不同，记录 UI 的实际说明，不要自行推断可用性。

### 3.6 复核 Rulesets

打开：

- https://github.com/OrzMC/PluginTemplate/rules
- https://github.com/OrzMC/OrzMC/rules

确认规则集仍然 active，目标为默认分支，且规则内容与本交接第 2 节一致。可使用：

```bash
gh api repos/OrzMC/PluginTemplate/rulesets
gh api repos/OrzMC/OrzMC/rulesets
```

对返回的每个规则集继续读取详情：

```bash
gh api repos/OrzMC/PluginTemplate/rulesets/<RULESET_ID>
gh api repos/OrzMC/OrzMC/rulesets/<RULESET_ID>
```

不要创建、编辑或删除 Ruleset。

## 4. 输出格式

请给出一份简短核验报告，按仓库分别列出：

| 安全项 | 状态 | 证据来源 | 备注 |
|---|---|---|---|
| Secret Scanning | Enabled / Disabled / Unknown | API / UI | |
| Push Protection | Enabled / Disabled / Unknown | API / UI | |
| Dependabot Alerts | Enabled / Disabled / Unknown | HTTP 状态 / UI | |
| Dependabot Security Updates | Enabled / Disabled / Unknown | HTTP 状态 / UI | |
| Code Scanning default setup | Enabled / Disabled / Unknown | API / UI | |
| 自定义 CodeQL workflow | Present / Missing / Unknown | 文件与运行记录 | |
| Default branch Ruleset | Active / Inactive / Unknown | Rulesets API / UI | |

最后单列：

1. 与本交接中已知配置不一致的地方；
2. 需要仓库所有者决定是否调整的项目；
3. 因权限或套餐限制无法确认的项目；
4. 核验时间、当前 GitHub 登录身份。

**本轮只核验，不执行开关变更、不修改仓库权限、不调整 Rulesets、不创建密钥、不输出 token。** 将报告交回用户确认后，再决定是否实施配置变更。
