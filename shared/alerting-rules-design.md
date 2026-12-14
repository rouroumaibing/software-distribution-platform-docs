# ALERTING-RULES-DESIGN：平台离线告警规则设计

- **状态**：Design（设计定稿，本轮落实）
- **住户依据**：横跨 hub（指标源 + 通知流）+ runner（指标源）+ 部署链（规则文件随版本包发布、chart 下发）三端，按「范围优先」判据入住 `shared/`
- **覆盖缺口**：PLANS.md **O-5**（集群离线告警规则 + 降级开关预发/灰度验证）

## 1. 设计目的

当前系统（三仓 main）双端指标埋点已就绪——hub `internal/metrics`（自研 0.0.4 文本导出器：`sdp_hub_http_requests_total` / `sdp_hub_http_request_duration_seconds_total` / `sdp_hub_in_flight_requests` / `sdp_hub_uptime_seconds` / `sdp_hub_build_info`）、runner `pkg/metrics`（`sdp_runner_taskrun_phase_transitions_total` / `sdp_runner_rollout_current_canary_weight` / `sdp_runner_connector_reconnects_total` / `sdp_runner_alert_failures_total`）——但**没有任何告警规则**消费它们：runner 与 hub 的 WS 断连、hub 5xx 激增、流水线连环失败都只能靠人盯 Grafana。本设计目的是补齐「指标 → 告警规则 → 通知流」的最后一环，使离线/异常**主动可发现**。

## 2. 设计逻辑

### 2.1 指标缺口（先补数，再配规则）

「target 离线」告警需要 **hub 侧 gateway 在线 target 数 gauge**，当前 hub 指标集没有。补一个最小指标（随本设计一并实现）：

```
sdp_hub_gateway_connected_targets{target=...} gauge   # 当前 WS 在线 runner 数
```

落点：`internal/gateway` 连接建立/断开处调用 `metrics.SetGatewayConnectedTargets(n)`（hub 导出器为无依赖文本实现，沿用 `RecordRequest` 同款注册模式）。runner 断连已可由该 gauge 掉 0 观测，无需 runner 侧新指标。

### 2.2 规则集（Prometheus rule 文件，真源 hub 仓 `scripts/alerting/`，随版本包发布）

| 规则 | 表达式（要点） | 级别 | 通知流挂点 |
|---|---|---|---|
| RunnerOffline | `sdp_hub_gateway_connected_targets == 0 for 2m`（按 target 维度） | critical | `internal/notification` 同一通知流（#7 通知中心已备好消费端） |
| RunnerFlapping | `increase(sdp_runner_connector_reconnects_total[15m]) > 3` | warning | 同上 |
| HubErrorSpike | `rate(sdp_hub_http_requests_total{status_class="5xx"}[5m]) / rate(sdp_hub_http_requests_total[5m]) > 0.05` | critical | Alertmanager → webhook → hub 通知注入 |
| PipelineFailBurst | `increase(sdp_runner_alert_failures_total{kind="pipelinerun"}[10m]) > 3` | warning | 同上 |
| TargetDown（无告警数据） | `up{job="sdp-runner"} == 0 for 3m` | critical | Prometheus 抓取失败的兜底（RunnerOffline 的双保险） |

**降级开关分级验证（钢人裁定）**：规则文件按 `groups:` 分 critical/warning 两组，部署时可按组分级启用（helm/模板裁剪）；预发环境先启用 warning 组验证通知流，灰度再放开 critical 组——避免新规则误报直接打扰生产值班。

### 2.4 投递链路（AlertmanagerConfig CR 接线 + hub 通知中枢）

告警投递经 AlertmanagerConfig CR 通道指向 hub 通知中枢，真源=hub 仓 `scripts/alerting/alertmanager-config.example.yaml`：CR 不进 chart——投递目标是环境级配置，属集群监控栈边界，不随版本包分发（与 Gateway 级资源同边界）。

- **测试环境（已实现）**：sdp-pytest `config.yaml` 的 `alerting_delivery_webhook_url`（common 段，空=不接线，保持收发层用例门控现状）。非空时部署用例 `wire_sdp_alert_delivery` 在监控栈在位后 apply AlertmanagerConfig CR（severity 单通道全路由 webhook，manifest 驱动侧生成、幂等 apply）；自装 kube-prometheus-stack 的安装 sets 开 alertmanagerConfigSelector/namespaceSelector 全捡，CCE 插件形态按其 `alertmanager-instance: alertmanager` selector 约定。URL 填 hub 公网投递端点即形成平台内闭环。
- **hub 通知中枢（已实现）**：`POST /api/v1/alerts/webhook` 免 JWT（可选共享 token `HUB_ALERT_WEBHOOK_TOKEN`，公网暴露必须配置；body 上限 1MB）接收 Alertmanager webhook JSON，按 fingerprint 去重落 `alert_notifications`（firing/resolved 状态机：repeatInterval 重发幂等吸收，仅状态翻转触发外发）；站内铃铛经 `/notifications` 聚合 firing 告警（title=labels.alertname、body=annotations.summary，未读随既有 per-subject 已读游标，resolved 后条目消失）；订阅 `alert_firing`（console 订阅设置页「平台告警」勾选）的主体在 firing 翻转时经 email/webhook 渠道广播外发（复用 O-36 渠道，best-effort）。
- **webhook 闭环终点**：闭环已实现——Rule → Alertmanager → hub 通知中枢（站内铃铛 + 订阅外发），`POST /api/v1/alerts/webhook` 由设计端点转为已实现端点。

### 2.3 验证方式（不臆想、真验证）

1. **promtool 静态校验**：`promtool check rules <rules.yaml>` + `promtool test rules`（自带测试用例文件，喂入序列样本断言告警触发/恢复）；
2. **kind 实测（可选增强）**：pytest 部署用例自装 kube-prometheus-stack（`ensure_cluster_monitoring_stack`）→ port-forward → 手动摘掉 runner pod → 断言 RunnerOffline 在 2m 内 fire → 恢复后 resolve。

## 3. 核心数据结构 / 接口定义

- **hub 侧**：`metrics.SetGatewayConnectedTargets(target string, online bool)`（per-target gauge，文本导出器同款；`internal/metrics/metrics.go:112`）；通知流注入函数复用 `internal/notification` 既有写入路径，签名不变。
- **hub 仓（真源）**：`scripts/alerting/sdp-alerts.yaml`（rules）+ `sdp-alert-test.yaml`（promtool 用例）；hub chart 经 `files/alerting/` 副本渲染 PrometheusRule（`alerting.rules.enabled` 开关默认 false，CRD 前提见 values 注释），副本与真源一致性由 `make alerts-check` 校验；pytest 仓 `scripts/alerting/` 为测试用例消费副本。
- **Alertmanager webhook → hub**：`POST /api/v1/alerts/webhook`（已实现：免 JWT pre-auth 端点 + 共享 token 门 `HUB_ALERT_WEBHOOK_TOKEN`，body 为 Alertmanager webhook JSON，按 fingerprint 去重落 `alert_notifications`。2026-12-14 #6 收口 fail-closed：token 未配置时 hub **不挂载该路由**；chart `alertIngest.enabled=true` 时 `token`/`tokenRef` 两通道全空即 helm install 失败。token 生成与两端投递由部署方完成：`openssl rand -base64 32`，一端经 `alertIngest.tokenRef`（部署用例指向 `sdp-platform-secrets` 的 `alert-webhook-token` key）进 hub、一端进 Alertmanager `webhook_config` 的 `http_config`（`Authorization: Bearer <token>`）——站内铃铛聚合 firing 告警，订阅 `alert_firing` 主体在状态翻转时经 email/webhook 广播外发，见 §2.4）。

## 4. 一致性校验

| 维度 | 结论 |
|---|---|
| 概念一致性 | 「指标缺口 / 规则集 / 分级启用 / 通知流挂点」统一命名；规则名与指标名零冲突 |
| 状态完备性 | 告警生命周期 firing→resolved 均有落点（for 子句 + 测试用例覆盖恢复路径）；Prometheus 自身不可达由 TargetDown 兜底 |
| 接口完备性 | gauge 写点（gateway 连接/断开）、webhook 端点、通知流注入均有落点 |
| 层次一致性 | 规则评估在 Prometheus（集群监控栈），hub 只做指标暴露与通知注入，不内嵌告警引擎 |
| 安全性 | webhook 端点带 token 鉴权；规则文件不含凭据 |
| 可靠性 | 分级启用防误报风暴；resolve 通知确保状态收敛可见 |
| 可测试性 | promtool test rules 用例随文件入库，CI 可跑 |
| 可调试性 | 告警名即文档；每条规则带 runbook 注释（annotation） |

## 5. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-10-08 | v1 初稿 | PLANS.md O-5 由「运维环境项」转「落实」：补 gateway gauge 指标缺口 + 规则文件 + promtool 验证路径 |
| 2026-10-23 | v2：§3 hub 侧 gauge 签名同步为 per-target 形态（`SetGatewayConnectedTargets(target string, online bool)`，`internal/metrics/metrics.go:112`）；`POST /api/v1/alerts/webhook` 改登记为未实现的设计端点（属运维部署项、单独立项，见 `plans/PLANS.md` §2 O-5），当前闭环止于 Rule → Alertmanager → 人工响应 | 文档 vs 代码全量审计：对齐 metrics.go 实际签名与 hub 无 alerts 路由的事实 |
| 2026-12-09 | 规则文件真源迁 hub 仓 `scripts/alerting/`（随版本包发布）+ hub chart PrometheusRule 开关（`alerting.rules.enabled` 默认 false，prometheus-operator CRD 为前提）+ `make alerts-check` 副本对账；pytest 仓 `scripts/alerting/` 为测试副本 | 运维配套资产归属裁定：随版本包发布；告警能力=规则文件 + Prometheus 部署（集群级基础设施，不进 chart）+ webhook 闭环三段，本轮只落第一段 |
| 2026-12-09 | §2.4 投递目标配置链路定稿：测试环境地址落 sdp-pytest `config.yaml` `alerting_delivery_webhook_url`（部署用例 `wire_sdp_alert_delivery` apply AlertmanagerConfig CR，已实现）；生产环境从 console 前端录入落 hub PG（环境级实体 + secret 引用存敏感字段），hub 渲染 CR 下发目标集群（设计未实现）；AlertmanagerConfig CR 不进 chart 的边界维持不变 | 用户裁定：测试侧 config.yaml、生产侧 console→数据库，配置链路落本设计文档；三组件同车发版（labels/SM 通道随 helm 接管）延后统一发布 |
| 2026-12-09 | §2.4 改述为投递链路（第二档落地）：hub 通知中枢实现——`/api/v1/alerts/webhook` ingestion（免 JWT + 可选共享 token，fingerprint 去重落 `alert_notifications`）+ 站内铃铛聚合 firing 告警 + 订阅 `alert_firing` 主体经 email/webhook 广播外发；原「生产环境 console→hub PG→渲染 CR 下发」设计作废，投递目标收敛为 hub 自身端点，环境级渠道凭据不再落库 | 用户拍板第二档（跨领域收敛的 N+M 中枢模式）：翻译点唯一化——hub 归一化一次、渠道适配只在 hub，替代按渠道渲染 CR 的 N×M 路线；本地真跑冒烟闭环（firing/去重/resolved/重触发全通过） |
