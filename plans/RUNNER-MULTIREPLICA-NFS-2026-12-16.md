# runner 多副本 + NFS 共享凭据设计

目标：在 hub / console / runner 三组件跨节点多副本的本地 kind 环境里，让 runner 以 2 副本运行且两份副本共享同一 per-target 凭据，凭据轮换对两副本一致生效；hub artifact 与 runner 凭据都走 NFS RWX 卷。本文是 `RUNNER-ENROLL-ONLY-2026-12-16.md` 的多副本扩展，复用其唯一注册链与凭据自续期模型。

## 1. 为什么 runner 可以多副本：身份分层

把被压平成一个 `credential` 的三层身份拆开看，多副本冲突即可逐层消解：

| 层 | 语义 | 载体 | 多副本下的形态 |
|---|---|---|---|
| 配置身份 | 这个 runner 属于哪个 target | per-target credential | 同一 target 的**共享配置身份**（不是每副本独立） |
| 实例身份 | 这是第几个执行体 | 无独立 token | 副本只是同一 agent 的多个执行体，不需要独立身份 |
| 连接槽位 | 谁在接收 WS 推送 | hub `conns map[targetID]*Conn` | 单槽位 last-write-wins，只影响通知延迟 |

跨领域同构：GitLab 用 `glrt-` 配置令牌 + `system_id` 实例标识 + pull `/jobs/request`；K8s bootstrap-token 换长期 cert；SPIFFE SVID 短期身份。共同模式是「配置身份长期可复用 + 任务由服务端原子分配 + 每实例身份可选」。

SDP 已有的关键事实让这件事比 GitLab 更简单（hub `gateway.go` NotifyJobs/HasLocalConn 注释）：

- job 投递正确性走 HTTP `POST /claims` 对共享 PG 的原子领取，WS `conns` 单槽位只提供「有活了」的轻量信号，丢帧只增延迟、不丢正确性。
- claim 与 WS 拨号每次都重读凭据文件（`client.go:currentToken` / `claim.go:129`），所以共享凭据文件写一次，所有副本下一次拨号/claim 自动读到新值。
- 凭据轮换靠 hub 推帧 + runner ack + PG `credential_prev` 宽限列，持有旧凭据的副本在宽限窗内仍可 claim。

结论：runner 多副本不需要「每副本独立身份 + leader 门控 conn.Run」的产品级重构；只需让凭据文件成为共享的、原子写的配置身份。

## 2. 落地改动

### 2.1 runner 凭据文件原子写加固（`pkg/connector/client.go`）

`persistCredential` 现在用 `os.WriteFile` 直写凭据文件。多副本经 NFS 写同一文件时，`WriteFile` 的 open-truncate-write 序列会短暂把文件截为 0，另一副本此时 `currentToken()` 读到空串 → 回落到一次性 enroll token（已 burn）→ 拨号 401。

改为「同目录临时文件写入 + fsync + `os.Rename` 原子替换」：

- 临时文件建在凭据文件同目录（保证 rename 是同一文件系统内的原子操作，跨 NFS 也成立）；
- 写完后 `Sync()`，再 `Chmod(0600)`，`Close()`，最后 `Rename` 覆盖目标；
- 目标路径始终要么不存在、要么是完整的新凭据——读者不会看到半截或空文件；
- 失败分支保留现有 best-effort + loud warning 语义（enroll token 已 burn，写失败会让下一跳 401，必须打日志）。

一个函数承担一类职责：仍只改 `persistCredential`，不改 `currentToken` 的读取形态（读取侧每次 ReadFile 天然读到 rename 后的完整文件）。

### 2.2 runner 凭据卷：仅本机开发测试，不进产品 chart

**边界裁定**：产品侧只有 hub chart 带通用 NFS 对接能力（`artifact.source=nfs` / `artifact.nfsServer`）。runner 凭据的 NFS 共享卷仅用于本机 kind 开发测试，不进产品 chart——runner chart 保持通用，不改 `values.yaml` / `deployment-runner.yaml`，不新增 PV/PVC 模板。构建与运行镜像也不含任何本机 NFS 路径。

本机验证多副本时，凭据共享通过**部署期临时手段**实现（部署脚本或 kubectl patch 挂一个临时卷到 `SDP_RUNNER_CREDENTIAL_FILE` 指向的目录），与产品 chart 解耦。`LeaderElection` 在 `replicaCount>1` 时由 chart 自动开启（`values.yaml:15`），只门控 reconcile，不门控 `conn.Run`——这是 runner 侧唯一进入产品的多副本相关行为（既有能力，非本次新增）。

### 2.3 hub artifact 共享卷（产品通用对接）

hub chart 已内置 `artifact.source=nfs` + `artifact.nfs.*` 静态 PV 通道（`values.yaml:118-160`），是产品侧唯一的 NFS 对接面，不改 chart；本机或生产部署时用 values 把 `source` 设为 `nfs`、`server/path` 指向 NFS 导出、挂 NFSv4.1 参数即可。

## 3. NFS 服务端（本地 kind 环境）

NFS server 跑在 **kind 集群内的 ganesha Pod**（用户态 NFS，无需 privileged/内核模块），kind 节点走集群网络直连，绕过 Docker Desktop 的转发层。数据盘用单 worker 的 hostPath（kind 只有 RWO local-path），ganesha 把它导出为 NFSv4.1 卷供 hub/runner 多副本挂 RWX。

**macOS 宿主 nfsd 已弃用**：kind 节点经 `host.docker.internal` 访问 macOS nfsd 时，Docker Desktop 的 gRPC 转发层只透传 TCP（111/2049 通）、不透传 NFS RPC 语义（MNT NULL 调用无响应），exports 放通后仍 `access denied`。内核 nfsd 容器（`erichough/nfs-server`）也因 macOS bind mount 目录 `does not support NFS export` 不可用。macOS nfs 服务与 `scripts/macos-nfs-server` 脚本已清理。

约束：

- 服务端 NFSv4.1（只 2049），pseudo export 配置需顶层 `Access_Type = RW`（izdock 镜像模板顶层写死 NONE 是坑，正式部署用 hub chart 内置 ganesha 模板的 config，顶层即 RW）。
- 导出目录必须是 Linux 侧文件系统（节点 hostPath 或容器 overlay）；macOS bind mount 目录不支持 NFS export。
- CA key 只留在 `cert-build/certs/`，不进 NFS 导出。
- 网络放通 cluster Pod CIDR（`10.244.0.0/16`）与 docker bridge（`172.18.0.0/16`）。

## 4. 影响面（反向追踪已核）

| 对象 | 改动 | 联动义务 |
|---|---|---|
| `runner/pkg/connector/client.go` | `persistCredential` 原子写 | `credential_test.go` / `credential_rotate_test.go` 的落盘断言继续成立；go build/vet/test |
| `runner/build/runner/charts/*` | **无改动**（本机 NFS 不进产品 chart） | 保持通用，无联动义务 |
| `hub/build/hub/charts/*` | 无代码改动，仅部署 values | 部署编排传 `artifact.source=nfs` + NFSv4.1 mountOptions |
| pytest 部署用例 | 本机验证用临时手段挂 runner 凭据卷 + hub NFS values + replicaCount=2 | 配置冒烟 + 设计文档同步；产品用例不引入本机 NFS 路径 |
| 本文档 | 新增 | PLAN 索引登记（如项目约定要求） |

不改 hub 业务代码、不改 wire 协议、不改 swagger——凭据轮换协议在多副本下形态不变。

## 5. 验证判据

1. **原子写**：`persistCredential` 单测覆盖「同目录临时文件 + rename」，并发读写无空窗；go test 全绿。
2. **chart 边界**：runner chart 无改动——helm template 产物与回退前一致，无 PV/PVC、volumeMount、`SDP_RUNNER_CREDENTIAL_FILE` 残留；hub chart 保持通用 NFS 对接，部署 values 传 `artifact.source=nfs` + NFSv4.1 mountOptions；本机验证的共享凭据卷走部署期临时手段，replicaCount=2。
3. **真集群多副本闭环**：runner 2 副本分布在不同 worker（`kubectl get pods -o wide`）；两副本都 online；触发一次凭据轮换后两副本的 claim 都在宽限窗内 200；hub artifact 两副本挂同一 RWX PVC 且 `.store-id` 一致不触发启动 fail-fast。
4. **收尾对账**：原型 / 设计文档 / 实际代码 / CI 状态 / sdp-pytest 用例五层同源；相关 issue 关联提交后关闭。

## 6. 已知边界

- 本机开发测试的 runner 凭据共享卷是单点（部署期临时挂载，不进产品 chart）：NFS 服务端不可用时两副本都读旧凭据继续跑，轮换帧写盘失败会 loud warning；服务端恢复后下一轮换收敛。与 hub artifact NFS 单点同语义。
- hub 轮换无跨副本选主（#35）：非持连 pod 的 ticker 会白做一次 DB swap，帧投递延迟至多一个轮换周期，宽限列自愈——多副本下此观察不变，保持 OPEN 待拍板。
- 凭据文件丢失（NFS 导出清空）不自恢复：operator 重新走 console join-bundle 注册，与 `RUNNER-ENROLL-ONLY` §1 同语义。
- 产品缺口（待拍板）：runner chart 回退后，产品侧没有任何通用 RWX 凭据卷通道，生产环境开 runner 多副本仍无法 bootstrap。共享凭据文件是真需求（单 target 单凭据 + enroll token 一次性消费 ⇒ 凭据必须在 hub 之外留存副本；轮换帧只推单槽位连接 ⇒ 新值写一份共享文件才对全体生效），NFS 只是一种 RWX 实现，且只承载几十字节文本，与 hub artifact NFS 承载制品数据不同质。三条路：① 多副本仅本机开发测试、产品保持单副本；② 抽象 `credential.rwx.*` 通用通道（存类 + PV/PVC，不绑 NFS server 参数）；③ 改 hub 身份模型为 per-instance 多凭据（GitLab `system_id` 路线）。倾向先 ① 完成验证；产品真要横向扩展时再在 ② 与 ③ 之间做选型（③ 的一个更优雅子集是把 `needsRotation` 的握手回推推广为「每个 WS 连接无条件回推当前凭据」，但需先把单槽位 `conns` 改为多连接集合）。

### 最强反对者复核（第一性原理）

对「产品保持单副本 + 凭据落盘 + 当前模型下多副本必须共享同一凭据值」做反例搜索，结论：

- **攻击「每副本各用独立 enroll token，无需共享文件」**：`GenerateEnrollToken` 每次生成新 token（`target.go:146-164`）、`ConsumeEnrollToken` 每次生成新凭据并覆盖 `runner_credential`（`credential.go:26`、`repository/target.go:44-67`），确实存在独立 bootstrap 路径。但 `GetByCredential` 只查 `runner_credential` 单列、`conns` 单槽位、轮换帧只投给登记连接（`gateway.go:250,436`），两副本不同凭据时必有一个 401。要成立必须做方案 ③ 的全套改造。**部分命中**：推翻了「读同伴落盘文件是唯一 bootstrap 路径」这一表述；未推翻「单凭据模型下多副本必须共享同一凭据值」。
- **攻击「凭据不必落盘，重启重走 enroll」**：`BurnEnrollToken` 消费后置 `enroll_token=nil`，重启后 env 里的 token 已失效。**未推翻**落盘必要性，原子写随之成立。
- **攻击「WS 握手回推凭据即可，无需共享文件」**：现有 `needsRotation` 已证明机制可行（`gateway.go:232-235`），但单槽位连接使第二副本收不到任何推送；推广需改 `conns` 为多连接集合，仍属方案 ③。**未推翻**，但指出 ③ 的更优雅子集。

**未被推翻**：产品保持 runner 单副本；凭据必须在 hub 之外留存副本；当前 hub 单凭据列 + 单槽位连接模型下多副本必须共享同一凭据值；`persistCredential` 原子写。
**已修正**：② 不再是产品化的唯一解，与 ③ 的选型留到产品真要横向扩展时再做。

## 变更历史

- 2026-12-16：初版。身份分层论证 + runner 原子写加固 + 共享凭据卷 + hub artifact NFS + 验证判据。基于本地 kind 集群（1cp+3worker）与最新代码复核落盘。
- 2026-12-16：边界裁定修订——本机 NFS 不进产品 chart，仅 hub chart 保留通用 NFS 对接。
- 2026-12-16：用户拍板根治——runner 身份模型改 1:N（`RUNNER-IDENTITY-1N-2026-12-16.md` 为决策真源）。runner 每副本持本地独立凭据，**共享凭据卷需求消失**；NFS 仅剩 hub artifact RWX 用途。本文档保留为多副本背景与 NFS 环境结论（kind ganesha 四层根因链）参考。
- 2026-12-16：边界裁定——本机 NFS 服务对接属开发测试，不上产品代码库；runner chart 的 NFS 凭据卷改动已回退（runner 仓 `c7abe9f`），产品侧仅 hub chart 保留通用 NFS 对接能力。§2.2 / §4 / §5 / §6 同步该裁定。
