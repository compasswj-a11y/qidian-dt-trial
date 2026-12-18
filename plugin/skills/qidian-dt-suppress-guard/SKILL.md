---
name: qidian-dt-suppress-guard
description: 触达前核查停止联系/黑名单（按邮箱、域名、企业/线索 ID 或联系方式）。当用户问“这家能不能联系”“是不是在黑名单里”时触发。
---

# 触达前风控核查

1. 至少收集 `email`、`domain`、`lead_id`、`contact` 中的一个参数，调用 `suppress_check`。
2. **只要 `suppressed: true`**：立刻给出红色警示，列出命中的范围（`scope`）、原因（`reason`）和生效时间，并明确建议**不要联系**。
3. 若 `suppressed: false`：告知当前库内未命中停止联系名单，仍需人工确认最终触达合规性。
