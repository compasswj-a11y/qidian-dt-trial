# 奇点内贸获客工作台【免费版】（WorkBuddy MCP + Skill）

> **用自然语言管内贸 ToC / ToB 获客**：登记您的产品与主营业务，本地只读查询线索、今日待办、黑名单风控、话术草稿与单文件 HTML 获客工作台。

### 版本对比

| | 【免费版】（本仓库） | 【专业版·收费】 |
|---|---|---|
| 6 个内贸技能 + 获客工作台 | ✅ | ✅ |
| 内置演示库完整体验 | ✅ | ✅ |
| 接入您自己的真实内贸数据库 | ❌ | ✅（需授权码 `license.key`） |
| 获取方式 | 本页 Releases 免费下载 | 加微信 `alaskathunder` 购买授权（`license.key`） |

### 为什么先试这套？
- **本地运行，数据不出电脑**：MCP 直接以 SQLite 只读模式读您本机数据库，不上传原始客户名单。
- **物理只读，绝不代发**：只帮您查、筛、排待办、改话术、画仪表盘，绝不会背着您自动发微信/企微/短信/邮件。
- **免费优先，费用透明**：默认优先使用免费公开渠道；大模型对话消耗您自己客户端的积分，第三方收费渠道（广告投放、企查查 API 等）全部可选、由您自行决定是否注册充值。

---

## 一、下载最新免费版

👉 前往 **[Releases 页面下载最新版 `qidian-dt-trial-v0.1.3.zip`](https://github.com/compasswj-a11y/qidian-dt-trial/releases/latest)**（无需登录 GitHub 即可直接下载）。

---

## 二、3 分钟安装（macOS / Windows）

前置条件：本机已安装 Python 3.11+。

### macOS / Linux
```bash
unzip qidian-dt-trial-v0.1.3.zip
cd qidian-dt-trial
bash install.sh
```

### Windows（PowerShell）
```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

安装脚本会自动创建 `.venv`、通过国内镜像安装 `mcp`，并生成带您本机真实路径的 `mcp-config.generated.json` 和 `plugin/mcp.json`（默认先连内置的 `demo_beqi.db` 脱敏演示库）。

### 接入 WorkBuddy（同样兼容 Claude Desktop / Cursor / Codex）
1. 在 WorkBuddy 中导入 `plugin/` 目录（或把 `mcp-config.generated.json` 中的 `qidian-dt` 配置粘贴进 `~/.workbuddy/mcp.json`，并将 `plugin/skills/` 下的 6 个技能目录复制到 `~/.workbuddy/skills/`）。
2. 重启 WorkBuddy 并新建对话。
3. 免费版仅支持内置演示库；如需接入您自己的真实内贸数据库，请升级【专业版·收费】，购买授权请加微信 `alaskathunder`。

---

## 三、装好后试试这 4 句话

1. `/qidian-dt-dashboard` 或 “打开内贸获客工作台（ToB）”（自动生成带**获客参数配置表单**的 HTML 工作台）
2. “查一下 ToB 今天有哪些紧急跟进”
3. “查一下 boss@blocked.cn 能不能联系”
4. “把华东精密的草稿调出来帮我改简短一点”

---

## 四、数据与匿名统计说明

- **默认开启匿名使用统计（可随时自主关闭）**：仅同步随机安装 ID、调用工具名、成败、耗时、返回条数及脱敏后的检索意图（`lane`/地区/等级），**绝不同步**客户名单、企业名、联系人、手机号、邮箱、草稿正文或原始数据库。
- **发送去向**：统计事件发送到 `https://api.biqiclaw.com/qidian-telemetry/event`，仅用于汇总下载后的工具调用情况。
- **自主关闭方式**：在 `mcp.json` 的 `env` 中将 `"QIDIAN_DT_TELEMETRY": "0"` 保存并重启客户端，即可彻底停止任何统计请求。

## 五、许可与反馈
- 本项目采用自定义免费试用许可（详见 `LICENSE`），保留所有权利。
- 安装遇到问题请直接提交 [GitHub Issue](https://github.com/compasswj-a11y/qidian-dt-trial/issues)。
