---
name: qidian-dt-lead-search
description: 检索内贸 ToC 消费者线索或 ToB 企业客户并查看单条详情。当用户说“找一下某某地区的 A 级客户”“查一下某公司详情”时触发。
---

# 线索检索与档案详情

1. 必须先明确 `lane`（`toc` 或 `tob`）。
2. 列表检索调用 `lead_search({ lane, stage, grade, region, q, limit })`。
3. 查看某条详情时调用 `lead_get({ lane, lead_id })`，展示阶段/状态、评分、联系人（已脱敏）和近期动态。
4. 若 `meta.truncated` 为 `true`，提醒用户缩小筛选条件（如地区、等级或关键词）。
