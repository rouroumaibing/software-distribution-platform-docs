# INSTALL-UPGRADE-EXECUTOR-DESIGN：agent_ops install/upgrade 执行器设计

- **状态**：Design（设计定稿，本轮落实）
- **住户依据**：横跨 runner（upgrade 执行体）+ hub（派发/对账）+ console（台账展示）三端，按「范围优先」判据入住 `shared/`
- **覆盖缺口**：PLANS.md **O-1**（install/upgrade 执行器，§9.9 接入引导）、**#3 的执行体半边**（平台自升级审批流的「审批通过后无执行体」阻塞）
- **关联**：runner-reflux-spec.md §5（升级完成后新 runner 经身份帧上报 agent_version，本设计的验收数据源）

## 1. 设计目的

本设计立项时（三仓 main）的 agent_ops 台账已受理三种 op（`AgentOpExec/Install/Upgrade`，hub `internal/target/models/agent_op.go:12-15`），但派发器对 install/upgrade **明确跳过**（等 §9.9 bootstrap），runner 侧 handler 拒绝非 exec 类型。后果：install/upgrade 台账行**永远 queued**，console「已受理待执行」语义成为死态；平台自升级审批流（#3）即使审批通过也无执行体。

**核心方案**：upgrade 走既有派发通道——旧 runner 以 client-go 直接 patch 自身 Deployment 镜像后静默（进程随 rollout 替换消亡），hub 以「新 runner 重连 + 身份帧 `agent_version`」对账终态（超时判 failed）；install 走 **enroll 对账收口**——op 保持 queued，runner 凭 enroll-token 首连时由握手对账推进 succeeded。台账从「受理」走到「终态」。执行面镜像统一裁定：**exec 与升级执行均复用 runner 自身镜像（chart 注入 `image.imageAddr` 单一真源），零第三方工具镜像**——runner 进程自身操作走 client-go（零 CLI），用户命令环境（exec Job）所需工具集内置在 runner 镜像（vendored kubectl/helm/git/curl）。

## 2. 设计逻辑

### 2.1 核心挑战与取舍

**挑战一：install 的鸡生蛋问题**——install 的目标是没有 runner 的目标集群，而派发通道（gateway WS）要求 runner 已在线。hub 无 client-go（三层边界①②），不能自己下集群装。

**取舍（裁定）**：install 不做「runner 执行安装」，改为 **enroll 对账收口**——install op 保持 queued，当目标集群的 runner 首次凭 enroll-token 完成接入（ADR-0001 一次性 bootstrap），hub 在握手对账时把匹配的 install op 推进到 succeeded。这复用了既有接入流，不引入「hub 遥装」这条被三层边界禁止的路径。

**挑战二：upgrade 的自毁式升级**——runner 升级要替换 runner 自己的 pod，执行中的上报通道随 pod 一起消失；runner 又是多副本 Deployment（rollout 默认允许立即下线旧 pod），发起 patch 的 pod 可能第一批就被杀，「patch 后活着观察结果」的窗口不保证存在。

**取舍（裁定）**：runner 职责收敛为**发起**——收到 upgrade op 先报 running，再以 client-go 直接 patch 自身 Deployment 的镜像（不建升级 Job：Job 是多余一层执行体，且其幂等/审计语义 hub 台账 + K8s 事件已覆盖）。patch 调用失败 → 同步上报 failed（此时 pod 未被替换，上报必达）；patch 成功 → 静默，成败判定完全交给 hub 对账——新 runner 身份帧 `agent_version` 匹配 → succeeded，超时（默认 15min）未重连 → failed（台账可观测，不静默悬挂）。升级失败（新 pod 起不来）的诊断延迟 = 对账超时，升级属低频运维操作，可接受。执行体镜像统一：不建 Job 后升级路径零镜像依赖（client-go 直调 API）；exec Job 镜像 = runner 自身镜像（chart 注入，见 §4.1）。

### 2.2 流程视图

```mermaid
sequenceDiagram
    participant C as console/操作者
    participant H as hub (dispatcher/对账)
    participant R as runner (旧 pod)
    participant K as 目标集群

    rect rgb(240,240,255)
    Note over C,K: upgrade：有 runner 在线，走派发通道
    C->>H: POST /targets/:id/upgrade (version)
    H->>H: agent_ops 行 (queued, Detail=version)
    H->>R: HTTP claim（Kind=agent_op）领取（WS notify 唤醒）
    R->>H: AgentOpStatus{running}
    R->>K: client-go patch 自身 Deployment 镜像 = name:version
    Note over R,H: patch 成功后 runner 静默；rollout 替换 pod，WS 断开（预期，非失败）
    K->>K: 新 runner pod 就绪，重连 hub
    R->>H: MessageAgentInfo{agentVersion: 新版本} (reflux spec §5)
    H->>H: 对账: agent_version==Detail → op=succeeded；超时 15min → failed
    end

    rect rgb(255,248,240)
    Note over C,K: install：无 runner 在线，走 enroll 对账
    C->>H: POST /targets/:id/install (enrollToken 已发)
    H->>H: agent_ops 行 (queued)
    Note over K: 操作者按 §9.9 引导在目标集群装 runner
    K->>H: runner 首连 (enroll-token 换正式身份)
    H->>H: 对账: enroll token 绑定 target 匹配 → install op=succeeded
    end
```

## 3. 核心数据结构

复用既有 `AgentOp`/`AgentOpLog` 表（**零新表**）；仅两处扩展：

| 扩展 | 内容 | 迁移方式 |
|---|---|---|
| `AgentOp.Detail` 语义 | upgrade=目标版本（既有）；install=enrollToken ID（新增约定） | 无 schema 变更 |
| `targets` 表对账字段 | `last_seen_at`（升级重连对账的时效判据）随 reflux spec §5 一并落 | AutoMigrate 只加 |

```mermaid
erDiagram
    agent_ops ||--o{ agent_op_logs : "op_id (既有)"
    targets ||--o{ agent_ops : "target_id (既有)"
    targets {
        uuid id PK
        string agent_version "reflux spec §5 写入"
        datetime last_seen_at "升级重连对账判据"
    }
```

## 4. 接口定义

### 4.1 runner 侧（upgrade 执行体 + exec 镜像统一）

```go
// internal/agentops/handler.go —— execute() 的 op-type 分支
// case runnerapi.AgentOpTypeUpgrade → executeUpgrade:
//   1. 前置校验: SelfUpgradeDisabled / Detail 为空 / 无 in-cluster 凭据 → 同步 failed
//      （此时 pod 未被替换，上报必达）
//   2. client-go patch（apps/v1 Patch，strategic merge）自身 Deployment：
//      spec.template.spec.containers[SelfContainer].image = SelfRunnerImage + ":" + Detail
//      （SA = runner 自身 SA，权限等价于原升级 Job 形态；幂等天然——重复
//      patch 同 image 无副作用，无需 opID 幂等键）
//   3. patch 成功 → 静默返回（不等待 rollout：多副本 maxUnavailable 下发起
//      patch 的 pod 可能第一批被杀，观察窗口不保证存在——成败判定全归 hub
//      对账，见 §2.1 裁定）；patch 失败 → 同步 failed（含 API 错误信息）
//
// 纯函数 BuildUpgradePatch(p *AgentOpDispatchPayload, o upgradeOpts) ([]byte, ns, error)：
//   patch 体 + 目标 ns 的构造，无 I/O，可单测（同 BuildJobSpec 先例）

// exec 镜像统一（G-7 彻底化）：
//   chart 注入 SDP_AGENT_EXEC_IMAGE = jobImages.exec | default image.imageAddr
//   （与 SDP_JOB_IMAGE_* 四槽位同型单一真源，外部 registry 形态自动跟随）；
//   编译期常量 DefaultImage 降级为 chart 恒注入后的兜底。
//   BuildJobSpec 容器 command = ["sh", "-c", p.Detail] 不变——runner 镜像
//   （ubuntu 基座）内置 shell + vendored kubectl/helm/git/curl，exec 环境工具集
//   天然就位；exec Job 与 runner pod 同镜像同节点 → IfNotPresent 零拉取。
//   权限边界说明：exec 的集群权限来自 claim 组装的 kubeconfig（按用户 RBAC
//   绑定），镜像内容不是安全边界——统一镜像不引入权限放大。

// 优雅退出（runner/features/graceful-shutdown.md）：SIGTERM → 停止接收新 op
//   → 在跑 op 收尾窗（terminationGracePeriod 30s 内）→ WS 随 ctx 取消干净关闭
```

### 4.2 hub 侧（claim 投递 + 双对账）

```go
// cmd/hub/agentop_payload_assembler —— claim 时组装载荷（coordination §2.6）
//   op.OpType == AgentOpUpgrade → buildPayload（Detail=version 原样透传）
//     → runner 经 HTTP claim（Kind=agent_op）领取，ledger 占坑 queued→dispatched
//   op.OpType == AgentOpInstall → 不进 claim 候选（等 enroll 对账）

// internal/gateway/agentinfo.go（reflux spec §5 落点）—— 两个对账钩子:
//   onAgentInfo(payload): 若 pending upgrade op 存在且 payload.AgentVersion==op.Detail
//     → op=succeeded("upgraded to "+version)
//   onHandshake(target, enrollTokenID): 若 pending install op 存在且 Detail==enrollTokenID
//     → op=succeeded("installed via enrollment")

// internal/target/service —— 超时对账器（复用 ticker 模式）
//   queued：claimable op（exec/upgrade）在在线 target 上滞留 queued 超 10min
//     → op=failed("claim timeout: target online (runner <版本>) but op queued …")
//     （只观察事实：在线判定 = targets.status=online 且心跳 5min 内新鲜；离线
//     target 的 op 保持重连 drain 语义；install 不参与——由 enroll 对账收口。
//     滚动升级混合窗自愈：新 runner 一 claim，op 离开 queued，sweep 永远看不到）
//   dispatched：claim 交付丢失兜底，超 5min 无 running 上报 → op=failed
//   upgrade op running 超 15min 且 targets.last_seen_at 未前进 → op=failed("upgrade timeout")
//   （幂等：仅对未终态操作，终态不可变——IsValidAgentOpTransition 已守卫）

// runner internal/agentops —— 拉取失败快速显影（exec 路径）
//   exec Job 等待循环每 tick 检查 pod Waiting 原因（ErrImagePull /
//   ImagePullBackOff / CreateContainerConfigError）→ 带镜像名精确 failed，
//   不再等 backoffLimit=0 下永远到不了的 JobFailed 或整体超时兜底
//   （升级路径已无 Job：patch 走 client-go 直调 API，镜像拉取发生在新
//   runner pod 上，失败由 hub 15min 升级对账兜底收口）
```

### 4.3 console 消费

```ts
// AgentOpsView 既有台账 + SSE 通道直接展示 upgrade/install 进度，无新 API；
// 升级完成后 targets.agent_version 变化由版本矩阵（reflux spec §5）自然反映
```

## 5. 一致性校验

| 维度 | 结论 |
|---|---|
| 概念一致性 | 「派发通道 upgrade / enroll 对账 install / hub 对账终态」三个机制全文同名；「runner 自身操作走 client-go、用户命令环境走统一工具镜像」双轨表述一致，不与 exec 的「直连执行」概念混用 |
| 状态完备性 | queued（未连接/未派发）→ running（已派发/patch 已受理）→ succeeded（重连对账命中）/ failed（patch 失败同步上报、超时对账兜底）；终态不可变由既有 `IsValidAgentOpTransition` 守卫；WS 断开不算 failed（对账窗口内重连即成功） |
| 接口完备性 | §2 流程图每个箭头（claim 领取/patch/状态上报/身份帧对账/enroll 对账/超时判定）在 §4 均有落点 |
| 层次一致性 | hub 仍无 client-go（patch 由 runner 在自己集群发起）；runner 不写 hub 台账（只报状态，终态判定在 hub）；console 只读 |
| 安全性 | upgrade 派发走既有 gateway 认证 + claim 占坑；patch 用的 SA 与原升级 Job 形态等价（runner 自身 SA，权限收窄为 patch 本 ns deployment）；升级镜像 = `SelfRunnerImage + ":" + Detail`，镜像名不可注入（仅版本号拼接）；exec 集群权限来自按用户 RBAC 组装的 kubeconfig，镜像统一不引入权限放大 |
| 可靠性 | 幂等：patch 幂等天然（重复 patch 同 image 无副作用）；悬挂恢复：15min 超时对账器兜底；patch 失败路径上报必达（pod 未被替换） |
| 可测试性 | BuildUpgradePatch 纯函数单测；hub 对账钩子可注入假 agent_version 序列单测；E2E 走 kind 集群真实升级一轮 |
| 可调试性 | exec 日志经 AgentOpLog 通道回流（复用 exec 日志差量机制）；patch 失败信息进 op.Message；对账命中/超时均写 op.Message |

## 6. 部署前提（非代码缺口，登记）

1. runner SA 需增加 `apps/deployments: patch, get`（自身 ns）——chart values 开关 `runner.selfUpgrade.enabled`，默认 **off**，开启时 chart 自动补 RBAC（patch 由 runner 进程发起，SA 与原升级 Job 形态等价）；
2. 升级镜像 = `SelfRunnerImage + ":" + Detail`（默认 `harbor.sdpworkflow.com/sdp/software-distribution-platform-runner:<version>`），必须预先存在于**目标镜像仓库（默认 harbor）**，与 O-22 镜像入库流程共用；**registry 经 `HARBOR_REGISTRY` / `SDP_RUNNER_IMAGE` 可配置为其他兼容 OCI Distribution 的仓库**，harbor 仅是默认实现、非强制依赖。
3. exec 镜像经 chart `SDP_AGENT_EXEC_IMAGE` 注入（default = `image.imageAddr`），外部 registry 形态自动跟随，无需额外备货。
4. #3 的「平台自升级审批流」完整版（审批角色矩阵、到期回收）仍留守——本设计只解除「审批通过后无执行体」的阻塞，审批 UI/角色矩阵等产品语义另行立项。

## 7. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-10-08 | v1 初稿 | PLANS.md O-1 由「留守」转「落实」：用户确认 kind 环境可验证；install 采用 enroll 对账方案绕开鸡生蛋，upgrade 复用 exec Job 模式 |
| 2026-10-20 | 设计裁定：§6.2 升级镜像"必须预先存在于 harbor"改为"必须预先存在于目标镜像仓库（默认 harbor）"，明确 registry 经 `HARBOR_REGISTRY` / `SDP_RUNNER_IMAGE` 可配置为其他兼容 OCI Distribution 的仓库，harbor 仅默认实现、非强制依赖 | 用户裁定镜像仓库不应强制绑定 Harbor 产品/API |
| 2026-12-04 | 文档优化：§1 重写为「现状 + 核心方案」结论先行；upgrade 执行半程已落码的状态信息自正文移入本表——hub `cmd/hub/agentop_dispatcher.go` 放行 exec+upgrade，runner `internal/agentops/handler.go` `BuildUpgradeJobSpec` + `upgrade_job_test.go` 落码，验收数据源 = runner-reflux-spec §5 身份帧；install 按 §2.1 裁定维持 enroll 对账收口 | 文档优化轮：结论先行 + 正文状态叙述收口到变更历史 |
| 2026-12-10 | §4.2 投递轨切换：upgrade 载荷改经 HTTP claim（Kind=agent_op）领取，ledger 占坑 queued→dispatched，组装器更名 `agentOpPayloadAssembler`；upgrade 超时对账对象含 claim 交付丢失兜底（dispatched 超 5min 判 failed） | agent_op 派发与 dispatch_jobs 统一为 notify+claim 双轨，WS 载荷推送轨整体退役（coordination-design §2.6） |
| 2026-12-10 | §4.2 投递轨超时语义补全（残余项 v2 裁定）：queued 滞留观察式 sweep（在线 target 超 10min 未 claim → failed 报事实，无版本推断、无能力常量，滚动混合窗自愈）+ runner 侧拉取失败快速显影（exec 等待循环 / 升级 Job patch 前观察窗）；备货拉取链 SWR→公网→节点缓存，busybox/kubectl 均 fail-closed（bitnami 无 library 前缀的公网引用同步修正） | 钢人裁定：创建时版本门控会在滚动升级瞬态窗内假拒绝，事前拦截让位事中快速显影；hub→harbor 凭据型 preflight 引入误报依赖被否 |
| 2026-12-10 | 执行体镜像与升级链终态收敛：§4.1 upgrade 执行体重写为 client-go patch（升级 Job 路径整体退役，patch 失败同步上报、成功静默，终态归 hub 对账）；exec 镜像统一 runner 自身镜像（chart 注入 `SDP_AGENT_EXEC_IMAGE` = `image.imageAddr` 单一真源，busybox:1.36/kubectl:1.30 双镜像消掉、hub 包备货块退役）；优雅退出独立成篇（runner/features/graceful-shutdown.md） | 用户四轮收敛拍板：多副本 maxUnavailable 下 patch 后观察窗不保证存在，runner 职责收敛为发起；权限边界 = RBAC 非镜像内容，exec Job 与 runner pod 同镜像同节点零拉取；平台执行面统一为 client-go（自身操作）+ 统一工具镜像（用户命令环境）双轨，零第三方工具镜像 |
