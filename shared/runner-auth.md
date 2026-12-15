# runner-auth：Runner 机器身份与制品签发端点收口

> **权威规格**：本文档是 RunnerFlowWhitelist 延期收口时承诺的 machine-identity 决策（#26 拆出 #28）的正式裁定。
> 关联：`shared/features/object-storage-switch.md` §8/§9（上传/下载）、`shared/API-REFERENCE.md`（端点）、
> `shared/ADR-0001-runner-first-connect-enrollment.md`（runner 身份层）、`shared/invariants.md`。

## 1. 问题与历史

`POST /artifacts/upload-url` / `POST /artifacts/storage-url`（#28）按任意 key 签发 15 分钟 PUT/GET URL，
授权谓词是「持任意有效 bearer」而非「对 key 有权」。历史成因（2026-09-09 → 12-02 演进，考古结论）：

1. upload-url 生于 auth 可选、零 RBAC、无 key 注册表的时期，「key 归调用方」是对信息真空的诚实文档；
2. storage-url 随 G-6 复制同型契约（跨任务 consume 的中间产物不保证登记制品行，按 id 取会打断交接）；
3. 11 月 RBAC 落地时机器流无法被用户级 RBAC 门，白名单 fail-open + census ratchet 显式延期；
4. 12-02 架构反转已裁定 run 作用域流式上传 + 短期 token（§8），runner 流式改造排「下一批」——#28 是未完成迁移的投影。

**裁定原则：不推翻历史决策，完成已裁定的迁移。**

## 2. 跨领域方案盘点（2026-12 调研）

| 领域 | 方案 | 与 SDP 的关系 |
|------|------|--------------|
| GitLab CI（当年参考对象） | `CI_JOB_TOKEN`：逐 job 铸唯一 token，仅运行期有效，终态即吊销；跨项目 allowlist | **架构完全同构**（server↔hub / runner↔runner / job↔TaskRun Job），双层身份与 ADR-0001 延续 |
| GitHub Actions | OIDC id-token：claims（repo/ref/environment）进 JWT，消费方按信任策略匹配 | 无状态 claims 模型；适合无 DB 消费方。SDP 声明集 hub 已算过，塞 claims 是重复嵌入且 token 膨胀 |
| Kubernetes | TokenRequest / projected SA token：audience+expiry 绑定 | 依赖目标集群 SA 语义，runner 多形态下不可控 |
| AWS IRSA / GCP WIF | 工作负载身份联邦 | 印证「授权谓词 = 身份+声明匹配」 |
| SPIFFE/SPIRE | 工作负载证明 + 短时效 SVID | 理论最优但需独立基础设施，单 hub 架构下过重 |
| PyPI/npm/Sigstore trusted publishing | OIDC 短时效发布凭据 | 连写路径都收敛到短时效身份，佐证 upload 侧适用 |

**五条公理**（各方案交集）：①双层身份（长寿命载体 + 短寿命工作）；②授权可由凭据推导，凭据≠授权；
③生命周期绑定工作单元；④最小授权面在发放时刻确定；⑤泄漏半径 = 单工作单元授权面 × 时限。

## 3. 裁定：GitLab 同构双层身份模型

- **身份层（已有）**：target enrollment credential（ADR-0001）= runner 长寿命机器身份，承载 WS 通道。
- **工作层（新增）**：`SDP_RUN_TOKEN` —— hub 在 dispatch 时铸造的 per-run 短时效 JWT：
  - claims：`sub=run:<runID>`、`runID`、`jti`、`exp`（≈run 超时上限，默认 2h 上限封顶）、`aud=sdp-artifact`、`typ=sdp_run`；
  - 线格式：`sdp_run_<JWT>`（前缀路由进 run-token 校验链，与 §6.4 PAT 前缀同型）；
  - 签名：HMAC-SHA256，密钥 `ARTIFACT_STORE_SIGN_SECRET` 复用（同一 hub 进程内的既有信任锚）；
    未配置时启动期 fail-fast（与本地驱动签名 URL 同门槛），不静默降级。
- **下发通道**：`ApplyPipelineRunPayload.RunToken`（WS 已鉴权帧）→ runner `PipelineRun.Spec.HubRunToken`
  → `TaskRun.Spec.HubRunToken` → Job pod env `SDP_RUN_TOKEN`（main + consume 容器）。
- **授权谓词**（hub 签发端点）：token 有效 → `key ∈ 该 run 声明集（resolved produces ∪ consumes）`；
  run 终态即拒（即时可撤销优于纯无状态）——**授权集服务端解析**（GitLab 模型），不进 claims。

## 4. 端点授权矩阵

| 调用方 | upload-url | storage-url |
|--------|-----------|-------------|
| run token（目标形态） | key ∈ 本 run produces | key ∈ 本 run produces ∪ consumes（跨任务 consume 是平台明确场景，consumes 声明即授权） |
| bearer + runId（P2 过渡） | key ∈ 该 run 声明集 | 同左 |
| 无 run 身份（无 token / 无 runId / 用户 JWT） | **403** —— 引导走 `GET /artifacts/:id/download`（行级 + RBAC 面）；机器流改用 per-run token | 同左 |

#29-D 桥移除（fail-closed）：P1 全局声明集桥（`DeclaredKeyPatterns` + 200 弃用信号
`ERR.11200001`）已删除。无运行身份的签发一律 403 `ERR.11403006`（module 11 + HTTP 403
桶 + seq 6），响应带 reasons 自描述迁移指引（`$SDP_RUN_TOKEN` + `$SDP_RUN_ID` 或
`GET /artifacts/:id/download`）。授权谓词收敛为单一不变量：**一次执行 = 一个精确身份
（run + 代 + 声明集）**；任何"证明不了身份就放行"的旁路都不存在。

实现注记：console 人流下载制品走 `GET /artifacts/:id/download`（行级 + RBAC），从不调用
签发端点，故桥移除不打断任何真实调用方；census 普查零存量模板，无迁移对象。

归属校验（run → pipeline → component）沿用既有 `RunSource` 解析面。

## 5. 迁移路线与验收

| 阶段 | 内容 | 验收标准 |
|------|------|----------|
| P1 桥 | 两端点 key∈声明集校验（全局声明集回退），调用方契约零变更 | pytest 越权 key 403 用例绿 |
| P2 | storage-url runId 化（runner 自产 consume 脚本同批带 runId） | runner CI + pytest 双仓绿；API-REFERENCE 同步 |
| P3 | per-run token 铸造/下发/校验全量落地；upload-url 支持 token 路径 | dispatch 链路 contract test；SDP_RUN_TOKEN 注入断言 |
| P4 | 共享 `SDP_HUB_API_TOKEN` 机器用途退役（R1）；**R2 完成**：runner chart `SDP_HUB_API_TOKEN` env 与 `hub.apiToken` 键彻底摘除；RunnerFlowWhitelist 两行注释改为「已自守收口」；**D 桥移除**：`authorizeKey` 删全局声明集回退，无 run 身份一律 403 | #28/#29 关闭；census fail-fast 保持绿；pytest 无身份签发 403 用例绿；四仓 CI 绿；`helm template` 渲染无 `SDP_HUB_API_TOKEN` |

**必须保留的资产**：①bytes 绕过 hub（presigned 直传，§9 唯一例外原则）；②声明 key 作任务间契约
（`${VERSION}` 参数化命名灵活性，声明集内自由命名）。fail-open ratchet 作为**迁移期历史机制已退役**——
授权边界一律 fail-closed（D 桥移除、token 换发失败即报错，见 §6）。

## 6. 泄漏半径与残余风险

- per-run token 泄漏：半径 = 单 run 声明集 × exp 时限；run 终态即失效。
- **重跑/重投的 token 换发**（#30）：终态 run 被 rerun（任务级）或 redispatch（run 级）复活时，首代 token 已接近或超过 `exp`，直接复用会在重跑任务上传制品时 401。hub 在这两条路径上重新 `Mint` token：rerun 通过 `RerunTaskPayload.RunToken` 下发、runner 写回 `pr.Spec.HubRunToken`；redispatch 在复制的 apply payload 上换发。**铸造失败即 fail-fast 报错、不重投**（2026-12-15 裁决，五仓无定稿 release 无需兼容老 runner）：不再继承首代已死 token，避免"重跑看似成功但制品上传 401 且无告警"。
  - rerun 还会产生新 TaskRun CR（新 Kubernetes UID = 代际身份），换发的 token 与代际绑定；历史代归档见 `GET /runs/:id/tasks/:name/attempts`。
- legacy 共享 credential 过渡期泄漏：半径从「整个桶」缩至「全体声明过的 key」（P1 后）；
  UUID 枚举成本 + AuditMiddleware 全量留痕。
- 目标集群内横向渗透（拿到 pod env）：与 GitLab「docker privileged / shell executor 共机」同级风险，
  由部署形态（Job 一次性 pod）缓解，属运维边界，不在本裁定内。

## 7. 变更历史

| 日期 | 变更 |
|------|------|
| 2026-12-15 | 初版裁定：GitLab 同构双层身份模型 + 四阶段迁移路线（#28 修复依据） |
| 2026-12-15 | #30：rerun / redispatch 复活终态 run 时换发 per-run token，绑定 TaskRun 代际 |
| 2026-12-15 | #30 收口：删除"铸造失败继承旧 token"降级，改 fail-fast（无定稿 release，无需兼容老 runner） |
| 2026-12-15 | #29-D：删除 P1 全局声明集桥，`authorizeKey` 无 run 身份一律 403 `ERR.11403006`；W 的 200 弃用信号退役；§4 矩阵与残留风险按 fail-closed 重写 |
| 2026-12-15 | #29-R2：runner chart 摘除 `SDP_HUB_API_TOKEN` env 与 `hub.apiToken` 键（R1 已证零消费方，machine 身份走 enroll/claim、任务 bearer 只取 `SDP_RUN_TOKEN`）；`helm lint`/`template` 绿、渲染零残留。#29 全部收口 |
