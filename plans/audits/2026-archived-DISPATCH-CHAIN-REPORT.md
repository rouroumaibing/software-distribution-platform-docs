# 调用链梳理报告 — 流水线任务下发全链路

> **状态**：已归档（RUN-RETRY-GENERATION-DESIGN 已落地为 `shared/features/run-retry-generation.md`，本文件仅保留历史证据）。
> 生成方式：`how-code-chain-work` 完整协议 Phase 0–2（只读梳理，未改任何代码）
> 用途：为 `shared/features/run-retry-generation.md` 提供现状证据，并检出设计遗漏点
> 证据基线：hub / runner 两仓 working tree（2026-12-15）

## Phase 0 任务边界

- **关心的行为**：任务下发主链（Hub 受理 → dispatch_jobs → WS notify / HTTP claim → Runner handler → CR → Job pod）与状态回流链（TaskRun.Status → PipelineRun.Status → status frame → hub reflux）；重点核对重试代际设计要触碰的点。
- **范围边界**：hub + runner 两仓；console 仅作入口旁证，未展开其 UI→API 映射。
- **正确性要求等级**：核心链路，未验证点趋近 0。

## 链路总览

```
console ──POST /runs/{id}/tasks/{name}/rerun──▶ PipelineRunHandler.RerunTask
                                                   │
                                      PipelineRunService.RerunTask
                                       (校验归属，无 phase 翻转 ★)
                                                   │
                                      enqueueControlJob → dispatch_jobs(pending, kind=rerun)
                                                   │
                        ┌──────────────────────────┴──────────────────────┐
                        │ WS notify_jobs 空帧（信号，可丢）                  │ HTTP POST /claims（权威投递）
                        ▼                                                   ▼
             NotifyJobsHandler ─┐                              hub ServeClaim → ClaimForTarget
                                │                              (MarkDispatching CAS → MarkDispatched)
                                └───────────▶ ClaimOnce ──────────────────────┘
                                                   │ kindMessageType(kind) → handler map（动态分发）
                                                   ▼
                                        RerunHandler.Handle
                        (删目标 TaskRun + 打 PR 注解 + 删传递下游 TaskRun)
                                                   │
                        PipelineRunReconciler.applyRerunReviveIntent (Failed→Running)
                                                   │ findRunnableTasks → buildTaskRun → Create TaskRun
                                                   ▼
                        TaskRunReconciler → JobBuilder.Build → Create Job → pod
                                                   │ status frame (TaskRunRef=CR name)
                                                   ▼
                        hub gateway.readLoop → ApplyStatus → ApplyStatusFrame
                                       (WHERE phase NOT IN terminalPhases ★)
```

★ = 缺陷①两处守卫，详见「既有问题」。

## 正向调用链

### 段 1 — Hub 受理（`rerun` 路径）

机械枚举 `PipelineRunHandler.RerunTask`（handler/pipeline_run.go:491）：N=3

| 层级 | 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|---|
| 1 | 路径参数 / operator 解析 | handler/pipeline_run.go:491-502 | 剪枝 | 确认 | 纯参数绑定 |
| 1 | `svc.RerunTask(id, taskName, operator)` | handler/pipeline_run.go:502 | 展开 | 确认 | 唯一 service 入口 |
| 1 | `common.OK(...)` | handler/pipeline_run.go:506 | 剪枝 | 确认 | 响应封装 |

机械枚举 `PipelineRunService.RerunTask`（run_control.go:133）：N=4

| 层级 | 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|---|
| 2 | `repo.GetByID(runID)` | run_control.go:137 | 展开 | 确认 | 取 `run.CRName` 作为 payload 身份 |
| 2 | `taskRepo.GetByRunAndTaskName(runID, taskName)` | run_control.go:143 | 展开 | 确认 | 任务归属校验；依赖「一任务一行」不变量 |
| 2 | `enqueueControlJob(kind=rerun)` | run_control.go:157 | 展开 | 确认 | 见段 2 |
| 2 | `applog.Infof` | run_control.go:160 | 剪枝 | 确认 | 日志 |

**关键差异（对比 redispatch）**：`RerunTask` 全程**不写 run phase**；`Redispatch`（pipeline_run.go:2043-2049）在 Failed 时做 `TransitionPhase(Failed→Pending)` CAS。这是缺陷①的上游成因。（确认）

### 段 2 — 入队与信号

机械枚举 `enqueueControlJob`（pipeline_run.go:1636）：N=4

| 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|
| `json.Marshal(payload)` | :1637 | 剪枝 | 确认 | 序列化 |
| `dispatchRepo.Create(job)` | :1648 | 展开 | 确认 | 落 `dispatch_jobs`，state=pending，kind=rerun |
| `dispatcher.HasLocalConn(targetID)` | :1651 | 展开 | 确认 | 决定是否立即发信号；非本副本由 pump 兜底 |
| `tryDeliver(ctx, job.ID)` | :1652 | 展开 | 确认 | → `notifyPending`（:1585）→ `dispatcher.NotifyJobs`（gateway.go:350）→ WS 空帧 `notify_jobs` |

其他入队触发点（**反向确认**，均经 `tryDeliver` 这一薄 shim）：`pumpPendingOnce`（:1843，1s tick）、`DrainTarget`（:1616，重连）、`sweepOnce`（:1737，失败重试）、`Redispatch`（:2060）。（确认）

**WS 帧不携带 payload**：`MessageNotifyJobs` 是 `Message{Type}` 空帧（message.go:23-27、gateway.go:357），丢帧由 runner 的 30s claim 轮询兜底。（确认）

### 段 3 — Runner 认领与动态分发

两条触发：① `RunClaimPoller`（claim.go:86）30s tick；② `NotifyJobsHandler`（client.go:188）收到空帧后异步 `ClaimOnce`。二者共用 claim 占用 CAS。（确认）

机械枚举 `ClaimOnce`（claim.go:114）：N=7

| 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|
| `handlerFor(MessageApplyPipelineRun)` guard | :115 | 展开 | 确认 | 未注册 apply handler 时不 claim（防丢 job） |
| HTTP `POST /claims` | :123-138 | 展开 | 确认 | → hub `ServeClaim`（gateway/claim.go:48）→ `ClaimForTarget`（pipeline_run.go:1686） |
| JSON decode | :147 | 剪枝 | 确认 | — |
| `kindMessageType(job.Kind)` | :158 | 展开 | 确认 | **动态分发表**（claim.go:46-63）：apply/approve/rollout/rerun/cancel/agent_op → MessageType |
| `handlerFor(mt)` | :159 | 展开 | 确认 | 从 `conn.handlers` map 取（client.go:166-178），注册于 main.go:199-207 |
| `handler(job.Payload)` | :164 | 展开 | 确认 | 无 handler 时跳过且 hub 已 MarkDispatched → 不可恢复（:155-157 注释承认） |
| `log.Printf` | :161/:165 | 剪枝 | 确认 | — |

`ClaimForTarget`（pipeline_run.go:1686）：`ListPendingByTarget` → `MarkDispatching` CAS（抢占判重）→ `json.Valid` → `MarkDispatched` → 返回 Kind+Payload。（确认）

### 段 4 — RerunHandler

机械枚举 `RerunHandler.Handle`（rerun_handler.go:27）：N=9

| 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|
| Unmarshal / 参数校验 | :28-34 | 剪枝 | 确认 | — |
| `Client.List(TaskRun, labels)` | :37 | 展开 | 确认 | 按 `sdp.io/pipeline-run` + `sdp.io/task` 标签查 |
| 取 `list.Items[0]` | :49 | 展开 | 确认 | **多代 TaskRun 共存时取哪一代不确定**（见既有问题 3） |
| `Client.Get(PipelineRun)` | :51 | 展开 | 确认 | 通过 `tr.Spec.PipelineRunRef` |
| `Client.Delete(target TaskRun)` | :65 | 展开 | 确认 | 失败现场销毁；同时使 `hasFailedTask=false`（:63-64 注释） |
| `Client.Patch(PR, AnnRerunRequested/Operator)` | :69-77 | 展开 | 确认 | 意图打在 **PipelineRun** 上，不是 TaskRun |
| `DependentsOf(tasks, taskName)` | :79 | 展开 | 确认 | BFS 算传递下游（:95-118，纯函数） |
| 循环 `Client.Delete(downstream TaskRun)` | :80-85 | 展开 | 确认 | 按 `pr.Name + "-" + name` 确定性命名删除 |
| `log.Printf` | :87 | 剪枝 | 确认 | — |

### 段 5 — 两级 Reconciler

机械枚举 `PipelineRunReconciler.Reconcile`（pipelinerun_controller.go:130）：N=13

| 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|
| `Get(pr)` | :131 | 剪枝 | 确认 | — |
| `applyRerunReviveIntent` | :139 → :231 | 展开 | 确认 | 消费注解 → Failed/Succeeded 翻 Running、清 CompletionTime、Message="rerun requested by X" → `updateStatus` → `reportStatus` |
| `applyCancelIfRequested` | :142 | 剪枝 | 确认 | 另一命令族 |
| `List(TaskRun)` | :153 | 展开 | 确认 | 重建 `existingByName`；`hasFailedTask` 的输入 |
| `List(Rollout)` | :169 | 剪枝 | 确认 | 仅灰度快照 |
| `summarizeTasks` | :175 → :375 | 展开 | 确认 | 生成状态帧的 Tasks；`TaskRunRef: tr.Name`（:385） |
| `findPendingApproval` | :178 | 剪枝 | 确认 | 审批分支 |
| `hasFailedTask` | :188 → :329 | 展开 | 确认 | 任一 TaskRun Failed → 整个 run Failed 并停止调度 |
| `findRunnableTasks` | :196 → :256 | 展开 | 确认 | 依赖满足且无 TaskRun 的节点 |
| `ensureRunRBAC` | :200 | 剪枝 | 确认 | 幂等 RBAC |
| `buildTaskRun` | :205 → :428 | 展开 | 确认 | 确定性命名 `pr.Name+"-"+task.Name`（:438）；透传 `HubRunID`/`HubRunToken`（:471/474） |
| `Create(TaskRun)` | :209 | 展开 | 确认 | DAG 重建 |
| `updateStatus` | :222 → :52 | 展开 | 确认 | → `reportStatus`（:65）→ FIFO queue → `statusSender`（:105）→ WS `status_update` |

机械枚举 `TaskRunReconciler.Reconcile`（taskrun_controller.go:51）：N=11

| 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|
| `Get(tr)` | :52 | 剪枝 | 确认 | — |
| `applyRerunIntent` | :59 → :264 | 展开 | 确认 | **死路径**：全仓无生产写点给 TaskRun 打 `AnnRerunRequested`（只有单测），见既有问题 5 |
| Approval / Rollout 分支 | :65/:97 | 剪枝 | 确认 | 非通用 Job 路径 |
| `JobBuilder.Build` | :108 | 展开 | 确认 | 生成 Job（token env 注入点在此下游） |
| `ensureHubCAMap` | :113 | 剪枝 | 确认 | ConfigMap |
| `Create(Job)` | :116 | 展开 | 确认 | — |
| `Get(Job)` + 状态同步 | :131-170 | 展开 | 确认 | Succeeded/Failed → TaskRun.Status；失败时 `RetryCount++`（:160）后删 Job 重建 |
| `maybeStreamLogs` | :125 | 剪枝 | 确认 | 日志流 |

### 段 6 — 状态回流

`gateway.readLoop`（gateway.go:375）`MessageStatusUpdate` → `statusH` → `cmd/hub/main.go:498` → `ApplyStatus`（pipeline_run.go:941）。

机械枚举 `ApplyStatus`：N=9

| 调用 | 位置 | 分类 | 置信度 | 说明 |
|---|---|---|---|---|
| `repo.GetByCRNameTarget(name, targetID)` | :942 | 展开 | 确认 | 按 **CR 名** 路由回 run 行（未知 run 静默忽略） |
| 时间字段转换 | :948-956 | 剪枝 | 确认 | — |
| `ApplyStatusFrame(...terminalRunPhases)` | :966 → repo/pipeline_run.go:257 | 展开 | 确认 | `WHERE id=? AND phase NOT IN terminalPhases`（repo:266）；rows=0 → 写入被吸收 |
| `n == 0 → return nil` | :970-973 | 展开 | 确认 | **整个 Tasks 循环被跳过**（见既有问题 1） |
| `finishedHook` / `notifySink` | :988/:1000 | 剪枝 | 确认 | best-effort 终态事件 |
| `taskRepo.SaveStatus` 循环 | :1018-1021 → repo/task_run.go:44 | 展开 | 确认 | 按 `(pipeline_run_id, task_name)` 匹配；`CRName = ts.TaskRunRef` 仅覆盖写、不参与匹配 |
| `registerProducedArtifacts` | :1024 | 剪枝 | 确认 | best-effort |
| `rolloutStore.UpsertSnapshot` | :1028 | 剪枝 | 确认 | best-effort |

## 反向调用点

| 目标函数 | 调用方 | 传参 / 影响 | 置信度 |
|---|---|---|---|
| `RerunTask` | handler/pipeline_run.go:502 | 唯一生产调用；无 phase 翻转 | 确认 |
| `Redispatch` | handler/pipeline_run.go:282 | 唯一生产调用；有 Failed→Pending CAS | 确认 |
| `ApplyStatus` | cmd/hub/main.go:498 | 唯一生产调用 | 确认 |
| `ClaimForTarget` | cmd/hub/main.go:459 | 唯一生产调用（与 agent op 合并返回） | 确认 |
| `GetByRunAndTaskName` | run_control.go:143、pipeline_run.go:896/1029/1054/1198 | 6 处生产调用，全部隐含「一任务一行」 | 确认 |
| `ListByPipelineRunID` | pipeline_run.go:780/1259/1886/1914 等 | StageProgress/Progress 全量聚合，历史行会污染 | 确认 |

## 非调用依赖（1.6 扫描结果）

| 类型 | 位置 | 对象 | 绑定是否确认 | 置信度 | 建议验证 |
|---|---|---|---|---|---|
| 动态分发表 | hub dispatch_job.go:37-48 ↔ runner claim.go:46-63 ↔ main.go:199-207 | kind 三处注册 | 是（本次逐一核对） | 确认 | 新增 kind 必须同步三处；漏一处 job 被静默跳过且不可重领 |
| 协议双定义 | hub runnerproto/payload.go ↔ runner api/v1alpha1/gateway_payloads.go | 同名字段靠 JSON tag 对齐 | 是 | 确认 | 任一侧加字段必须两侧同步；无编译期检查 |
| 资源命名耦合 | pipelinerun_controller.go:438 ↔ rerun_handler.go:81 | `pr.Name+"-"+task.Name` | 是 | 确认 | 改命名规则会同时破坏删下游与 TaskRun 查找 |
| CR 身份 | summarizeTasks:385 → SaveStatus:55/70 | `TaskRunRef` = CR **name**（非 UID），重建同名 | 是 | 确认 | hub 无法从现有帧区分代际 |
| per-run token 传递 | apply_handler.go:78-80 → buildTaskRun:474 → JobBuilder | `HubRunToken` 由 PR.Spec 继承 | 是 | 确认 | rerun 不改 PR.Spec → 重建 TaskRun 继承**原 token**；终态 run 的 token 已 dead（pipeline_run_params.go:265），需评估重跑任务能否上传制品 |

## 字段数据流（1.6c 对账）

| 字段 | 写点 | 读点 | 对账 | 置信度 |
|---|---|---|---|---|
| `AnnRerunRequested` | rerun_handler.go:73（**仅 PipelineRun**） | pipelinerun_controller.go:232；taskrun_controller.go:265 | **TaskRun 侧只读不写**（死路径） | 确认 |
| `TaskRunStatusSummary.TaskRunRef` | summarizeTasks:385 | SaveStatus:55/70（写入 CRName，不参与匹配） | 正常但身份信息不足 | 确认 |
| `RetryCount` | taskrun_controller.go:160（自动重试）、:296（rerun 清零，死路径） | summarizeTasks:387 → SaveStatus:57/72 | 正常；语义=当前 CR 生命周期内自动重试数 | 确认 |
| `pipeline_runs.phase` | ApplyStatusFrame:257、TransitionPhase:237 | ApplyStatus:966 守卫、Redispatch:2043、CancelRun:67 | 正常；终态吸收与 CAS 复位并存 | 确认 |
| `task_runs` 行 | SaveStatus:44（按 task_name upsert） | 6 处 GetByRunAndTaskName + ListByPipelineRunID | 正常；单行原地更新 | 确认 |

## 未验证-动态 清单

| 位置 | 气味 | 候选范围 | 建议验证 |
|---|---|---|---|
| claim.go:155-157 / run_control.go:153-156 | 配置驱动 + 时序竞态 | handler 失败后 job 已 MarkDispatched 不可重领；rerun 重复投递会重跑任务（注释称 "astronomically rare"） | 运行时注入失败 handler 观察；不在本轮核心范围 |
| console UI → API 映射 | 未展开 | 上次对话确认有「↻ 重跑任务」按钮，本次未追其前端调用链 | 若改入口需单独梳理 |

## 剪枝日志

| 被剪枝 | 位置 | 理由 |
|---|---|---|
| 参数绑定 / 响应封装 | handler 各层 | 纯格式化，不影响链路语义 |
| 日志、`applog.Infof` | 全程 | 无副作用分支 |
| Approval / Rollout 分支 | taskrun_controller.go:65/97 | 非通用 Job 路径，与重跑代际无关 |
| `finishedHook` / `notifySink` / 制品登记 / rollout upsert | ApplyStatus:988-1034 | best-effort，失败不影响状态写入 |
| `ensureRunRBAC` / `ensureHubCAMap` | Reconcile | 幂等资源准备 |

## 梳理中发现的既有问题

| # | 问题 | 证据 | 影响面 | 建议时机 |
|---|---|---|---|---|
| 1 | `ApplyStatus` 在 `n==0` 时**直接 return**，连 `taskRepo.SaveStatus` 都跳过 | pipeline_run.go:970-973 | 终态 run 的任务状态帧全部丢弃；缺陷①的实际破坏面比「run phase 冻结」更大 | 设计文档 §reflux 必须覆盖 |
| 2 | `RerunTask` 不翻转 run phase，而 `Redispatch` 翻转 | run_control.go:133-162 vs pipeline_run.go:2043-2049 | 两条恢复路径语义不对称，是缺陷①成因 | 与设计文档合并处理 |
| 3 | `RerunHandler` 取 `list.Items[0]`，无代际选择 | rerun_handler.go:49 | 「保留历史 CR/行」方案会让取哪代不确定 | **设计文档需补**：历史 CR 必须脱离 label 或显式选最新 |
| 4 | 删目标 TaskRun 是 `hasFailedTask=false` 的**前提** | rerun_handler.go:63-64 + pipelinerun_controller.go:188 | 「保留失败现场（不删 CR）」方案会让 run 永久 Failed | **设计文档需补**：保留现场与 DAG 推进的冲突解法 |
| 5 | `TaskRunReconciler.applyRerunIntent` 是死路径 | 全仓仅 taskrun_controller.go:59 + 单测引用；写点只在 PR | 维护负担；设计文档若引用「TaskRun 级意图」需修正 | 设计文档措辞校正 |
| 6 | kind 三处注册漏一处即静默丢 job | dispatch_job.go:37-48 / claim.go:46-63 / main.go:199-207 | 与代际设计无关，但属链路固有风险 | backlog |

## 结论与建议

**可以安全修改的范围**：代际方案若只动 `ApplyStatus` 之前的帧筛选 + `RerunTask` 的 phase CAS，链路其他段（`dispatch_jobs`、claim、handler、两级 reconciler、Job 构建）无需改动。

**需人工确认后才能继续的点**：

1. **设计文档需修正两处断言**：
   - 「零协议字段」不成立——`TaskRunStatusSummary` 加 `uid` 必须 hub/runner 两侧同步（协议双定义，无编译期检查）。
   - 「保留失败现场」与现有 DAG 推进耦合（既有问题 3、4）——必须先定「历史 CR 如何脱离 `sdp.io/pipeline-run` 标签/如何避免 `Items[0]` 误取」，否则方案跑不通。
2. **代际门位置**：必须放在 `ApplyStatusFrame` **之前**（先判帧代际再决定写不写 run phase），否则旧代尾帧仍会导致 `n==0` 并把新代 task 帧一起丢掉。
3. **per-run token**（已决策，见设计文档 D6）：rerun 重建 TaskRun 继承 PR.Spec 里的原 token，而终态 run 的 token 已 dead。重跑任务若需上传制品会 401。**决策：随代际方案一并换发**——hub 在 rerun 端点 best-effort `Mint` 新 token 写入 `RerunTaskPayload.RunToken`，runner 写回 `pr.Spec.HubRunToken`，重建 TaskRun 继承新 token；与 D4 的 phase 翻转互补（后者解终态拒绝与状态帧丢弃，前者解 exp 与身份隔离）。

**建议的回归验证方式**：现有 `test_failed_run_task_rerun_starts_new_attempt` 做主验证；补一条「rerun 后任务上传制品」的 e2e 以验证新 token 生效；kind 注册表变更时跑 claim 路由单测。

## 机械完整性核对

- 各段枚举直接子调用数：段1=3+4、段2=4、段3=7、段4=9、段5=13+11、段6=9；各段「展开 + 剪枝 + 未验证」均等于该段 N。
- 非调用依赖扫描：已做（5 项），未确认项 0；未验证项全部标「未验证-动态」（2 项）。
- 字段数据流：本次涉及的 5 个字段均列出全部写点 / 读点；发现「只读不写」1 处（`AnnRerunRequested` on TaskRun）。
- 删除场景：本次非删除任务，不适用。
- 结论：报告完整；Phase 2 确认关卡触发（既有问题 3/4/5 与设计文档冲突），故**未进入修改阶段**。
