# 缺口分析 — runner 注册链路改造（chart 接线 enroll token + 文档对齐）

任务：基于 2026-12-16 注册链路梳理结论做改造。
档位：完整协议（Phase 0–2 已启动；Phase 3–4 待方案确认）。

## 真源消解（已裁定项，直接采用并标来源）

| # | 裁定 | 来源 | 成立前提 | 前提重核探针 | 结果 |
|---|---|---|---|---|---|
| Z1 | 演进路径：join-bundle v1 → per-target WS 鉴权链落地 → enrollToken 被消费 → 共享 token 收敛为纯引导凭据 | ADR-0001 §2 与 ADR-0002 §2 末段（两处一致） | 代码是否已走到「enrollToken 被消费」 | 读 gateway.go ServeWS + runner main.go | **已走到**：hub `ConsumeEnrollToken` 换发 per-target 凭据（gateway.go:196-203/228-231）；runner `WithEnrollBootstrap`（cmd/runner/main.go:100） |
| Z2 | ADR-0002 §3「enrollToken 只是预留凭据，不参与当前 WS 鉴权」、§6「消费端仍未接」 | ADR-0002 | 与 Z1 同一事实 | 同上 | **已过时（文档漂移）**：消费端已落地，文档未更新 |
| Z3 | runnerInstall.ts 注释「token 字段为演进预留」 | console/src/utils/runnerInstall.ts:17-18 | 同上 | 同上 | **已过时（同型漂移）** |
| Z4 | runner chart 未接线 SDP_ENROLL_TOKEN（deployment env 无此键、values 无通道） | 2026-12-16 链路梳理（本轮读码） | 梳理结论是历史探索结论，引用即复核 | grep deployment-runner.yaml/values.yaml | **复核通过**：deployment env 仅 TARGET_NAME/HUB_GATEWAY_URL/TARGET_AUTH_TOKEN/TARGET_VENDOR/TARGET_REGION/SDP_ROLLOUT_SVC_TARGET_PORT |
| Z5 | hub 侧零改动即可支持 enroll 路径（identity mode 默认 auto，探测顺序 shared→enroll→per-target） | gateway.go:212-243 | chart 是否显式覆盖 mode | grep hub chart values identity/WS_IDENTITY | **复核通过**：values 无 identity 键，走默认 auto；gateway.tokenRef 与 publicUrl 已配置 |
| Z6 | chart 凭据注入先例 = 明文 value + secretRef 双通道（authToken/authTokenRef 同型） | runner chart values.yaml target 段 | — | — | 复核通过，接线形态照此先例 |

## 数据流推演（接线后链路）

helm 部署 console 注册页取 join-bundle → operator 把 enrollToken 放入 Secret → helm install 引用 enrollTokenRef → env SDP_ENROLL_TOKEN 注入 → runner 首拨携 token 拨 `/gateway/ws` → hub `ConsumeEnrollToken` 原子消费换发 per-target 凭据（101 响应头 X-SDP-Runner-Credential）→ runner 落盘 `/etc/sdp-runner/credential` → 后续拨号走 per-target 凭据（GetByCredential）→ `targets.status=online`。

输入产生者核对：enrollToken 产生者 = console `POST /targets/:id/join-bundle`（已存在）；Secret 创建者 = operator（手工，一次性）；验证方式 = hub 日志 `WS identity=enroll` + targets 表 status=online。

## 缺口表

| # | 类 | 缺口 | 阻塞 | 处置 |
|---|---|---|---|---|
| B-1 | B | 改造范围：是否本次包含「共享 GATEWAY_TOKEN 收敛为纯引导凭据」（ADR 演进路径终点） | 是 | 问人 |
| B-2 | B | 文档/注释漂移（Z2/Z3）修正是否纳入本次交付 | 是 | 问人 |
| D-1 | D | enroll token 注入形态照 chart 先例：明文 value + secretRef 双通道（Z6） | 否 | 默认采用，交付时汇总确认 |
| D-2 | D | 验收 gate：本地 helm lint + helm template 渲染断言（SDP_ENROLL_TOKEN env 出现 / 不出现两态）；真集群 join 换发凭据 E2E 标注【未运行验证】交部署验收 gate | 否 | 默认采用 |

## C 类探针（排 Phase 1/3）

| # | 探针 | 验证方式 |
|---|---|---|
| C-1 | enroll 路径在 auto 模式下的探测顺序：token != gatewayToken 时先试 ConsumeEnrollToken——确认 helm 注入的 enroll token 不会被误判进 shared 分支 | 已静态确认（gateway.go:213-232 顺序），真集群回归时看日志 `WS identity=enroll` |
| C-2 | chart 渲染两态：设 enrollTokenRef 与不设时 deployment env 差异 | helm template 本地执行（Phase 3） |

## B/D 裁决记录

### 第一轮（2026-12-16）
- B-1 裁定：都做（chart 接线 + 共享 token 收敛 + 文档对齐）。用户原话「都做」。
- B-2 裁定：文档漂移修正纳入本次交付。

### 答复次生影响推演（第二缺口轮）

B-1 裁定改变的前提：共享 GATEWAY_TOKEN 不再是长期 WS 身份。引出新缺口：

| # | 类 | 缺口 | 阻塞 | 处置 |
|---|---|---|---|---|
| B-3 | B | **auto-enroll（ADR-0001 vendor/region 自建行）路径去留**——收敛后共享 token 的残余语义。两模型：①保留为纯引导（首连持共享 token+vendor/region 建行并立即换发 per-target 凭据，`serveSelfReported` 需加换发；ADR-0001 语义存续）；②废弃（唯一注册路径=console 建行+join-bundle，共享 token 从 hub/双 chart 完全摘除，ADR-0001 需用户重裁推翻） | 是 | 问人（模型层，不设推荐） |
| Z7 | 真源 | 迁移策略直接采用 fail-closed 直切：无 git tag、双 chart version 0.0.1（探针已核），与 runner-auth.md 2026-12-15「无定稿 release 无需兼容老 runner」裁决同款前提 | 否 | 已采用，标来源 |
| D-3 | D | hub identity mode 保持 main.go 写死 auto，不新增 env 配置面（SetIdentityMode 仅测试用）；收敛改 auto 探测顺序内部实现 | 否 | 默认采用 |
| D-4 | D | dev/本地部署流程适配随 B-3 模型走：①模型下 chart 默认共享 token 保留（语义=引导）；②模型下摘除并改 pytest 部署用例编排（admin token 建 target → 取 enroll token → helm 注入） | 否 | 随 B-3 裁定，不算独立待确认 |
| D-5 | D | 验收 gate：hub/runner go build+vet+test+gofmt；双 chart helm lint+template 两态渲染断言；console pnpm build+test（注释改动）；pytest 配置冒烟；真集群 join 换发 E2E 标注【未运行验证】交部署验收 gate | 否 | 默认采用 |

### 待呈现的方案确认 gate（铁律 6）
B-3 答复后产出 execution-plan.md（含鉴权语义变更清单、影响面、迁移顺序），经用户确认后才写第一份交付文件（含 chart/代码改动）。


---

# 执行方案 — runner 注册唯一流程化 + 凭据自续期

任务：把 runner 接入收敛为唯一产品流程（console 注册 → helm 引用 → 上报 → 自续期），废弃共享 token/auto-enroll 路径。
档位：完整协议；Phase 1 静态探索降级（无本地集群，E2E 归部署验收 gate，相关结论标【未运行验证】）。
文档落点：`software-distribution-platform-pytest/tmp/`（本文件 + gap-analysis.md）。

## 0. 目标终态（用户拍板，2026-12-16）

1. console target 页注册 → 取 join-bundle（gatewayUrl/apiBaseUrl/CA/一次性 enroll token）
2. helm 部署 runner 引用信息（enroll token 注入 env）→ 安装后首拨上报注册
3. console 显示 runner online
4. 临时凭证消费后，runner **自续期** per-target 凭据（新能力）

共享 token / ADR-0001 auto-enroll：废弃（用户裁定「这一条路才是一直产品使用的流程」）。无定稿 release（git tag 空、chart 0.0.1 探针已核）→ fail-closed 直切，无兼容期。

## 1. 凭据自续期设计（新增能力，核心决策）

**模型：hub 主动轮换 + runner 确认闭环 + PG 宽限列**

- `targets` 表加列 `credential_prev varchar`（AutoMigrate 只加不删，SSOT 契约）。双列语义：`RunnerCredential`=当前有效凭据，`credential_prev`=轮换过渡期旧凭据（空=无过渡）。
- 轮换流程（hub 侧，持 WS 连接的实例执行）：
  1. 周期触发（默认 24h，env `GATEWAY_CREDENTIAL_ROTATION` 可配，0=关闭供 dev）
  2. `newRunnerCredential()` 铸新凭据 → PG 事务：`RunnerCredential=新, credential_prev=旧`
  3. 经 WS 帧下发新凭据（新帧类型 `MessageCredentialRotate`，payload 含新凭据）
- runner 侧：收到帧 → 原子落盘覆盖 credential 文件（0600）→ 回确认帧
- hub 收确认帧 → 清 `credential_prev`（过渡结束）
- **宽限语义**：`GetByCredential` 查不到 `RunnerCredential` 时回查 `credential_prev` 命中即放行并立即补推新凭据帧——runner 丢帧/落盘失败不会失联，下一轮轮换再收敛
- 凭据文件丢失（PV 清空/误删）：无法自恢复（enroll token 已 burn）→ operator 重新走 console join-bundle 注册，与 kubeadm 证书过期语义一致，不做自动兜底

泄漏半径：单 target × 轮换周期（24h）× 时限，对齐 runner-auth.md §6 双层身份模型语义。

## 2. 分步拆解（前置/操作/断言）

| # | 步骤 | 前置 | 操作 | 断言（期望值来源=本方案+现有先例） |
|---|---|---|---|---|
| S1 | hub 帧协议 | — | runner `api/v1alpha1` 加 `MessageCredentialRotate` + payload（hub/runner 共享 wire 包机制与既有 Message* 常量同源） | 两仓编译过；常量唯一来源 |
| S2 | hub 凭据轮换 | S1 | `credential.go` 加 `RotateCredential(targetID)`（双列事务）+ `ClearPrevCredential`；`GetByCredential` 加 prev 回查；gateway 加周期轮换器（复用 connectH 持连映射）+ 确认帧 handler | go build/vet/test；单测覆盖：轮换双列、prev 回查、确认清列 |
| S3 | runner 自续期 | S1 | connector 加凭据帧 handler（落盘+确认帧）；落盘复用 `persistCredential` 原子写 | go build/vet/test；单测：帧→落盘→确认、落盘失败不失联（旧凭据宽限） |
| S4 | hub 收敛 shared/auto-enroll | S2 | ServeWS 删 `WSIdentityShared` 分支与 `serveSelfReported`/`Enroll` auto-enroll（auto 探测序只剩 enroll→per-target）；匿名 dev 开关保留评估（dev 无 token 直接 401，靠轮换周期=0 + enroll 流程） | go gates；负路径：无效凭据 401；`gateway: target %s auto-enrolled` 日志断言摘除 |
| S5 | runner chart 接线 | S1-S3 | values `target.enrollToken`（明文 dev）+ `target.enrollTokenRef`（secretRef 生产，同 authTokenRef 先例）→ env `SDP_ENROLL_TOKEN`；摘除 `authToken`/`authTokenRef`/`vendor`/`region`（渲染零残留，runner-auth.md P4 同款核对） | helm lint+template 两态：设 ref → env 注入 secretKeyRef；不设 → 无 env；旧键零命中 |
| S6 | hub chart 收敛 | S4 | `gateway.tokenRef` 摘除（ServeWS 不再消费共享 token；tokenRef 无其他消费方——反向追踪已核 gateway.go 唯一消费）；`gatewayToken` config 保留 or 摘除随 S4 结论 | helm template 渲染零 `GATEWAY_TOKEN` 注入 |
| S7 | console 注释对齐 | — | `runnerInstall.ts:17-18` 注释改为已实现现状（enrollToken 消费链已落地） | pnpm build+test |
| S8 | 文档同步 | S1-S6 | ADR-0001 状态改 Superseded（用户重裁记录）；ADR-0002 §3/§6 更新（消费端已接+轮换机制）；DATA-MODEL §9.9 凭据生命周期；API-REFERENCE 网关鉴权 ⚠️ 解除；各文档变更历史追加，正文只写现状 | 死链扫描；变更历史格式合规 |
| S9 | pytest 部署用例编排 | S5 | 部署顺序插入：admin token 建 target → join-bundle 取 enroll token → secret → helm 注入；E2E 断言更新（auto-enroll 日志断言摘除、`WS identity=enroll`/`per-target` 断言） | 配置冒烟；真集群 E2E 标【未运行验证】 |

## 3. 运行前提

- 本地 gate：/usr/local/go/bin/go（hub+runner）、helm /usr/local/bin/helm、console pnpm。
- 真集群 E2E：部署验收 gate 承接，本地标注【未运行验证】。

## 4. 待确认项（模型层，本方案整体待批）

- ① 凭据轮换模型（hub 主动推 + 确认闭环 + prev 宽限列）是否认可；轮换周期默认 24h 是否合适。
- ② 共享 token 全面摘除后，dev 本地四件套流程变为「部署编排先建 target 取 enroll token」——接受部署脚本加这段编排（S9）吗。
- ③ ADR-0001 标注 Superseded（推翻已采纳 ADR 的记录方式）。

## 5. 已采用的默认假设（D 类，交付时汇总确认）

- D-3 identity mode 保持写死 auto（删分支后 auto=探测序 enroll→per-target），不新增 env 配置面。
- D-5 验收 gate 清单见 §2 断言列；轮换周期 env `GATEWAY_CREDENTIAL_ROTATION`，0 关闭。
- 凭据文件丢失不自恢复（operator 重新注册），注释声明豁免。
- `SetIdentityMode` 保留（测试用），shared 常量删除。

## 6. 影响面（反向追踪已核）

- `serveSelfReported` 调用点：gateway.go:195/215/225（auto 三分支）——S4 全部摘除，无其他调用方。
- `gatewayToken`/`cfg.GatewayToken` 消费点：gateway.go 构造+shared 分支——S4/S6 同批摘除；hub chart tokenRef 仅注入此 env（已核 values 注释）。
- `authToken`/`WithEnrollInfo` runner 消费点：main.go:81/105——S5 摘除 env 后 vendor/region 逻辑保留代码或同删（随 S5，倾向保留代码摘 chart 值，S4 已断 auto-enroll 链路，头部透传成 no-op）——**倾向同删**，泄漏面最小。
- 联动义务：swagger（hub 无 REST 变更，不触发）；console smoke 数量即契约（S7 仅注释不触）；docs 三源合并扫描（ADR-0001/0002/join-bundle/enroll/GATEWAY_TOKEN/auto-enroll）。

---
## 7. 后续轮（2026-12-16）：console 同款链路部署验证（A-runner-online）

用户拍板补部署验收段：console 同款 API 全链路（① join-bundle 取凭证/注册地址 → ② runner helm 部署消费 → ③ GET /targets 查状态）。落点经对抗分析裁定并入 post_verify（runner 是 COMPONENTS 之一，pod ready ≠ 链路活；「幂等放行 × 一次性 token 串行必挂」攻击被证伪——ensure 无条件重签 token，hub GenerateEnrollToken 每次替换 EnrollToken 字段）。

落地内容（pytest 仓 test_ssh_deploy_sdp.py）：
- `ensure_runner_enroll_secret` 增强 join-bundle 响应字段校验（gatewayUrl/caFingerprint/apiBaseUrl 非空 + expiresIn=="24h"，失败标记 FIELD-FAIL:<field>，不打值）。
- 新增 `probe_runner_online` 探针：console 同款 GET /targets（KC Bearer JWT），解析 status + lastHeartbeatAt；post_verify 轮询 8 轮 × 15s（总窗 120s = runner 心跳 15s × e2e-verify.sh:55 先例窗口），断言 `status=="online"` 且心跳 ≤120s；认证类失败 fail-fast。
- 修复 `pick_id` 的 targets 列表解析：GET /targets 响应为 `{data:{items:[...]}}`（hub common OKPaged），原实现把 data 当 list 迭代——真集群首跑必挂，由契约矛盾检索暴露（e2e-verify.sh 用 data.items vs ensure 用 data=list）。
- 设计文档 docs/design/ssh/test_ssh_deploy_sdp.md：断言清单 A-runner-online 行 + 变更历史。

验证状态：宿主门禁（py_compile/ruff/collect 6 条）+ 内嵌脚本 stub 七分支 + 探针解析契约七用例全过；真集群 E2E（实际转 online 时延、时钟偏差对 age 影响）标【未运行验证】，归部署验收 gate。

---
## 8. 本地整链实测（2026-12-16 下午）：E2E 闭环 + 两处缺口修复（hub f7b52fc / pytest 6b1b118）

用户本地 Docker Desktop k8s 按最新代码部署（hub 26.12.0.20261216105053 + runner 26.12.0.20261216105054），§5/§7 的【未运行验证】项全部真跑采证：

**链路证实**：① join-bundle 首拨换发——runner 启动日志 `per-target credential stored`，targets 行 enroll_token 清空、cred_len=64；② WS 心跳转 online——status=online 心跳 15s 节奏，且跨 hub 滚动重启自动重连；③ console 同款 API 探针——BFF 登录 + GET /targets 断言 online + 心跳 <120s 实测 PASS（heartbeatAge=8s）；④ 轮换帧→落盘→ack→宽限清除——缩短 credentialRotation=1m 后观测：凭据指纹翻转、prev 满格→一个采样间隔内清零、全程心跳连续不掉线；⑤ 宽限回查放行——park prev 后 claim 200（live/prev 双态）。

**实测暴露两处 hub 缺口（修复于 f7b52fc，热修镜像 26.12.0.hotfix150714 已滚动上线）**：
- `ClearPrevCredential` 配对谓词反了：runner ack 回显**新凭据**指纹，原实现与**宽限值**比对恒不等 → 宽限永不清除（实测 prev 滞留跨两次轮换）。修正为与 live 凭据配对：runner 确认最新值才清；陈旧 ack 对不上 live 值同样不清，防过早关窗语义保留。
- `resolveClaimTarget` 只查 live 凭据：claim 轮询是并行 HTTP 认证通道，轮换帧未投递窗口内（双副本竞态下可长达一个轮换周期——每 pod 独立 ticker、无跨副本选主）runner 持宽限值会被 401 锁出。修正为 `GetByCredentialGrace`（与 WS 拨号同款回查）。

**实测暴露 pytest 缺口（修复于 6b1b118）**：hub `/api/v1` Bearer 通道只认 `azp=sdp-backend`（KeycloakResourceClientID），KC sdp-console 直发 JWT 一律 401 errWrongClient——§7 的 `ensure_runner_enroll_secret`/`probe_runner_online` 真集群首跑必挂。console 真实链路 = `POST /api/v1/auth/login` 建 `sdp_sess` 会话（cookie jar）；两个函数改为 BFF 登录 + cookie（jar 0600 trap 清理），标记 `HUB-TOKEN-FAIL`→`HUB-LOGIN-FAIL`。stub 七分支实跑通过。

**遗留观察（非阻塞）**：hub 双副本下轮换无跨副本选主——非 runner 连接 pod 的 ticker 会白转一次 DB swap（事务安全、宽限列自愈），服务 pod 下一 tick 推帧闭环。帧投递时延 = 至多一个轮换周期，可接受；若要消除，后续可给 `RunCredentialRotation` 挂 coordination 集群锁（登记面多活语义不变）。

**部署状态注意**：本地 helm release revision 8 已对齐热修镜像 tag + credentialRotation=24h；下次正式构建交付新版本后应重装回正式 tag。
