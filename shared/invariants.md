# 平台隐含不变量清单（机制锚定）

> **方法**：不变量只在存在强制机制（DB 约束 / 条件更新 CAS / 事务隔离 / 租约）时成立；没有机制支撑的「不变量」只是愿望。每条给出形式化陈述、强制机制、证明论证或反例（含代码路径），判定三档：**PROVEN**（机制+论证闭合）/ **COUNTEREXAMPLE**（反例实锤，附修复方向）/ **CONVENTION**（无机制，过程约定，静默违反不可检测）。范围以 hub 控制面核心（下发 / 协调 / 并发）为已验证域，其余域登记待验证。

## A. 下发链（dispatch durable queue，ADR-dispatch-durable-queue）

| # | 不变量（形式化） | 机制 | 判定 |
| --- | --- | --- | --- |
| A1 | 交付安全：任一 pending job 的 CAS 占用赢家唯一，即 `|{p : p wins MarkDispatching(j)}| ≤ 1` | `MarkDispatching` 条件更新 `WHERE id=? AND state IN (pending,failed)` + RowsAffected 门控 | **PROVEN** |
| A2 | 重试预算语义：`ErrNoRunner`（离线）不消耗重试预算，仅真实投递失败计入 | 无有效机制（见反例） | **COUNTEREXAMPLE** |
| A3 | 交付活性：job 终将送达 runner（终态 ∈ {dispatched, dead} 且 dispatched ⇒ runner 已受理） | 无机制（fire-and-forget，无 ack、无收割器） | **COUNTEREXAMPLE** |
| A4 | dead 终局性：dead job 永不再投递（除 Redispatch 显式重建新 job 的合法路径） | 全部消费方状态过滤：`ListPending`(pending)、`ListPendingByTarget`(pending,failed)、`ListDueRetry`(failed)、claim 复用前者 | **PROVEN** |

### A1 证明

所有投递路径（触发时 push、pending 泵、reconnect drain、claim 轮询、failed sweeper）汇聚到 `tryDeliver` / `ClaimForTarget`，二者均以 `MarkDispatching` 的条件更新为入口（`internal/run/repository/dispatch_job.go:47`：`state IN (pending, failed)` → `dispatching`，返回 RowsAffected）。PG 单行 UPDATE 具原子性，对同一 job 两并发调用至多一方 RowsAffected=1；败者得 0 即退出。CAS 前的 `GetByID` 读仅为快速路径，CAS 重验状态，TOCTOU 无害。∎

### A2 反例：离线轮次消耗重试预算

- `MarkDispatching` 对每次 CAS 赢家**无条件** `attempts = attempts + 1`（含最终走 `ErrNoRunner → MarkPending` 的轮次）；
- `MarkPending`（dispatch_job.go:70）只置回 `state=pending`，**不回滚 attempts**；
- 死亡判定 `newAttempts := job.Attempts + 1; newAttempts >= MaxDispatchAttempts(10) → dead`（pipeline_run.go `tryDeliver`）。

**触发场景**：抖动目标（连接在 `HasLocalConn` 判定与 WS write 之间掉线，或连接表残影）连续 10 轮 ErrNoRunner → attempts=10 → 第 11 轮任意**一次**真实瞬态失败立即判 dead——名义预算 10 次实际只兑现 1 次，违反 ADR-002 决策 A「重试预算只计真实投递失败」。**修复方向**：`MarkPending` 同步 `attempts = attempts - 1`（回滚本轮占用），或 `MarkDispatching` 由调用方声明是否计预算。

### A3 反例：CAS 赢家窗口 = 永久丢失（at-most-once after CAS）

CAS 赢家后续序列为「WS write / claim HTTP 响应 → MarkDispatched」，该序列无原子性且无事后回收：

1. **crash 窗口**：hub 在 WS write 之后、`MarkDispatched` 之前崩溃 → job 滞留 `dispatching`。全库 `DispatchJobDispatching` 消费方仅 2 处（写入方自身 + Redispatch 的 in-flight 检查），**无收割器**；`ListPending` / `ListPendingByTarget` / `ListDueRetry` / claim 均不回收 dispatching 态。
2. **响应丢失**：`ClaimForTarget`（pipeline_run.go）在 HTTP 响应序列化**之前**就 `MarkDispatched`——响应在网络中丢失则 runner 永不知情；push 路径 `WriteJSON` 成功仅代表字节进内核缓冲，TCP black hole 下同样成立。
3. **人工恢复也被堵死**：Redispatch 对 `dispatching/dispatched` 态直接返回「已投递」（pipeline_run.go:1536），运维无法重投，只能整条 run 重跑。

即安全不变量 A1 成立的代价是「CAS 赢家之后至多一次、可能零次」。**修复方向**：① dispatching 超龄收割器（> N×投递超时 → 回 failed 烧预算）+ MarkDispatched 改为 runner ack 后落库（runner 回流协议已有 status 通道）；或 ② 接受 at-most-once 并在文档显式声明 + run 级超时默认开启兜底。

## B. 并发与协调（coordination，shared/hub/features/coordination-design.md）

| # | 不变量（形式化） | 机制 | 判定 |
| --- | --- | --- | --- |
| B1 | 租约互斥：同一 key 任一时刻至多 1 个有效持有者 | `coord_leases`：INSERT ON CONFLICT → SELECT FOR UPDATE → 条件覆写，单事务 | **PROVEN** |
| B2 | O-41 并发上限：pipeline 活跃 run 数 ≤ `RUN_CONCURRENCY_LIMIT` | check-then-act（无事务/锁） | **COUNTEREXAMPLE** |
| B3 | sweepGate 单实例性：后台 sweep 同 tick 至多一实例执行 | 租约驱动 gate() 每 tick 前置检查 + sweep 操作幂等（复用 CAS） | **PROVEN（最终一致）** |

### B1 证明

`LeaseStore.Acquire`（lease.go:37）全程单事务：① `INSERT ... ON CONFLICT (key) DO NOTHING` 收敛并发首抢为单行；② `SELECT ... FOR UPDATE` 行锁串行化所有竞争者；③ 锁内条件判定 `holder==identity || holder=="" || expired` 后覆写。check-then-act 在 FOR UPDATE 保护下无竞态窗口；过期判定用 DB `now()`，无应用时钟漂移。`Release` 带 `WHERE holder=?` 条件，属幂等让位。∎

### B2 反例：并发触发超限过账

`resolveStartPhase`（pipeline_run.go:567）在**任何持久化之前**读 `CountActiveByPipeline` 判 Forbid/Queue——典型 check-then-act：两个并发 trigger 都读到 active=N-1 → 双双通过 → 活跃 run 达 N+1。PG READ COMMITTED 下读与后续 INSERT 之间无隔离保障。**低危**（上限为软性治理值，超限量=并发触发数-1），但形式上不变量不成立。**修复方向**：pipeline 维 advisory lock 包裹「计数+插入」，或 partial unique index（限=1 时可用），或 serializable 隔离。同型竞态存在于 `SweepQueued` 唤醒路径。

### B3 论证

gate 检查与执行之间存在租约转移窗口（检查时是主、执行时已易主），理论上双主可同 tick 各跑一轮；但 sweep 全部操作经 A1 同型 CAS / 条件更新收敛，重复执行无害，属**最终一致的单实例性**而非强互斥。15s tick 对 10s TTL + 2s 续约，实际窗口概率可忽略。∎

## C. 数据与过程约定（登记待验证）

| # | 不变量 | 现状 | 判定 |
| --- | --- | --- | --- |
| C1 | AutoMigrate 只加不删（schema SSOT 单向演进） | 无机制强制，靠 review | **CONVENTION** |
| C2 | run 终态不可逆（phase 一旦终态不再迁移） | hub 侧全部相位写（ApplyStatus/超时清扫/唤醒/取消/Redispatch）走 `WHERE phase` 条件更新，终态吸收由 DB 级守卫保证 | **VERIFIED**（2026-12-14 收口） |
| C3 | 防自审 + 生产环境强制审批 fail-closed | handler 比对 + guard，未逐行验证 | 待验证 |
| C4 | 制品/日志 GC 只删「终态 + 超龄」双保险 | retention artifact GC 先删对象后删行（失败留行重试）；task_run_logs 随 run GC 一并清理；Cancelled 拼写已对齐 runnerproto 常量 | **VERIFIED**（2026-12-14 收口） |
| C5 | 存储后端标识 fail-closed（`.store-id` 与 DB 比对不符拒启） | object-storage-switch §6/§7 记载 | 待验证 |
| C6 | hub 唯一权限权威（主体=token `sub`，KC 仅身份） | 架构裁定，全局成立 | **CONVENTION**（架构级） |

## 变更历史

| 日期 | 变更 | 触发 |
| --- | --- | --- |
| 2026-12-14 | C2/C4 判定升级为 VERIFIED：run 相位写收口为条件更新原语；retention 补齐 blob 删除与 task_run_logs GC | 全仓代码审计（hub#6/#11/#20） |
| 2026-12-08 | 首版清单：下发链 A1-A4、协调 B1-B3 完成证明或反例实锤（A2 离线烧预算、A3 CAS 后丢失窗口、B2 并发超限）；C 组 6 项登记待验证 | 用户指令「找出所有隐含不变量，形式化证明或找反例」 |
