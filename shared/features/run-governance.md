> **来源**：行为规格唯一权威（原 plans/release-governance.md、plans/target-runtime.md 草案已随 O-38/O-39/O-41 落地删档，裁定记录见 UNIMPLEMENTED-ANALYSIS-2026-10-23（已删档，git 历史可查））；API 契约以 [shared/API-REFERENCE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md) 为准。
> **拆分说明**：本文件是**行为规格**（运行治理三件套如何工作：可部署版本来源、运行级超时、同 pipeline 并发/排队）；设计起草证据与钢人记录见 UNIMPLEMENTED-ANALYSIS-2026-10-23（已删档，git 历史可查）。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 shared 域的 ADR（`shared/ADR-*.md`）与 [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 1. 问题与目标

运行治理三缺口：① canary 回滚到指定版本缺目标来源（制品库里的"可部署版本"没有只读端点）；② 长尾/卡死 run 无自动终止，占住 target 与配额；③ 同 pipeline 可无限并发 trigger，资源争抢与重复部署冲突无约束。

**核心方案**：① 制品行只读端点 `GET /components/:id/versions` 供回滚选版；② 触发体可选 `timeoutSeconds` + hub 侧超时清扫 ticker（默认关闭）批量置 Failed；③ pipeline 定义层 `concurrency_policy`（allow/queue/forbid）在 `CreateRunWithQuota` 事务内判定：pipeline 行锁串行化同 pipeline 并发触发，配额计数与 run 行、seed 的 task/approval 行同事务提交（forbid 超限 409、queue 落 `PendingQueue` + held job，由统一 ticker 唤醒）；seed 失败整体回滚，不留下没有 task 行的 run。

## 2. 可部署版本（O-38）

- `GET /components/:id/versions`：返回组件**可部署版本**列表（新→旧）。数据源 = `artifacts` 表中该组件 `cleanup_state<>'pending_deletion'` 的制品行，按版本去重、每版取最新一条；非全历史、非 pipeline 结构快照。
- 限流参数：`?limit=` 默认 50、上限 100（超过夹取，非 400——与 pipeline versions 端点的"超限 400"语义**不同**，前者是分页窗口、本端点是展示上限）。
- 响应项：`{ version, publishedAt, source: "artifact", artifactRef }`。
- 消费方：console 灰度控制台「回滚到指定版本」的目标选择器（契约：`console/features/ui-09-backend-deps-api-contract.md` 附 A · N-33）。

## 3. 运行级超时（O-39）

- **字段链**：触发体可选 `timeoutSeconds` → `TriggerRequest.TimeoutSeconds` → `PipelineRunSpec.TimeoutSeconds`（runnerproto 既有协议字段）→ `pipeline_runs.timeout_seconds`（迁移 0021）。`0`/缺省 = 不限。
- **计时口径**：`COALESCE(start_time, created_at) + timeout_seconds`——run 未被 runner 领取（仍 Pending）也计时，从创建时刻起算。
- **清扫作业**：hub `SweepRunTimeouts`（ticker `RUN_SWEEP_INTERVAL`，默认 **0=关闭**，与 `ARTIFACT_GC_INTERVAL` 同款"会改状态的作业不由部署悄悄打开"约定）把超时且非终态的 run 批量置 `Failed`，`Message=PipelineRunTimeout`（无独立 reason 列，前端按 Message 展示"超时失败"），写 `CompletionTime`。终态写走相位 CAS（`WHERE phase IN 非终态`）：快照与写回之间已回流真实终态的 run 更新零行被跳过，失败通知只在实写时发出。
- **副作用链**：与任何其他终态转换一致——finished-hook（trigger 评估）与通知订阅 sink 照常触发，panic 隔离。
- **边界**：清扫是 hub 侧软终止——不向 runner 发 cancel、不清理 runner 在途任务容器；runner 侧任务结束后回报的状态被 ApplyStatus 的终态幂等短路丢弃（run 已 Failed 不再改写）。

## 4. 同 pipeline 并发/排队（O-41）

- **策略落点**：pipeline 定义层（`pipelines.concurrency_policy`，迁移 0023），非每次 trigger。三枚举：`allow`（默认，行为与历史完全一致）/ `queue` / `forbid`。空值归一为 `allow`；非法值在 pipeline Create/Update 即 400。
- **容量口径**：活跃 run = `Pending` + `Running` + `WaitingApproval`。**`PendingQueue` 不占容量**（排队 run 不占坑，否则前序终态后永远无空位可唤醒）。上限 N = `RUN_CONCURRENCY_LIMIT`（默认 4）。
- **守卫时机**：`createRun` 内、任何持久化之前——
  - `forbid`：活跃数 ≥ 1 → `409 + {reasons}`（`ERR.09xx...`），不留半个 fan-out（多 target fan-out 下第一个 target 成功、后续 forbidden 时整体回滚不发生——守卫在 per-target createRun 层，fan-out 前序成功行保留）。
  - `queue`：活跃数 ≥ N → 新 run 直接落 `PendingQueue` 阶段（迁移新增运行阶段，非终态），其首个 dispatch job 落 **held** 态：executor 领取扫描（`ListPendingExec`）与 `MarkDispatching` 均按 state 过滤跳过 held，不会被拉起。
- **唤醒**：`SweepQueued`（与超时清扫同一 ticker）按 pipeline 分组，从最老排队 run 开始补足容量：run 回 `Pending` + held job 释放为 `pending`，之后由 executor 领取扫描拉起。promote 与排队取消同为 `PendingQueue` 相位 CAS，先到先得：取消赢则清扫跳过（不再有僵尸 Pending run 占配额），promote 赢则取消请求落到活跃 run 路径；held job 释放失败回滚 promote，下一轮重试。
- **排队 run 的取消**：`POST /runs/:id/cancel` 对 `PendingQueue` 为 **hub 侧本地终态**（未派发、无 runner 在途工作）：直接置 `Cancelled` + held job 退役（dead），不需要 runner 在线。
- **runner 感知面**：`PendingQueue` 是 hub 侧状态机概念，runner 永远收不到 PendingQueue 的 run（held job 不投递）；runner 状态机/协议零改动。

```mermaid
stateDiagram-v2
    T["触发 createRun（守卫在持久化前）"] --> Pending : allow 或 queue 未满
    T --> PendingQueue : queue 且活跃≥N，job 落 held
    T --> [*] : forbid 且活跃≥1，返回 409
    PendingQueue --> Pending : SweepQueued 唤醒，held 释放
    PendingQueue --> Cancelled : cancel（hub 本地终态，held 退役）
    Pending --> Running : 正常派发
    Pending --> Failed : 超时清扫（Running/PendingQueue 同样适用）
    Running --> 终态
```

## 5. 验证 gate

- 单测（`internal/run/service`）：forbid 第二次触发 409 且不落库；queue 排队落 PendingQueue + held job、前序终态后 SweepQueued 唤醒回 Pending 并释放 job；超时清扫只打超时非终态 run（新鲜/无超时 run 不动）。
- 全量：hub `go build`/`vet`/`test` + `gofmt -l` 全绿（31 包 ok）。
- 静态契约：`API-REFERENCE.md` 已登记 `concurrencyPolicy` / `timeoutSeconds` / `/components/:id/versions` / PendingQueue 语义。

## 6. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-14 | O-41 配额判定收进 `CreateRunWithQuota` 事务（pipeline 行锁 + 计数 + run/seed 行同提交，消灭 count/create TOCTOU 与 seed 失败僵尸 run）；O-39/O-41/取消/Redispatch 的相位写全部改为 `WHERE phase` 条件更新（终态吸收，并发写方不再互相覆盖）；触发 fan-out 部分失败时对已建 run 走 CancelRun 补偿；状态回流 ApplyStatus 走终态吸收 CAS，重放终态帧不再重复触发 finished 事件/通知 | 全仓代码审计发现多写方全行覆盖竞态（hub#5-#8），按第一性原理收口为条件更新原语 |
| 2026-10-26 | 首次成文：O-38/O-39/O-41 行为规格，随代码落地（hub 31 包 gate 绿）。 |
| 2026-12-04 | 文档优化：§1 补核心方案结论行；§4 补并发策略状态图。 |
