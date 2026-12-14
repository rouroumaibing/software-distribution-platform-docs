# hub 认证子系统：Keycloak 子 chart 与 realm 预置

> **一句话**：hub 的 chart **内嵌** codecentric/`keycloakx` 7.3.2 子 chart（vendor 在 `charts/keycloak/`，随 hub **一次安装**），并预置本项目 realm `sdp` —— 它为 console 的 OIDC 登录与 hub 的令牌校验提供**身份底座**。
>
> **权威落点（代码）**：hub 仓 `build/hub/charts/software-distribution-platform-hub/` 下的 `Chart.yaml`（依赖声明）、`values.yaml`（`keycloak:` 参数段）、`templates/keycloak-realm-secret.yaml`（realm 预置，Secret 载体）。
> **权威落点（认证逻辑）**：hub 仓 [`internal/middleware/`](https://github.com/rouroumaibing/software-distribution-platform-hub/tree/main/internal/middleware)（`auth.go` / `user_context.go` / `WIRING.md`）。

---

## 1. chart 从哪来（上游来源与固定版本）

| 项 | 值 |
| --- | --- |
| 上游仓库 | [codecentric/helm-charts](https://github.com/codecentric/helm-charts) 的 [`charts/keycloakx`](https://github.com/codecentric/helm-charts/tree/master/charts/keycloakx) |
| chart 版本 | **7.3.2**（固定） |
| Keycloak 版本（`appVersion`） | **26.7.4**（Quarkus 发行版） |
| Helm repo 地址 | `https://codecentric.github.io/helm-charts` |
| 获取命令 | `helm repo add codecentric https://codecentric.github.io/helm-charts`<br>`helm pull codecentric/keycloakx --version 7.3.2` |

- **为什么用它**：`keycloakx` 是社区维护度最高的**官方通用** Keycloak chart（Quarkus 版），无任何厂商定制。
- **为什么不 vendor `~/Downloads/keycloak/keycloak`**：那份是**华为 CCE 定制 fork**（keycloakx **2.3.0** / Keycloak 22.0.5）——模板硬引用 `tenant-management-service-server` secret、`PAAS_CRYPTO_PATH` / `ENCRYPT_JGROUPS` 环境、CCE 节点亲和，以及标准镜像里不存在的 `keycloakadm add-mgn` Job 命令。在通用 k8s 上它的 Pod / Job **必起不来**，故不采用。
- 参考：[Keycloak 官方项目](https://github.com/keycloak/keycloak)。

---

## 2. 本地如何共存（vendored 子 chart，不走远程依赖）

子 chart **整包 vendor 进 hub 仓**，安装时不联网拉依赖：

```
software-distribution-platform-hub/
└── build/hub/charts/software-distribution-platform-hub/
    ├── Chart.yaml                      # dependencies: name=keycloak, repository=file://charts/keycloak
    ├── Chart.lock                      # 依赖锁定（helm dependency build 生成）
    ├── values.yaml                     # keycloak: 段 —— 参数透传入口
    ├── charts/
    │   ├── keycloak/                   # vendored 子 chart 源码目录（唯一人工维护点）
    │   └── keycloak-7.3.2.tgz          # helm dependency build 的产物（file:// 就地打包）
    └── templates/
        └── keycloak-realm-secret.yaml       # 项目 realm 预置（Secret sdp-keycloak-realm）
```

依赖声明（[`Chart.yaml`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/build/hub/charts/software-distribution-platform-hub/Chart.yaml)）：

```yaml
dependencies:
  - name: keycloak
    version: 7.3.2
    repository: "file://charts/keycloak"   # 本地 vendor，不触发联网
```

**三个必须知道的点**：

1. **`file://` 是本地路径依赖**：`helm dependency build` 会把 `charts/keycloak/` 就地打成 `keycloak-7.3.2.tgz`，**不联外网**。（当初拉取上游 chart 时才需联网一次：`helm pull`。）
2. **子 chart 内部 `name` 是 `keycloak`（非上游原名 `keycloakx`）**：须与 `dependencies.name: keycloak`、`values.yaml` 的 `keycloak:` 透传作用域一致，否则 helm 报「`keycloakx` 依赖缺失」。资源名由 `_helpers.tpl` 用 `.Chart.Name` 拼出。
3. **`charts/` 与 `.tgz` 并存是正常的**：源目录用于人工改动，`.tgz` 是 build 产物；打包交付时（`build/hub/build.sh` → `output/charts`）会把整个 chart 目录随 `charts` 交付，**不改仓内源文件**。

---

## 3. 参数如何传（values 透传链路）

链路：**hub `values.yaml` 的 `keycloak:` 段 → 子 chart 作用域 `keycloak.*`**。即 `keycloak:` 下的每个键，就是 keycloakx chart 的顶层 values。

```yaml
# hub: build/hub/charts/.../values.yaml
keycloak:
  image: { repository: harbor.sdpworkflow.com/sdp/keycloak, tag: "26.7.4" }   # 镜像走 harbor（部署用例预推），不走 quay.io
  hostname: ""                 # 对外前端地址（KC_HOSTNAME，完整 URL 含 scheme/端口/路径）；dev 留空由 proxy 推导
  extraEnv: |                  # 首次启动的 admin 引导（见 §7）
    - name: KEYCLOAK_ADMIN
      value: admin
    - name: KEYCLOAK_ADMIN_PASSWORD
      value: "sdp@12345"
    - name: KC_HOSTNAME_STRICT # KC26 生产模式强制 hostname 校验，dev 关掉
      value: "false"
    # hostname 非空时模板另注入 KC_HOSTNAME（完整对外 URL，须带 /keycloak 路径）
  extraVolumes: |            # 挂 realm CM（见 §5）
    - name: sdp-realm-import
      secret: { secretName: sdp-keycloak-realm }
  extraVolumeMounts: |
    - name: sdp-realm-import
      mountPath: /opt/keycloak/data/import
      readOnly: true
  args:                  # 替换镜像 CMD，等效 kc.sh start --import-realm
    - "start"
    - "--import-realm"
  database: { vendor: postgres, hostname: postgres.sdp-workflow.svc, port: 5432, database: CMDB, username: postgresql, password: postgresql@123 }
  serviceAccount: { create: false }
  ingress: { enabled: false }  # 子 chart 自带 Ingress 关闭：平台对外入口走 Envoy Gateway 的 HTTPRoute，不用 ingress-nginx（见 §4）
  proxy: { enabled: true, mode: xforwarded }   # ⚠️ 不是 keycloakx 默认的 forwarded，见「坑 5」
  http: { relativePath: /keycloak }    # ⚠️ 不能用 Keycloak 默认的 /auth，见「坑 4」
```

| 参数 | 作用 | 一句话说明 |
| --- | --- | --- |
| `image` | 镜像 | 固定 Keycloak 26.7.4，与 chart `appVersion` 对齐；仓库走 harbor（部署用例预推后节点从 harbor 拉） |
| `hostname` | 对外前端地址 | KC_HOSTNAME（完整 URL 含端口/路径）；dev 留空由 `proxy` 的 `X-Forwarded-*` 推导；设了**必须带 `/keycloak` 路径**（见 §6.5） |
| `extraEnv` | 附加环境变量 | 首次启动引导 admin 账号（`KEYCLOAK_ADMIN*`）+ `KC_HOSTNAME_STRICT=false`（dev 关 hostname 校验）+ `KEYCLOAK_HTTPS_CERTIFICATE_FILE`/`KEYCLOAK_HTTPS_CERTIFICATE_KEY_FILE`（keycloakx 检测到这对 env 时自动向 `kc.sh start` 追加 `--https-certificate-file/--https-certificate-key-file`，即开启 HTTPS 8443） |
| `extraVolumes` / `extraVolumeMounts` | 卷 / 挂载 | 把 realm Secret 挂进 `/opt/keycloak/data/import`；把 `hub-keycloak-tls` secret 挂进 `/etc/keycloak-tls`（HTTPS 证书，key= `tls.crt`/`tls.key`，CA 为 `ca.crt`） |
| `args` | 启动参数 | **替换**镜像 CMD：`start --import-realm` |
| `database.*` | 数据库 | 接本平台 postgres；chart 自动拼 `KC_DB_URL_*` 等环境 |
| `ingress.enabled` | 子 chart Ingress | **`false`** —— 平台对外入口走 Envoy Gateway 的 HTTPRoute（本 chart `templates/keycloak-httproute.yaml`，见 §4），不启用 ingress-nginx |
| `proxy` | 反代模式 | **`xforwarded`**（不是 keycloakx 默认的 `forwarded`）—— 解析 `X-Forwarded-*`，见「坑 5」 |
| `http.relativePath` | HTTP 相对路径 | **`/keycloak`** —— 刻意不用默认 `/auth`（会撞 console SPA 的 `/auth/callback`），见「坑 4」 |
| `serviceAccount.create` | SA | 复用默认 SA（`false`） |

**hub 自身的 OIDC 校验参数（顶层 `auth:` 段，与子 chart 无关）**

上表是**子 chart** 的参数（作用域 `keycloak.*`）。hub **自己**的鉴权开关是**另一个顶层键** `auth:`——它渲染进 hub Deployment 的环境变量（`KEYCLOAK_ISSUER` / `KEYCLOAK_CLIENT_ID` / `KEYCLOAK_RESOURCE_CLIENT_ID` / `LOGIN_MODE`），与子 chart 互不相干：

```yaml
# hub: build/hub/charts/.../values.yaml
auth:
  keycloakIssuerUrl: ""          # 空 => 关闭鉴权（dev 默认）
  keycloakClientId: "sdp-console"  # 登录 client（public + PKCE）；hub 与 console 共用同一取值
  resourceClientId: "sdp-backend"  # 资源 client（confidential）；hub 校验会话令牌 azp/aud == 它
  loginModeSeed: "default"        # 协议层登录模式初值（default|keycloak），运行后可经 API 切换
  adminClientSecret: ""          # sdp-backend 的 secret（org 载体组预置 + IDP CRUD 用）；真源 = 部署用例持久化的集群 Secret sdp-platform-secrets（.env 的 SDP_BACKEND_CLIENT_SECRET 已配置时每次部署对齐回该值）；hub env 生产通道 = adminClientSecretRef（Secret 注入），本明文值兼作 realm 首导字面量
  trustedCASecret: ""            # dev-only：自签 CA 时设为 sdp-ca（key ca.crt）→ 挂 /etc/sdp-ca + SSL_CERT_FILE
  resolveHostIp: ""              # dev-only：hub 解析不到 issuer 域名时，把 issuer host 指到该 IP（envoy svc）
```

| 参数 | 渲染为 | 一句话说明 |
| --- | --- | --- |
| `auth.keycloakIssuerUrl` | `KEYCLOAK_ISSUER` | realm 的公开地址；**空 = 关闭鉴权**。模板会去掉末尾斜杠，避免 `iss` 对不上 |
| `auth.keycloakClientId` | `KEYCLOAK_CLIENT_ID` | **登录 client `sdp-console`**（public + PKCE）；hub 与 console 共用同一取值（详见 §5 双 client 模型） |
| `auth.resourceClientId` | `KEYCLOAK_RESOURCE_CLIENT_ID` | **资源 client `sdp-backend`**（confidential）；hub 校验会话令牌的 `azp`/`aud` 必须等于它（双 client 二次签发的资源令牌面） |
| `auth.loginModeSeed` | `LOGIN_MODE` | 协议层登录模式初值（`default`\|`keycloak`）；运行后经 `PUT /api/v1/login` 切换并持久化到 hub DB |
| `auth.adminClientSecret` | `KEYCLOAK_ADMIN_CLIENT_SECRET` | hub 用 `sdp-backend` 服务账号调 Admin API（org 载体组预置 + IDP CRUD）；真源 = 部署用例随机生成持久化的集群 Secret `sdp-platform-secrets` 的 `backend-client-secret` key（`.env` 的 `SDP_BACKEND_CLIENT_SECRET` 已配置时每次部署对齐回该值 = 改 `.env` 即轮换；空 = 生成一次终身持有）：hub 容器经 `auth.adminClientSecretRef` 走 Secret 注入，realm CM 首导字面量仍消费明文值（ConfigMap 无 ref 通道），后续每次部署由用例经 Admin API 把库内 secret 幂等对齐回真源值（见 §7 服务账号行） |
| `auth.trustedCASecret` | 挂载 secret 名 | dev-only：把该 secret 的 `ca.crt` 挂到 `/etc/sdp-ca` 并设 `SSL_CERT_FILE`（Go 系统信任池读该变量）；pytest 部署用例建 `sdp-ca` 并 `--set` 传入 |
| `auth.resolveHostIp` | hostAliases IP | dev-only：hub 解析不到 issuer 域名时，把 issuer host 指到该 IP（本地 = envoy svc ClusterIP）；生产用真 DNS，留空 |

> **`auth` 与 `keycloak` 是两个不同的顶层键**，勿混。
> **键名仍与 console chart 的 `auth.*` 对齐**（同名 `keycloakIssuerUrl` / `keycloakClientId`），使同一份 values 可同时喂两端、避免 issuer 漂移；`keycloakClientId` 两端取值相同 = 登录 client `sdp-console`；hub 额外用 `resourceClientId`（→ `KEYCLOAK_RESOURCE_CLIENT_ID` = 资源 client `sdp-backend`）校验会话令牌 `azp`/`aud`（仅 hub 侧，见上表与 §5）。

**五个坑（都踩过）**：

1. **`args` 会替换镜像 CMD（不是追加）** —— 必须写全 `start --import-realm`；只写 `--import-realm` 会因缺子命令而启动失败。
2. **`extraVolumes` / `extraVolumeMounts` 是字符串（经 `tpl` 注入）**，不是 YAML 列表 —— 用 `|` 块标量写。
3. **命名空间**：hub chart 自己的模板（含 realm CM）注入 `metadata.namespace: {{ .Values.namespace }}`（默认 `sdp-workflow`）；子 chart 的资源用 `.Release.Namespace`，随 `helm -n sdp-workflow` 一并落该命名空间。
4. **`http.relativePath` 不能用默认的 `/auth`** —— console 是 SPA，它的 OIDC 回调路由就是 **`/auth/callback`**（`console/src/router/index.ts:14`）。若 keycloak 占住 `/auth` 前缀，nginx-ingress 会按**最长前缀**把 `https://<host>/auth/callback` 路由到 **keycloak**，登录回调直接失败。故本项目改走专属前缀 **`/keycloak`**（console 侧零占用）。
   **结构性隔离 > 依赖路由优先级**：不要用"再给 `/auth/callback` 加一条更长的 console 规则"来绕——那是跨 chart 的隐式优先级，任一侧改了路径就静默失效。
5. **`proxy.mode` 必须是 `xforwarded`，不是 chart 默认的 `forwarded`** —— Keycloak 官方语义：`forwarded` 解析 **RFC 7239 的 `Forwarded`** 头，`xforwarded` 解析 **`X-Forwarded-*`**。而本仓的入口网关 **Envoy Gateway** **只发 `X-Forwarded-*`**，不发 RFC 7239 `Forwarded`。用 `forwarded` 的后果：keycloak 取不到原始 scheme/host → 令牌 `iss` 被推导成集群内地址（`http://hub-keycloak-http.<ns>.svc/...`）→ hub 按配置的 issuer 校验**必然失败**。另：完全不设 `proxy-headers` 时，经代理的请求会因 origin 校验直接 **403**，所以此项必设。

**资源命名规则**：子 chart 资源名 = `<release>-keycloak…`。默认部署 release 名为 **`hub`**（见 §4），故实际是：

| 资源 | 名字 |
| --- | --- |
| StatefulSet | `hub-keycloak` |
| Service（HTTP + HTTPS） | `hub-keycloak-http`（keycloakx 渲染双端口：`http` 80 + `https` 8443；HTTPRoute 指向 8443） |
| Service（headless，JGroups） | `hub-keycloak-headless` |
| DB 密码 Secret（chart 自动生成） | `hub-keycloak-database` |
| TLS Secret（keycloak HTTPS 证书 + BackendTLSPolicy CA） | `hub-keycloak-tls`（generic 三 key，见 [CERTIFICATES.md](./CERTIFICATES.md) §3） |
| realm Secret（本项目模板） | `sdp-keycloak-realm` |
| HTTPRoute（对外 `/keycloak`） | `keycloak`（本 chart `templates/keycloak-httproute.yaml` 渲染，parentRef `sdp-gateway`） |
| BackendTLSPolicy | `keycloak`（同文件渲染，target `hub-keycloak-http:8443`，校验 `hub-keycloak-http.<ns>.svc.cluster.local`，CA 引用 `hub-keycloak-tls`） |

---

## 4. 安装步骤

**前置**：命名空间 + postgres 已就绪（keycloak 复用本平台 postgres；chart 里**不含** postgres）。

```bash
# 1) 前置依赖（若尚未装）
kubectl apply -f deploy/manifests/00-namespace.yaml       # ns sdp-workflow
kubectl apply -f deploy/manifests/10-postgres.yaml        # postgres（keycloak 的 DB）
kubectl -n sdp-workflow rollout status deploy/postgres --timeout=180s

# 2) 构建子 chart 依赖（本地 file://，不联网；产物 charts/keycloak-7.3.2.tgz）
helm dependency build build/hub/charts/software-distribution-platform-hub

# 3) 安装 / 升级（keycloak 随 hub 一次装齐，无需单独安装 keycloak）
helm upgrade --install hub build/hub/charts/software-distribution-platform-hub \
  --namespace sdp-workflow

# 4) 验证
kubectl -n sdp-workflow get pods -l app.kubernetes.io/name=keycloak   # hub-keycloak-0 Running
kubectl -n sdp-workflow logs hub-keycloak-0 | grep -i "import"        # 看到 realm 导入日志
kubectl -n sdp-workflow get httproute keycloak                         # /keycloak -> hub-keycloak-http:8443（sdp-gateway）
kubectl -n sdp-workflow get backendtlspolicy keycloak                  # 校验 hub-keycloak-http:8443，CA=hub-keycloak-tls
kubectl -n sdp-workflow logs hub-keycloak-0 | grep -i "Listening on"   # 应同时出现 http://0.0.0.0:8080 与 https://0.0.0.0:8443
# issuer 可达性（浏览器与 hub 都要能取到 discovery 文档）：
curl -k https://www.sdpworkflow.com/keycloak/realms/sdp/.well-known/openid-configuration

# 5) 验证预置账号 admin 可登录（password grant 直连 realm；sdp-console 已开 directAccessGrants）
curl -k -s -X POST https://www.sdpworkflow.com/keycloak/realms/sdp/protocol/openid-connect/token \
  -d grant_type=password -d client_id=sdp-console \
  -d username=admin -d password='sdp@12345' | head -c 160
# 返回包含 "access_token" 即成功；invalid_grant = 用户/密码不对或 realm 未导入
```

- 走交付形态时，`build/hub/build.sh` 会自动 `helm dependency build` + 把 `charts/` 复制进 `output/charts` 再打包（见 hub 仓 `build/hub/build.sh`），无需手工 build。
- **幂等**：`helm upgrade --install` 可重复执行。

**访问管理控制台**（两种方式：ingress 对外，或本地端口转发）：

```bash
# A) 对外（ingress 已开）：https://www.sdpworkflow.com/keycloak/admin/
# B) 本地端口转发（HTTPS 8443，与 HTTPRoute 后端一致）：
kubectl -n sdp-workflow port-forward svc/hub-keycloak-http 8443:8443
# 浏览器打开 https://localhost:8443/keycloak/admin/   → 用 §7 的 admin 账号登录
```

> HTTP 相对路径由 chart `http.relativePath` 决定；本项目**刻意设为 `/keycloak`**（不是 keycloak 默认的 `/auth`）——原因见 §3「坑 4」。
> ⚠️ 该前缀会让 **`/keycloak/admin` 也对外可达**（Prefix 匹配包含管理台）。生产建议给管理台加来源限制，如 `nginx.ingress.kubernetes.io/whitelist-source-range`。

---

## 5. realm 预置内容（一句话说明）

realm 由 [`templates/keycloak-realm-secret.yaml`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/build/hub/charts/software-distribution-platform-hub/templates/keycloak-realm-secret.yaml) 定义，Secret `sdp-keycloak-realm` 内嵌 `sdp-realm.json`（2026-12-14 起由 ConfigMap 改 Secret——realm JSON 内嵌 adminPassword 与 backend client secret 明文，Secret 收窄 etcd/RBAC 暴露面），经 keycloak 首次启动的 `--import-realm` **自动导入**（DB 已有该 realm 时不会重复覆盖）。

| 预置项 | 内容 | 一句话说明 |
| --- | --- | --- |
| realm | `sdp` | 本项目唯一的域（区别于内置 `master`）；用户 / 客户端 / 角色都挂在它下面 |
| `displayName` | `Software Distribution Platform` | 登录页显示名 |
| `sslRequired` | `none` | 允许非 HTTPS 访问（本地 / 内网联调用；**生产应改 `external`**） |
| `defaultLocale` / `supportedLocales` | `zh-CN` | 登录页默认中文 |
| `accessTokenLifespan` 等 | 300s / 会话 1800s… | 令牌与会话生命周期（与常见默认一致） |
| 客户端 `sdp-console` | **登录 client（浏览器 / SPA 用）**：public + PKCE(S256) + directAccessGrants（Flow A 密码直登） | 仅**发起**登录 / 换码；**不**承担 hub 验签。回调 `https://www.sdpworkflow.com/*` 与 `https://www.sdpworkflow.com:8443/*` 两个变体；不存 client secret；`baseUrl` = `/keycloak/realms/sdp/account`（随相对路径）。Flow A 用它做 password grant，Flow B 用它做 authorization code 登录 |
| 客户端 `sdp-backend` | **资源 client（hub 验签其签发的令牌）**：confidential + service account | 双 client 模型下，hub 以它做 **token-exchange（RFC 8693）二次签发**资源令牌（会话令牌 `azp`/`aud` = `sdp-backend`），浏览器 / console 不直接用它。token-exchange 权限（允许 `sdp-console` → `sdp-backend`）由 pytest 部署用例运行时幂等补丁开放，见 §8c |
| 角色 `default-roles-sdp` | 复合角色 | 新用户默认授予（composites 仅 realm 角色 `offline_access` + 内置 `account` 客户端的 `manage-account` / `view-profile`；**不含** `uma_authorization`） |
| 角色 `view` / `edit` / `admin` | 普通 realm 角色 | 与 hub 组件级 RBAC 的**粒度命名对齐**（授权判定仍落 hub，见 §6） |
| 用户 `admin` | **预置的人类登录账号（bootstrap）** | realm `sdp` 下的普通用户：用户名 `admin` / 密码 **`sdp@12345`**（`temporary: true`，**bootstrap 首登强制改密**，见 §6.5 / §7），带 `default-roles-sdp` + `admin` 两个 realm 角色、并挂入组 `/admin`；console 登录用它。**注意**：此 bootstrap 账号的 `temporary: true` 与「新建用户 `temporary: false`」是**两条独立路径**（见 §7.1），不要混淆 |
| 用户 `service-account-sdp-backend` | 服务账号 | realm JSON **静态预置**的服务账号（`serviceAccountClientId: sdp-backend`，**不是**客户端自动生成），手写 `clientRoles`：`realm-management` 的 `query-groups` / `manage-users` / `query-users` / `view-users`（org 载体组预置 + IDP CRUD 用，见 §8c） |
| protocolMapper `roles` / `groups` | OIDC 映射 | 把 realm 角色、组成员关系写进令牌（hub 当前只消费 `groups`，见 §6） |
| 组 `/org:<slug>`（**由 hub 运行时自动预置**） | 组织载体（**D1 默认 ②**） | 「组织」维度的落点：**静态 realm JSON 只预置 `/admin` 一个组**（admin 用户已挂入），`/org:<slug>` 类组不预置、由 hub `orgsvc` 在 `Create` 后幂等 `EnsureGroup("/org:<slug>")`、启动 `ReconcileGroups` 回填存量（`internal/keycloak` Admin 客户端，依赖 `KEYCLOAK_ADMIN_CLIENT_SECRET`；缺失则 dev 不建组只告警）。Keycloak Organizations 的**组织集导入未证实**，故仍走 ② 路径（见 `shared/ACCOUNT-PERMISSION-MODEL.md` §2.1 / §2.3）。**`/org:` 为保留前缀** —— 该类组**不得**作为 `subject_type=group` 的绑定主体（组织不作 RBAC 主体）。**无需**开 realm 的 Organizations 开关（可避免 identity-first 登录流变化）。**真集群 E2E 已验证**：hub 注入 issuer+secret 后 `POST /orgs` 201 → KC 组列表出现 `org:e2e-org2`；还原 env 后 dev 姿态恢复 |

**双 client 模型（详见 [AUTH-ARCHITECTURE.md](AUTH-ARCHITECTURE.md) §4）**：

- 浏览器 / console 用 **`sdp-console`**（public + PKCE）登录或换码，拿到的是 `sdp-console` 令牌；
- hub 在拿到 `sdp-console` 令牌后，**以资源 client `sdp-backend` 做 token-exchange 二次签发**，会话持有 `azp`/`aud` = `sdp-backend` 的资源令牌；
- hub 中间件只校验 `azp`/`aud` == `sdp-backend`（即 `KEYCLOAK_RESOURCE_CLIENT_ID`）；
- 该模型下 `sdp-console` 与 `sdp-backend` 是**两个独立 client**，用途不同，**刻意不相等**，不是配置漂移。旧的「hub 被动验签、复用 console client ID、不需要单独建 client」结论已作废。

**E2E 揪出的三个 KC26 集成坑（均已修/规避）**：
1. **realm JSON 的 `realmRoles` 装不下 realm-management 客户端角色**：`query-groups` / `manage-users` 是 realm-management **client roles**，写在 user 的 `realmRoles` 里会被 `--import-realm` **静默丢弃**（导入不报错），provisioner 调 Admin API 时 403。realm JSON 对 user 写的是 **`clientRoles`: {"realm-management": ["query-groups","manage-users","query-users","view-users"]}**（`build/hub/charts/.../keycloak-realm-secret.yaml`，仅新 realm 首次导入生效）；存量 realm 用 kcadm 对 `role-mappings/clients/<realm-management-uuid>` POST 角色数组补授（`add-roles` 在此场景报 `Role not found`，须走 REST）。
2. **issuer 端点形态**：KC 26 实际通告的 issuer 是 `http://hub-keycloak-http/keycloak/realms/sdp`（svc **短名**、默认端口被剥）——hub 的 `KEYCLOAK_ISSUER` 必须与之一字不差，否则 go-oidc 报 issuer mismatch（fatal crash-loop）。
3. **password grant 报 `Account is not fully set up`**：声明式 user profile 下用户缺 `firstName`/`lastName` 会隐式触发 UPDATE_PROFILE，即使 `requiredActions=[]` 也拒绝发 token——E2E 用户必须带全姓名字段。

**说明**：这里**没有直接采用** `~/Downloads/keycloak/realms-config.json` 那份全量导出（realm 名 `console-account`）——它含华为 CCE 定制 protocolMapper（`org_viewer`/`org_admin`）且引用内置 client / role，全量导入易冲突。本表是**按项目内容手写的聚焦版**；如需保留原导出的额外字段（如自定义认证流），在预置 JSON 中增补即可。

**预置账号的密码存法**：realm JSON 里写的是**明文** `credentials[].value`，keycloak 在 `--import-realm` 时自行哈希入库；`temporary: false` 表示不强制首登改密。`--import-realm` **不覆盖已存在的 realm / 用户**，所以改预置值后必须删掉该 realm 再重装才生效（详见 §7）。

---

## 6. 与 console、hub 的交互逻辑

> **认证架构已迁移到 BFF 模型**（hub 是会话权威，浏览器不持 KC token）：完整架构、端点契约、强制改密闭环、三坑约束见 [shared/AUTH-ARCHITECTURE.md](AUTH-ARCHITECTURE.md)。本节 KC↔console **时序图**描述的是旧「浏览器持 token + oidc-client-ts」模型，作为历史参考保留；本节其余部分（当前状态块、配置表、权威代码位置表）为现状口径。旧模型已被 AUTH-ARCHITECTURE.md 取代，新实现以该文为准。本节「realm 角色不参与授权」「授权 = hub DB 绑定行」两条结论与鉴权强制点 id 反查（backlog B-18）**仍然有效**。

**设计原则（见 [README §5.2](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/README.md)）**：**Keycloak 只管身份 + 组**；业务授权与审批全部落 hub（app 内 RBAC + 审批表）。Keycloak 不是授权中心。

由此推出两条**容易误解**的实际结论（预置 `admin` 账号尤其要留意）：

1. **realm 角色不参与授权**：[`internal/middleware/auth.go`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/internal/middleware/auth.go) 只读 `sub` / `preferred_username` / `email` / `groups` / `azp`，**刻意不读角色**（本 realm 的角色实际写在**顶层 `roles` claim** —— `sdp-console` 上挂的是 `oidc-usermodel-realm-role-mapper`、`claim.name: roles`，**不是** Keycloak 默认的 `realm_access.roles`；按 `realm_access` 去查会误判为「角色没进 token」）。所以给用户加 realm 角色 `admin` 只是 Keycloak 侧的标注，**不会**让它在 hub 里有管理员权限。依据见 [shared/ACCOUNT-PERMISSION-MODEL.md §2.2](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md)。
2. **授权 = hub DB 里的绑定行**：判定走 `platform_role_bindings` / `component_role_bindings`（`subject_type` 支持 `user` 或 `group`）。用 `group` 时匹配的是令牌里的 `groups` claim（由 `sdp-console` 的 `groups` mapper 写入），但**绑定行本身仍要落在 hub DB**。起有两条变化：① **平台级绑定已有 API**（`/platform-role-bindings`，C-10）；② seed 里**已种一条组绑定** `/admin` → `admin`（`cmd/hub/conf/09_rbac_multiorg.sql`）—— **该种子要生效，realm 必须先存在组 `/admin`**；realm JSON 已静态预置该组、预置用户 `admin` 也已挂入（`keycloak-realm-secret.yaml` 顶层 `groups[]` 与 `users[admin].groups`），`groups` mapper（`full.path=true`）会把 `/admin` 写进令牌 claim，故新装 realm 种子可直接生效。⚠️ `--import-realm` 不覆盖已存在的 realm：存量安装须手工在 Keycloak 建组加人（或删 realm 重装）。组件级绑定仍只能经 API 创建。

> 落到预置 `admin`：它登录后**能看到整个 console 界面**（console 路由守卫只校验「已登录」，见 [`console/src/router/index.ts`](https://github.com/rouroumaibing/software-distribution-platform-console/blob/main/src/router/index.ts)），但**组件级写操作会 403** —— hub 只对少数组件级路由挂 `RequirePermission`（触发流水线 / 审批 / 重派发 / 列出流水线运行），且当前**没有**给任何主体建绑定。要给 `admin` 完整能力，二选一：① 把它设为组件 owner（owner 天然持有 `component-admin`，见 hub DATA-MODEL §7.4）；② 在 console「组件权限」页给它绑 `component-admin`（或建 group 绑定）。

> **鉴权强制点的 id 反查（backlog B-18）**：有 4 条流水线路由，`cmd/hub/main.go` 给它们的 `RequirePermission` 传的 ID 参数名都是 `id`，而中间件是把该参数**当组件 ID 用**的，可这些路由的 `:id` 实际是 **pipeline id / run id**：
>
> - `POST /pipelines/:id/runs`（`pipeline:pipeline:trigger`）
> - `GET /pipelines/:id/runs`（`component:component:read`）
> - `POST /pipelines/:id/runs/:runId/tasks/:taskName/decision`（`pipeline:approval:approve`）
> - `POST /runs/:id/redispatch`（`pipeline:pipeline:trigger`，这里 `:id` 是 **run id**）
>
> 若按组件 ID 查绑定：查询永远匹配不到绑定行（pipeline/run 的 UUID 不会等于组件 UUID），⇒ 这 4 条路由对所有人（含组件 owner）都返回 403，**与绑定无关**。
>
> **现行机制**：`middleware.RequirePermission` 按 `Requirement.Resource`（component / pipeline / run）解析路径 id，`internal/permission/service/locator.go` 负责反查（run 走 **run → pipeline → component** 两跳）；拒码语义固定为 **401 无身份 / 400 参数非 UUID / 404 反查不到 / 403 确实无权限 / 500 查询本身失败**（故障不伪装成「没权限」）。因此上面那 4 条路由**可以**通过绑定获得权限（组件 owner 天然持有 `component-admin`，见 DATA-MODEL §7.4）。
>
> ⚠️ **仍然成立的一点**：repo 里**没有 seed 任何绑定** ⇒ 在给主体建绑定之前，这些路由依旧会 403。**但这已经是「没配权限」，不是「配了也不生效」。**

**时序（双 client 模型，BFF + token-exchange）**：

```
 浏览器(console SPA)            Keycloak(hub-keycloak)              hub(Go)
      │                              │                               │
      │ 1. Flow B: 跳 KC 授权端点(PKCE)                              │
      ├─────────────────────────────▶│  登录页 / required-action      │
      │    code                                                      │
      │◀─────────────────────────────┤                               │
      │ 2. POST /api/v1/auth/session/code (带 code)                   │
      ├─────────────────────────────────────────────────────────────▶│
      │                               │  3. ExchangeCode → 拿 sdp-console token
      │                               │  4. LoginClientImpersonate: token-exchange
      │                               │     sdp-console → sdp-backend (RFC 8693)
      │                               │  5. CreateSession(allowExist=true) 持 sdp-backend token
      │◀── session cookie ────────────┤                               │
      │                                                              │
      │ 6. GET /api/v1/... 带 session cookie                          │
      ├─────────────────────────────────────────────────────────────▶│
      │                                      7. 会话换 sdp-backend token → 验 azp/aud==sdp-backend
      │                                      8. RequirePermission: 组件级 RBAC
      │◀─────────────────────── 响应 / 401 ───────────────────────────┤
```

> Flow A（default 模式，密码直登）同构：`/api/v1/auth/login`（password grant 经 `sdp-console` 拿 token）→ 同样 token-exchange 到 `sdp-backend` → 建会话；首登改密走 `/api/v1/auth/password`（旧密码放行 not-fully-set-up → `temporary=false` → `RequiredAction=[""]` → 清 session）。详见 AUTH-ARCHITECTURE.md §2.1 / §2.2 / §3。

**权威代码位置**：

| 环节 | 位置 | 一句话 |
| --- | --- | --- |
| hub 令牌校验中间件 | [`internal/middleware/auth.go`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/internal/middleware/auth.go) | 走 **OIDC 标准流程**（discovery → JWKS → 验签）+ 校验 `azp`/`aud` == `KEYCLOAK_RESOURCE_CLIENT_ID`（= `sdp-backend`，资源 client）；读取 `sub`/`preferred_username`/`email`/`groups` |
| hub 用户上下文 | [`internal/middleware/user_context.go`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/internal/middleware/user_context.go) | 把验签后的 claims 写进请求上下文：**主体 = token `sub`**、组 = `groups` claim；**刻意不碰数据库** |
| hub 接线 | [`cmd/hub/main.go`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/cmd/hub/main.go) | auth 恒开：`auth.Middleware()` 无条件挂载；组件级路由包 `RequireResourceOwnership` + `RequirePermission` |
| hub 配置 | [`internal/config/config.go`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/internal/config/config.go) | `KEYCLOAK_ISSUER`（**必填**，缺失启动失败）、`KEYCLOAK_ADMIN_CLIENT_SECRET`（**必填**，缺失启动失败）、`KEYCLOAK_CLIENT_ID`（默认 `sdp-console`，登录 client）、`KEYCLOAK_RESOURCE_CLIENT_ID`（默认 `sdp-backend`，资源 client，hub 校验 `azp`/`aud`）、`LOGIN_MODE`（默认 `default`，协议层登录模式初值） |
| 历史迁移 | [`migrations/0003_keycloak_auth.sql`](https://github.com/rouroumaibing/software-distribution-platform-hub/blob/main/migrations/0003_keycloak_auth.sql)（其中 `users` 表已不存在——建表被 `0015` 迁移 DROP） | hub **不存本地用户**（认证无库操作），身份主体只有 token `sub`（绑定按 `sub`/组解析） |
| console 登录 | [`console/src/stores/auth.ts`](https://github.com/rouroumaibing/software-distribution-platform-console/blob/main/src/stores/auth.ts) | BFF 会话模型：登录页经 hub `/api/v1/auth/*` 端点（Flow A 密码直登 / Flow B code 交换），浏览器只持 httpOnly session cookie、不持 KC token（AUTH-ARCHITECTURE.md） |
| console 图配置 | [`build/console/.../templates/config.yaml`](https://github.com/rouroumaibing/software-distribution-platform-console/blob/main/build/console/charts/software-distribution-platform-console/templates/config.yaml) | chart `auth.*` → `config.js` 的 `window.__APP_CONFIG__` |

**❗ 当前状态：认证恒开（无运行时开关），必配项缺失即失败**

| 端 | 现状 | 依据 |
| --- | --- | --- |
| console | 产物不带任何认证开关；chart `auth.*` 三键 `required`，缺任一 helm install 失败 | console chart `values.yaml` 的 `auth:` 段 + `templates/config.yaml` |
| hub | `Validate` 启动即校验：`KEYCLOAK_ISSUER` / `KEYCLOAK_ADMIN_CLIENT_SECRET` 缺任一 fail-fast；chart 模板同样 `required` | hub `internal/config/config.go` `Validate()` + chart `templates/deployment-hub.yaml` |

**部署必配项**（两端 chart 都要填）：

1. **console**：`keycloakIssuerUrl`、`keycloakClientId: sdp-console`（**登录 client**）、`keycloakRedirectUri`（本地 = `https://www.sdpworkflow.com:8443/auth/callback`）。
2. **hub**：设 `auth.keycloakIssuerUrl`（填 console 用的**同一个** issuer）；`auth.keycloakClientId` 须设为 **`sdp-console`**（登录 client，与 console 一致——同一份 values 两端共用）；`auth.resourceClientId` 设为 **`sdp-backend`**（资源 client，hub 校验会话令牌 `azp`/`aud` 用它，与登录 client 刻意不同，这是 BFF 二次签发的需要）；`auth.adminClientSecret`（org 载体组预置 + BFF 登录 + 目录代理，取值 = pytest `.env` 的 `SDP_BACKEND_CLIENT_SECRET`，唯一真源：首次部署渲染进 realm CM 导入 KC，后续部署由用例经 Admin API 幂等对齐库内值，改 `.env` 即轮换）。模板透传为 `KEYCLOAK_ISSUER` / `KEYCLOAK_CLIENT_ID` / `KEYCLOAK_RESOURCE_CLIENT_ID` / `KEYCLOAK_ADMIN_CLIENT_SECRET` / `LOGIN_MODE`。
3. **双 client 一致性**：console 用 `sdp-console` 登录、hub 用 `sdp-backend` 验签，这是 BFF 二次签发的设计需要，**两者 clientId 取值不同是正确态**；唯一的硬约束是**两端 issuer 必须一字不差**（见 §3 键名对齐）。
4. **前置（已完成）**：keycloak 的 `keycloak.ingress` 已关，路由走 Envoy Gateway 的 keycloak HTTPRoute（同域名 `www.sdpworkflow.com`、前缀 `/keycloak`、TLS 复用 `console-ingress-tls`）；`http.relativePath` 已同步为 `/keycloak`，`proxy.mode` 已修为 `xforwarded`（见 §3 坑 4/坑 5）。

### 6.5 真对接已落地（本地 kind 全链 E2E 通过）

由 pytest 部署用例的 `helm_extra_sets` 显式注入（`auth.*` 六键，见 pytest `config.yaml`），**issuer 三方一字不差** = `https://www.sdpworkflow.com/keycloak/realms/sdp`：

| 侧 | 配置 | 关键点 |
| --- | --- | --- |
| Keycloak | `keycloak.hostname: "https://www.sdpworkflow.com:8443/keycloak"`（KC_HOSTNAME，完整 URL） | ⚠️ **路径必须带上 `/keycloak`**——实测 KC 不把 `http.relativePath` 追加到 KC_HOSTNAME 后面，不带路径时 issuer 通告成 `.../realms/sdp`，网关 `/keycloak` 前缀路由下不可达 |
| 网关 | https listener 端口 **443** | issuer 推导不带端口，浏览器入口与 issuer 一致 |
| hub | `auth.keycloakIssuerUrl`（同 issuer）+ 两个 dev-only 脚手架 | ① hostAliases 指 **envoy svc ClusterIP**（`auth.resolveHostIp`）——**不能指节点 IP**：pod 只能达 nodePort 30k 段，URL 的 `:8443` 对不上；② `auth.trustedCASecret: sdp-ca`（generic secret，key `ca.crt`，由 pytest 部署用例建）挂自签 CA + `SSL_CERT_FILE`（Go 系统信任池读该变量；注意不是 `console-tls`——那是 console nginx 用的三 key secret） |
| console | `auth.*` 三键（issuer / clientId(`sdp-console`) / redirectUri），chart `required` | 认证恒开，产物不携带任何认证开关（旁路限定 vite dev server） |

E2E 证据（全部经网关 https 或 hub API 实测）：discovery 通告 issuer 与配置一字不差；无 token 调 hub API 401（直连与走网关皆验）；带 token `GET /targets` 200、`POST /orgs` 201 且 KC 自动出现 `/org:e2e-auth` 组（provisioner 经公网 issuer 走 Admin API 全链）；console `config.js` 三键注入正确。

**临时密码强制重置（仅 bootstrap admin）**：realm JSON 预置 admin 的 `credentials[].temporary: true`（存量集群以 `UPDATE_PASSWORD` requiredAction 等价落地——KC26 对临时凭据登录也是加该 action），首次登录被 KC 硬性拦截改密；API 可验证：password grant 返回 `400 invalid_grant "Account is not fully set up"`。

> ⚠️ **双 client 模型澄清（取代旧结论）**：旧的「`sdp-console` 是 public client、hub 不需要单独建 client、被动验签复用 console client ID」**已作废**。新模型下 `sdp-console` 是**登录 client**（浏览器发起登录/换码），`sdp-backend` 是**资源 client**（hub 经 token-exchange 二次签发、并校验其令牌）。hub 持有的是 `sdp-backend` 令牌，`KEYCLOAK_CLIENT_ID` 须等于 `sdp-backend`。详见 §5 双 client 模型与 AUTH-ARCHITECTURE.md §4。

---

## 7. 用户名 / 密码如何修改

| 对象 | 当前值 | 怎么改 |
| --- | --- | --- |
| **`admin`（管理控制台，realm `master`）** | `admin` / 部署注入（`sdp-platform-secrets` 的 `admin-password`，chart 已无内置默认——`keycloak.adminPassword` 未 --set 时 helm install 模板期失败） | 首次启动由 `keycloak.extraEnv` 的 `KEYCLOAK_ADMIN` / `KEYCLOAK_ADMIN_PASSWORD` **引导**（仅「master realm 尚无 `admin`」时生效 —— 已用旧口令启动过则改这里无效，须先删该用户或用 `kc.sh bootstrap-admin user` 重置）。<br>① 生产：改成 `valueFrom.secretKeyRef` 引一个 Secret（chart README「Creating a Keycloak Admin User」即此写法）；<br>② 改已有密码：登录控制台 → realm **`master`** → Users → 选中用户 → Credentials → Set password。 |
| **`admin`（realm `sdp`，console 登录用，bootstrap）** | `admin` / 与 master 同源（`keycloak.adminPassword`，2026-12-09 单源裁定；chart 已无内置默认） | 预置在 realm JSON（`templates/keycloak-realm-secret.yaml`）的 `users[]`。<br>① **改密（推荐）**：控制台 → realm `sdp` → Users → `admin` → Credentials → Set password（改完不必动 chart，重启也不回滚）；<br>② **改预置值**：改 realm JSON 的 `credentials[].value` 后，**删掉 realm `sdp` 再 `helm upgrade`** —— `--import-realm` 对已存在的 realm / 用户不覆盖；<br>③ **加用户**：同样在 `users[]` 增补，或直接在控制台建。 |
| **realm 普通用户（其他）** | 未预置 | hub 侧**无任何开户动作**（users 表已删，认证不落库、主体 = token `sub`），但用户须先在 Keycloak 里存在——手工建用户 / 改密：控制台 `https://www.sdpworkflow.com/keycloak/admin/`（或端口转发后 `http://localhost:8080/keycloak/admin/`）→ realm `sdp` → Users。 |
| **服务账号 `service-account-sdp-backend`** | 凭 `sdp-backend` 客户端 secret | 查看在控制台 → Clients → `sdp-backend` → Credentials；**重置走真源**：真源 = 集群 Secret `sdp-platform-secrets` 的 `backend-client-secret`（pytest `.env` 的 `SDP_BACKEND_CLIENT_SECRET` 已配置时每次部署对齐回该值）；改真源后重部署（用例经 Admin API 把库内 secret 幂等对齐回真源值）。不建议控制台手工改 secret——下次部署会被收敛回真源值。 |
| **console 登录** | 无 client secret | 登录经 hub BFF（`/api/v1/auth/*`）；`sdp-console` public client 无 secret，PKCE verifier 由 hub 持有（AUTH-ARCHITECTURE.md D4）。 |

> ⚠️ `admin` / `sdp@12345`（master 与 realm `sdp` 两处）与 realm JSON 里 `sdp-backend` 的 client secret（唯一真源 = pytest `.env` 的 `SDP_BACKEND_CLIENT_SECRET`：realm CM 从该值渲染、部署后用例幂等对齐 KC 库，无需两处手工同步）都是**开发默认值**，生产务必替换为强凭据并经 Secret 注入（至少把 `KEYCLOAK_ADMIN_PASSWORD` 改成 `valueFrom.secretKeyRef`）。console 登录说明页（`/login-hint`）会把预置账号批注为「**临时初始密码，仅供首次登录，登录后请立即重置**」并提供 Keycloak 账户控制台（`{issuer}/account`）重置入口；展示值由 console chart values `auth.loginHintUser` / `auth.loginHintPassword`（经 config.js `VITE_LOGIN_HINT_USER/PASSWORD` 注入）提供，**与 realm JSON 同源、改动须两处同步**，生产可置空隐藏凭证块。
>
> ⚠️ 两个 `admin` 是**不同 realm 的两个账号**：`master` 的那个能管 Keycloak 本身（管理台），realm `sdp` 的那个只是 console 的业务账号。dev 刻意用同一口令便于记忆，**改密时务必看清当前 realm**，改错 realm 会出现「密码明明改了却登不上」。
>
> ⚠️ **在 Keycloak 侧删用户 / 改角色，不会回收 hub 侧的绑定行**：hub 的授权是 `platform_role_bindings` / `component_role_bindings` 里的**独立数据**（不动式②：hub 是唯一权限权威），Keycloak 的身份变化**不会**同步过去。人员离职 / 换岗时须**两侧都处理**（Keycloak 停用账号 **+** hub 侧解绑），否则会留下「身份已失效、绑定仍生效」的行。绑定的**到期回收**由 hub 负责（见 [shared/ACCOUNT-PERMISSION-MODEL.md §7.4](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md)）。

---

### 7.1 口令策略分层裁定（harbor / keycloak 解耦）

平台对默认口令不再「一刀切强制改强口令」，按依赖强度分层处置（详见 PLANS.md O-25）：

- **Keycloak（强依赖）—— 保留初始口令 `sdp@12345`**：realm `sdp` 的 **bootstrap** `admin` 预置账号已设 `credentials[].temporary: true`（见 §5），Keycloak 在**首次登录时硬性拦截要求改密**（`UPDATE_PASSWORD` requiredAction 等价落地），HTTP API 侧表现为 password grant 返回 `400 invalid_grant "Account is not fully set up"`（见 §6.5）。即「保留初始密码 + 首登强制改密」**已落地，无需改码**；master realm 的 `KEYCLOAK_ADMIN_PASSWORD` 仅用于首次引导（已存在 admin 则失效），保留为 dev 默认。
- **Harbor（周边依赖）—— 解耦**：harbor values（现真源=pytest 部署用例 `render_harbor_values` 内嵌模板）—— 删除写死的 `adminPassword`，由 bitnami 随机生成 22 位存 Secret（lookup 持久化，upgrade 不重置），部署后从 Secret 取回。
- **console 前端职责**：登录说明页（`/login-hint`）须把预置账号明示为「**临时初始密码，仅供首次登录，登录后请立即重置**」，并提供 Keycloak 账户控制台（`{issuer}/account`）入口；生产可置空隐藏凭证块（见 §7 末段）。
- **生产 hardening 留待 O-29（harbor 正规 CA + sdp 项目转 private）收口**：含 master 口令强随机 + 经 `valueFrom.secretKeyRef` 注入、凭据轮换流程。当前不做。

### 7.2 新建用户口令策略（`temporary=false`）

- **新建用户（`CreateUser` API，含组织载体组预置）**：采用 **`temporary=false`** —— 管理员设的初始密码即**永久有效**，用户首次登录**不触发**强制改密，可直接登录。
- **适用范围收紧**：强制改密闭环只保留两类——① bootstrap `admin`（realm seed，`temporary:true`，见 §5/§7.1）；② 显式 reset-password 操作（管理员主动重置某用户密码并标记 temporary）。
- **与旧结论的关系**：旧「管理员建号 `temporary=true`（首登强制改密）」**已作废**——该语义改为 `temporary=false`（见 AUTH-ARCHITECTURE.md 变更历史 D10）。这是 hub `internal/keycloak/directory.go` `CreateUser` 的代码改动（realm JSON 的 bootstrap admin 不受影响）。
- **实现落点**：`CreateUser` 写 `credential.Temporary=false` 且**不设 `requiredActions`**；存量调用方（org 载体组预置、管理员建号）同步免触发改密。

## 8. 运维：既有集群补挂 `basic` client scope

**症状**：hub 全部鉴权路由（含 `/api/v1/userinfo`）恒 401，GIN 日志只见 auth 中间件通过但下游报 `no RBAC subject on context`；解码 access token 发现 **`sub` 缺失**（判别特征：同一授权响应里 id_token 有 `sub`、access_token 没有）。

**根因**：KC 25 起 access token 的 `sub` 由内置 `basic` client scope 提供。`--import-realm` 导入的 realm 若沿用 KC 24 前的 `defaultClientScopes` 旧清单（`web-origins/acr/profile/roles/email`），两个业务客户端 `sdp-console` / `sdp-backend` 就都没有 `basic` —— 内置客户端（account/admin-cli 等）不受影响。种子已修复（realm configmap 补 `"basic"`）；但 **`--import-realm` 不覆盖已存在 realm**，既有集群须手工补挂。

**操作**（幂等；经 master admin 拿 token，路径带 `/keycloak` relativePath 前缀）：

```bash
kubectl -n sdp-workflow port-forward --address 0.0.0.0 svc/hub-keycloak-http 8081:80 >/tmp/kc.log 2>&1 &
AT=$(curl -s -X POST http://localhost:8081/keycloak/realms/master/protocol/openid-connect/token \
  -d "grant_type=password&client_id=admin-cli&username=admin&password=sdp@12345" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
python3 - "$AT" <<'PY'
import json, sys, urllib.request
AT, BASE = sys.argv[1], "http://localhost:8081/keycloak/admin/realms/sdp"
def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE+p, headers={"Authorization":"Bearer "+AT})))
def put(p):
    return urllib.request.urlopen(urllib.request.Request(BASE+p, headers={"Authorization":"Bearer "+AT,"Content-Type":"application/json"}, data=b"{}", method="PUT")).status
basic = {s['name']: s['id'] for s in get('/client-scopes')}['basic']
for c in get('/clients'):
    defaults = [s['name'] for s in get(f"/clients/{c['id']}/default-client-scopes")]
    if 'basic' not in defaults:
        print(f"ADDED basic -> {c['clientId']}: HTTP {put(f'/clients/{c['id']}/default-client-scopes/{basic}')}")
    else:
        print(f"OK {c['clientId']}")
PY
kill %1 2>/dev/null
```

执行后重新登录获取新 token 即恢复（无需重启 hub）。

## 8b. 运维：account client 补 `aud=account` audience mapper（KC 26.7.4 内置缺陷）

- **症状**：登录 Keycloak account 控制台（`/keycloak/realms/sdp/account`）后页面顶部红条 `Danger alert: 发生错误 Server responded with an invalid status`，控制台内所有数据加载失败。
- **根因**：account REST API 校验 token 的 `aud` 必须含 `account`；`roles` scope 的 audience-resolve mapper 会**排除 token 自身的 client**，因此 account client 自己签发的 token `aud=null`（对照组：sdp-console token 经同一 mapper 获得 `aud=["account"]`，调同一 API 返回 200）。KC 26.7.4 自动创建的 account client 未内置 audience mapper——master 原生 realm 同样复现，属版本内置缺陷而非 realm 种子问题。
- **修复**（幂等）：经 master admin API 给 account client 追加 protocol mapper `{name: "account audience", protocolMapper: "oidc-audience-mapper", config: {included.client.audience: "account", access.token.claim: "true"}}`。mapper 落 DB，KC 重启不丢；`--import-realm`（IGNORE_EXISTING）不动已存在 client 的 mapper。
- **自动化**：pytest 部署用例在 keycloak ready 后自动执行该补丁（查重→缺才建），fresh deploy 与存量集群重跑部署段均覆盖。

## 8c. 运维：双 client 模型下开放 `sdp-backend` 的 token-exchange 权限

- **为什么需要**：双 client 模型（§5）下，hub 要以资源 client `sdp-backend` 对 `sdp-console` 拿到的令牌做 token-exchange（RFC 8693）二次签发。Keycloak 默认**只允许 client 交换自身令牌**，跨 client 交换须在目标 client（`sdp-backend`）上**开启 token-exchange 权限并授权源 client（`sdp-console`）**。
- **权限形态**：token-exchange 是目标 client 的**细粒度授权（authz resource-server）设置**，无法可靠用静态 realm JSON 的 `permissions` 字段表达（需 authz policy/scope  machinery，导入易失败）。故**不在 realm JSON 里预置**，改由运行时幂等补丁开放——与 §8b 同源机制。
- **补丁逻辑**（由 pytest 部署用例在 keycloak ready 后执行，随双 client 实现一并落地）：
  1. 经 master admin 拿 token；
  2. 取 `sdp-backend` client 的 token-exchange scope permission（`clients/{sdp-backend-id}/authz/resource-server/permission/scope` 中 `scopes` 含 `token-exchange` 的那条）；
  3. 缺则创建（resource=`client.resource.{sdp-backend-id}`、`scopes=["token-exchange"]`、`decisionStrategy=AFFIRMATIVE`），并挂一条 **client policy**（type=client，`clients=["sdp-console"]`）授权来源；
  4. 幂等：查重→缺才建，fresh deploy 与存量集群重跑均覆盖。
- **验证**：开放后，hub 用 `sdp-console` 令牌调 token-endpoint（`grant_type=urn:ietf:params:oauth:grant-type:token-exchange`、`audience=sdp-backend`）能换到 `azp/aud=sdp-backend` 的新令牌；未开放时返回 `access_denied`（token exchange not allowed）。

## 9. 相关文档

- [shared/AUTH-ARCHITECTURE](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/AUTH-ARCHITECTURE.md) —— **认证架构单一真源**：BFF 模型、Flow A（password grant）/ Flow B（OIDC code）两入口、双 client + token-exchange、强制改密闭环、session/cookie/middleware 设计、坑约束（§5 双 client 模型与本文互为参照）。
- [hub ACCOUNT-PERMISSION-MODEL](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md) —— **下游规范**：账号与权限（三条不动式、鉴权两段式、RBAC 引擎、审计、权限申请审批）。**本文只讲「认证子系统如何部署」；「权限如何判定」以该文为准。**
- [hub API-REFERENCE](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md) —— API 端点与鉴权约定。
- [hub DATA-MODEL](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md) —— `users` / 授权模型（§7 授权模型）。
- [README §5.2 授权模型（G7）](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/README.md) —— Keycloak（身份+组）/ k8s RBAC / hub 业务授权三者的边界。
- 上游：[codecentric/helm-charts · keycloakx](https://github.com/codecentric/helm-charts/tree/master/charts/keycloakx) · [Keycloak 官方](https://github.com/keycloak/keycloak)。

## 10. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-12-14 | **secret 随机生成→Secret 持久化→升级继承**：sdp-backend client secret 真源由「`.env` 唯一真源」改为「集群 Secret `sdp-platform-secrets` 兜底、`.env` 优先」（hub env 经 `auth.adminClientSecretRef` Secret 注入；realm CM 仍字面量首导）；admin 口令（master 引导 + sdp realm admin）纳入部署用例随机生成持久化（`SDP_E2E_PASS` 显式覆盖仍优先，取代 2026-12-09「api.password ← SDP_E2E_PASS」单通道裁定）；gateway token 同步改 Secret 注入（hub `gateway.tokenRef` / runner `target.authTokenRef` 成对同 key）；`CREDENTIAL_ENCRYPTION_KEY` 经 Secret 注入并列入备份资产清单（docs shared/backup-restore.md，写过凭据不可换） | 用户裁定（杜绝 sdp-token-2026/sdp@12345 类可采值上生产；一次生成升级全部继承，升级永不轮换 credential-encryption-key；口令改走 KC 管理台或清库重导） |
| 2026-12-11 | **sdp-backend client secret 真源统一 + 部署幂等对齐（取代本表上条「realm 预置字面量模式不变」）**：realm CM 的 `sdp-backend` secret 由硬编码字面量改为 `required` 渲染 `auth.adminClientSecret`（缺值 helm install 即失败）；pytest 部署用例新增 A-realm-secret 收敛步（`align_sdp_backend_client_secret`）：每次部署后经 master token 读库内 secret，≠ `.env` 真源值即 GET 全量 representation → 改 secret → PUT 回写并复核断言（本地 KC 26.7.4 探针实测：更新 204、字段无丢失、二轮 already-in-sync 幂等）。`--import-realm` 对已存在 realm skip，旧模式下历史硬编码与 `.env` 双真源任一漂移即 hub SA/token-exchange 401 | 用户裁定对齐方向为「配置为准」（config→DB）：Ansible/GitOps/K8s reconcile 标准方向，无需部署前查库与 hub 重启，`.env` 成唯一真源、改 `.env` 即轮换 |
| 2026-12-11 | **BFF 口径收尾 + sdp-backend client 收紧 + client secret 轮换**：§6 权威代码位置表 console 登录行与 §7 console 登录行改为 BFF 会话口径，banner 明确「时序图 = 历史参考，当前状态块 / 配置表 / 权威表 = 现状」；§7 警告行不再复制 secret 字面值，改指 pytest `.env` 同源；realm 预置 `sdp-backend` client `directAccessGrantsEnabled=false`、`redirectUris` 清空（hub 仅经 client_credentials SA 与 RFC 8693 token exchange 消费，无密码 grant / 浏览器流——`auth/handler/handler.go` 的 `PasswordGrant` 只打登录 client）；client secret 由占位星号字面量轮换为强字面量（与 pytest `.env` `SDP_BACKEND_CLIENT_SECRET` 同步，realm 预置字面量模式不变） | 占位符串充当生产凭据、旧模型文档口径与代码冲突均为诊断确认的缺陷；远端环境已清空、无存量集群受影响 |
| 2026-12-11 | **删除 dev 认证模式，auth 恒开 + fail-closed**：hub `AuthModeDev`/`DevSubject` 移除（`user_context.go` 不再为无 claims 请求 stamp 伪主体），`Validate` 必查 `KEYCLOAK_ISSUER` + `KEYCLOAK_ADMIN_CLIENT_SECRET`（缺失启动失败）；main.go 全部 `auth != nil` / `kcAdmin != nil` 裸挂分支解包为恒挂守卫；两端 chart 对认证必配键加 `required`（缺任一 helm install 失败）；`setupBFFAuth` 恒挂 BFF 会话层 | 存量 `owner_sub="dev"` 假主体 403 问题的根因处置：认证模式曾被建模成可静默降级的运行时开关（缺省即无鉴权 + 假身份写持久化字段），裁定按生产环境运行——不再存在"未配置也能跑"的降级通道 |
| 2026-11-04 | 同步认证架构两层设计裁定：① 双 client 模型——`sdp-console`=登录 client（浏览器）、`sdp-backend`=资源 client（hub 经 token-exchange 二次签发并验签其令牌），旧的「hub 不需要单独 client / 复用 console client ID」结论作废；② hub `auth.keycloakClientId` 由 `sdp-console` 改为 `sdp-backend`（与 console 的 `sdp-console` 刻意不同）；③ 新增 §8c：token-exchange 权限走 deploy-local.sh 运行时幂等补丁（不在静态 realm JSON 预置）；④ 新增 §7.2：新建用户 `CreateUser` 改 `temporary=false`（与 bootstrap admin 的 `temporary:true` 区分）；⑤ §5 客户端表 / §6 时序 / §6.5 澄清同步双 client 模型 | 两层设计定版（AUTH-ARCHITECTURE.md 变更历史 D2 推翻 / D7-D10），KEYCLOAK.md 须与认证架构单一真源一致 |
| 2026-11-03 | 新增 §8b：account client 补 `aud=account` audience mapper（KC 26.7.4 内置缺陷——roles scope audience-resolve 排除自身 client，account 控制台自身 token aud=null → 控制台全 API 401，症状 "Server responded with an invalid status"）；deploy-local.sh stage_components 落幂等自动补丁（实测：删 mapper → 重跑重建 → GET /account/ 200） | 用户浏览器实测报错；master 原生 realm 复现排除种子问题，定位为版本内置缺陷 |
| 2026-10-22 | 设计裁定：keycloak 后端改真 HTTPS——`keycloak.extraEnv` 增 `KEYCLOAK_HTTPS_CERTIFICATE_FILE`/`KEYCLOAK_HTTPS_CERTIFICATE_KEY_FILE`（keycloakx 检测到该对 env 自动追加 `--https-*` 启动参数）、`extraVolumes/extraVolumeMounts` 挂 `hub-keycloak-tls` 到 `/etc/keycloak-tls`；`keycloak-httproute.yaml` 后端端口 80 → 8443 并新增 `BackendTLSPolicy`（target `hub-keycloak-http:8443`，CA=`hub-keycloak-tls`）；§4 验证命令与端口转发同步指向 8443 | 用户裁定 hub 与 keycloak 后端一并改真 TLS 并各配 BackendTLSPolicy；keycloak 证书由 cert-create.sh 新增 `hub-keycloak-http` 组件生成 |
| 2026-10-27 | kind 集群端到端验证发现并修复：realm 种子 `defaultClientScopes` 沿用 KC 24 前旧清单、缺 `basic` scope（KC 25+ access token 的 `sub` mapper 在该 scope），导致业务客户端 token 无 `sub`、hub 鉴权路由恒 401；种子两处补 `"basic"` 并加防回退注释，新增 §8 既有集群手工补挂操作（幂等脚本） | hub 对外 401 的根因定位（id_token 有 sub、access_token 无 sub 为判别特征）；`--import-realm` 不覆盖存量 realm，既有集群须手工补挂 |
| 2026-12-04 | 清理本地 kind 脚手架：token-exchange 补丁与 sdp-ca 自动化真源收敛为 pytest 部署用例；网关 https listener 端口表述改为云上 443。 | 用户指令移除 local-kind-dev，引用真源收敛 |
