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

### 2.2 runner chart 共享凭据卷通道

`build/runner/charts/software-distribution-platform-runner/`：

- `values.yaml` 新增 `credential.nfs` 段（复用 hub chart `artifact.nfs` 的取值形态）：`enabled` / `server` / `path` / `mountOptions` / `pvName` / `storage`。
- `templates/` 新增静态 PV + PVC（与 hub `artifacts-pvc.yaml` 同型；NFS 静态供给，不依赖 storageClass）。
- `deployment-runner.yaml` 在 `SDP_RUNNER_CREDENTIAL_FILE` 指向的目录挂该 PVC；`basic.replicaCount` 设为 2。
- 挂载参数走 NFSv4.1：`vers=4.1,tcp,hard,timeo=600,retrans=2`（与 hub chart 默认 `artifact.nfs.mountOptions` 同款）。NFSv4 只走 2049，不依赖 rpcbind/mountd 动态端口。

`LeaderElection` 在 `replicaCount>1` 时自动开启（`values.yaml:15` 注释已声明），只门控 reconcile，不门控 `conn.Run`——多副本都会拨号，这正是共享凭据文件要自愈的场景。

### 2.3 hub artifact 共享卷

hub chart 已内置 `artifact.source=nfs` + `artifact.nfs.*` 静态 PV 通道（`values.yaml:118-160`），不需改 chart；部署时用 values 把 `source` 设为 `nfs`、`server/path` 指向 NFS 导出、挂 NFSv4.1 参数即可。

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
| `runner/build/runner/charts/*` | values + 静态 PV/PVC + deployment 卷挂载 | `helm lint` + `helm template` 两态渲染（enabled 有卷 / 无 enabled 零残留） |
| `hub/build/hub/charts/*` | 无代码改动，仅部署 values | 部署编排传 `artifact.source=nfs` + v3 mountOptions |
| pytest 部署用例 | 传 runner/hub NFS values + replicaCount=2 + 多副本断言 | 配置冒烟 + 设计文档同步（生成用例同步产设计文档） |
| 本文档 | 新增 | PLAN 索引登记（如项目约定要求） |

不改 hub 业务代码、不改 wire 协议、不改 swagger——凭据轮换协议在多副本下形态不变。

## 5. 验证判据

1. **原子写**：`persistCredential` 单测覆盖「同目录临时文件 + rename」，并发读写无空窗；go test 全绿。
2. **chart**：helm template 渲染出静态 PV/PVC 与 deployment volumeMount；replicaCount=2；关闭 NFS 时零残留。
3. **真集群多副本闭环**：runner 2 副本分布在不同 worker（`kubectl get pods -o wide`）；两副本都 online；触发一次凭据轮换后两副本的 claim 都在宽限窗内 200；hub artifact 两副本挂同一 RWX PVC 且 `.store-id` 一致不触发启动 fail-fast。
4. **收尾对账**：原型 / 设计文档 / 实际代码 / CI 状态 / sdp-pytest 用例五层同源；相关 issue 关联提交后关闭。

## 6. 已知边界

- runner 凭据文件 NFS 是单点：NFS 服务端不可用时两副本都读旧凭据继续跑，轮换帧写盘失败会 loud warning；服务端恢复后下一轮换收敛。与 hub artifact NFS 单点同语义。
- hub 轮换无跨副本选主（#35）：非持连 pod 的 ticker 会白做一次 DB swap，帧投递延迟至多一个轮换周期，宽限列自愈——多副本下此观察不变，保持 OPEN 待拍板。
- 凭据文件丢失（NFS 导出清空）不自恢复：operator 重新走 console join-bundle 注册，与 `RUNNER-ENROLL-ONLY` §1 同语义。

## 变更历史

- 2026-12-16：初版。身份分层论证 + runner 原子写加固 + 共享凭据卷 + hub artifact NFS + 验证判据。基于本地 kind 集群（1cp+3worker）与最新代码复核落盘。
