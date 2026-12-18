# 任务重跑与代际可见性

> **状态**：已落地（hub issue #30）。范围：Failed run 的任务级重跑（console「重跑任务（含下游）」入口）在控制面的可见性、历史保留，以及重跑/重投递的 per-run token 换发。自动重试、阶段级重试不在范围内。

## 1. 问题陈述

### 1.1 用户交互入口

| 入口 | 位置 | 显示条件 | 语义 |
|---|---|---|---|
| `↻ 重新投递` | console `RunMonitorTab.vue`（run 详情顶部） | `run.phase === 'Failed'` | redispatch：整条 run 复位重投 |
| `↻ 重跑任务（含下游）` | console `RunMonitorTab.vue`（任务详情面板） | 任务 phase ∈ Failed/Skipped | rerun：该任务 + DAG 传递下游 |

stage 层没有任何操作：stage 在 console 是展示分组（`stageGroups`），在 hub 是 `task_runs.stage_name` 反规范化快照，不是实体、没有状态、没有端点。

### 1.2 设计要解决的问题

- **控制面可见性**：任务重跑后 hub 的 `pipeline_runs` / `task_runs` 必须反映新执行，不能停在旧的 Failed 记录上。
- **旧代尾帧隔离**：重跑前已在回调通道中的旧执行状态帧，不得把 Failed 写回刚复活的 run。
- **凭据换发**：重跑是一次全新执行，必须持有新铸造的 per-run token；旧 token 的 `exp` 绑定首次投递时刻，且 run 终态即作废。
- **历史保留**：每次重跑前的终态快照要可查询，当前态与历史态分离。

## 2. 设计决策

**根本问题**：如何区分「同一个逻辑任务的多次执行」，且不对现有消费者（审批、进度、控制命令、状态投影）制造语义分裂？

**答案**：代际身份不是造出来的新计数器，而是执行侧任务实例的对象身份——重跑会重建任务实例，对象身份必然更新。hub 只用一个单边标志标记「代际边界」，不引入每代一行。

| 决策 | 内容 | 依据 |
|---|---|---|
| D1 身份 | 代际身份 = 执行侧任务实例的对象身份，经状态帧 `TaskRunStatusSummary.UID` 上报；hub 以 `awaiting_generation` 标志标记代际边界，不新增 attempt 计数器 | 对象身份天然唯一、重建即变；标志只做边界信号，不破坏现有行级不变量 |
| D2 当前态/历史分离 | `task_runs` 保持一任务一行原地更新（当前态）；`task_run_attempts` 事件表记录每代归档快照 | `GetByRunAndTaskName` 的全部调用、StageProgress 聚合、三个外键全部零改动；历史只读新表 |
| D3 协议 | 状态帧 `TaskRunStatusSummary` 带 UID（`json:"uid,omitempty"`）；不加 CRD spec 字段、不加 annotation | 可选字段，老版本不阻断；执行侧从已持有的任务对象读 UID，零额外 API 调用 |
| D4 reflux | 代际门位于 `ApplyStatus` 入口、`ApplyStatusFrame` 之前：帧内任务满足「`awaiting=true` 且 UID 等于归档 UID」则整帧丢弃；新代首帧清标志、写入新 UID；下游任务靠 `SaveStatus` 的 UID-diff 幂等归档 | 终态吸收防同代乱序，代际门防跨代污染，两层各司其职 |
| D5 展示 | 「第 N 次执行」由 `task_run_attempts` 按首次上报顺序派生，不作为权威字段存储 | 展示值是派生量，不成为一致性负担 |
| D6 凭据换发 | rerun / redispatch 均经 `enqueueDispatch` 重新 `Mint` 一张 per-run token 随 payload 下发；铸造失败即 fail-fast，不重投 | token 是「一次执行的短期身份」：每次 `Mint` 生成全新 `jti` 与 `iat/exp`，run 终态作废；跨代复用会撞 `exp` 过期并破坏审计语义 |

**边界说明**：redispatch 复制最近一次 apply job 的 payload 后经 `enqueueDispatch` 换发 token 重新入队；run 级重投不开启新代际（没有任务被单独重置），代际只在任务级 rerun 时开启。

## 3. 关键现状事实（设计约束）

| 事实 | 位置 |
|---|---|
| 状态帧 wire 真源（含 `TaskRunStatusSummary.UID`）；`internal/runnerproto` 为派生快照，经 `go run ./hack/protocol-contract` 对账 | hub `internal/runnerexec/api/v1alpha1/protocol.go` |
| `task_runs` 一任务一行；`UID` 为当前代标识；`awaiting_generation` 由 rerun 端点置位、新代首帧清除 | hub `internal/run/models/task_run.go`、`internal/run/repository/task_run.go` |
| `task_run_attempts` 以 `(task_run_id, uid)` 联合唯一，`ON CONFLICT DO NOTHING` 幂等归档 | hub `internal/run/models/task_run.go`、`internal/run/repository/task_run.go` |
| 三个外键指向 `task_runs` 当前行：`approval.TaskRunID`、`pipeline_approval.TaskRunID`、`rollout_run.TaskRunID` | hub `internal/run/models/approval.go`、`pipeline_approval.go`、`rollout_run.go` |
| `RerunTask`：重置闭包内任务行为 Pending（目标任务 `RetryCount++`）、MarkDead 活跃段、run 翻回 Running、入队 resume 段、`MarkAwaitingGeneration` | hub `internal/run/service/run_control.go` |
| `Redispatch`：复制最近 apply payload，经 `enqueueDispatch` 换发 token 重新入队 | hub `internal/run/service/pipeline_run.go` |
| `enqueueDispatch` 为 dispatch 唯一写入点：mint 失败即拒绝入队 | hub `internal/run/service/pipeline_run.go` |
| 历史查询端点 `GET /runs/:id/tasks/:name/attempts`，按首次上报顺序返回，不含当前代 | hub `internal/run/handler/pipeline_run.go`、`internal/run/service/run_control.go`（`TaskAttempts`） |
| console「执行历史」区：显示「当前第 N 代 · 历史 M 代」 | console `src/views/RunMonitorTab.vue`、`src/api/run.ts` |

## 4. 详细设计

### 4.1 数据模型（hub）

- `task_run_attempts`：`id` / `task_run_id`（指向 `task_runs` 当前行）/ `uid`（与 `task_run_id` 联合唯一）/ `phase` / `exit_code` / `retry_count` / `start_time` / `completion_time` / `message` / `operator` / `created_at`。
- `task_runs.uid`：当前代标识；`task_runs.awaiting_generation`：代际边界标志。
- `task_runs` 其他字段、唯一性、外键关系不变；`retry_count` 语义不变（rerun 时目标任务递增）。

### 4.2 协议

- 状态帧 `TaskRunStatusSummary.UID`（`json:"uid,omitempty"`）：执行侧构造 summary 时附带任务实例 UID；空 UID（老版本）时跳过代际判定，按原有逻辑回流。
- 协议真源为 hub `internal/runnerexec/api/v1alpha1`，`internal/runnerproto` 为派生快照；变更须跑 `go run ./hack/protocol-contract`。

### 4.3 hub 行为

- **rerun 端点（`RerunTask`）**：校验任务属于该 run → `rerunClosure` 计算目标与传递下游 → 闭包内任务行置 Pending、目标任务 `RetryCount++` → 活跃 apply 段 `MarkDead` → run 翻回 Running → `enqueueSegment` 入队 resume 段（经 `enqueueDispatch` 换发 token）→ `MarkAwaitingGeneration` 归档旧代并置标志。
- **代际门（`ApplyStatus`）**：在 `ApplyStatusFrame` 之前批量查 `AwaitingGenerations(runID)`；帧内任一任务满足「已置位 且 帧 UID 等于归档 UID」即判为旧代尾帧，整帧丢弃（不写 run phase、不写 tasks）。查询失败时 fail-open（记 warn，不阻断回流）。
- **新代首帧（`SaveStatus`）**：帧 UID 非空则清 `awaiting_generation`、写入新 UID；若帧 UID 与行 UID 不同且两者均非空，先把旧代快照写入 `task_run_attempts`（`ON CONFLICT DO NOTHING`），并清空旧代 `completion_time`。
- **redispatch（`Redispatch`）**：Failed→Pending CAS 后复制最近 apply payload，经 `enqueueDispatch` 重新铸造 token 入队。

### 4.4 console 行为

- 任务详情面板「执行历史」区读 `GET /runs/:id/tasks/:name/attempts`，展示每代的 phase / 时间 / operator，并显示「当前第 N 代 · 历史 M 代」。
- 两个重试按钮同区标注语义：重新投递 = 整 run；重跑任务 = 该任务及下游。stage 仍为展示分组，不新增操作。

## 5. 二阶影响

| 影响 | 处置 |
|---|---|
| run 翻回 Running 后终态事件每代各发一次 | 既有事实（redispatch CAS 已使终态可逆）；审计/通知消费者需幂等 |
| `task_run_attempts` 历史表增长 | 当前态查询零影响；复用 GC 骨架设保留期 |
| 并发双 rerun | rerun 端点 run 行 CAS 冲突即拒绝；历史表联合唯一兜底 |
| 审批/rollout 外键指向当前 `task_runs` 行 | 三个外键与 StageProgress 零改动 |
| 换发 token 落 `dispatch_jobs` payload | 与 apply 同安全边界：可见性限于有 `dispatch_jobs` 读权限者；TTL 24h + 终态作废兜底 |
| 代际门仅覆盖 awaiting 窗口内的旧代尾帧 | 窗口外迟到帧退化为 UID-diff 归档，不污染 run phase（终态守卫吸收重复终态帧） |

## 6. 验收判据

- Failed run 的任务重跑后 hub 可见新执行完成并回流终态；历史表记录每一代；旧代帧不污染当前态。
- 重跑/重投递的任务持有新 token（`jti` 与首代不同）且制品上传成功。
- 并发 rerun 冲突被拒绝；`go test ./internal/run/service/...` 覆盖 rerun 流程、代际门与历史查询。
