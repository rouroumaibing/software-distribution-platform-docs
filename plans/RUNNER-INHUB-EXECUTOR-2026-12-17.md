# runner 集成 hub（in-hub executor）设计文档

> 状态：**裁决 1 已于 2026-12-17 被 `HUB-CONTROL-PLANE-2026-12-17.md`（PLANS #41）推翻**，其余裁决 2-6 仍有效。裁决 1 原定"PipelineRun CR 建在目标集群"，经重审与"零侵入目标环境"目标冲突，改为 hub 唯一运行态状态机、CR/CRD 全部取消、目标环境零写入。**顺序前端静态定序部分（裁决 1 前半）不变**。零入侵目标环境的接入模型（出站回连 agent）整体退役，runner 收编为 hub 内置执行器。

## 1. 设计目的

当前系统（hub `5ea2859` / runner `f578c0c` / docs `da1d2f0`，均为 2026-12-16）的执行模型是：runner 作为独立 agent 部署到各目标环境，出站回连 hub 网关（WS），按 claim 轨领取 `dispatch_jobs`，在目标集群内以 kubebuilder operator 执行 `PipelineRun` CR。这条链路维持了三层边界与"目标环境零凭据"的安全模型，但带来持续成本：runner 注册/enroll/身份体系（ADR-0001 → per-target auth #33 → RUNNER-IDENTITY-1N 三轮演进）、网关 WS 长连接运维（O-42）、agent_ops 安装引导（鸡生蛋问题）、以及"每个环境都要装一个常驻组件"的运维面。

本设计目的：**将 runner 的消费职责收编进 hub 进程（内置执行器），与 hub 同部署、默认 2 实例，取消 runner 独立下发与注册管理体系**；所有目标类型统一为"hub 集群内动态 Job 执行"，容器内按目标类型选择连接方式（kubernetes 目标 kubeconfig 直连、vm 目标 ssh 连接）。这是 `target-access-modes.md` §3 预留的"直连执行器"立项，执行器归属从 runner 改为 hub。

## 2. 核心方案（结论先行）

**一句话方案**：hub 新增内置 `executor` 模块，作为 `dispatch_jobs` 的消费者；对**所有目标类型**统一在 hub 自身集群动态创建一次性 Job（runner 镜像），凭据经任务级 Secret 注入，容器内按 `env_type` 连接目标环境执行任务、回调上报、上传产物、优雅退出；targets 表从"runner 注册表"转为"环境连接登记"，注册/心跳/enroll/网关 WS 全链退役。

**统一执行链路**（kubernetes 与 vm 仅容器内连接段不同）：

```mermaid
sequenceDiagram
    participant H as hub (executor, 多副本)
    participant DB as PG dispatch_jobs
    participant K as hub集群 apiserver
    participant J as Job (runner镜像)
    participant T as 目标环境 (kubernetes/vm)
    H->>DB: 领取 job (主cluster门控 + CAS 占坑)
    H->>K: 创建 Job + 任务级 Secret(凭据注入)
    alt env_type = kubernetes
        J->>T: kubeconfig 连接目标集群
        J->>T: 部署/构建/测试 (命令执行)
    else env_type = vm
        J->>T: ssh 连接目标主机
        J->>T: 生成临时 shell 脚本并执行
        T-->>J: 退出码 (0=成功, 非0=失败)
    end
    J->>H: 回调上报任务状态(https, 阶段/日志)
    J->>H: 产物上传至配置的存储地址
    H->>K: Job 终态后删除 Job/Secret
```

**取消面**（本次设定拍板）：console 前端 targets 注册管理页、hub 的 runner 注册/enroll/心跳/网关 WS 鉴权逻辑。targets 行为语义见 §4。

## 3. 设计逻辑

### 3.1 因果链与核心取舍

| 决策点 | 选择 | 理由 | 代价 |
|---|---|---|---|
| 执行器归属 | hub 进程内置模块 | 消费职责收编，消除独立部署面 | hub 从纯控制面变为控制+执行调度混合面，多副本（跨集群）并发分配成为新问题——已裁定集群锁门控 + CAS 占坑（§7.4） |
| 执行形态（统一） | **所有目标类型统一动态 Job（runner 镜像）**，连接方式下沉容器内 | 动作模型单一：hub 侧只有"建 Job → 收上报 → 清理"一条路径；kubernetes/vm 差异收敛为容器内连接配置，driver 无分叉；hub 进程资源不被长任务或 ssh 会话占用 | vm 任务多一层 Pod 调度开销；hub 需要 Job/Secret 写权限（自身集群，不触"不碰目标集群"边界） |
| 队列复用 | 复用 `dispatch_jobs` + `MarkDispatching` CAS 占坑 | 持久化、幂等、离线容忍语义已验证，invariants A4 已 PROVEN | 语义从"投递给常驻 agent"变为"调度一次性执行"，`reapLost` 收割对象统一为孤儿 Job/执行超时 |
| 概念命名 | **采用 `env_type`（值 `kubernetes`/`vm`）**，替代 `target_kind`（k8s/host） | 用户裁决（2026-12-17）：env_type 比 target_kind 更容易理解，与 console 环境创建话术一致；裁决 6 已定：无存量数据，模型直接更名，`environments.env_type`→`type` 消同名不同义 | 与环境"档位"字段名的区分依赖 console 文案（目标类型 vs 环境档位） |
| 凭据注入 | kubeconfig / ssh 凭据（key 或 password + 主机地址）按任务级 Secret 注入，容器内存解密使用 | Secret 生命周期随 Job，不落磁盘/日志；两种凭据同型通道 | credentials 物理存储已裁定 K8s Secret + secretRef（§7.5，收口 DATA-MODEL §9.7） |

### 3.2 与既有裁定的关系（影响面，非重新仲裁）

本次设定推翻/退役下列既有裁定的存在前提，处置见 §7 裁决记录：

| 既有裁定/资产 | 本次影响 |
|---|---|
| 三层边界 ①②（hub 不入站、不持目标凭据） | **前提变更**：直连通道（kubeconfig/ssh）本就裁定 hub 持凭据（DATA-MODEL §9.5），本次只是执行器归位；agent 通道的"零凭据"红利随之消失 |
| ADR-0001（enrollment，已 Superseded） | 残余 enroll 逻辑随裁决 2 整体摘除 |
| per-target auth #33（2026-12-16 代码侧完成） | 刚落地即退役对象；真集群 E2E 留守 gate 随退役取消 |
| RUNNER-IDENTITY-1N（2026-12-16 落地） | 1:N 身份模型失效前提（不再有按环境分布的 runner） |
| 网关 WS + notify/claim 轨（coordination-design §2.6） | 对外 WS 网关退役；`dispatch_jobs` 持久队列与 CAS 占坑语义**保留**（in-hub 消费者仍需多副本幂等） |
| agent_ops（install/upgrade/exec 对账） | install 鸡生蛋问题消失（不再需要引导）；upgrade 语义转为 hub 自升级 |
| coordination 分片队列（Deprecated 未挂接） | 维持退役（裁决 4 选 DB 抢占简案，不复活分片队列）；其两级选主中的**集群锁**复用为主 cluster 门控 |
| targets.access_mode 三态 | `agent` 态随裁决 2 整体摘除，收敛为 `kubeconfig`/`ssh` 两态（无存量迁移——测试环境拆装重建） |
| targets.target_kind（k8s/host） | 判别字段直接更名 `env_type`（kubernetes/vm），无存量（裁决 6） |

### 3.3 执行任务状态机

状态挂在 `dispatch_jobs` 既有状态机上的**执行段扩展**（`dispatching` 之后）：

```mermaid
stateDiagram-v2
    [*] --> pending: 触发/控制指令入队
    pending --> running: executor CAS 领取(job→executing)
    running --> succeeded: 上报终态成功
    running --> failed: 执行失败/退出码非0/超时reap
    running --> running: 阶段性上报(进度/日志回流)
    failed --> running: 重试(退避内, reapLost 同型)
    succeeded --> [*]
    failed --> dead: 重试耗尽(MaxDispatchAttempts)
    note right of running: 统一为 Job Pod Running<br/>(kubernetes/vm 同型)
```

非法事件处理：对 `running` 任务重复领取（CAS affected=0）→ 忽略；`running` 超过执行超时 → `reapLost` 同型收割标 failed 重试并删孤儿 Job；取消指令对 `running` 任务 → 删 Job 后标 failed。

### 3.4 关键流程具体实现（多副本协作）

1. **领取（多副本）**：执行循环前先过**主 cluster 门控**——复用 coordination 两级选主的集群锁，多 cluster 部署下仅持有集群锁（主 cluster）的 hub 参与任务执行；主 cluster 内各实例 `RunExecution` 循环（tick 1s），`ListPending` 按并发额度过滤，`MarkDispatching` CAS 占坑保证单副本领取（与现 `pumpPendingOnce` 同型）。
2. **建 Job（统一入口）**：executor 用 in-cluster config（自身集群 SA 权限）创建 Job：镜像 = runner（`SDP_JOB_IMAGE_*` 覆盖位沿用 harbor 约定）、env 注入任务上下文（job_id/run_id/target_id/hub 回调地址）、凭据经任务级 Secret 卷挂载——kubernetes 目标挂 kubeconfig，vm 目标挂 ssh 凭据（key/password）与主机地址，另挂平台 CA（sdp-ca）作 https 回调信任锚。Secret 由 executor 创建、Job 终态后删除。
3. **容器内执行（env_type 分流）**：
   - `kubernetes`：以 kubeconfig 连接目标集群，执行部署/构建/测试命令（裁决 1：runner 任务内核随镜像带走，PipelineRun CR 建在目标集群）；
   - `vm`：以 ssh 凭据连接目标主机，生成临时 shell 脚本执行——脚本退出码即结论：0 = 成功（含 shell 正常退出），非 0 = 失败；stdout/stderr 流式回收为任务日志。
4. **上报**：Job 容器内进程按现 runner 回流协议回调 hub（协议与 runnerproto 兼容，**传输 https**，见 §7.3）；产物走既有 artifacts 上传链路（`RegisterProduced` 幂等登记）传至配置的存储地址。
5. **优雅退出**：Job 容器收 SIGTERM → 完成当前步骤 → 终态上报 → exit 0；hub drain 时未终态 Job 统一走收割重试（drain 序列复用 coordination §2.7）。
6. **在线状态**：targets.online 语义从"runner 心跳"改为"探活"——kubernetes 目标 apiserver 连通性检查、vm 目标 ssh 端口探活（executor 进程内轻量实现，**不起 Job**），结果写 heartbeat 字段，下游（触发前置校验）不变。

### 3.5 执行顺序标识（裁决 1 落地方式——现状机制已覆盖，不新增）

执行顺序在前端配置（pipeline 编排）时静态确定，spec JSON 用**既有字段**标识，hub 与执行端都不重排序：

| 字段 | 语义 | 出处 |
|---|---|---|
| `stage` | 阶段分组：跨阶段依赖由 hub 按配置态阶段顺序自动派生（派生非重排） | `runnerproto/spec.go:35-38` |
| `dependsOn` | 显式上游任务名数组，前端可直接声明精确依赖（绕过 stage 自动派生） | `runnerproto/spec.go:63-65` |
| `executionMode` | 同阶段兄弟任务的并行/串行模式（默认并行） | `runnerproto/spec.go:40-42` |
| `Tasks` | trigger 时已是**完整已解析 DAG**，执行端按 `dependsOn` 拓扑执行 | `runnerproto/spec.go:103-106` |

即：前端编排界面按用户配置生成 `stage`/`dependsOn`/`executionMode` 三项 → hub trigger 时解析为完整 DAG 落入 spec 快照 → Job 内 runner 内核按依赖拓扑执行。**不引入新的顺序标识机制**。

## 4. 核心数据结构

`dispatch_jobs` 复用不重建（状态机扩展字段）：

| 变更 | 内容 | 类型 |
|---|---|---|
| `dispatch_jobs` | `exec_kind`（`kubernetes`/`vm`，由 target join 派生）+ `exec_pod_ref`（Job 命名空间/名称，收割/删除用）；拆装重建后无存量投递语义兼容问题 | AutoMigrate 加列（只加不删） |
| `targets` | 行为语义转变：`access_mode` 收敛 kubeconfig/ssh（`agent` 态摘除随裁决 2）；`credential_ref` 成为执行必需；heartbeat 字段语义改探活时间戳；判别字段 `target_kind` 直接更名 `env_type`（kubernetes/vm，裁决 6 无存量） | 模型更名/语义变更 |
| `environments` | `env_type` 更名 `type`（test/production 策略档位），JSON 字段 `envType`→`type`；补 create/update 值域校验（收口现网 `dev` 松散值，裁决 6） | 模型更名 |
| 无新表 | 执行日志/产物复用 task_runs/artifacts 既有链路 | — |

概念：**执行器（executor）**= hub 内置消费者模块；**执行单元（execution round）**= 一次 Job 生命周期，对应 dispatch_jobs 一次 `executing` 占坑。

## 5. 接口定义

```go
// executor 是 hub 内置消费者：从持久队列领取执行单元并统一以 Job 形态执行
type Executor interface {
    // 单轮领取执行：主 cluster 门控(集群锁) → CAS 占坑 → 创建 Job，返回本轮创建数
    RunExecutionRound(ctx context.Context) (int, error)
    // 收割：扫描执行超时的 executing 任务，删孤儿 Job 并按退避重试
    ReapTimedOut(ctx context.Context) error
}

// JobDriver 是执行单元的生命周期：两目标类型共用，差异仅在任务级 Secret
// 的凭据内容与容器内连接配置（构建时按 env_type 决定）
type JobDriver interface {
    // 创建 Job（含任务级 Secret），返回 pod 引用供收割/清理
    Launch(ctx context.Context, job ExecutableJob) (PodRef, error)
    // 优雅终止：删除 Job（取消/收割路径）
    Terminate(ctx context.Context, ref PodRef) error
}

// ExecutableJob 携带执行所需全部上下文，由 payload 反序列化得到
type ExecutableJob struct {
    JobID       uuid.UUID
    PipelineRun uuid.UUID
    Spec        json.RawMessage // PipelineRun spec 快照(与现 payload 同形, 已解析完整 DAG)
    Conn        TargetConn      // 凭据引用已解密, 仅内存驻留, 随 Secret 注入
}
```

对外 HTTP 面：**无新增 runner 侧端点**；Job 容器回调复用现 runnerproto 回流端点，鉴权为任务级一次性 token（铸造复用 `runtoken`），**传输 https**（网关 443 / hub service TLS），Job 容器注入平台 CA（sdp-ca）作信任锚（裁决 3）。console 面：targets 注册管理 API 退役（DELETE-CONTRACT 登记表随裁决 2 落）。

## 6. 端到端验证与资源闭环

**端到端验证**（gate 设计，随实现落）：
1. kubernetes 链路：触发 run（kubernetes 环境）→ 断言 dispatch_jobs 进入 executing → 断言 hub 集群出现 Job → Job 经 https 回调 status_update → run 终态 succeeded → Job/Secret 被清理 → 产物在配置地址可取。
2. vm 链路：触发 run（vm 环境）→ Job 创建 → 容器内 ssh 执行临时脚本 → exit 0 → succeeded；构造脚本 exit 2 → failed 且 lastError 含退出码。
3. 多副本/跨集群：非主 cluster 的 hub 不领取任务（集群锁断言）；主 cluster 内双实例同时 RunExecutionRound，同 job 仅一副本执行（CAS 断言）；一实例 drain，另一实例接管 pending。
4. 收割：kill Job Pod 模拟执行超时 → ReapTimedOut 删孤儿 Job → 重试轮次正确。
5. 顺序执行：多阶段 pipeline（stage + dependsOn）按配置态依赖拓扑执行，阶段内 executionMode 生效；执行端不重排序（对照 spec 快照断言）。

**资源闭环**：

| 资源 | 申请点 | 使用范围 | 释放点 |
|---|---|---|---|
| K8s Job | executor 创建 | 单次执行 | 终态回调后 executor 删除；孤儿 Job 由收割路径删除 |
| 任务级 Secret | executor 创建（kubeconfig / ssh 凭据 + 平台 CA） | 卷挂载 | Job 终态后删除 |
| 平台 CA（sdp-ca） | executor 注入 Job（https 回调信任锚） | 单次执行 | 随任务级 Secret 清理 |
| 临时脚本 / ssh 连接（容器内） | Job 容器内生成 | 容器存续期 | 随容器生命周期终结（容器退出即回收，无跨容器残留） |
| 执行并发额度 | executor 信号量（同时在跑 Job 数上限，值进 config） | 执行期 | Job 终态归还 |
| hub 回调 token | runtoken 铸造 | 单次执行 | 任务终态作废（既有 runtoken 生命周期） |

## 7. 裁决记录（2026-12-17，六项全部落定）

| # | 分叉 | 裁定 | 落地要点 |
|---|---|---|---|
| 1 | **DAG/CR 归属** | 案 A + **配置态定序** | runner 任务内核随镜像带走，PipelineRun CR 建在目标集群；执行顺序在前端配置时静态确定，JSON 标识用既有 `stage`/`dependsOn`/`executionMode`（§3.5，现状机制已覆盖，执行端不重排序）；无历史 release，不考虑 CR 残留（测试环境拆装重建） |
| 2 | **agent 通道退役深度** | 案 A 整体摘除 | targets enroll 字段、gateway WS、agent_ops、per-target auth、console 注册管理 API 一并移除（DELETE-CONTRACT 登记表照落）；无存量迁移——测试环境拆装重建 |
| 3 | **上报通道** | 案 A（**https**） | Job 回调 hub，协议 runnerproto 兼容，任务级一次性 token；传输协议 https（用户裁定：应为 https 而非 http），Job 注入平台 CA 信任 |
| 4 | **副本分配机制** | **多副本分配**（原 2 副本推广） | 新增主 cluster 判定条件：多 cluster 部署下仅主 cluster 的 hub 执行任务（复用 coordination 集群锁）；主 cluster 内按案 A DB 抢占（CAS 占坑 + tick），无额外框架 |
| 5 | **credentials 物理存储** | 案 A | K8s Secret 存储，hub 按 secretRef 取用；顺势收口 DATA-MODEL §9.7 未定项 |
| 6 | **`env_type` 落地与重名消歧** | 案 A（无存量版） | targets 判别字段直接更名 `env_type`（kubernetes/vm）；`environments.env_type` 更名 `type`（JSON `envType`→`type`）；补值域校验收口 `dev` 松散值；无历史数据，无需过渡列/迁移映射（测试环境拆装重建） |

## 8. 一致性校验

- 概念一致性：目标类型判别字段统一为 `env_type`（值 `kubernetes`/`vm`），全文不再以 `target_kind`/`k8s`/`host` 作判别术语（"k8s" 仅保留为 Kubernetes 生态通用简称，如 K8s Job）；环境"档位"字段已裁定更名 `type`（§7.6），同名冲突消除；"执行器/执行单元"为本设计新概念，数据结构与接口已用其命名；统一 Job 模型下无"连接方式分叉 driver"的残余概念。
- 状态机完备性：running 态事件（成功/失败/超时/取消/重试）均有去向；非法重复领取显式忽略。
- 接口完备性：§3.4 六步流程均落到 §5 接口（领取→Launch→上报→清理→ReapTimedOut）；探活（3.4.6）归属 targets 服务既有 liveness 职责，不改 executor 接口。
- 层次一致性：executor 不承担审批/权限语义（hub 既有层职责）；执行前置校验（环境在线/审批通过）仍由 run service 层完成；ssh 会话管理与脚本生成属容器内层，hub 层接口不暴露 ssh 概念；执行顺序解析属配置/触发态（hub 既有 pipeline 服务），executor 不重排序。
- 安全性：kubeconfig/ssh 凭据不落日志（Secret 卷挂载 + 容器内内存解密）；回调 token 一次性；凭据存储已裁定 K8s Secret + secretRef（§7.5），实现时替换现明文列过渡态。
- 可靠性：CAS 占坑 + ReapTimedOut 收割 + MaxDispatchAttempts 退避复用已验证机制；主 cluster 门控复用已验证的集群锁；幂等性依赖执行内核（runner 内核本就 create-or-update 幂等）；vm 脚本退出码语义显式（0=成功，非 0=失败，无隐式状态）。
- 可测试性：kubernetes/vm 两链路各自可独立注入（fake apiserver / ssh 测试容器）；Job 创建/收割/集群锁门控路径可单测。
- 非目标：不解决 pipeline 维并发判定 B2（PLANS #34，低危留守）；不做 windows host（用户已拍板当前不支持）。

## 9. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-12-17 | 首版提案：runner 收编 hub 内置执行器，k8s Job / host ssh 双链路，注册体系取消，5 项 B 类裁决留白 | 用户拍板零入侵接入模型退役、执行职责收编（会话决策） |
| 2026-12-17 | vm 目标执行形态统一：取消 hub 进程内 ssh 直连方案，host 与 k8s 同为动态 Job，ssh 连接下沉容器内；接口收敛为单一 JobDriver，资源闭环 ssh 段移交容器生命周期 | 用户补充"保持动作统一"（会话决策） |
| 2026-12-17 | 概念命名改判：判别字段采用 `env_type`（值 `kubernetes`/`vm`）替代 `target_kind`（k8s/host），全文判别术语同步对齐；新增 §7 裁决 6（DB 列落地方式与 `environments.env_type` 重名消歧） | 用户裁决"env_type 比 target_kind 更容易理解"（会话决策） |
| 2026-12-17 | **六项裁决全部落定（§7）**：① DAG/CR=案 A+配置态定序（stage/dependsOn 既有机制，执行端不排序）；② agent 通道案 A 整体摘除；③ 上报案 A 且传输 https（Job 注平台 CA）；④ 2 副本推广为多副本分配（主 cluster 集群锁门控 + CAS 抢占）；⑤ credentials 案 A（K8s Secret/secretRef）；⑥ env_type 案 A 无存量版（targets→env_type、environments.env_type→type，补值域校验）。无历史 release，测试环境拆装重建、不做存量迁移；状态改为已裁决可实施 | 用户逐项裁定（会话决策） |
| 2026-12-17 | **下线前置批次落地（hub issue #38）**：exec 闭包源码（api/v1alpha1+pkg/executor+internal/execmode，约 3.9k 行）与镜像构建资产（build/runner/build.sh+Dockerfile）迁入 hub 仓，cmd/runner 为 exec-only 入口；runner 常驻 chart 整体作废（不迁）；hub chart 清理死资产（/gateway 路由+wsIdlePolicy、RunnerOffline 告警组、GATEWAY_PATH/ROTATION、packageVersions.runner）并注入 EXEC_IMAGE（S5 后缺此 env 即启动 Fatal 的断链修复）；protocol-contract 由跨仓 pin 降级为仓内对账；hub 孤儿代码（enroll/credential/liveness/runner_instances）删除；console packageversion 去 runner 键；pytest 构建链 runner 组件映射 hub 仓、部署用例摘 runner helm 分支与 enroll 编排、退役用例删除。runner 仓自此可整体删除 | 用户裁定 runner 仓整体下线（会话决策） |
