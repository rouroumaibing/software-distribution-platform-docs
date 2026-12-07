# Runner 任务容器加固与多副本防呆（行为规格）

> **范围**：runner 创建的任务 Job/Pod 的默认安全上下文与资源上限（O-31）、多副本 LeaderElection 的 chart 联动防呆（O-32）。
> **权威边界**：本文件是行为规格；状态判断以 `plans/STATUS.md` §1/§2 为准；实现落点 `runner/pkg/executor/job_builder.go` 与 runner chart。

---

## 1. 任务容器默认加固（O-31）

**目标**：非特权任务容器获得平台默认安全上下文与资源上限，消除「默认以容器 root + 未 drop capability + 无 seccomp 运行、单任务可吃满节点」的逃逸面；**privileged 构建路径（dind/cind）保持裸 privileged，不受加固影响**。

### 1.1 行为规则

- **开关**：`SDP_TASK_HARDEN`，默认开启；显式置空/`false` 退回裸容器（兼容特殊任务）。
- **SecurityContext（仅非特权分支注入）**：
  - `SeccompProfile: RuntimeDefault`
  - `AllowPrivilegeEscalation: false`
  - `Capabilities.Drop: ["ALL"]`，**保留 `NET_BIND_SERVICE`**（低端口绑定是合法任务需求）
  - **`RunAsNonRoot` 刻意不强制**：主流任务镜像以 root 运行，强制即开箱即败；逃逸面由 drop ALL + seccomp + 非 privileged 覆盖
- **资源上限**：任务 spec 自带的 requests/limits **恒优先**（不做逐键混合）；未声明的槽位由平台默认值补位（防单任务吃满节点）。平台默认经 chart `taskDefaults` 值组渲染为 `SDP_TASK_*_REQUEST` / `SDP_TASK_*_LIMIT` env（默认 100m/128Mi → 2 CPU/2Gi）。
- **init 容器同加固**。
- **privileged=true**：完全不注入默认上下文（G-4 dind/cind 构建路径不变）。

### 1.2 实现落点

| 位置 | 职责 |
| --- | --- |
| `runner/pkg/executor/job_builder.go`（`applyDefaultSecurityContext` 及调用点） | 非特权分支 SecurityContext 注入 + 默认资源补位 |
| runner chart `values.yaml` `taskDefaults` / `deployment-runner.yaml` env 渲染 | 平台默认值组下发 |

### 1.3 验收 gate

单测覆盖双分支（privileged 真/假）+ 降级路径（开关关闭）+ 资源合并语义；真集群双路径（非特权任务断言 SecurityContext 注入 + dind 构建不断路）随下轮部署执行。

## 2. 多副本 LeaderElection 防呆（O-32）

**目标**：消除「`replicaCount>1` 但忘了开 `LEADER_ELECTION` → 双 reconcile 重复建 Job/Pod」的运维陷阱；单副本默认行为不变。

- **联动规则**：runner chart 按 `basic.replicaCount>1` 自动注入 `LEADER_ELECTION=true`；`basic.leaderElection` 显式设 `"true"`/`"false"` 可覆盖；缺省（空值）自动。
- **模板边界**：`leaderElection | toString | default $autoLE`——消解 `--set leaderElection=false` 时 bool false 被 sprig `default` 当空值吞掉的边界。
- **选主 RBAC**（coordination.k8s.io）chart 既有，不新增。
- values.yaml 注释强提示多副本依赖此联动。

## 3. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-07 | 首次成文：O-31/O-32 行为规格自 plans/runner-hardening.md 草案沉淀（该文档保留 O-33 活跃草案）；以最终实现为准——RunAsNonRoot 不强制、资源补位为槽位级、privileged 路径零注入。 |
