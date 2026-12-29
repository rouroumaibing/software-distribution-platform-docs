> **来源**：行为规格唯一权威；上游裁决 `DATA-MODEL.md` §9（环境语义 / 凭据承载 / 两通道矩阵）。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 shared 域的 ADR（`shared/ADR-*.md`）与 [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 1. 问题与目标

环境（`environments`）是所有被管对象的**唯一对接单元**（D-15，hub#117 PR-2）：K8s 集群与主机由环境的 `access` 通道区分，连接材料经 `access_config` 内的凭据引用指向 `credentials` 行。hub 在自身集群拉起一次性 exec Job，按通道出站连到环境执行；环境侧无常驻进程。原 `targets` 注册表已退役，决策论证见 console `ui-10-decision-records.md` D-15。

## 2. 字段语义

| 字段 | 类型 | 语义 |
| --- | --- | --- |
| `access` | varchar(16)，NOT NULL，无默认值 | `kubeconfig`（exec Job 直连 apiserver）/ `ssh`（exec Job 直连 sshd） |
| `access_config` | JSON | 非密配置 + 凭据引用：`kubeCredRef` / `sshSecretRef` 指向 `credentials` 行；`kubeServer` / `sshTargets` 等非敏感项 |
| `status` | varchar(32)，NOT NULL | 可达性状态机：`unconfigured` → `configured_unverified` → `verified` / `failed`（console「运行连接测试」驱动） |
| `namespace` | varchar | `kubeconfig` 通道下任务 Job / 发布的落脚 namespace |

- **一致性校验**（environment service Create / Update 双入口，`validateAccess`）：`access` 只接受 `kubeconfig` / `ssh`，其他值（含 `agent` 与空值）400。
- **值的边界**：`agent` 是已退役通道，服务边界拒绝；不得因缺省复活。

## 3. 通道与执行的对应

| `access` | 流水线 `env_type` | exec 执行体 | 凭据用途 |
| --- | --- | --- | --- |
| `kubeconfig` | `kubernetes` | 环境 namespace 内建任务 Job（`internal/runner/exec/jobbuild`） | 连接环境 apiserver |
| `ssh` | `vm` | 远程命令 / 脚本（`internal/runner/exec/execmode/vm.go`） | 登录环境 sshd |

- 流水线触发时 `pipelines.env_type` 须与所选环境的 `access` 通道匹配（`kubeconfig↔kubernetes`，`ssh↔vm`；否则 `400`），`env_type` 同时决定子任务模板允许的字段（`vm` 流水线下 `image` / `privileged` / `releaseConfig` / `rolloutConfig` 无语义）。
- 凭据值存 `credentials` 表（AES-GCM 信封加密），`credentials` 行存在性校验未做（引用当前只校验非空）。

## 4. 验证 gate

- 单测：`kubeconfig` 缺凭据引用拒绝、`ssh` 带凭据引用正常、`agent` / 空值拒绝（hub `go test`）。
- API 契约：`API-REFERENCE.md`「环境对接」节登记 `access` / `access_config`。
