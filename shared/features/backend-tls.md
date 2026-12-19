> **来源**：后端 TLS 化的缺口清单、验证 gate 与业界方案对比见 git 历史（audits 目录已清理）；权威证书/secret 契约为 [shared/CERTIFICATES.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CERTIFICATES.md) 与 [shared/KEYCLOAK.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/KEYCLOAK.md)。
> **定位**：本文件是**行为规格**（hub 后端 TLS 如何工作、信任如何锚定），不是跟踪记录。验收判定证据见 §6。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 shared 域的 ADR（`shared/ADR-*.md`）与 [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 1. 问题与目标

hub 后端以 TLS 提供（REST API + 执行回流通道，https 同端口 `8080`），执行侧凭 CA 信任 hub 后端，用户脚本零改动。若不校验对端身份，执行 Job 与任务脚本（curl 上传/下载）存在 MITM / 凭据泄露面。

**约束（bootstrap 悖论）**：自签 CA 无第三方背书，任何经 TLS 的带内通道都无法分发它自己的信任根。因此 CA 的信任锚必须是**带外通道**：集群内 = secret 挂载（k8s 内信任）；集群外 = 装机物料（IaC 通道）。

## 2. 范围

### 2.1 In-scope
- 执行侧→hub 连接走 `https://`，CA 由 secret 挂载注入。
- job Pod（任务容器）挂载 hub CA ConfigMap，使任务内 curl 原生信任 hub 后端。
- hub HTTPRoute 只带 `/api`（与 keycloak 路由 `/keycloak` 共存），由 `BackendTLSPolicy` 做后端 TLS 校验。

### 2.2 Out-of-scope
- keycloak 双端口 HTTPS（8443）：见 [shared/KEYCLOAK.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/KEYCLOAK.md)。
- 云上公网证书（Web PKI）：见 [shared/certificate-lifecycle.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/certificate-lifecycle.md)，触发条件未到。
- 网关级资源（GatewayClass/EnvoyProxy/Gateway）：由部署用例持有（真源 = pytest 仓部署用例模板），不随三仓 chart 分发。

## 3. 信任模型

- **CA 是公开物**（含公钥不含私钥）：保护的是**完整性**（防 MITM 整体替换信任根），非保密。
- **信任锚真源**：hub 启动时读 `EXEC_CA_FILE`（平台 CA `sdp-ca`）到内存；每次 launch 把这份 CA 写入 exec Job 的任务级 Secret（`ca.crt`），可执行体以它为 https 回调的信任锚。
- **job Pod**：可执行体把这份 CA 同步为 job 所在 ns 的 `sdp-hub-ca` ConfigMap → job Pod 挂载 + `SSL_CERT_FILE` → 任务内 curl 信任 hub 后端。真实 PKI 部署（CA 为空）时整条链路 no-op，走系统信任池。

```mermaid
flowchart LR
    SEC["secret sdp-ca (ca.crt)<br/>带外信任锚"] -->|"EXEC_CA_FILE 挂载"| HUB["hub Pod<br/>启动读入 CA"]
    HUB -->|"launch: 写入任务级 Secret ca.crt"| CS["exec Job Secret"]
    CS -->|"可执行体读入"| EX["execmode<br/>https 回调信任 hub"]
    EX -->|"ensureHubCAConfigMap upsert"| CM["ConfigMap sdp-hub-ca (job ns)"]
    CM -->|"挂载 + SSL_CERT_FILE"| J["job Pod<br/>任务内 curl 信任 hub"]
    GW["Envoy Gateway"] -->|"BackendTLSPolicy<br/>CA=hub-tls ca.crt"| HUB
```

## 4. 实现机制

### 4.1 hub chart CA 接线（`build/hub/charts/software-distribution-platform-hub/templates/deployment-hub.yaml`）
`auth.trustedCASecret` 非空时渲染两个 env：`SSL_CERT_FILE=/etc/sdp-ca/ca.crt`（hub 自身访问 Keycloak 的信任锚）与 `EXEC_CA_FILE=/etc/sdp-ca/ca.crt`（exec Job 回调信任锚）。留空则两个 env 都不渲染（真实 PKI 路径，不影响 Go 默认信任池）。

### 4.2 hub Go 侧读入（`cmd/hub/exec_conn_resolver.go`）
`newExecConnResolver` 在启动时读 `EXEC_CA_FILE` 到内存（文件不可读或为空直接 fail-fast，避免每个 Job 退回系统 CA 池后对自签网关报 `x509: unknown authority`）；未设置则告警并让 `ca.crt` 为空。

### 4.3 exec Job Secret 组装与 CA 同步（`internal/executor/k8s_driver.go` + `internal/runner/exec/`）
`buildSecret` 把 `ca.crt`（hub 内存中的 CA）与 `payload.json` 写进同一个任务级 Secret（清理路径为单一删除对）。可执行体 `execmode` 读入后：`ensureHubCAConfigMap` 在建 Job 前 upsert job ns 的 ConfigMap `sdp-hub-ca`（key `ca.crt`）；`jobbuild` 在 `HubCABundle != ""` 时为每个调用 hub 的容器（`fetch-artifacts` init + main）挂载该 CM 并设 `SSL_CERT_FILE`。空 bundle 整条 no-op。

### 4.4 hub 后端 TLS + 路由（`build/hub/charts/software-distribution-platform-hub/templates/httproute.yaml`）
`HTTPRoute hub` 单条规则 `/api`（keycloak 路由 `/keycloak` 独立）。`BackendTLSPolicy hub` 引用 `hub-tls` 的 `ca.crt` 校验 hub 后端证书（SAN 覆盖 `hub.<ns>.svc.cluster.local`）。hub 后端 TLS 由 deployment 挂 `hub-tls` + `HUB_TLS_CERT_FILE/KEY_FILE/CA_FILE` 开启；`gatewayRoute.enabled=false` 时回落明文。

## 5. 代码证据（实测 file:line）

| 行为 | 位置 |
|------|------|
| hub chart `EXEC_CA_FILE` / `SSL_CERT_FILE` 接线 | `build/hub/charts/software-distribution-platform-hub/templates/deployment-hub.yaml`（`auth.trustedCASecret` 条件块） |
| hub 启动读入 CA（fail-fast） | `cmd/hub/exec_conn_resolver.go`（`newExecConnResolver`） |
| exec Job Secret 写入 `ca.crt` | `internal/executor/k8s_driver.go`（`buildSecret`） |
| 可执行体读入 CA 并 upsert `sdp-hub-ca` | `internal/runner/exec/execmode/kube.go`（`ensureHubCAConfigMap`）、`execmode/conn.go`（`loadConn`） |
| job Pod 挂 CM + `SSL_CERT_FILE` | `internal/runner/exec/jobbuild/job_builder.go`（`HubCAConfigMapName`/`HubCAKey` 与挂载逻辑） |
| hub HTTPRoute `/api` + `BackendTLSPolicy` | `build/hub/charts/software-distribution-platform-hub/templates/httproute.yaml` |
| hub 后端 TLS 开关 | `deployment-hub.yaml`（`HUB_TLS_CERT_FILE/KEY_FILE/CA_FILE`，受 `gatewayRoute.enabled` 控制） |

## 6. 测试与验收

- **静态 gate**：hub `helm template` 全绿；hub `go build/vet/test` 全绿。
- **真集群 gate**（云上 E2E 回归）：

| 项 | 判定证据 |
|------|------|
| B keycloak HTTPS | keycloakx env→args 自动追加 `--https-*`：日志 `Listening on: https://0.0.0.0:8443`；网关上游 `keycloak:8443` 返回 200 |
| C 证书链落地 | 部署用例（pytest 仓 `TestCase/ssh/test_ssh_deploy_sdp.py`）生成 `hub-tls`/`hub-keycloak-tls` 四 secret，hub/keycloak 后端均以 TLS 起 |
| D BackendTLSPolicy CA 校验 | 网关上游均 `response_flags:"-"`、`upstream_transport_failure_reason:null`、SNI `www.sdpworkflow.com` 命中（运行时证伪） |
| E issuer / xforwarded | `KEYCLOAK_ISSUER` 钉死 + `auth.resolveHostIp` hostAlias 回归；`/keycloak/.../token` 经网关 200 |
| F README 同型扫描 | 三仓扫描 `ws://hub`/`8080 明文`并同步 |

## 7. 决策记录（指针）

后端 TLS 化方案权衡、业界成熟方案对比（指纹 Pinning / 短时效凭证 / 公网 PKI 三派）、bootstrap 悖论论证见 git 历史（原 `GAP-BACKEND-TLS-2026-10-22` §6，audits 目录已清理）。

## 8. 实现记录

- **hub chart**：`build/hub/charts/software-distribution-platform-hub/templates/{deployment-hub.yaml,httproute.yaml}`
- **hub Go**：`cmd/hub/exec_conn_resolver.go`（CA 读入）、`internal/executor/k8s_driver.go`（`buildSecret` 写 `ca.crt`）、`internal/runner/exec/{execmode/kube.go,execmode/conn.go,jobbuild/job_builder.go}`（`sdp-hub-ca` upsert + Job 容器挂载 + `SSL_CERT_FILE`）
- **权威证书契约**：docs `shared/CERTIFICATES.md` §3（`hub-tls`/`hub-keycloak-tls`）
- **关联特性**：[shared/features/target-access-modes.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/target-access-modes.md)（目标接入与凭据承载）
