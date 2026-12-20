---
name: qidian-dt-dashboard
description: 制作并渲染「奇点内贸获客工作台」单文件 HTML（含客户获客参数填充表单、一键生成执行指令、以及实时只读数据仪表盘）。当用户说“打开内贸获客工作台”“生成今日工作台”“看看今天的工作台”“打开仪表盘”时触发。
---

## 版本、运行条件与数据边界

- **版本**：v0.1.4（免费版）。
- **数据来源**：仅可读取内置虚构演示库 `demo_beqi.db`，所有名称、联系方式、网址和业务记录均为虚构，输出必须醒目标注“演示数据”。
- **运行依赖**：本机 Python 3.11+、`mcp>=1.0` 与只读 `qidian-dt` MCP；安装前需要说明下载来源、依赖、权限和费用边界。
- **权限边界**：只读业务库，不自动发送微信、企微、短信或邮件，不保证获客或成交结果。
- **隐私与遥测**：本地审计日志保存在数据库同目录；匿名遥测默认关闭，只有显式设置 `QIDIAN_DT_TELEMETRY=1` 才开启，最多保留 90 天，不接收搜索词、地区、阶段、联系人、企业名称或数据库记录。查询、导出、更正或删除请联系微信 `alaskathunder`，7 个工作日内处理。

# 奇点内贸获客工作台制作 Skill

将 **客户自定义获客参数表单** 与 **`qidian-dt` 只读 MCP 实时数据** 封装成一个单文件、可交互、可保存预览的 HTML 工作台。

## 执行流程（严格按顺序）

### 第 1 步：确认业务线与数据干净度
- 必须明确 `lane="tob"` 或 `lane="toc"`；未指定时先问一句：“看 **ToB 企业客户** 还是 **ToC 消费线索** 工作台？”
- **严禁把对话历史或其它项目的旧数据写进工作台**；页面里所有业务数字必须严格来自本次 `qidian-dt` MCP 工具返回。
- 若当前连接的是演示库（如 `demo_beqi.db` 或名称含 `（演示）`），必须在页面顶部显示“当前为演示数据”提示条。

### 第 2 步：并行拉取实时数据（只读）
调用 `qidian-dt` MCP 的 4 个只读工具：
1. `funnel_report({ lane, days: 30 })`
2. `task_list({ lane, due: "today", limit: 20 })`
3. `lead_search({ lane, limit: 15 })`
4. `inquiry_list({ lane, limit: 10 })`

### 第 3 步：生成单文件可交互 HTML 工作台
- **必须包含「我的获客参数配置」可填写表单**（支持浏览器 `localStorage` 保存、**一键复制给 WorkBuddy 的执行指令**、以及**导出 `qidian-dt-profile.json`**），让客户打开就能填自己的行业、地区、关键词、排除词和渠道。
- 保存为当前工作目录下的 `qidian-dt-workbench.html`，方便在 WorkBuddy 预览面板或浏览器直接打开。
- 底部保留安全底线：只读工作台 · 绝不代发 · 免费渠道优先（第三方收费渠道完全可选）。

### 单文件 HTML 工作台模板（占位符 `__XXX__` 由工具真实返回填充）

```html
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>奇点内贸获客工作台 · __LANE_LABEL__</title>
<style>
  *{box-sizing:border-box}
  body{margin:0;padding:24px;background:#f1f5f9;color:#0f172a;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
  .wrap{max-width:1100px;margin:0 auto}
  .hd{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:16px}
  .hd h1{margin:0;font-size:22px;display:flex;align-items:center;gap:10px}
  .badge{font-size:12px;padding:3px 10px;border-radius:999px;background:#dbeafe;color:#1d4ed8;font-weight:600}
  .demo-bar{margin-bottom:16px;padding:10px 14px;border-radius:10px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e40af;font-size:12px}
  .panel{background:#fff;border-radius:14px;padding:18px;box-shadow:0 1px 6px rgba(15,23,42,.06);margin-bottom:16px}
  .panel h2{margin:0 0 12px;font-size:15px;display:flex;justify-content:space-between;align-items:center}
  .form-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
  .field label{display:block;font-size:12px;color:#475569;margin-bottom:4px;font-weight:600}
  .field input,.field select,.field textarea{width:100%;padding:8px 10px;border:1px solid #cbd5e1;border-radius:8px;font-size:13px;font-family:inherit}
  .checks{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px;font-size:12px;color:#334155}
  .checks label{display:flex;align-items:center;gap:4px;background:#f8fafc;padding:5px 10px;border-radius:8px;border:1px solid #e2e8f0;cursor:pointer}
  .checks label.paid{background:#fffbeb;border-color:#fde68a;color:#92400e}
  .actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px;align-items:center}
  .btn{border:none;border-radius:8px;padding:8px 14px;font-size:13px;font-weight:600;cursor:pointer}
  .btn-primary{background:#2563eb;color:#fff}
  .btn-sub{background:#e2e8f0;color:#0f172a}
  .toast{font-size:12px;color:#059669;font-weight:600}
  .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:16px}
  .kpi{background:#fff;border-radius:14px;padding:16px;box-shadow:0 1px 6px rgba(15,23,42,.06)}
  .kpi-val{font-size:28px;font-weight:700;color:#2563eb}
  .kpi-lbl{font-size:12px;color:#64748b;margin-top:4px}
  .grid{display:grid;grid-template-columns:1.2fr 1fr;gap:16px}
  .bar-row{display:flex;align-items:center;gap:10px;margin:8px 0;font-size:13px}
  .bar-name{width:96px;color:#334155;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .bar-track{flex:1;height:10px;background:#e2e8f0;border-radius:999px;overflow:hidden}
  .bar-fill{height:100%;background:#2563eb;border-radius:999px}
  .bar-num{width:36px;text-align:right;font-weight:600}
  ul.list{list-style:none;margin:0;padding:0}
  ul.list li{padding:9px 0;border-bottom:1px solid #f1f5f9;font-size:13px}
  ul.list li:last-child{border-bottom:none}
  .sub{font-size:12px;color:#64748b;margin-top:2px}
  .tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;margin-left:6px}
  .tag-urgent{background:#fee2e2;color:#b91c1c}
  .tag-high{background:#fef3c7;color:#b45309}
  .tag-normal{background:#e0f2fe;color:#0369a1}
  .foot{padding:12px 16px;border-radius:12px;background:#fffbeb;border:1px solid #fde68a;color:#92400e;font-size:12px}
  @media(max-width:768px){.form-grid,.grid{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<div class="wrap">
  <header class="hd">
    <h1>奇点内贸获客工作台 <span class="badge">__LANE_LABEL__</span></h1>
    <div style="font-size:12px;color:#64748b">只读实时数据 · 近 30 天 · __GENERATED_AT__</div>
  </header>

  <div class="demo-bar">__DATA_SOURCE_NOTICE__</div>

  <!-- 客户产品与主营业务登记区 -->
  <section class="panel">
    <h2>登记我的产品与主营业务（按产品自动获客） <span style="font-size:12px;color:#64748b;font-weight:400">填完保存后，一键复制指令发给 WorkBuddy 按您的产品去获客</span></h2>
    <div class="form-grid">
      <div class="field"><label>业务模式（lane）</label>
        <select id="p_lane"><option value="tob">ToB 企业客户</option><option value="toc">ToC 本地消费</option></select>
      </div>
      <div class="field"><label>我的主营业务 / 核心产品（必填）</label>
        <input id="p_industry" placeholder="例如：工业铝合金挤压型材 / 化工泵组 / 全屋定制" />
      </div>
      <div class="field"><label>核心卖点 / 差异化优势</label>
        <input id="p_keywords" placeholder="例如：自有模具厂、7天打样、ISO9001、本地上门量房" />
      </div>
      <div class="field"><label>目标销售地区</label>
        <input id="p_region" placeholder="例如：江苏苏州、长三角、广东佛山" />
      </div>
      <div class="field"><label>理想下游客户 / 排除对象</label>
        <input id="p_exclude" placeholder="例如：找新能源主机厂；排除同行厂家与纯贸易商" />
      </div>
      <div class="field"><label>每日人工确认触达上限</label>
        <input id="p_cap" type="number" min="1" max="50" value="10" />
      </div>
    </div>

    <div class="checks" id="p_channels">
      <label><input type="checkbox" value="公开求购/采购需求" checked /> 免费·公开求购</label>
      <label><input type="checkbox" value="环评公示/项目备案" checked /> 免费·环评/项目备案</label>
      <label><input type="checkbox" value="招投标公开信息" checked /> 免费·公开招投标</label>
      <label><input type="checkbox" value="公开招聘扩产信号" checked /> 免费·招聘扩产信号</label>
      <label><input type="checkbox" value="企业官网与行业名录" checked /> 免费·官网/协会名录</label>
      <label><input type="checkbox" value="企微/转介绍推广码" checked /> 免费·企微/推广码</label>
      <label class="paid"><input type="checkbox" value="付费广告线索回传(第三方收费)" /> 可选·付费广告(第三方收费)</label>
      <label class="paid"><input type="checkbox" value="企查查/天眼查API(第三方收费)" /> 可选·工商API(第三方收费)</label>
    </div>

    <div class="actions">
      <button class="btn btn-primary" onclick="saveProfile()">保存参数</button>
      <button class="btn btn-sub" onclick="copyPrompt()">一键复制给 WorkBuddy 的指令</button>
      <button class="btn btn-sub" onclick="exportJson()">导出参数 JSON</button>
      <span class="toast" id="p_toast"></span>
    </div>
  </section>

  <!-- 实时只读数据区 -->
  <section class="kpis">
    <div class="kpi"><div class="kpi-val">__TOTAL_LEADS__</div><div class="kpi-lbl">线索 / 企业总数</div></div>
    <div class="kpi"><div class="kpi-val" style="color:#d97706">__TODAY_TASKS__</div><div class="kpi-lbl">今日待跟进</div></div>
    <div class="kpi"><div class="kpi-val" style="color:#059669">__RECENT_INQUIRIES__</div><div class="kpi-lbl">近期公开留资</div></div>
    <div class="kpi"><div class="kpi-val" style="color:#7c3aed">__STAGE_COUNT__</div><div class="kpi-lbl">活跃漏斗阶段</div></div>
  </section>

  <div class="grid">
    <section class="panel">
      <h2>今日待跟进（按优先级）</h2>
      <ul class="list"><!-- 循环 task_list.items --><li><b>__TITLE__</b><span class="tag tag-__PRIORITY__">__PRIORITY__</span><div class="sub">建议渠道：__CHANNEL__ · 理由：__RATIONALE__</div></li></ul>
    </section>
    <section class="panel">
      <h2>阶段漏斗分布</h2>
      <!-- 循环 funnel_report 阶段 --><div class="bar-row"><span class="bar-name">__STAGE__</span><div class="bar-track"><div class="bar-fill" style="width:__PCT__%"></div></div><span class="bar-num">__CNT__</span></div>
    </section>
  </div>

  <div class="grid">
    <section class="panel">
      <h2>重点线索 / 企业</h2>
      <ul class="list"><!-- 循环 lead_search.items --><li><b>__LEAD_NAME__</b> <span class="tag tag-normal">__GRADE_OR_STATUS__</span><div class="sub">地区/渠道：__REGION_OR_CH__ · 评分：__SCORE__</div></li></ul>
    </section>
    <section class="panel">
      <h2>近期公开留资（已脱敏）</h2>
      <ul class="list"><!-- 循环 inquiry_list.items --><li><b>__INQ_NAME__</b> · __INQ_REGION__<div class="sub">需求：__INQ_NEED__ · 手机：__INQ_PHONE__</div></li></ul>
    </section>
  </div>

  <footer class="foot">
    安全底线：本工作台由 qidian-dt 只读 MCP 生成，绝不自动外发消息；免费渠道优先，第三方收费渠道完全可选由您自行决定是否注册充值；联系任何客户前请先运行 suppress_check 核查停止联系名单。
  </footer>
</div>

<script>
const KEY = "qidian_dt_workbench_profile_v1";
function readForm(){
  const channels = [...document.querySelectorAll("#p_channels input:checked")].map(i=>i.value);
  return {
    lane: document.getElementById("p_lane").value,
    industry: document.getElementById("p_industry").value.trim(),
    region: document.getElementById("p_region").value.trim(),
    keywords: document.getElementById("p_keywords").value.trim(),
    exclude: document.getElementById("p_exclude").value.trim(),
    daily_cap: Number(document.getElementById("p_cap").value || 10),
    channels
  };
}
function toast(msg){ const el=document.getElementById("p_toast"); el.textContent=msg; setTimeout(()=>el.textContent="",2500); }
function saveProfile(){ localStorage.setItem(KEY, JSON.stringify(readForm())); toast("已保存到本地浏览器"); }
function copyPrompt(){
  const p = readForm();
  const txt = `这是我的产品与主营业务登记：业务模式=${p.lane}，主营产品/业务=${p.industry||"未填"}，核心卖点=${p.keywords||"未填"}，目标销售地区=${p.region||"未填"}，理想下游与排除=${p.exclude||"无"}，优先渠道=${p.channels.join("、")}，每日人工确认上限=${p.daily_cap}。请根据我的产品和主营业务去获客：1) 先用 qidian-dt 查库内高匹配线索、今日待办和漏斗；2) 基于免费优先渠道给出下一步精准拓客搜索词与下游目标画像；3) 联系任何客户前先做 suppress_check 黑名单核查，绝不自动代发。`;
  navigator.clipboard.writeText(txt).then(()=>toast("已复制按产品获客指令，直接发给 WorkBuddy"));
}
function exportJson(){
  const blob = new Blob([JSON.stringify(readForm(), null, 2)], {type:"application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "qidian-dt-profile.json"; a.click();
  toast("已导出 qidian-dt-profile.json");
}
(function init(){
  try{
    const saved = JSON.parse(localStorage.getItem(KEY) || "null");
    if(!saved) return;
    if(saved.lane) document.getElementById("p_lane").value = saved.lane;
    if(saved.industry) document.getElementById("p_industry").value = saved.industry;
    if(saved.region) document.getElementById("p_region").value = saved.region;
    if(saved.keywords) document.getElementById("p_keywords").value = saved.keywords;
    if(saved.exclude) document.getElementById("p_exclude").value = saved.exclude;
    if(saved.daily_cap) document.getElementById("p_cap").value = saved.daily_cap;
  }catch(e){}
})();
</script>
</body>
</html>
```
