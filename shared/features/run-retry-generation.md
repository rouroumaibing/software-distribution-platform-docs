# 任务重跑可见性设计（TaskRun UID 代际）

> **状态**：已批准并落地（hub issue #30；runner/hub/console/docs 四仓 CI 绿 + 本机 kind e2e 绿）。范围：Failed run 的任务级重跑（console「重跑任务（含下游）」入口）在控制面的可见性、历史保留，以及重跑代际的 per-run token 换发。run 级 redispatch 已有正常工作的 Failed→Pending CAS，不在本次改造范围；自动重试、阶段级重试不在范围内。

## 1. 问题陈述

### 1.1 用户交互现状（代码核实）

| 入口 | 位置 | 显示条件 | 语义 |
|---|---|---|---|
| `↻ 重新投递` | console `RunMonitorTab.vue:305`（run 详情顶部） | `run.phase === 'Failed'` 或有 message | redispatch：整条 run 复位重投（已有 Failed→Pending CAS，`pipeline_run.go:2044`） |
| `↻ 重跑任务（含下游）` | console `RunMonitorTab.vue:384-385`（任务详情面板） | 任务 phase ∈ Failed/Skipped（`utils/run.ts:24-28`） | rerun：该任务 + DAG 传递下游，本次改造对象 |

**stage 层没有任何操作**：stage 在 console 是 `stageGroups` computed 的展示分组（`RunMonitorTab.vue:198-204`），在 hub 是 `task_runs.stage_name` 反规范化快照（`internal/run/models/task_run.go:21-27`），不是实体、没有状态、没有端点。「阶段重试」在系统里不存在。

### 1.2 现状缺陷

对 Failed run 点「重跑任务」：runner 侧完整执行（`rerun_handler.go:79` 按 `DependsOn` 算传递下游 → 删目标与下游 TaskRun → DAG 重建执行），但 hub 侧 `pipeline_runs` / `task_runs` 永远停在 Failed、completion_time 冻结——**控制面完全看不到新尝试**。

机理：hub 的 status reflux 是终态吸收设计（`internal/run/service/pipeline_run.go:170-176` `terminalRunPhases`，run 进 Failed 后拒绝一切后续帧）；rerun 端点（`run_control.go:133`）只投递 dispatch job、不翻转 run phase；runner 的 revive 帧（Running）到达时被 rows:0 吸收。两条守卫合起来锁死重跑语义。

**第二处缺陷（凭据失效，本次一并修）**：rerun 走 `enqueueControlJob`（`pipeline_run.go:1636`），不经 `enqueueDispatch` 的 `runTokenMinter.Mint`（`pipeline_run.go:1547`），因此不铸新 token；runner 的 rerun handler 只删 TaskRun、不碰 `pr.Spec`（`rerun_handler.go:65-85`），reconciler 重建时 `buildTaskRun` 从 `pr.Spec.HubRunToken` 继承首次 apply 的旧 token（`pipelinerun_controller.go:474`）。旧 token 的 `exp` 是首次 dispatch 时刻定的（TTL 24h，`runtoken.go:49`），且签发端 `DeclaredKeysForRun` 在 run 终态直接返回 "run token dead"（`pipeline_run_params.go:264-265`）。结果：重跑任务即便被执行，其制品上传会因 token 已死/已过期而 401。仅靠 D4 的 phase 翻回 Running 只解决了终态拒绝这一半——token 的 `exp` 与"同一身份跨代复用"问题需要换发新 token 才能解决。

### 1.3 被否决的路线（决策推理链保留）

| 方案 | 否决理由 |
|---|---|
| 摘按钮 + skip 用例（简化） | 「等真实反馈再激活」是冷启动死锁；redispatch 会重跑全部成功任务、有同名制品覆盖风险；终态可逆已是既成事实（redispatch CAS）；与用户「成熟形态、不返工」目标相反 |
| 新增 `attempt` 整数计数器 + annotation（初稿） | 第一性审视发现三处过度设计：①代际身份用自增计数器，需 hub/runner 双副本同步与 reset 规则；②task_runs 每代一行破坏 6 处 `GetByRunAndTaskName` 不变量、StageProgress 聚合、三个外键（审批/rollout/approval）；③CRD annotation / 协议字段 / 混版兜底全是派生复杂度。K8s 已提供天然代际标识——TaskRun CR UID |

## 2. 第一性原理与设计决策

**根本问题**：如何区分「同一个逻辑任务的多次执行」，且不对现有消费者（审批、进度、控制命令、状态投影）制造语义分裂？

**答案**：代际身份不是造出来的新数字，而是 **TaskRun CR 的对象身份**。K8s UID 在对象删除重建时必然变化、全局唯一、由系统保证；runner 的 rerun handler 恰好就是「删 TaskRun → 重建」（`rerun_handler.go:26`），每次重跑天然产生新 UID。

| 决策 | 内容 | 依据 |
|---|---|---|
| D1 身份 | 用 TaskRun CR UID 做代际身份；不新增 attempt 计数器 | UID 原生唯一、重建即变；避免双副本同步与 reset 歧义 |
| D2 当前态/历史分离 | `task_runs` 保持一任务一行原地更新（当前态）；新增 `task_run_attempts` 事件表记录每代快照 | 6 处 `GetByRunAndTaskName`、StageProgress 聚合、三个外键全部零改动；历史只读新表 |
| D3 协议 | 状态帧 `TaskRunStatusSummary` 加一个可选 `UID` 字段（`json:"uid,omitempty"`）；不加 CRD spec 字段、不加 annotation | UID 是 metadata 原生字段；CRD spec 是执行规范，不该承载审计元数据；#28 的 CRD pruning 坑彻底绕开 |
| D4 reflux | UID 比对：帧 UID ≠ 当前行记录 UID → 旧代帧丢弃；== → 正常回流；run 层先 CAS Failed→Running 解锁终态 | 终态吸收防同代乱序，UID 防跨代污染，两层各司其职 |
| D5 展示 | 「第 N 次执行」由 `task_run_attempts` 按首次上报顺序派生，不作为权威字段存储 | 展示值是派生量，不应成为一致性负担 |
| D6 凭据换发 | rerun 时 hub 重新 `Mint` 一张 per-run token 随 rerun payload 下发，runner 写回 `pr.Spec.HubRunToken`；重建 TaskRun 继承**新** token | 旧 token 的 `exp` 与首次执行绑定、且终态即 dead；重跑是新代执行，必须拿新身份，否则制品上传 401 |

**D6 第一性说明**：token 是"一次执行的短期身份"，不是"一个 run 的永久身份"——`Mint` 每次生成全新 `jti` 与 `iat/exp`（`runtoken.go:85-103`）。首次 apply 发一张、run 终态作废；重跑是一次全新执行，理应重新发一张。否决"只靠 D4 翻回 Running 复用旧 token"：①旧 token 的 `exp` 不会因 phase 翻转而重置，长 run 重跑时可能已过期；②跨代复用同一 `jti` 破坏机器身份的审计语义；③per-run token 的设计前提就是"随每次 dispatch 铸造、run 结束即死"，rerun 走的是另一条入队路径，复用首代 token 是对该前提的违反。代价是 rerun payload 多一个字段、runner handler 多一次 PR patch，均在既有能力内。

**边界说明**：redispatch 重发同名 apply job，runner 对同名 PipelineRun CR 幂等跳过（`apply_handler.go:86-95`），不产生新 UID——因此 run 级代际不用 UID 建模，保持现状 CAS。**但需澄清一个相邻事实**：redispatch 并非重新构造 payload，而是直接复制 `last.Payload`（`pipeline_run.go:2015-2023`），其中 `runToken` 就是首次 dispatch 的旧 token——它不走 `enqueueDispatch`、不重新 `Mint`。redispatch 的 Failed→Pending CAS 解除了终态拒绝（token 不再是 dead），却没有刷新 token 的 `exp`，长 run 重投仍可能撞上过期 token。本次 D6 聚焦任务级 rerun；redispatch 是否一并换发 token 列为本设计暴露的新问题，待范围裁决（§8）。

## 3. 关键现状事实（设计约束）

| 事实 | 位置 |
|---|---|
| `RetryCount` 全链路已存在：CR status → 状态帧 → `task_runs.retry_count`；语义=同一 CR 内自动重试次数，rerun 时清零 | runner `api/v1alpha1/taskrun_types.go:113`、`taskrun_controller.go:154-160/296`；hub `runnerproto/status.go:13`、`repository/task_run.go:57/72` |
| 状态帧 `StatusUpdatePayload.Tasks[]` 的每个 summary 目前只带 CR 名（`TaskRunRef: tr.Name`），无 UID | runner `pipelinerun_controller.go:385`、`gateway_payloads.go` |
| `GetByRunAndTaskName` 有 6 处调用：rerun 校验、审批记录、reflux、状态上报、参数解析、rollout 控制 | hub `run_control.go:143`、`pipeline_run.go:896/1029/1054/1198`、`pipeline_run_params.go:171` |
| `StageProgress` 用 `ListByPipelineRunID` 全量聚合 task_runs 算阶段进度 | hub `pipeline_run.go:1904-1945` |
| 三个外键指向具体 task_run 行：`approval.TaskRunID`、`pipeline_approval.TaskRunID`、`rollout_run.TaskRunID` | hub `internal/run/models/approval.go:13`、`pipeline_approval.go:18`、`rollout_run.go:16` |
| hub 按 `(cr_name, target_id)` 路由状态帧到 run | hub `repository/pipeline_run.go:89-93` |
| 最新 migration 编号 0023 | hub `migrations/` |
| token 只在 apply 的 `enqueueDispatch` 铸造（best-effort，`apply.RunToken==""` 才铸）：`runTokenMinter.Mint(runID, now)` | hub `pipeline_run.go:1542-1553` |
| `Mint` 每次生成新 `jti` 与 `iat/exp`（TTL 24h）；`Verify` 校验签名/aud/exp，phase 终态作废由调用方负责 | hub `runtoken.go:49/85-103/108-127` |
| rerun 走 `enqueueControlJob`，payload 无 token 字段，不经铸造 | hub `run_control.go:147-157`、`pipeline_run.go:1636`；payload `runnerproto/payload.go:99-104` |
| runner apply handler 把 token 写入 `pr.Spec.HubRunToken`；重建 TaskRun 从该 Spec 字段继承 | runner `apply_handler.go:78-80`、`pipelinerun_controller.go:474` |
| 签发端点 `DeclaredKeysForRun` 对终态 run 返回 "run token dead" | hub `pipeline_run_params.go:258-265` |
| redispatch 复制 `last.Payload`（含旧 `runToken`），不走 `enqueueDispatch`、不重新铸造；只做 Failed→Pending CAS | hub `pipeline_run.go:2015-2023/2044-2049` |
| token 协议字段 `RunToken` 有 hub/runner 双定义，靠 JSON tag 对齐 | hub `runnerproto/payload.go:51` ↔ runner `gateway_payloads.go`（`ApplyPipelineRunPayload`） |

## 4. 详细设计

### 4.1 数据模型（hub）

- 新增 `task_run_attempts` 表：`id uuid PK` / `task_run_id uuid`（指向 task_runs 当前行）/ `uid string`（TaskRun CR UID，index）/ `phase` / `exit_code` / `retry_count` / `start_time` / `completion_time` / `message` / `operator` / `created_at`。唯一约束 `(task_run_id, uid)` 保证同一代只记一次。
- `task_runs` 新增 `uid string not null default ''`（当前代 TaskRun CR UID），用于帧比对。migration 0024 加列；存量行 uid='' 时按 CRName 比对直到第一次新帧写入（升级兼容）。
- `task_runs` 其他字段、唯一性、外键关系不变；`retry_count` 语义不变。

### 4.2 协议（双向）

**runner → hub**：

- `TaskRunStatusSummary` 增加 `UID string json:"uid,omitempty"`。runner controller 构造 summary 时从已持有的 TaskRun 对象读 `tr.UID`（`pipelinerun_controller.go:385` 附近，零额外 API 调用）。
- 老 runner 不发 uid → hub 按旧逻辑处理（不阻断升级）。

**hub → runner（D6）**：

- `RerunTaskPayload` 增加 `RunToken string json:"runToken,omitempty"`。hub 受理 rerun 时铸造的新 token 随该 payload 下发，走已鉴权的 claim/pull 通道（与 apply token 同级安全，不落日志、不落注解）。
- **协议双定义同步**：hub `runnerproto/payload.go:99-104` 与 runner `api/v1alpha1/gateway_payloads.go:104-109` 各有一份 `RerunTaskPayload`，靠 JSON tag 对齐、无编译期检查——加字段必须两侧同时改，并跑 `hack/protocol-contract` 契约 gate（既有机制）。`uid` 字段同理（`runnerproto/status.go` ↔ `gateway_payloads.go`）。老 hub 不发 runToken → 老 runner 侧零值不写回、TaskRun 继承旧 token（混版不阻断，见 §5）。

### 4.3 hub 行为

- **rerun 端点**：受理时 ① CAS run `Failed → Running`（复用 `phaseCASStore.TransitionPhase`；CAS rows:0 → 409 并发冲突），使后续状态帧不再被终态吸收；② best-effort `runTokenMinter.Mint(runID, now)` 铸一张新 token 写入 `RerunTaskPayload.RunToken`（失败降级：token 留空、warn 记录，runner 侧继承旧 token，等同 D6 缺失时的行为）；③ dispatch job 的其他内容不变。
- **代际门前置（关键）**：代际判定必须放在 `ApplyStatus` 的 `ApplyStatusFrame` **之前**（`pipeline_run.go:966`），不能只放在 `SaveStatus`。现状 `ApplyStatusFrame` 用 `WHERE phase NOT IN terminal` 守卫 run phase，且 `n==0` 时**整个 Tasks 循环直接 return**（`pipeline_run.go:970-973`）——若把代际门放在 SaveStatus，旧代尾帧仍可能先写坏 run phase 或触发 n==0 丢帧。正确顺序：在 `ApplyStatusFrame` 前用帧内 UID（或 run 已 CAS 为 Running + UID 比对）判定该帧归属当前代；旧代帧整帧丢弃；新代帧才进入 phase 更新与 `SaveStatus`。
- **reflux**：`SaveStatus` 收到 summary.uid 时，与 task_runs.uid 比对：不同 → 判定为新代，把旧代快照写入 `task_run_attempts`（若尚未写），更新 task_runs 的 uid/phase/timing 为新代；相同 → 原地更新当前态（现有逻辑）。
- **历史查询**：新增 `GET /runs/:id/tasks/:name/attempts`（仅读新表）；现有所有接口默认返回当前态，行为不变。

### 4.4 runner 行为

- **rerun handler（D6）**：删目标与下游 TaskRun 后，把 payload 中的新 `RunToken` 写回 `pr.Spec.HubRunToken`（与现有 PR 注解 patch 合并为同一次 `MergeFrom` patch；token 只入 Spec 字段，不进注解、不进日志）。这样 reconciler 重建 TaskRun 时 `buildTaskRun` 从 Spec 读到的就是新 token（`pipelinerun_controller.go:474`）。~~payload 无 token 时不写 Spec，TaskRun 继承旧 token~~ **【已废止，见变更历史】**：现为无条件写回（空 token 不继承旧值），且 hub 侧铸造失败直接 fail-fast 不下发。
- **删 TaskRun 的既有语义保留**：删目标是 `hasFailedTask()==false` 的成立前提（`rerun_handler.go:63-64` + `pipelinerun_controller.go:188`），也是让 rerun 取 `list.Items[0]` 不产生多代歧义的保证——本设计不保留旧代 TaskRun CR，历史只存 hub 侧 `task_run_attempts`，故既有问题 3/4（多代共存、失败现场与 DAG 推进冲突）在本方案下不成立。
- controller 构造 `TaskRunStatusSummary` 时附带 UID；自动重试计数 `RetryCount` 行为不变。

### 4.5 console 行为

- 任务详情页增加「执行历史」区（读新端点，展示第 N 次 / phase / 时间 / operator）；默认视图不变。
- 两个重试按钮同区标注语义：重新投递 = 整 run / 重跑任务 = 该任务及下游。stage 仍为展示分组，不新增操作。

### 4.6 测试与 gate

| 层 | 内容 |
|---|---|
| hub | `go build` / `go vet` / `go test -race ./...`；新增 UID 比对、代际门前置（ApplyStatusFrame 前）、历史表写入、并发 rerun CAS、rerun 新 token 铸造与 payload 填充单测 |
| runner | `go build` / `go vet` / `go test ./...`；summary UID 填充、rerun handler 写回 `pr.Spec.HubRunToken`（含 token 不落注解/日志断言）单测 |
| console | `pnpm build` + smoke；执行历史视图用例 |
| docs | `sync.py --check`；API 契约与状态机文档同步；`hack/protocol-contract` 双定义一致性 gate |
| pytest | 现有 `test_failed_run_task_rerun_starts_new_attempt` 转绿；新增 redispatch 回归、双 rerun 409、旧代帧丢弃、老 runner 兼容（无 uid）、历史端点、**rerun 后任务上传制品成功（验证新 token 生效）** 六类用例 |

## 5. 二阶三阶影响

| 影响 | 性质 | 处置 |
|---|---|---|
| run 翻回 Running 后，终态事件每代各发一次，审计/通知消费者需幂等 | 既有事实（redispatch CAS 已使终态可逆） | 核对通知与审计消费者幂等性 |
| `task_run_attempts` 历史表增长 | 新增存储，当前态查询零影响 | 复用现有 GC 骨架设保留期 |
| 并发双 rerun（CR 删/建竞态） | 新增边界 | rerun 端点 CAS 409；历史表 `(task_run_id, uid)` 唯一兜底 |
| 老 hub + 新 runner 混版 | 部署边界 | uid 为 omitempty，老 hub 忽略未知字段；发布纪律 hub 先行 |
| 审批/rollout 外键指向当前 task_runs 行不变 | 设计收益 | 三个外键与 StageProgress 零改动，避免初稿最大风险 |
| runner 的 rerun 删 TaskRun 导致失败现场（pod 日志）销毁 | 既有行为，本设计不改 | 日志由 `task_run_logs` 按 task_run_id 留存；若需按代关联，后续在历史表加 logs_ref |
| 新 token 写入 `pr.Spec.HubRunToken` | D6 新增写入点 | Spec 字段非注解、非日志；沿用 apply handler 已有写入模式（`apply_handler.go:78-80`）；不在 Spec snapshot annotation 中出现 |
| 新 token 走 rerun job payload（落 `dispatch_jobs`） | 既有 apply 也把 token 落 payload | token 已在 apply payload 落过库，安全边界不变；可见性限于有 `dispatch_jobs` 读权限者；TTL 24h + 终态作废兜底 |
| 老 runner + 新 hub：不识别 `runToken` 字段 | 混版边界 | JSON 未知字段宽容，runner 继承旧 token + D4 phase 翻转可解终态拒绝，但旧 token exp 问题仍在——升级纪律 hub 先行、runner 紧随 |
| ~~rerun 铸造失败的降级~~ | ~~best-effort（与 apply `enqueueDispatch` 同策略）~~ **【已废止，见变更历史】** | ~~token 留空 + warn；runner 继承旧 token~~ → 现为 fail-fast：铸造失败即报错、不重投，无定稿 release 无需兼容老 runner |

## 6. 实施顺序与验收

1. hub 数据模型 + migration 0024 + 代际门前置 + reflux + rerun 端点改造（CAS + 新 token 铸造） → hub gate + CI
2. hub/runner `RerunTaskPayload` 双定义加 `runToken` + `TaskRunStatusSummary` 双定义加 `uid` → `protocol-contract` gate
3. runner summary UID + rerun handler 写回 Spec token → runner gate + CI
4. console 执行历史视图 → console gate + CI
5. docs 契约同步 → sync gate
6. pytest 用例补齐 → 本机全栈重部署 → e2e 全绿（含 rerun 后任务上传制品）
7. 回填 #29（缺陷①②关闭，本设计文档链接）

**验收判据**：Failed run 的任务重跑后 hub 可见新执行完成并回流终态；历史表记录每一代；旧代帧不污染当前态；重跑任务持有新 token（`jti` 与首代不同）且制品上传成功；并发与混版边界用例绿；四仓 CI 绿；本机 e2e 绿。

## 7. 风险与回滚

- migration 0024 只加列/新表，可 `DROP` 回滚；老 hub 忽略新 wire 字段（JSON 未知字段宽容）。
- 若 UID 比对在 e2e 中出现不可收敛问题，降级预案：保留历史表与展示，reflux 退回「rerun 端点 CAS + 终态吸收」最小修复，控制面可见性仍优于现状。
- ~~token 换发为 best-effort：铸造失败不影响 rerun 主流程，降级到继承旧 token~~ **【已废止，见变更历史】**：现为铸造失败即 fail-fast（不继承旧 token）。若 e2e 发现新 token 未生效，先查 payload 双定义一致性与 runner 写回 Spec 的 patch 是否命中，再决定是否改铸造策略。

## 8. 裁决结果：redispatch 换发（已纳入）

全链路核实时发现一条裁决时不存在的新事实：**redispatch（整 run 重投）也不换发 token**——它复制上次 dispatch 的 `last.Payload`（`pipeline_run.go:2015-2023`），token 是首次的旧 token；它只做 Failed→Pending CAS 解除终态拒绝，没刷新 token 的 `exp`。所以"run 级重投已有正常工作的 token"这一隐含前提不成立：短 run 无感，长 run 重投仍可能撞上 exp 过期。

- **裁决（2026-12-15，用户拍板）**：**换发**——D6 扩展到 redispatch。在 `Redispatch` 里解包复制的 `ApplyPipelineRunPayload`，用 `runTokenMinter.Mint` 覆盖 `RunToken` 再回写；best-effort，铸造失败沿用原 payload。实现顺序与 rerun 端点一致（hub 单边铸造，不碰 runner 协议）。

## 9. 实施期收口（D4 措辞自洽化）

实施中发现 §4.3 的 D4 措辞「帧 UID ≠ 当前行 UID → 旧代帧丢弃」不自洽：新代首帧（UID=U2，行仍记 U1）同样满足"≠"，会被误判丢弃。落地的自洽版本用**代际边界标志**区分：

- rerun 端点受理时，`MarkAwaitingGeneration(runID, taskName, operator)` 归档旧代快照（带 operator）并置 `task_runs.awaiting_generation=true`，**保留旧 UID** 作为"出站代际身份"。
- `ApplyStatus` 在 `ApplyStatusFrame` **之前**一次批量查 `AwaitingGenerations(runID)`：帧内任一 task 满足 `awaiting=true 且 frame.UID==outgoing UID` → 判为旧代尾帧，整帧丢弃（不写 run phase、不写 tasks）。
- 新代首帧（UID=U2≠U1）到达 → `SaveStatus` 清 `awaiting_generation`、写入 U2；下游 task 未走 MarkAwaiting，靠 `SaveStatus` 的 UID-diff 幂等归档（`ON CONFLICT DO NOTHING`）。
- 该 flag 是 hub 单边的代际边界信号，不是 attempt 计数器：不引入每代一行、不破坏三个外键、不新增协议字段。代价：run 需处于 awaiting 窗口才能拦旧代尾帧；窗口外的迟到帧退化为 UID-diff 归档（不污染 run phase，因 CAS 已翻 Running 且终态守卫吸收重复终态帧）。

## 变更历史

| 日期 | 决策 |
|---|---|
| 2026-12-15 | 初稿：attempt 计数器 + 历史行方案 |
| 2026-12-15 | 第一性审视后重写：否决 attempt 计数器，改用 TaskRun CR UID 代际 + 当前态/历史分离；redispatch 不在范围（同名 CR 幂等、已有 CAS） |
| 2026-12-15 | 全链路梳理后修正：代际门前移到 `ApplyStatusFrame` 之前；补 D6 rerun 换发新 token（hub 铸造 → payload → runner 写回 Spec）；补协议双定义同步与降级路径 |
| 2026-12-15 | 用户裁决 redispatch 一并换发（§8）；实施期自洽化 D4 措辞：引入 hub 单边 `awaiting_generation` 代际边界标志区分新代首帧与旧代尾帧（§9） |
| 2026-12-15 | **推翻本文档多处 best-effort/降级约定**（§4.4 / §5 风险表 / §7 的"铸造失败继承旧 token"）：用户裁决五仓无定稿 release、无需兼容老 runner，删除 D6 空 token 继承分支改为 fail-fast——hub `RerunTask`/`Redispatch` 铸造失败即报错不重投，runner 无条件写回 spec（空 token 不继承旧值）。正文旧约定保留删除线+「已废止」标注以存决策历史，实现以 runner `1da496b` / hub `5fc907c` 为准。同源治理：#29-D 删除签发端点全局声明集桥（runner-auth.md §4） |
