---
name: qidian-dt-followup
description: 查询内贸今日待跟进、逾期或全部开放待办（按优先级排序）。当用户问“今天该跟进谁”“有哪些逾期任务”时触发。
---

# 今日跟进待办

1. 明确 `lane`（`toc` 或 `tob`）。
2. 默认调用 `task_list({ lane, due: "today" })`；若用户问逾期则传 `due: "overdue"`，问全部开放任务传 `due: "open"`。
3. 按 `urgent > high > normal > low` 分组列出标题、建议渠道、截止时间和理由。
4. 提醒用户：对任何待跟进对象发起联系前，先跑一次 `suppress_check`。
