# ALERTING-RULES-DESIGN：平台离线告警规则设计

- **状态**：Design（设计定稿，本轮落实）
- **住户依据**：横跨 hub（指标源 + 通知流）+ runner（指标源）+ 部署链（规则文件随版本包发布、chart 下发）三端，按「范围优先」判据入住 `shared/`
- **覆盖缺口**：PLANS.md **O-5**（集群离线告警规则 + 降级开关预发/灰度验证）

## 1. 设计目的

当前系统 hub 侧指标埋点已就绪——hub `internal/metrics`（自研 0.0.4 文本导出器：`sdp_hub_http_requests_total` / `sdp_hub_http_request_duration_seconds_total` / `sdp_hub_in_flight_requests` / `sdp_hub_uptime_seconds` / `sdp_hub_build_info`，以及 exec 路径事件计数器 `sdp_hub_exec_launch_failures_total` / `sdp_hub_exec_reaped_stale_total` / `sdp_hub_approval_timeout_rejects_total`）。exec 模型下执行体是一次性短任务（无长连、无 `/metrics` 抓取面），容器内的执行结果经 exec 回调落 `task_runs` 状态；但**hub 自身发起执行的那一段**（Job 拉起、执行轮确认、审批超时关单）发生在回调之前、没有 run 级通知承载，只能靠 hub 进程内计数器暴露。本设计目的是补齐「指标 → 告警规则 → 通知流」的最后一环，使 hub 异常**主动可发现**。

## 2. 设计逻辑

### 2.1 规则集（Prometheus rule 文件，真源 hub 仓 `scripts/alerting/sdp-alerts.yaml`，随版本包发布）

| 规则 | 表达式（要点） | 级别 | 说明 |
|---|---|---|---|
| `HubErrorSpike` | `sum(rate(sdp_hub_http_requests_total{status_class="5xx"}[5m])) / sum(rate(sdp_hub_http_requests_total[5m])) > 0.05`，`for: 5m` | critical | hub 5xx 占比超过 5% 持续 5 分钟；分母为零时结果为 NaN，比较不成立——低流量时段不会误报 |
| `ExecLaunchFailing` | `increase(sdp_hub_exec_launch_failures_total[10m]) >= 3`，`for: 5m` | critical | exec Job 持续拉起失败（token 铸造 / 目标连接解析 / Job create 任一环节）。单次失败会退避重试；持续失败意味着凭据、镜像或 RBAC 坏了，流水线会静默卡在 pending |
| `ExecRoundsLost` | `increase(sdp_hub_exec_reaped_stale_total[30m]) >= 2` | warning | dispatch 行卡在 dispatching 被 reaper 回收：hub 在 launch 两步 API 调用间崩溃或 API server 不可达。与发布重叠可忽略 |
| `ApprovalTimeouts` | `increase(sdp_hub_approval_timeout_rejects_total[1h]) >= 1` | warning | 审批因超时被系统自动拒绝。流程信号而非故障：审批人未及时处理或时限过短 |

runner 常驻指标类告警（`RunnerOffline` / `TargetDown` / `RunnerFlapping` / `PipelineFailBurst`）已随出站长连通道退役摘除：exec Job 为一次性短任务，无 WS 长连与 `/metrics` 抓取面；**容器内**执行失败经 exec 回调直接落 `task_runs` 状态，由 run 级失败通知（`internal/notification`）承载，不走 Prometheus 告警；**hub 侧发起执行**的失败由上表 exec 三条规则承载。

**分级启用（钢人裁定）**：规则文件按 `groups:` 分 critical / warning 两组，部署时可按组分级启用（helm / 模板裁剪）；预发环境先启用 warning 组验证通知流，灰度再放开 critical 组——避免新规则误报直接打扰生产值班。

### 2.2 投递链路（AlertmanagerConfig CR 接线 + hub 通知中枢）

告警投递经 AlertmanagerConfig CR 通道指向 hub 通知中枢，真源=hub 仓 `scripts/alerting/alertmanager-config.example.yaml`：CR 不进 chart——投递目标是环境级配置，属集群监控栈边界，不随版本包分发（与 Gateway 级资源同边界）。

- **测试环境（已实现）**：sdp-pytest `config.yaml` 的 `alerting_delivery_webhook_url`（common 段，空=不接线，保持收发层用例门控现状）。非空时部署用例 `wire_sdp_alert_delivery` 在监控栈在位后 apply AlertmanagerConfig CR（severity 单通道全路由 webhook，manifest 驱动侧生成、幂等 apply）；自装 kube-prometheus-stack 的安装 sets 开 alertmanagerConfigSelector/namespaceSelector 全捡，CCE 插件形态按其 `alertmanager-instance: alertmanager` selector 约定。URL 填 hub 公网投递端点即形成平台内闭环。
- **hub 通知中枢（已实现）**：`POST /api/v1/alerts/webhook` 免 JWT（可选共享 token `HUB_ALERT_WEBHOOK_TOKEN`，公网暴露必须配置；body 上限 1MB）接收 Alertmanager webhook JSON，按 fingerprint 去重落 `alert_notifications`（firing/resolved 状态机：repeatInterval 重发幂等吸收，仅状态翻转触发外发）；站内铃铛经 `/notifications` 聚合 firing 告警（title=labels.alertname、body=annotations.summary，未读随既有 per-subject 已读游标，resolved 后条目消失）；订阅 `alert_firing`（console 订阅设置页「平台告警」勾选）的主体在 firing 翻转时经 email/webhook 渠道广播外发（复用 O-36 渠道，best-effort）。
- **webhook 闭环终点**：闭环已实现——Rule → Alertmanager → hub 通知中枢（站内铃铛 + 订阅外发），`POST /api/v1/alerts/webhook` 由设计端点转为已实现端点。

### 2.3 验证方式（不臆想、真验证）

1. **promtool 静态校验**：`promtool check rules <rules.yaml>` + `promtool test rules`（自带测试用例文件，喂入序列样本断言告警触发/恢复）；
2. **kind 实测（可选增强）**：pytest 部署用例自装 kube-prometheus-stack（`ensure_cluster_monitoring_stack`）→ port-forward → 对 hub 制造 5xx 流量 → 断言 `HubErrorSpike` 在 5m 内 fire → 恢复后 resolve。

## 3. 核心数据结构 / 接口定义

- **hub 侧**：指标由 `internal/metrics` 文本导出器暴露（`sdp_hub_http_requests_total{method,status_class}` 等）；通知流注入复用 `internal/notification` 既有写入路径。
- **hub 仓（真源）**：`scripts/alerting/sdp-alerts.yaml`（rules）+ `sdp-alert-test.yaml`（promtool 用例，每条规则覆盖「不触发 → 触发」生命周期，并断言已退役规则不再存在）；hub chart 经 `files/alerting/` 副本渲染 PrometheusRule（`alerting.rules.enabled` 开关默认 false，CRD 前提见 values 注释）；pytest 仓 `scripts/alerting/` 为测试用例消费副本，与真源的逐字节一致性由 pytest 用例 `RECONCILED_ASSETS` 清单对账。
- **Alertmanager webhook → hub**：`POST /api/v1/alerts/webhook`（已实现：免 JWT pre-auth 端点 + 共享 token 门 `HUB_ALERT_WEBHOOK_TOKEN`，body 为 Alertmanager webhook JSON，按 fingerprint 去重落 `alert_notifications`。token 门为 fail-closed：token 未配置时 hub **不挂载该路由**；chart `alertIngest.enabled=true` 时 `token`/`tokenRef` 两通道全空即 helm install 失败。token 生成与两端投递由部署方完成：`openssl rand -base64 32`，一端经 `alertIngest.tokenRef`（部署用例指向 `sdp-platform-secrets` 的 `alert-webhook-token` key）进 hub、一端进 Alertmanager `webhook_config` 的 `http_config`（`Authorization: Bearer <token>`）——站内铃铛聚合 firing 告警，订阅 `alert_firing` 主体在状态翻转时经 email/webhook 广播外发，见 §2.2）。

## 4. 一致性校验

| 维度 | 结论 |
|---|---|
| 概念一致性 | 「指标缺口 / 规则集 / 分级启用 / 通知流挂点」统一命名；规则名与指标名零冲突 |
| 状态完备性 | 告警生命周期 firing→resolved 均有落点（for 子句 + 测试用例覆盖恢复路径）；执行失败不走告警，由 run 级失败通知承载 |
| 接口完备性 | 指标暴露点、webhook 端点、通知流注入均有落点 |
| 层次一致性 | 规则评估在 Prometheus（集群监控栈），hub 只做指标暴露与通知注入，不内嵌告警引擎 |
| 安全性 | webhook 端点带 token 鉴权；规则文件不含凭据 |
| 可靠性 | 分级启用防误报风暴；resolve 通知确保状态收敛可见 |
| 可测试性 | promtool test rules 用例随文件入库，CI 可跑 |
| 可调试性 | 告警名即文档；每条规则带 runbook 注释（annotation） |

