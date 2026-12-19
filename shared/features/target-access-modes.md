> **来源**：行为规格唯一权威；上游裁决 `DATA-MODEL.md` §9（targets 语义 / 凭据承载 / 两通道矩阵）。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 shared 域的 ADR（`shared/ADR-*.md`）与 [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 1. 问题与目标

`targets` 是所有被管目标的统一注册表：K8s 集群与 vm 主机同表承载（`env_type` 判别），接入通道 `access_mode` 两态必填，连接材料经 `credential_ref` 指向 `credentials` 行。hub 在自身集群拉起一次性 exec Job，按通道出站连到目标执行；目标侧无常驻进程。

## 2. 字段语义（迁移 0022）

| 字段 | 类型 | 语义 |
| --- | --- | --- |
| `env_type` | varchar(16)，NOT NULL，默认 `kubernetes` | 目标类别：`kubernetes`（集群）/ `vm`（主机） |
| `access_mode` | varchar(16)，NOT NULL，无默认值 | `kubeconfig`（exec Job 直连 apiserver）/ `ssh`（exec Job 直连 sshd） |
| `credential_ref` | varchar(255)，NOT NULL | 指向 `credentials` 行的引用字符串（两类通道均必填） |
| `status` | varchar(32)，NOT NULL，默认 `offline` | console 管理的可达性标记；调度门控只认 `Status == Online` |

- **一致性校验**（target service Create / Update 双入口，`validateAccessMode`）：`access_mode` 只接受 `kubeconfig` / `ssh`，其他值（含 `agent` 与空值）400；`credential_ref` 为空 400。
- **列与值的边界**：`agent` 是已退役通道，服务边界拒绝；`TargetAccessModeAgent` 常量已删，列默认值已移除（AutoMigrate 只加不删，存量行不迁移）。存量 `access_mode=agent` 行在 Update 时被拒，需运维补 `credentialRef` 改为两态之一。

## 3. 通道与执行的对应

| `access_mode` | `env_type` | exec 执行体 | 凭据用途 |
| --- | --- | --- | --- |
| `kubeconfig` | `kubernetes` | 目标 namespace 内建任务 Job（`internal/runner/exec/jobbuild`） | 连接目标 apiserver |
| `ssh` | `vm` | 远程命令 / 脚本（`internal/runner/exec/execmode/vm.go`） | 登录目标 sshd |

- 流水线触发时 `pipelines.env_type` 须与所选 `targets.env_type` 一致（否则 `400`），`env_type` 同时决定子任务模板允许的字段（`vm` 流水线下 `image` / `privileged` / `releaseConfig` / `rolloutConfig` 无语义）。
- 凭据值存 `credentials` 表（AES-GCM 信封加密），`credentials` 行存在性校验未做（`credential_ref` 当前只校验非空）。

## 4. 验证 gate

- 单测：`kubeconfig` 缺 `credentialRef` 拒绝、`ssh` 带 `credentialRef` 正常、`agent` / 空值拒绝（hub `go test`）。
- API 契约：`API-REFERENCE.md`「接入管理」节登记 `access_mode` / `credential_ref`。
