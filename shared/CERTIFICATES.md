# 平台 TLS 证书（统一生成与引用契约）

> 单一真源：本文档（`docs/shared/CERTIFICATES.md`）是平台**自身 TLS** 证书的生成源与引用契约的权威说明。
> 任何关于“证书在哪生成、被谁引用、如何替换”的疑问，以本文为准。

## 1. 定位

- `env/cert-build/cert-create.sh` 生成的证书是**商用 CA 证书申请之前的替代证书**（dev / staging / 本地联调占位）。
  真实 PKI 证书到位后，运维**手工创建同名 secret 替换**即可（secret 名与 key 名不变，组件无感）。
- **严格范围**：只管**平台自身 TLS**，绝不签发 / 触碰租户 `kubeconfig` 内嵌的 CA / client-cert
  （那些由用户自带，平台只做结构校验 + AES-GCM 信封加密存储，见 hub `internal/credentials`）。
- 与参考工程 `old/go-devops` 一致：**组件镜像与交付包不携带任何证书或私钥**；
  生产由运维手工建 secret，chart 只按 `secretName` 引用。`cert-create.sh` 是“没有 PKI 时的统一兜底”。

## 2. 生成器

- 源（单一真源）：`software-distribution-platform-hub/scripts/cert-build/cert-create.sh`（随版本包发布；pytest 仓 `scripts/cert-build/` 为测试副本，env 仓 `cert-build/` 为本地执行现场副本——CA key 所在地，三者同版）
- 行为：对 console / hub / hub-keycloak-http / harbor 四个组件各生成——自签 CA（**10000d**，`self-signed-ca-cert.sh`，CA 文件已存在则复用）+
  由 CA 签发的 server 证书（**10000d**，SAN 覆盖 `<component>.<ns>.svc` 链 + `*.sdpworkflow.com` +
  `sdpworkflow.com` + `127.0.0.1`；**不含** `localhost`）+ client 证书 / pfx（10000d）。
- 部署期由 pytest 仓 `TestCase/ssh/test_deploy_sdp.py` 的 `create_certs()` 运行 `scripts/cert-build/cert-create.sh` 副本（产物目录经 `CERT_OUTPUT_DIR` 环境变量指向用例受控目录）；
  也可随版本包分发到目标环境后运行。
- 产物目录：默认脚本同级 `certs/`，可由 `CERT_OUTPUT_DIR`/`CERTPATH` 环境变量覆盖（`self-signed-ca-cert.sh` 的 CA 复用判定以 `CERTPATH` 下 ca.key/ca.crt 为准）。
  脚本自身**不写集群**：仅在有 kubectl 时用 `create secret --dry-run=client -o yaml` 生成 `<component>-*-secret.yaml` 文件（不 apply）。
- 幂等：CA 文件已存在则复用；重复运行只重签证书文件，无集群副作用。

## 3. 消费契约（secret 名 / key / 用途 / 状态）

| Secret | 类型 / key | 生成方 | 消费方（引用点） | 状态 |
| --- | --- | --- | --- | --- |
| `console-tls` | generic: `ca.crt` / `server.crt` / `server.key` | 证书由 cert-create.sh 生成；secret 由 pytest 部署用例 `create_certs()` 创建 | ① console nginx 443 挂载 `/etc/nginx/ssl`（console chart `deployment.yaml` + `cert.secretName`）<br>② console `BackendTLSPolicy` 校验后端证书（`gatewayRoute.caSecretName`）<br>③ console nginx 只服务前端 SPA；`/api` 由网关的 hub 独立 HTTPRoute 承接（见 hub chart `templates/httproute.yaml`） | 复用同一 CA，统一核心 |
| `console-ingress-tls` | tls: `tls.crt` / `tls.key`（= 同一 console 证书） | 证书由 cert-create.sh 生成；secret 由 pytest 部署用例 `create_certs()` 创建（tls 类型） | Gateway **https listener** 终结外部 HTTPS（pytest 部署用例内嵌 Gateway https listener 的 `certificateRefs`） | **在用**，勿删（命名遗留自 ingress 时代） |
| `hub-tls` | generic: `ca.crt` / `server.crt` / `server.key` | 证书由 cert-create.sh 生成；secret 由 pytest 部署用例 `create_certs()` 创建 | ① hub Go 后端 TLS listener 挂 `/etc/hub-tls`（`deployment-hub.yaml` + `HUB_TLS_CERT_FILE`/`HUB_TLS_KEY_FILE`，`cmd/hub/main.go` 按 env 有无切 `ListenAndServeTLS`）<br>② hub `BackendTLSPolicy` 校验后端证书（`gatewayRoute.caSecretName`，validation.hostname=`hub.<ns>.svc.cluster.local`） | 与 console 同一 CA |
| `hub-keycloak-tls` | generic: `ca.crt` / `tls.crt` / `tls.key` | 证书（component=hub-keycloak-http）由 cert-create.sh 生成；secret 由 pytest 部署用例 `create_certs()` 创建 | ① keycloak HTTPS 挂 `/etc/keycloak-tls`（hub values `keycloak.extraEnv` 的 `KEYCLOAK_HTTPS_*` + `extraVolumes/extraVolumeMounts`）<br>② keycloak `BackendTLSPolicy` 校验后端证书（validation.hostname=`hub-keycloak-http.<ns>.svc.cluster.local`） | 与 console 同一 CA |
| `sdp-ca` | generic: `ca.crt` | pytest 部署用例 `create_certs()`（用 `cert-build/certs/ca.crt` 创建） | hub `auth.trustedCASecret` 出站信任自签 issuer（`deployment-hub.yaml` 挂 `/etc/sdp-ca` + `SSL_CERT_FILE`） | pytest 部署用例已 `--set auth.trustedCASecret=sdp-ca` 接上 |

> 历史说明：`console-ingress-tls` 命名源自早期 ingress-nginx 时代；网关切到 Envoy Gateway 后，
> 该 secret 由 pytest 部署用例内嵌 Gateway 的 **https listener** 引用（console chart 已无 ingress 模板）。
> 改名易让人误判其无用 —— **勿删**。

> **hub 独立路由（网关拆分）**：hub 对外 API 经 hub chart 的 `templates/httproute.yaml`
> （PathPrefix `/api` → hub svc:8080，后端真 TLS，配 `BackendTLSPolicy` 引用 `hub-tls`），与 console 的 `PathPrefix /` 拆为**两条独立路由**；
> 浏览器 `https://www.sdpworkflow.com:8443/api/v1/...` 由网关直连 hub，不经 console nginx 反代。
> hub service 为 `ClusterIP`（不对外直连），无对外直连端口映射。

## 4. 分发与创建 secret

**方式 A — 部署用例自动**：pytest 部署用例 `create_certs()` 在 TLS 前置阶段**直接运行源脚本** `cert-create.sh`
（脚本按自身位置定位**同目录** `self-signed-ca-cert.sh` 与产物目录 `certs/`）。**cert-create.sh 本身不建 secret**
（只生成证书文件，有 kubectl 时另产出 secret 的 dry-run yaml 文件）；真正建 secret 的是该用例的 `CERT_SECRET_PLAN`：用 `cert-build/certs/` 下的产物显式 `kubectl apply` 四个 secret——
`console-ingress-tls`（tls 类型，`console.crt`/`console.key`）、`console-tls`、`hub-tls`、`hub-keycloak-tls`
（后三个均 generic：`console-tls`/`hub-tls` 用 `ca.crt`/`server.crt`/`server.key` 三 key，
`hub-keycloak-tls` 用 `ca.crt`/`tls.crt`/`tls.key` 三 key），幂等（`--dry-run=client -o yaml | kubectl apply`，secret 已存在则更新）。

> 云上无 harbor 路径（部署用例 registry-remote 组合）执行**同一套 TLS 前置**（cert-create.sh 生成 + 显式建 4 secret + sdp-ca），并额外应用平台网关与 Envoy proxy 资源收敛（`ensure_platform_gateway`）；其 secret 接线与方式 A 一致，不依赖 cert-create.sh 的输出命名（`*-server-secret` 不匹配平台期望）。

**方式 B — 目标环境无 env 仓时手工执行**：

1. 把版本包内 `scripts/cert-build/` **整个目录**（或从 hub 仓拷 `scripts/cert-build/`）拷到目标环境（如 `/opt/sdp/cert/`）——
   `cert-create.sh` 按自身所在目录**同目录**调用 `self-signed-ca-cert.sh`，只拷单文件必失败。
2. 生成证书：
   ```bash
   cd /opt/sdp/cert && bash cert-create.sh   # NAMESPACE 默认 sdp-workflow（env 可覆盖）；无 --local-only 参数
   # 产出 <dir>/certs/{ca.crt, console.crt, console.key, console-client.*}（另有 hub/harbor 同构一套）
   ```
3. 用 kubectl 引用该目录创建 secret（**脚本不 apply，此步即真正建 secret**）：
   ```bash
   kubectl -n sdp-workflow create secret generic console-tls \
       --from-file=ca.crt=certs/ca.crt \
       --from-file=server.crt=certs/console.crt \
       --from-file=server.key=certs/console.key
   kubectl -n sdp-workflow create secret tls console-ingress-tls \
       --cert certs/console.crt --key certs/console.key
   kubectl -n sdp-workflow create secret generic hub-tls \
       --from-file=ca.crt=certs/ca.crt \
       --from-file=server.crt=certs/hub.crt \
       --from-file=server.key=certs/hub.key
   kubectl -n sdp-workflow create secret generic hub-keycloak-tls \
       --from-file=ca.crt=certs/ca.crt \
       --from-file=tls.crt=certs/hub-keycloak-http.crt \
       --from-file=tls.key=certs/hub-keycloak-http.key
   ```
4. hub 出站信任：确保 hub chart `auth.trustedCASecret=sdp-ca`
   （pytest 部署用例用 `cert-build/certs/ca.crt` 另建 generic secret `sdp-ca`，key 为 `ca.crt`，**无需单独手工创建**）。生产用公共 CA 时留空。

## 5. 商用证书替换（从自签切到真实 PKI）

自签证书仅为占位。拿到真实证书后，用真实文件**覆盖同名 secret** 即可，组件无需改动
（secret 名 / key 名契约不变，chart 仍按 `secretName` 引用）。

前置：从 CA 取得
- 服务端证书 `server.crt`（含完整链；如有中间证书请合并进同一文件）
- 服务端私钥 `server.key`
- 信任 CA（根 / 中间）`ca.crt`（用于校验 issuer / 后端 mTLS 校验）

步骤：

1. 重建 `console-tls`（generic，key 名不变 `ca.crt` / `server.crt` / `server.key`）：
   ```bash
   kubectl -n sdp-workflow create secret generic console-tls \
       --from-file=ca.crt=<真实CA路径>/ca.crt \
       --from-file=server.crt=<真实server证书路径>/server.crt \
       --from-file=server.key=<真实server私钥路径>/server.key \
       --dry-run=client -o yaml | kubectl apply -f -
   ```
2. 重建 `console-ingress-tls`（tls 类型，证书 + 私钥）：
   ```bash
   kubectl -n sdp-workflow create secret tls console-ingress-tls \
       --cert <真实server证书路径>/server.crt \
       --key <真实server私钥路径>/server.key \
       --dry-run=client -o yaml | kubectl apply -f -
   ```
3. 让挂载生效（chart 未强制 secret hash 滚动）：
   ```bash
   kubectl -n sdp-workflow rollout restart deploy/console deploy/hub
   ```
4. hub 出站信任：
   - 真实证书由**公共 CA** 签发 → hub chart `auth.trustedCASecret` 留空（Go 用系统信任池即可）；
   - 真实证书由**私有 CA** 签发 → 把其 `ca.crt` 单独建 secret 并设 `auth.trustedCASecret=<该 secret>`（复用 `console-tls` 的 `ca.crt` 亦可，只要同一 CA）。
5. 浏览器 / 客户端：重新信任新 `ca.crt`（若非公共 CA）；旧自签 `ca.crt` 指纹变化，已信任旧证书者需清理。

> ⚠️ 真实 server 证书 **SAN 必须覆盖 `www.sdpworkflow.com`**（及集群内 svc FQDN，若保留集群内访问），
> 否则 Gateway / nginx 报证书名不匹配（TLS handshake / x509 unknown authority）。

## 6. 已修正的历史漂移（本次 consolidat​ion 一并修复）

- `console/scripts/cert-create.sh` 注释称 `console-ingress-tls` 用于 “ingress 终结 TLS”
  → 实际由 pytest 部署用例内嵌 Gateway 的 https listener 引用（console chart 已无 ingress 模板）。
  脚本已**迁移至 `env/cert-build`** 并改正注释。
- console chart `values.yaml` 无 `frontGateway.tlsSecretName` value；
  TLS 实际引用点是 pytest 部署用例内嵌 Gateway 的 `certificateRefs`。
- console `README.md` 的 TLS 引用不含 `templates/ingress.yaml` 与 `ingress.tlsSecretName`（console chart 无 ingress 模板、values 无此 key）。

### 网关拆分 + 证书命名对齐 + 脚本迁移（本轮 consolidation）
- **网关拆分**：console nginx 只服务前端 SPA，不反代 `/api`；hub 拥有独立 `HTTPRoute`（`hub` chart `templates/httproute.yaml`，`PathPrefix /api` → hub svc:8080，后端真 TLS，配 `BackendTLSPolicy` 引用 `hub-tls`），与 console 各为一条独立路由。hub `service.yaml` 为 `ClusterIP`（不对外直连）；`local-kind-dev/deploy/kind.yaml` 无 hub 直连 `30080` 映射；`local-kind-dev/deploy/gateway-sdp.yaml` / `local-kind-dev/deploy/kind.yaml` 注释与上述一致。前端 `baseUrl` 维持相对 `/api/v1`（经网关直连 hub，无需重建镜像）。
- **脚本迁移**：根目录 5 个本地联调脚本（`deploy-` / `teardown-` / `undeploy-` / `stop-` / `clean-local.sh`）迁至 `software-distribution-platform-env/local-kind-dev/`；本地测试基础设施 `deploy/`（gateway-sdp.yaml / kind.yaml / envoy tgz）一并迁入 `local-kind-dev/deploy/`（随 env 仓跟踪，envoy `.tgz` 已 gitignore）。脚本 `ROOT` 重定义为上两级、互调用改 `$SCRIPT_DIR`；`undeploy-local.sh` 命名空间 `sdp-system`→`sdp-workflow` 修正。

## 7. 密钥轮换 / 过期

- CA 10000d、server / client 10000d。轮换时在生成器目录重跑（复用已有 CA 或一并重签），再用产物**重建**对应 secret
  （脚本自身不 apply：重跑 pytest 部署用例，或按 §4 方式 B 手工 `kubectl apply`）；
  或按 §5 用真实证书覆盖。
- 集群内挂载是否自动滚动取决于 chart 是否用 secret hash 注解触发重启；当前 console / hub 未强制，
  必要时手动 `kubectl -n sdp-workflow rollout restart deploy/console deploy/hub`。

## 8. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-10-22 | 设计裁定：网关后端全面 TLS 化——`cert-create.sh` 组件清单扩为 console / hub / hub-keycloak-http / harbor 四个；新增 `hub-tls`（generic 三 key，hub Go 后端 TLS listener + hub BackendTLSPolicy CA）与 `hub-keycloak-tls`（generic 三 key，keycloak HTTPS + keycloak BackendTLSPolicy CA）两个 secret 契约；hub 独立路由说明由"ClusterIP 明文后端"修正为"后端真 TLS + BackendTLSPolicy"；§4 方式 A/B 同步补齐四 secret 创建 | 用户裁定 hub 与 keycloak 后端一并改真 TLS 并各配 BackendTLSPolicy（envoy 后端证书校验）；网关级资源维持留在 env 不进三仓 chart |
| 2026-12-04 | 清理本地 kind 脚手架：TLS secret 创建真源统一为 pytest 部署用例 `create_certs()`；网关级资源真源统一为用例内嵌 Gateway 模板；本地部署路径叙述移除。 | 用户指令移除 local-kind-dev，引用真源收敛 |
| 2026-12-09 | 生成器真源迁 hub 仓 `scripts/cert-build/`（随版本包发布）：pytest 用例改跑仓内 `scripts/cert-build/` 副本（产物目录经 `CERT_OUTPUT_DIR` 指向用例受控目录）；env 仓 `cert-build/` 定位为本地执行现场副本并同步演进版 | 运维配套资产归属裁定：随版本包发布，执行位置不变 |
