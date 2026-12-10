# 通知渠道（行为规格）

> **范围**：hub 通知投递的渠道抽象、邮件与 Webhook 双渠道行为、订阅字段与入口校验（O-36）。
> **权威边界**：本文件是行为规格；状态判断以 `plans/PLANS.md` §1/§2 为准；实现落点 `hub/internal/notification/`。

---

## 1. 渠道抽象与投递

- **`Channel` 接口**（`internal/notification/webhook.go`）：`Send(dest, subject, body string) error`——SMTPMailer 与 WebhookChannel 同签名满足，渠道可插拔。
- **双渠道独立投递**（`Dispatch`）：按订阅行分发——有 `email` 走邮件、有 `webhook_url` 走 Webhook，互不短路；`mailer==nil` 不再吞掉整个 Dispatch（邮件未配置不影响 Webhook 投递，反之亦然）。
- **失败契约**：渠道投递 best-effort，失败不令调用方（run 状态写 / 审批 seeding）失败；Webhook 5xx 有界重试 2 次/线性退避，4xx 不重试。

## 2. Webhook 适配器

- **载荷**：POST JSON `{title, body, timestamp}`。
- **入口校验**（`handler.go` PutSubscription）：`webhook_url` 只收 `http/https` scheme + host 校验，防 SSRF 到非 web scheme。

## 3. 订阅模型

- `Subscription.webhook_url` 列（Upsert 同步：`subscription_store.go` `AssignmentColumns` 含 `webhook_url`）；投递与否由订阅行字段决定，无需全局开关。
- 全局装配 `SetWebhook(WebhookChannel{})`；未装配时 Webhook 渠道静默跳过。

## 4. 范围边界

IM（企业微信 / 钉钉 / 飞书）适配器留后续立项；告警规则（O-5，真源 hub 仓 `scripts/alerting/`）经本渠道出 Webhook 闭合运维回路。

## 5. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-07 | 首次成文：O-36 行为规格自 plans/notification-webhook.md 草案沉淀（草案随后删除）；范围锁 Webhook，IM 留后续。 |
