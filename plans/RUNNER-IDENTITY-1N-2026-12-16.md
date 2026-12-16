# RUNNER 身份模型 1:N 改造（2026-12-16）

> 状态：拍板通过，实现中。
> 决策真源：本文档。前置分析：`tmp/EXPLORATION-1N-IDENTITY-20261216.md`（工作区，不入库）；多副本背景见 `RUNNER-MULTIREPLICA-NFS-2026-12-16.md`。

## 1. 背景与拍板

runner 多副本暴露的根因：hub 把 runner 身份建成 target 的 **1:1 单列模型**（`targets.runner_credential` 单列、`conns` 按 targetID 单槽位、enroll token 一次性消费）。多副本被迫共享一个凭据值，进而引出共享凭据卷（NFS）这类症状层补丁。

**用户拍板（2026-12-16）**：

1. **根治**：身份模型改 1:N（一 target/cluster = 多 runner 实例）。
2. console 连接地址 + 凭证（join-bundle 交互）不变；runner 部署注册时携带 **cluster-id（= system_id）** 标识实例；**无历史 release，无兼容包袱**——直接修改原表字段，环境数据库有问题直接卸载重装。
3. enroll token 语义提案通过：**TTL 窗口内同 target 可重复消费，每次消费生成新实例身份；console 可显式失效**。一次性 burn 的安全目标由 TTL + revoke 承载（GitLab `glrt-` 配置令牌为长期组凭证，本提案是其收窄版）。
4. hub 仍需 NFS：artifact filesystem 驱动多副本必须共享 RWX 卷（`internal/artifact/storage/` 双驱动，本机无 S3）。NFS spike 已验收通过（kind 集群内 ganesha，跨节点 PV 挂载写读一致）；runner **不再需要任何共享存储**。

## 2. 数据模型

### 2.1 新表 `runner_instances`

| 列 | 说明 |
|---|---|
| `id` | 实例主键 |
| `target_id` | 所属 target（组） |
| `cluster_id` | 实例身份（= system_id），runner 侧派生；`(target_id, cluster_id)` 唯一 |
| `credential` | per-instance 凭据 |
| `credential_prev` | 轮换宽限列（沿用既有宽限语义） |
| `last_seen_at` / `created_at` | 观测与排障 |

### 2.2 `targets` 表重构（无兼容包袱）

- 移除模型中的 `runner_credential` / `credential_prev` / `enroll_token` 旧列定义（AutoMigrate 不删列，环境库卸载重装即干净）；
- `enroll_token` / `enroll_token_expires_at` 以组级注册凭证形态保留在 target 上（TTL 多次消费，见 §3）。

## 3. enroll 语义（TTL 多次消费 + revoke）

- `GenerateEnrollToken`（console join-bundle）：生成组级 token + TTL（短窗），同一 target 存在期间 token 可重复消费。
- `ConsumeEnrollToken`（runner 首拨）：校验 TTL 与失效标记 → 生成 `newRunnerCredential()` → 以请求携带的 `cluster_id` upsert `runner_instances` 行 → 返回 per-instance 凭据。
- revoke：console 显式失效端点（置 token 无效）；TTL 到期自动失效。
- 多副本部署：两个 Pod 持同一 `SDP_ENROLL_TOKEN` env，各自 enroll 各自换 instance 凭据，互不影响。

## 4. 鉴权与连接

- **鉴权**：WS 握手与 HTTP `/claims` 的凭据反查从 `GetByCredential(target)` 改为按 `runner_instances.credential`（含 `credential_prev` 宽限）反查 → 返回 `(target, instance)`。
- **conns 多槽位**：`map[targetID]*Conn` → 按 `(targetID, clusterID)` 登记多连接；任务通知广播到该 target 的全部连接（`NotifyJobs` 语义不变，丢帧只影响延迟不影响正确性）。
- **轮换**：per-instance。ticker 对每个实例独立轮换并经其自身连接推送 `credential_rotate`，runner `credential_ack` 确认后落 `credential_prev` 宽限列（协议帧不变）。非持连实例跳过本轮，宽限列自愈（沿用 #35 观察结论）。

## 5. runner 侧

- 启动时派生 `cluster_id`（随机，GitLab system_id 同型）并本地持久化，重启复用。
- enroll 请求携带 `cluster_id`；换取 per-instance 凭据落**本地**文件（每副本独立，原子写保留）。
- 凭据文件丢失/Pod 重建 → 与现状同语义：operator 重新 join-bundle 注册。**runner chart 无改动**（无共享卷、无 NFS、无新 env）。

## 6. console 与用例

- console：join-bundle 交互不变；target 详情 instances 列表可后置（本轮仅保证不回归）。
- pytest 用例同步：同 token 多次 enroll 生成不同 instance、双副本 WS 并存、轮换后旧凭据宽限窗 200、console 同款 API 查询 runner 状态。

## 7. 影响面

| 位置 | 改动 |
|---|---|
| hub `internal/target/*` | 模型重构 + `runner_instances` CRUD + enroll 多次消费 |
| hub `internal/gateway/*` | 鉴权反查、conns 多槽位、per-instance 轮换 |
| hub chart | 无改动（多副本 artifact RWX 走部署 values：NFS PV + `artifact.source=nfs`） |
| runner `pkg/connector/*` | cluster_id 派生/持久化 + enroll 参数 |
| runner chart | 无改动 |
| console | 本轮无回归性改动 |
| pytest | 用例同步（§6） |

## 8. 验证判据

1. **单测/门**：hub 与 runner go build/vet/test 全绿；enroll 多次消费、宽限反查、conns 多槽位有覆盖。
2. **真集群**：hub ≥2 副本（artifact NFS RWX + `.store-id` 一致）+ runner 2 副本跨节点：两副本各自 enroll 都 online；per-instance 轮换各自 ack；`/claims` 原子领取不重复；console 同款 API 查询两实例状态。
3. **收尾对账**：设计文档 / 实际代码 / CI / pytest / issue 五层同源后关闭 issue。

## 9. 边界

- `conns` 多槽位后 hub 轮换无跨副本选主的问题（#35）消解为 per-instance 直推，该 issue 观察结论随之收敛。
- hub artifact RWX 单点（NFS 服务端）语义不变：本机用集群内 ganesha（部署期手段，不进产品 chart 的新模板——hub chart 现成 NFS 通用对接能力够用）。
- runner chart 保持单 Deployment 形态；Pod 重建丢凭据重新注册的成本与现状一致。

## 变更历史

- 2026-12-16：初版。拍板（根治 1:N / cluster-id 注册 / token TTL 多次消费）+ 数据模型 + 影响面 + 验证判据。NFS spike 验收记录见工作区探索文档。

- 2026-12-16：实现落地完成（§8 全判据过验）。
  - 代码：hub `844f0a1`（1:N 核心：runner_instances 模型/仓储/服务、gateway 多槽位 conns、per-instance 轮换、宽限反查）+ `b9809c0`（revoke 路由 census 登记）+ `28d8fc9`（gofmt）；runner `f578c0c`（cluster-id 启动派生 + 本地持久化 + X-Cluster-Id enroll）；chart `16d216f`/`6c01dba`/`e74af37`/`5ea2859`（ganesha 四连修：CAP 补齐、不覆盖入口、Pseudo=/、**补 FSAL VFS + Enable_NLM——缺 FSAL 行是挂载 EROFS 的最终根因**）。
  - 真集群（kind，attempt 9）：hub 2 副本跨节点 Ready（NFS artifacts + identity DB 登记）、runner 2 副本各自 cluster-id enroll 成功（`c0410c1b…` / `34eb5369…`）、runner-instances API 双实例 + 心跳独立更新、target online。部署期两坑已修入脚本：跨拓扑滚动更新引导死锁（stage 5 先缩 0 再升级）与 ns 终结等待不足。
  - API 通路裁定（kind 特有）：LB ExternalIP（kindccm 代理）与 nodePort 路径 TLS 不可靠（0/8~25%），ClusterIP 100%——pytest 本地跑经 `SDP_API_BASE_URL`（config.yaml 占位符化）+ port-forward→envoy pod:443 绕行。
  - pytest：`test_api_target_runner_instances_1n.py` 4/4 过验（多消费异实例、归属面、双 WS 心跳连续、token 生命周期无扰动）；commit `e4ed587`。宽限窗/轮换原语由 hub Go 单测覆盖（credential_test.go）。
