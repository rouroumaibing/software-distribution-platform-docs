> **来源**：行为规格唯一权威（原 plans/observability-security.md、plans/data-lifecycle.md 草案已随 O-34/O-35/O-37 落地删档，裁定记录见 UNIMPLEMENTED-ANALYSIS-2026-10-23（已删档，git 历史可查））；保留 GC 骨架范本 `hub/internal/artifact/service/gc.go`（`ArtifactGC`）。
> **拆分说明**：本文件是**行为规格**（API 边界防护三件套 + 数据保留 GC + 结构化日志如何工作）；O-35 已实施（见 §5）。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 shared 域的 ADR（`shared/ADR-*.md`）与 [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 1. 问题与目标

API 边界此前无安全响应头、无限流、无 CORS 白名单；审计日志 / 运行日志 / 历史制品版本无保留期，PG 与对象存储无限增长。目标：防御纵深标准件 + 分级保留 GC（均默认关闭或零成本，部署显式开启）。

**核心方案**：hub 侧三件 Gin middleware（安全响应头恒开 / token-bucket 限流 / CORS 白名单）+ 单 ticker 的 `RetentionGC` 三档保留清理，全部经环境变量开关、默认关闭。

## 2. 安全响应头（O-34a）

- `middleware.SecurityHeaders()` 挂 root engine（全路由，含 /api 与 /gateway）：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Content-Security-Policy`（default-src 'none' 族）、`X-XSS-Protection`、`Referrer-Policy`。
- 零配置、恒开启；不影响 API JSON 响应与 WS 升级。

## 3. API 限流与 CORS（O-34b/c）

- **限流**：`middleware.RateLimit`（in-memory token bucket），`HUB_RATE_LIMIT_RPS` > 0 启用，burst = rps（过载请求 429）。按客户端 IP（`X-Forwarded-For` 末跳优先）。**单副本实现**：计数不跨副本，多副本部署需共享存储（与 O-32 LeaderElection 同款"先单副本防呆"边界）。闲置 bucket 由 sweeper 回收。
- **CORS**：`HUB_CORS_ORIGINS`（逗号分隔白名单）设置时生效——非白名单 origin 拒发 `Access-Control-Allow-Origin`，OPTIONS 预检内联处理；未配置 = 同源 no-op（当前 console 与 hub 同源，默认零影响）。

## 4. 数据保留 GC（O-37）

- **骨架**：`internal/retention.RetentionGC` 复用 `ArtifactGC` 范本（默认关闭、批量、失败记日志吞掉），ticker `HUB_RETENTION_GC_INTERVAL`（默认 0=关闭），批大小 `HUB_RETENTION_GC_BATCH`（默认 1000）。
- **三档保留**（全部默认 0=关闭）：

| 配置 | 清理对象 | 判定 |
| --- | --- | --- |
| `HUB_AUDIT_LOG_RETENTION_DAYS` | `audit_logs` | `created_at` 超龄即删（审计日志无终态概念） |
| `HUB_RUN_LOG_RETENTION_DAYS` | `pipeline_runs` + `task_runs`（级联） | **终态 + 超龄双保险**：仅 `Succeeded/Failed/Error/Cancelled/Canceled` 且超龄的 run；运行中永不删 |
| `HUB_ARTIFACT_VERSION_RETENTION` | `artifacts` | 每组件保留最新 N 版（ROW_NUMBER 窗口），更旧版本删除（对象存储删除为 best-effort，失败记日志不重试阻塞） |

- **与 O-26 备份协同**：GC 删的是"过保留期的历史数据"，备份策略独立评估；两者都默认关闭，运维显式开启。

## 5. 结构化日志（O-35，已实施）

统一 JSON schema：单行 `{"time","level","component","scope","msg"}`（trace_id 预留，缺省不输出）。hub `internal/common/logger` 加 `LOG_FORMAT=json`（jsonLineWriter 包装 klog 行输出）；runner `pkg/logging` 同 schema（公开 API + stdlib log 一行重定向 + logr sink 接管 controller-runtime）；采集端点约定 stdout，后端（Loki/ES）留待 B1 立项。text 缺省旧行为不变。

## 6. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-10-26 | 首次成文：O-34 安全头/限流/CORS + O-37 三档保留 GC 行为规格，随代码落地（hub 31 包 gate 绿）；O-35 维持登记。 |
| 2026-12-07 | O-35 结构化日志落地，§5 登记项转为行为规格；头部来源指针移除（plans 草案已删档，本文件为唯一权威）。 |
