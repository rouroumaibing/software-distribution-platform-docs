# 云上验收 gate 待确认清单（CLOUD-GATE-CHECKLIST）

> 用途：云上 gate 实跑前的执行清单。把散落在 `PLANS.md`、各 feature 文档里的
> 「未完成 / 待验证 / 他域 / 代码侧落地·验收 gate 待云上」条目，按**云上验收的相关性**收口到一处，
> 供执行人逐项确认、留证。
>
> 状态权威仍是 `plans/PLANS.md`——本清单不自持状态，只做「云上验收专项」的执行编排；
> 编号族权威见 `ID-INDEX.md`。凡本清单与 `PLANS.md` 冲突，以 `PLANS.md` 为准。

---

## 0. 执行摘要

云上验收入口：pytest 仓用例（四步 E2E 已全部转译为 pytest：api 契约冒烟 / 取消重跑 / canary / example-release），由 pytest 全量收集编排——它只编排、不部署、不清理，
串行执行四步 E2E（`e2e-smoke` → `e2e-cancel-rerun` → `e2e-canary` → `e2e-example-release`），
只认结尾 `RESULT: PASS=n FAIL=m` 行判定（FAIL>0 / 无 RESULT 行 / 非零退出即停），证据落
`tmp/evidence/`。

三个决定性的前置事实：

1. **云上环境可能为归零态**。历史验收记录（§5）是当时的状态，不是常驻状态；部署链重建后才能跑任何云上 gate。
2. **「代码完成」≠「验收 gate 通过」**。`PLANS.md` 文首定义了完成语义：凡标「代码侧落地」而 gate 未跑者，
   须显式标注「待云上」。本清单 P1 大都是这类——代码已落、只欠云上实跑。
3. **本地已闭环 ≠ 云上已闭环**。网关后端 TLS、OIDC 冷启动重试等已在本地 kind 验证，
   云上是另一次独立验收，需按本文逐项重跑确认。

一次通过的标准动作序：`§1 重建环境 → §2 跑 pytest 验收集（四步 E2E 转译用例 + 协调/运维用例，全量 collect 为门） → §3 逐项确认 → §4 收证据 → 结果记入 PLANS.md / DONE.md`。

---

## 1. P0｜环境前置（不先做则 gate 无法启动）

| # | 确认项 | 通过标准 | 权威落点 / 命令 |
| --- | --- | --- | --- |
| P0-1 | 云上环境是否已重建 | `sdp-workflow` / `harbor` / `sdp-run` 三命名空间存在，工作负载 Running，PVC Bound | `kubectl get ns,pods,pvc -A`；归零则按 pytest 仓部署用例重跑 |
| P0-2 | 网关与 DNS/证书链 | Gateway Programmed，https=443 listener，harbor/www 内网 DNS 解析正确，CA 已分发全节点 | `shared/NETWORKING-GATEWAY.md` |
| P0-3 | pytest 验收集可运行 | 四步 E2E 转译用例 + 协调/运维用例 collect 全过；契约冒烟用例能跑出 `RESULT` 行 | pytest 仓 `pytest TestCase/ --collect-only` |
| P0-4 | 令牌与访问参数 | TOKEN 留空时动态换取可用；BASE/KC_ISSUER/KC_* 与云上实际一致（云上 issuer 无 8443 端口） | pytest `config.yaml`/`.env` 变量入口；`KC_ISSUER=https://www.sdpworkflow.com/keycloak/realms/sdp` |
| P0-5 | hub 镜像是否上云 | 若本次验收要覆盖 OIDC 冷启动重试修复，需确认云上 hub 镜像为含修复版本 | 本地镜像版本与 `build/hub/build.sh` 产物 tag 对齐 |

> 执行策略：先跑 pytest 契约冒烟打通前置，再跑全量验收集。前者是后者的前置，不可换序。

---

## 2. P1｜云上 gate 直接相关（代码已落地，待云上实跑确认）

这些是 `PLANS.md` 标注「代码侧落地·验收 gate 待云上」的项。

| 编号 | 确认项 | 当前状态 | 云上确认动作 / 通过标准 | 权威落点 |
| --- | --- | --- | --- | --- |
| **O-42 G2** | 网关 ELB 健康探针归因 | 未归因（既有 4×200 属结果性通过） | 查 EG 插件 autogen ELB 的探针协议/路径/端口/Host；若用业务路径 + 无匹配路由的 Host 探活，Envoy 404 会误摘整入口 → 须改显式就绪端点 | `PLANS.md` §2 O-42；[pytest#8](https://github.com/rouroumaibing/software-distribution-platform-pytest/issues/8) |
| **#31 / O-31** | 任务容器安全加固 | 加固逻辑在 hub `internal/runner/exec/jobbuild`，对目标侧 task Job 生效 | 随 exec 端到端回归一并验证非特权任务 SecurityContext 注入 | `hub/features/exec-architecture.md` |
| **exec 端到端** | exec 通道全链路（hub 领取 → Job → 回调） | 本机 Docker Desktop k8s 全栈绿；真实目标集群 / SSH 端到端未回归 | 四步 E2E 转译用例全绿；真实目标集群与 VM（ssh）目标各跑一条 | `hub/features/exec-architecture.md` |
| **#5** | 告警出口部署 | 规则文件 + promtool 验证已过；Prometheus 进集群 + Alertmanager webhook 未实装 | 云上部署 Prometheus/Alertmanager，验一条告警经 webhook 送达 | `PLANS.md` §2 #5；[hub#40](https://github.com/rouroumaibing/software-distribution-platform-hub/issues/40) |
| **#25 / O-29** | 弱口令整改 / harbor 正规 CA + private | 生产 hardening 留待 O-29；自签 CA + dev 初始口令 | 云上确认 master 强随机、`valueFrom.secretKeyRef`、凭据轮换；正规 CA 与 sdp 项目 private + imagePullSecrets | `PLANS.md` §2 #25/#29 |
| **#8 / #10** | canary 真流量 + 精确权重回传 | 历史 PASS=9 FAIL=0；环境归零后待重跑 | 本次 gate 的 `e2e-canary` 重跑，验 50% 双版本并存 + 权重快照回流 + 100% 收口 | `shared/E2E-THREE-PIPELINES-2026-09-26.md` §9 |

---

## 3. P2｜上线前置 / 他域（非 gate 硬阻塞，但需明确责任与结论）

| 编号 | 确认项 | 状态 | 说明 | 权威落点 |
| --- | --- | --- | --- | --- |
| **#26 / O-26** | 备份策略 | 脚本+设计已落地 | 云节点真集群首跑与恢复演练待执行 | `PLANS.md` §2 #26；`shared/backup-restore.md` |
| **#27 / O-27** | 证书续期策略 | 续期机制已落地 | `cert-renew.sh --check-only` 接 cron + 告警待接线 | `PLANS.md` §2 #27；`shared/certificate-lifecycle.md` §2 |
| **#29** | imagePullSecrets 支持 | chart 已渲染 | 正规 CA 替换首跑待窗口 | `PLANS.md` §2 #29 |
| **#30** | 权限「入口按权限降级隐藏」 | 已落地 | `capabilitiesApi` 驱动 tab 过滤，服务端 403 仍是墙 | `DONE.md` §1.2「权限 UI」 |
| **#35 / O-35** | 结构化日志 + 集中采集 | JSON schema 已落地 | 采集后端（Loki/ES）未立项，非 gate 硬阻塞 | `PLANS.md` §2；`shared/features/api-edge-hardening.md` |
| **#36 / O-36** | 通知渠道 Webhook 适配器 | 已落地 | O-5 告警可经 Webhook 出站 | `shared/features/notifications.md` |
| **E1** | 证据留存边界 | 已收口 | 生成内容统一落 pytest 仓 `tmp/evidence/`（gitignore），`tmp/evidence/baseline/` 人审后可入库 | `console-ui-verification-testcases.md` §九 |
| **UI 验证缺口** | 五态与视觉基线人审 | 未闭环 | 本地 kind 前端呈现验证，非云上 gate | `console-ui-verification-testcases.md` |
| **O-17/O-18/O-22②** | 版本选择联动 / 构建环境模板 / Build→Harbor 对接 | 最小版落地，完整版留守 | 产品语义未定稿 | `PLANS.md` §2 |

---

## 4. 测试与证据汇总（gate 通过 = 以下四步全绿）

| 步骤 | 用例 | 判定 | 最近一次云上结果 |
| --- | --- | --- | --- |
| 1 冒烟 | `e2e-smoke` | RESULT PASS=n FAIL=0 | PASS=15 FAIL=0 |
| 2 取消/重跑 | `e2e-cancel-rerun` | RESULT | PASS=11 FAIL=0 |
| 3 灰度 | `e2e-canary` | RESULT（需 kubectl + STABLE/CANARY_IMG） | PASS=10 FAIL=0 |
| 4 发布 | `e2e-example-release` | RESULT（需 kubectl） | PASS=7 FAIL=0 |

**证据留存**：全部 tee 到 `tmp/evidence/<UTC>/<用例>.log`，汇总 `summary.txt`；FAIL>0 / 无 RESULT / 非零退出即停。
**执行顺序不可换**：smoke → cancel-rerun → canary → example，前者是后者前置。

---

## 5. 最近一次云上实跑基线

### 5.1 gate 结论

四步全绿，总判定 PASS：smoke 15/0、cancel-rerun 11/0（含 rerun 后新尝试 phase=Running）、canary 10/0（50% 暂停窗口双版本真实流量 20/20，终态 100% 副本占满）、example 7/0（weight=100 语义：canary 占满、stable 归零）。

### 5.2 部署形态

- 镜像仓库：SWR `swr.cn-north-4.myhuaweicloud.com/sdp-20261022`（default-secret 拉取，未安装 harbor）。
- 组件：hub ×2 副本（`SDP_COORDINATION_ENABLED=true`，cluster `sdp-cloud`，artifact PVC 关闭）、console、PG `postgres:16-alpine`（PGDATA 子目录规避 csi-disk lost+found）、keycloak 26.x。
- 网关：CCE 官方 Envoy Gateway 插件（EG configmap proxy requests 收敛至 500m/512Mi），ELB 内网地址经 `/etc/hosts` 指向 `www.sdpworkflow.com`。
- 部署脚本：pytest 仓部署用例（`deploy-without-harbor` 路径 + `run.sh`）。

### 5.3 协调框架验证

- 两级选主：`coord_workers` 双实例注册心跳，`coord_leases` instance 租约唯一持有者即 master。
- 故障转移：强杀 master pod → TTL(10s) 到期后 standby 接管 instance lease，重建 pod 以 worker 注册，全程 API 探活 200。
- 参数：renewal 2s / ttl 10s（与 `hub/features/coordination-design.md` 一致）。

### 5.4 遗留 open 项

- 多副本生产化需为 artifact 配置 S3 兼容存储（OBS 等）；当前多副本形态 artifact 落容器临时盘，仅适用于协调/选主验证场景。
- example/canary 采样镜像 `curlimages/curl` 依赖节点缓存（源为公网 docker.io）；离线环境需推入私有 registry 并覆盖。

### 5.5 负发现

- **O-25 裁定偏移**：为打通 keycloak password grant（gate 动态取 token），云上 realm 导入改为 admin credential `temporary:false` + `requiredActions:[]`——与 O-25 设计的「首登强制改密（UPDATE_PASSWORD）」语义相悖。当前形态仅适用于验收环境；生产 hardening（O-29）须恢复 UPDATE_PASSWORD 并改走 console 首登链路，`PLANS.md` #25 已登记。
