# 访问控制模型（Access Control：用户 / 用户组 / 组织 + 双层角色 + K8s RBAC）

> **本文件的地位 = 规范（normative），不是现状快照。**
> 它写「应当是什么」，并在 §12 与代码 / realm 配置做逐项对账；对账不通过即视为漂移。
>
> **范围**：前端访问控制（用户 / 用户组 / 组织的 CRUD 与页面可见性）+ K8s RBAC 授权层（集群权限下发、kubeconfig 签发、证书吊销）。
> **不在范围**：认证会话（见 [shared/AUTH-ARCHITECTURE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/AUTH-ARCHITECTURE.md)）与 hub API 鉴权决策（见 [shared/ACCOUNT-PERMISSION-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md)）——两者是本文档的下游地基。

---

## 0. 三层叠加与两条不动式

平台访问控制由三层叠加，各层职责互不替代：

| 层 | 文档 | 职责 |
| --- | --- | --- |
| 认证层 | AUTH-ARCHITECTURE | 你是谁（BFF cookie session，KC 签发 token 不出后端） |
| 安全层 | ACCOUNT-PERMISSION-MODEL | hub API 能不能调（hub RBAC 绑定表是唯一判定权威） |
| **可见性 + K8s 授权层（本文档）** | ACCESS-CONTROL | 页面/菜单看不看得见（L1/L2 双层角色）；用户集群里能操作什么（K8s RBAC 下发） |

**两条不动式：**

| # | 不动式 | 含义 |
| --- | --- | --- |
| ① | **L1/L2 只决定可见性** | 双层角色喂前端菜单/路由守卫（UX）；hub API 鉴权仍走安全层绑定表。**菜单可见 ≠ API 可调**；「前端已隐藏所以后端不必校验」依旧无效（承接 ACCOUNT-PERMISSION-MODEL 不动式③）。 |
| ② | **K8s RBAC 层是独立授权面** | 它授权的是**用户目标集群内**的操作（经 kubeconfig 证书），与 hub API 鉴权互不替代、互不推导。两把钥匙，两道门。 |

---

## 1. 双层角色模型

### 1.1 L1 系统角色 = realm role（决定平台级菜单可见）

| 角色 | 语义 | 菜单面 |
| --- | --- | --- |
| `admin` | 平台管理员：全部平台级管理面 | `/admin/*` 全部 |
| `operator` | 运维操作员：执行操作，不管账号/组织 | 总览、服务树、运行中心、接入/凭据管理 |
| `auditor` | 审计员：只读 + 审计面 | 总览、服务树（只读）、平台审计日志 |
| `viewer` | 观察者：纯只读 | 总览、服务树（只读） |
| `self-provisioner` | 自助开通者：可自助建组件/环境 | 服务树 + 自助开通入口 |

- **预置**：五角色随 realm JSON 导入（`roles.realm` 顶层，非 client role）；token 经 `sdp-console` 的 `oidc-usermodel-realm-role-mapper` 携带于**顶层 `roles` claim**（KC26 现状：不在 `realm_access`，核对按 `roles`）。
- **判定边界（不动式①）**：L1 只喂前端可见性。hub 鉴权路径**不消费** realm role（`conformance_test.go` 的 `TestConformance_NoRealmRoleConsumption` 门禁维持不变）。
- **对账义务**：五角色须同步种入 hub `platform_roles`（`actions` 对齐各角色语义）。token 里的 L1 与 hub 绑定表的角色是**两份事实**，由对账暴露错位（菜单可见但 API 403，或反之）——错位是配置错误，不是设计行为。

### 1.2 L2 组织角色 = org_members（决定组织内页面可见）

- **载体**：hub `org_members` 表的 `role=admin` 行（多组织天然支持）。**不是 realm role**，也**不再是** KC user attribute（`org_admin` attribute 载体已废弃，不再写入）。
- **进前端**：hub `GET /api/userinfo` 的 `orgAdmins` 字段——由 `UserContext` 从 `org_members` 解析（按 token `sub` + 组路径查询 role=admin 行的组织 slug）。
- **判定**：`orgAdmins` 由 `UserContext` 解析并经 `userinfo` 下发，供组织作用域菜单与资源承载消费（`/org/dashboard` 路由已下线，见 §6；当前无路由守卫消费方）。
- **事实源**：`org_memberships` 显式绑定 API（§3.2）——组织管理员把主体（user `sub` / 组路径）绑到组织并给 `admin` 角色；bootstrap admin 经 `/admin` 组路径由启动编排写入。

### 1.3 前端数据源

菜单/路由守卫的角色数据一律来自 **`GET /api/userinfo`**（hub 会话面返回 `roles`（L1）+ `orgAdmins`（L2）+ `orgs`/`groups`），**不直接解析 token**（承接 ACCOUNT-PERMISSION-MODEL §10 #13 裁定：授权相关展示必须来自 hub 权威端点）。

---

## 2. 预置与启动编排

1. **realm 预置**：五 realm role（§1.1）+ `sdp-console` client（已有，public + PKCE + directAccessGrants）。
2. **hub 启动编排**（幂等，启动时执行）：
   - 建默认组织（仅 DB `orgs` 一行；组织不带服务树，服务群由用户创建并选择所属组织——见 features/service-group.md）；
   - 把 bootstrap admin 的主组路径 `/admin` 以 `subject_type=group`、`role=admin` 写入 `org_members`——L2 管理员维度由此表解析，不经 Keycloak。
3. **bootstrap admin 语义不变**：`admin/sdp@12345` 首登强制改密（UPDATE_PASSWORD），改密后即为默认组织管理员（L2：`org_members` role=admin，经 `/admin` 组绑定生效）+ `admin`（L1）。

---

## 3. 组织（Org）

### 3.1 模型

| 字段 | 载体 | 说明 |
| --- | --- | --- |
| `metadata.name` | DB `orgs.name`（slug 唯一索引） | 组织名 |
| `annotations.org_manager` | DB（jsonb） | 组织管理员的 username（登记用途） |
| `quotas` | DB（jsonb） | 组织配额（组件数/环境数/pipeline 数等，落地时定字段） |
| **归属关系** | DB `org_members`：`subject_type`(user/group) + `subject_id`(KC `sub` / 组路径) + `org_id` + `role`(member/admin)，唯一键 `(subject_type,subject_id,org_id)` | **组织维度唯一真源**；Keycloak 只做身份，不再有组织载体组、不再写 `org_admin` attribute |

### 3.2 CRUD 契约

- **组织本体是独立 CRUD**（`/orgs` 组，读/写挂裸 api、DELETE 收平台守卫组）：`POST/GET /orgs`、`GET/PUT /orgs/:id`、`DELETE /orgs/:id`。创建 = 仅一行 org 记录，**不附带任何服务树**——服务树的根是服务群，由用户在服务树页创建并选择所属组织；**不触碰 Keycloak**。删除只软删 org 行，不级联服务群 / 服务 / 组件（它们经 `service_groups.org_id` 引用组织，删组织前应先迁移或删除）。
- **归属关系是显式 API**（平台 `iam:user:manage` 组；资源创建端点一律不携带组织，前端选定组织后落关系）：
  - `POST /api/v1/org-memberships`：`{orgId, subjectType, subjectId, role?}`（role 缺省 member；org 必须存在）；
  - `GET /api/v1/org-memberships`：全量（org join，含 slug/name）；`?orgId=` 按组织、`?subjectType=&subjectId=` 按主体过滤；
  - `DELETE /api/v1/org-memberships/:id`：移除一行。
- **运行时解析**：`UserContext` 携带 org_members resolver——按请求主体（token `sub` + 组路径）一次查询得 `orgs` / `orgAdmins`（role=admin 行）；resolver 故障回落 token groups 解析（记日志，不致命）。`userinfo.orgs` / `userinfo.orgAdmins` 与 ownership 链共用同一 context 维度。
- `DELETE /api/v1/orgs/{id}`：软删 + 级联清 hub RoleBinding（platform/component 两类）+ 活跃 session（坑 2）；删除用户/组时级联清 `org_members`（`DeleteBySubjectID`）。

### 3.3 服务群 / 服务管理员（L2.5，经组织继承）

组织是**隔离边界**，服务群是**服务树的根**（`service_groups.org_id` 归属组织，一个组织可挂多个服务群）。在组织管理员之下还有两级资源管理员，二者都可绑到用户或用户组：

| 级别 | 载体 | 能做什么 |
| --- | --- | --- |
| 组织管理员 | `org_members.role=admin`（§3.1） | 本组织下**全部**服务群 / 服务：建服务群、建服务、增删服务群 / 服务管理员 |
| 服务群管理员 | `service_role_bindings(resource_type=service_group)` | 本服务群：建服务、编辑 / 删除服务群、增删本服务群及其下服务的管理员 |
| 服务管理员 | `service_role_bindings(resource_type=service)` | 本服务：建组件、增删本服务管理员 |

判定顺序与写守卫（`parent` 规则族 / `IsParentAdmin`）、表结构、换组织时的冗余列级联，**权威见 [features/service-group.md](features/service-group.md) §2.3 / §5.3**；本节只登记它在三层模型中的位置：介于 L2 组织角色与组件级 RBAC（ACCOUNT-PERMISSION-MODEL §7）之间，面向**管理权**而非运行态动作。

**可见域**：普通用户能看到的服务群 = 其 `orgs`（含 `orgAdmins`）对应的 `service_groups.org_id`；服务群下的服务 / 组件 / 流水线 / 运行经该 JOIN 继承同一可见域。平台管理员全量。未挂 `ResolveOrgScope` 中间件时按空集处理（fail-closed）。

---

## 4. 用户（User）

- `POST /api/v1/users?org=&group=`，body：`{ username, email, initialPassword }`
  - hub 调 KC `CreateUser`，**一次写入组路径**：`user.Groups = ["/{org}", "/{org}/{group}"]` —— KC 层级组语义自动建立 membership（组 + 父组），无需二次 AddGroupMember。
  - 初始口令 temporary + `UPDATE_PASSWORD`（承接强制改密闭环）。
- `DELETE /api/v1/users/{id}`：级联清 KC 用户 + **hub RoleBinding** + **活跃 session**（坑 2）。

## 5. 用户组（Group）

- `POST /api/v1/organizations/{org}/groups`，body：`{ name }` → KC `CreateSubGroup`（父 = `/{org}`）。
- 成员管理：
  - `POST /api/v1/organizations/{org}/groups/{group}/users/{userId}`（adduser）
  - `DELETE /api/v1/organizations/{org}/groups/{group}/users/{userId}`（deluser）
- `DELETE /api/v1/organizations/{org}/groups/{group}`：级联清成员 membership + hub RoleBinding + 活跃 session（坑 2）。
- **保护规则**：默认管理员子组 `/{org}/admins` **不可删、不可改名**（hub 服务层强制，非仅 UI 置灰）。

---

## 6. 前端双路由与菜单可见性

| 路由 | 守卫输入 | 数据源 |
| --- | --- | --- |
| `/admin/dashboard`（平台管理面） | L1：`userinfo.roles` 含 `admin`（细分页按 §1.1 菜单面） | `/api/userinfo` |
| `/org/dashboard`（组织工作台） | **已下线**（console#14）：路由、导航入口与 L2 守卫一并移除；`userinfo.orgAdmins` 数据源保留，待组织级资源承载落地时再加回 | （当前无消费方） |

- 守卫失败 → `/forbidden`（已有页），不回登录（已认证，只是无权）。
- 菜单渲染同一数据源驱动（L1 → 平台级菜单树；L2 → 组织作用域菜单，待组织级资源承载落地后接线）。
- 既有 `/admin/*` 五页（targets/credentials/audit/settings/upgrade-approvals）并入 L1 守卫；`/org/dashboard` 已随 console#14 下线，不再是新增面。

---

## 7. K8s RBAC 授权层（独立授权面）

> 前端「集群权限」菜单创建 RoleBinding / ClusterRoleBinding；hub 复用 **environment kubeconfig 凭据**（parse-kubeconfig 已解析的目标集群凭据）直连目标集群下发。**通道裁定**：不新增凭据种类，环境凭据即集群管理凭据（`create` RBAC 资源权限须在环境凭据中具备，缺失时创建报 403 并提示凭据权限不足）。

### 7.1 绑定契约

- `subject.kind`：`User` / `Group` / `Org`，`subject.name` 分别绑 `user_id` / `group_id` / `org_id`（hub 侧 ID）。
- 预置五角色（目标集群内以 ClusterRole + Role 形式落）：

| 角色 | 资源面 | 语义 |
| --- | --- | --- |
| `admin` | 全资源 + RBAC 资源 | 集群内管理员 |
| `ops` | 工作负载 + 网络 | 运维操作 |
| `dev` | 工作负载（namespaced） | 开发自助 |
| `readonly` | 全资源只读 | 观察者 |
| `custom` | 自选资源 × 操作 | 按勾选生成 verbs |

### 7.2 资源 × 操作 → K8s verbs 映射

资源五类（`pods` / `deployments` / `services` / `configmaps,secrets` / `namespaces`），操作两类：

| 操作 | K8s verbs |
| --- | --- |
| `manage` | `create, update, patch, delete, deletecollection` |
| `query` | `get, list, watch` |

`custom` 角色 = 五类资源 × 两操作的任意勾选组合 → 生成对应 verbs 集合（Role rules）。

## 8. Kubeconfig 签发

- 给主体签发 kubeconfig 时：
  - **证书 CN（subject.name）** = `<uid>-<hash>`（用户）或 `<groupid>-<hash>`（组）——`<id>` 为 hub 侧 ID，`<hash>` 为一次性随机值；
  - **证书 O 字段** = 同一 `<hash>`（吊销审计标识）；
  - **CRB/RoleBinding 资源名固定** = `<id>-cert`，其 `subjects[0].name` = `<uid>-<hash>`（与证书 CN 逐字一致，K8s 认证才通过）。
- 签发通道：经目标集群 CSR API（`certificates.k8s.io`）签发，hub 不持目标集群 CA 私钥（最小信任面）；CA 来源 = 目标集群自身。

## 9. 证书吊销

- **只换 subject，不删 CRB**（坑 3）：
  1. 生成新 `<hash'>`；
  2. `PATCH` CRB `<id>-cert` 的 `subjects[0].name` → `<uid>-<hash'>`；
  3. 旧证书（CN = 旧 hash）不再匹配任何 CRB subject → 认证失效，**吊销完成**。
- 不删 CRB 的理由：删除会丢失 `roleRef` 关联与审计脉络；换 subject 保持绑定结构稳定，吊销 = 纯 subject 变更。
- 重新签发 = 同一 CRB 换新 subject + 新 CSR 流程。

---

## 10. 三坑（设计内硬约束）

| # | 坑 | 根因 |
| --- | --- | --- |
| 1 | **组织角色不用 realm role、不用 token 属性** | KC realm role 是全局扁平命名空间，承载不了「同一人分别是 A/B 两组织管理员」的组织维度；token attribute 又把组织语义外泄到身份层。归属关系落 hub `org_members`（多值行 + role 列），hub 是组织维度唯一权威，Keycloak 保持纯身份层。 |
| 2 | **删用户/组/组织必须级联清 RoleBinding**（hub 两类绑定表 + 活跃 session） | hub 主体键 = KC `sub`/组路径，KC 侧删除后 hub 绑定成孤儿行——孤儿绑定继续授权即越权。`BindingReaper` 只回收过期，不回收孤儿，级联必须在删除路径上同步做。 |
| 3 | **吊销证书只换 subject 不删 CRB** | 删 CRB 丢 roleRef 关联；换 subject 即达成「旧证书无处匹配」，结构零破坏。 |

---

## 11. 与既有规范的关系

| 对象 | 关系 |
| --- | --- |
| ACCOUNT-PERMISSION-MODEL **D1**（组织载体组） | 组载体为层级模型 `/{org}/{group}`；`/{org}` 与 `/{org}/{group}` 均可作 `subject_type=group` 绑定主体。 |
| ACCOUNT-PERMISSION-MODEL **D2**（角色权威全在 hub 表，token 角色仅对账/展示） | **维持且强化**：L1 realm role 的消费面 = 前端菜单可见性（属 D2 已许可的「展示」）；hub 鉴权路径不读 realm role 的 conformance 门禁不变。 |
| AUTH-ARCHITECTURE | 上游：本文档所有「当前用户是谁」来自 BFF 会话（cookie + `/api/userinfo`）；浏览器不持 Bearer token。 |
| KEYCLOAK.md | realm 预置（五 role + 层级组 + attributes mapper）落地图纸。 |

## 12. 现状对账（Conformance）

| # | 规范要求 | 现状 | 结论 |
| --- | --- | --- | --- |
| 1 | realm 预置五 L1 角色 | realm roles = `default-roles-sdp/view/edit/admin`，无五角色 | ❌ 待落 |
| 2 | 启动建默认组织 + bootstrap admin 写入 `org_members`（group `/admin`，role=admin） | `EnsureDefaultOrgWithAdmin` 幂等落 org 行 + membership 行；KC 载体组 provisioning 已拆除 | ✅（2026-12-13 起，hub 归属模型） |
| 3 | 用户/组目录 + 组织归属 API | `/keycloak/users` `/keycloak/groups` 目录代理 + `/org-memberships` 显式绑定（bind/list/unbind，全量与按 org/subject 过滤） | ✅（创建用户/组不携带组织） |
| 4 | 组 CRUD + 成员管理 + 保护规则 | 目录代理原子能力全有；默认 admin 组不可删；存量 `/org:` 组只读 | ⚠️ 层级子组编排未做（组为顶层、归属走 org_members） |
| 5 | 组织独立 CRUD + org_manager + 归属真源 | `/orgs` CRUD（DELETE 收平台守卫）+ `org_members` 表（AutoMigrate，唯一键 `(subject_type,subject_id,org_id)`） | ✅ quotas 未落 |
| 6 | 双路由 + 守卫 | `/admin/*` 五页有（L1 守卫）；`/org/dashboard` 入口已随 console#14 下线 | ✅ L1 在用；L2 通路保留数据源（`org_members` → `orgAdmins`），**无承载页** |
| 7 | L1 → 菜单可见 | userinfo.roles 驱动 | ✅ |
| 8 | L2 通路 | `userinfo.orgAdmins` 由 org_members 解析；org_admin attribute 停写 | ✅（attributes 载体退役） |
| 9 | K8s RBAC 下发 | ClusterBinding + CSR 签发链路（见 §7/§8） | ✅ |
| 10 | 五集群角色 + verbs 映射 | k8srbac 模块 | ✅ |
| 11 | kubeconfig 签发（CSR 通道） | parse-kubeconfig + CSR 签发 | ✅ |
| 12 | 证书吊销（换 subject） | 换 subject 流程 | ✅ |
| 13 | 删除级联清绑定 + session + org_members | 删除路径级联（坑 2）+ `DeleteBySubjectID` | ✅ |

## 13. 落地顺序与门禁

| # | 步骤 | 门禁 |
| --- | --- | --- |
| 1 | realm：五 role + 层级组模型 + `org_admin` attributes mapper | `helm template` 渲染解析 realm JSON；password grant 解码断言 `roles`（五角色）与 `groups`（`/{org}` 层级） |
| 2 | hub：组织模型扩展（quotas/org_manager/事务三件套）+ 存量 `/org:<slug>` → `/{org}` 迁移 | 事务回滚单测（KC 失败注入）；迁移脚本幂等 |
| 3 | hub：用户/组 CRUD 新端点 + 删除级联（绑定 + session） | go build/vet/test；级联单测 |
| 4 | hub：`/api/userinfo` 扩展 `orgAdmins` | 契约冒烟 |
| 5 | console：双路由 + 菜单守卫（数据源 userinfo） | pnpm build + smoke |
| 6 | K8s RBAC 层：五角色模板 + CRB 下发 + kubeconfig 签发（CSR）+ 吊销（换 subject） | kind 集群 E2E：签发 → kubectl 通 → 吊销 → kubectl 拒 |

## 14. 变更历史

| 日期 | 变更 | 触发 |
|---|---|---|
| 2026-12-25 | §1.2 判定条：`/org/dashboard` 守卫描述改为「`orgAdmins` 下发供组织作用域菜单/资源承载消费，当前无路由守卫消费方」；§6 末条「`/org/dashboard` 为新增面」改为「已随 console#14 下线」，菜单条注明 L2 菜单待资源承载落地后接线 | docs#8：与 §6 表格「已下线（console#14）」自相矛盾 |

## 15. 相关文档

| 文档 | 关系 |
| --- | --- |
| [shared/AUTH-ARCHITECTURE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/AUTH-ARCHITECTURE.md) | 下游地基：认证会话（BFF） |
| [shared/ACCOUNT-PERMISSION-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md) | 下游地基：hub API 鉴权（安全层） |
| [shared/KEYCLOAK.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/KEYCLOAK.md) | realm 预置落地图纸 |
| [shared/CERTIFICATES.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CERTIFICATES.md) | 平台自身 TLS（与本文档的用户集群 kubeconfig 证书分属两域） |
