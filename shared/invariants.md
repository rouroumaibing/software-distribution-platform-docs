# 平台隐含不变量清单（机制锚定）

> **方法**：不变量只在存在强制机制（DB 约束 / 条件更新 CAS / 事务隔离 / 租约）时成立；没有机制支撑的「不变量」只是愿望。每条给出形式化陈述、强制机制、证明论证或反例（含代码路径），判定三档：**PROVEN**（机制+论证闭合）/ **COUNTEREXAMPLE**（反例实锤，附修复方向）/ **CONVENTION**（无机制，过程约定，静默违反不可检测）。范围以 hub 控制面核心（下发 / 协调 / 并发）为已验证域，其余域登记待验证。

## A. 下发链（execution rows，hub/features/exec-architecture.md §2）

| # | 不变量（形式化） | 机制 | 判定 |
| --- | --- | --- | --- |
| A1 | 领取安全：任一执行行的 CAS 占用赢家唯一，即 `|{p : p wins MarkDispatching(j)}| ≤ 1` | `MarkDispatching` 条件更新 `WHERE id=? AND state IN (pending,failed)` + RowsAffected 门控；同集群争用由 CAS 收敛，跨集群由协调 Role 门控只放行主集群实例 | **PROVEN** |
| A2 | 行形状完整：每个新 apply 行都带 `exec_kind`（无 `""` 孤儿行） | `enqueueDispatch` 是唯一写入点，`execKindFor` 解析失败即拒绝入队（fail-fast）；Trigger / Redispatch / enqueueSegment 三条上游全部经它 | **PROVEN** |
| A3 | 领取活性：启动失败的行终将被再次领取（`failed` 不是吸收态） | `ListPendingExec` 领取 `pending OR (failed AND next_retry_at <= now)`；`MarkDispatching` 接受两态；attempts 不回滚 | **PROVEN** |
| A4 | 崩溃恢复：hub 在 launch 路径崩溃留下的 `dispatching` 行在 `EXEC_TIMEOUT`（默认 120s）内被回收 | `Executor.ReapTimedOut` 扫 `ListStaleDispatching(now - ExecTimeout)` → Terminate 孤儿 Job → `MarkFailed` 带退避重回领取 | **PROVEN**（窗口内 at-most-once，apply 幂等兜底） |
| A5 | dead 终局性：dead 行永不再领取（除 Redispatch 显式建新行的合法路径） | 唯一领取查询 `ListPendingExec` 只取 pending/failed-due；Cancel / Rerun / 排队取消把活跃行 `MarkDead` 后不再被扫到 | **PROVEN** |

### A1 论证

所有执行行只有一个消费者 `Executor.claimOnce`：`ListPendingExec` 取候选 → 逐行 `MarkDispatching` CAS（`internal/run/repository/dispatch_job.go`：`state IN (pending, failed)` → `dispatching`，`attempts + 1`，返回 RowsAffected）。PG 单行 UPDATE 原子，同一行并发领取至多一方 RowsAffected=1；协调框架的 cluster gate 让备集群实例根本不进入领取循环。CAS 赢家独占 launch；launch 失败走 `MarkFailed`，不释放锁给并发方，而是带退避让**下一次**领取接管。

### A3 论证

`failed` 态带 `next_retry_at`，`ListPendingExec` 的谓词 `(state = pending OR (state = failed AND next_retry_at <= now))` 让到期 failed 行与 pending 行走**同一条**领取路径，无需 sweeper 推回 pending，也无需 `attempts` 回滚——重试预算严格只计真实失败（ADR-002 决策 A 的语义在 exec 通道由「直领」而非「回滚」兑现）。`MaxDispatchAttempts` 耗尽后 `MarkDead`，A5 接管。

### A4 边界

`EXEC_TIMEOUT` 只覆盖 launch 路径（Create Secret + Create Job 两个 API 调用，不含镜像拉取），因此默认 120s。Job 一旦 `MarkLaunched` 进入 `dispatched`，行不再受 reaper 约束——执行耗时由 run 级超时（`SweepRunTimeouts`）兜底，而非 exec 行超时。一个 launch 耗时超过 120s 的慢 API server 会让本轮被判死并重领：孤儿 Job 被 Terminate、行重回 failed，apply 幂等使实际落地的重复轮次坍缩为 no-op。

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
