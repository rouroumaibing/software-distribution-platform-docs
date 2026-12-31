# 服务群（Service Group）与服务树分层设计：组织 / 服务群 / 服务三级管理员

> **来源**：用户决策 2026-12-31——「服务树的最顶端现在叫组织，平台按单独的项目隔离权限也叫组织，这和我的预期是相违背的」；拍板：① 组织 = 资源隔离的独立属性，同组织资源互见，一组织可关联多服务群；② 服务群创建时选所属组织，不随组织自动创建；③ 普通用户只能看到自己绑定的组织下的资源；④ 一次做完三层管理员（组织 / 服务群 / 服务），可给用户、用户组单独授权；⑤ 服务群下仍有服务时拒绝删除；⑥ 无 release 版本，不做兼容开发，测试环境按需清库。
> **权威关系**：行为规格以本文档为准；状态由 `plans/PLANS.md` 维护；数据模型总览见 `shared/DATA-MODEL.md` §1 / §4 / §7（本文档落地后同步改写）；权限主体模型以 `shared/ACCOUNT-PERMISSION-MODEL.md` §5.3 为准；组织可见域机制沿用 `shared/features/org-all-scope.md`。
> **状态**：设计定稿，待实施。
> **范围**：hub 新增 `service_groups` 表 + `service_role_bindings` 表、重命名 `services.service_tree_id` → `service_group_id`、共享变量组 `variable_groups.org_id` → `service_group_id`、删除 `service_trees` 表与 `/orgs/:id/service-tree` 端点、新增 `/service-groups` 资源族与两级管理员绑定端点、可见域中间件扩展到目录浏览链、`DomainWriteGuard` 新增「父资源管理员」规则族、服务群换组织时级联冗余 `org_id`；console 服务树页树根换服务群 + 创建弹窗选组织 + 两级管理员面板 + 变量组 Tab 删组织下拉；原型 / pytest / seed SQL 同步。**不做**：组织本体字段与 `org_members` 变更、组件级与平台级 RBAC 变更、服务群跨组织共享（`allowed_orgs`）、兼容读取。

## 0. 结论（一页版）

| 问题 | 结论 |
| --- | --- |
| 服务树根是什么 | **服务群（`service_groups`）**，独立资源，`org_id NOT NULL` 归属一个组织；一组织多服务群 |
| 组织是什么 | **纯粹的隔离边界 + 管理单元**，不再是服务树节点；`orgs` / `org_members` 保持原样 |
| 服务挂哪 | `services.service_group_id`（原 `service_tree_id`）；组件仍挂 `services.service_id` 不变 |
| 可见性 | 用户看到的服务群 = `org_id ∈ 本人组织集合`；服务 / 组件随之。平台管理员（`iam:user:manage`）全量 |
| 谁能建服务群 | 组织管理员（目标组织）或平台管理员 |
| 谁能建服务 | 服务群管理员（目标服务群）、该组织组织管理员、或平台管理员 |
| 谁能建组件 | 服务管理员（目标服务）、服务群管理员、组织管理员、或平台管理员 |
| 谁能建共享变量组 | 服务群管理员（目标服务群）、组织管理员、或平台管理员；**创建时不选组织**，归属由服务群决定 |
| 创建服务 / 组件 / 变量组要选组织吗 | **不要**。`POST /services` 只带 `serviceGroupId`；`POST /components` 只带 `serviceId`；`POST /variable-groups` 只带 `serviceGroupId`；组织由 hub 派生 |
| 删除服务群 | 下仍有服务 → `409 + {reasons}`，不级联 |
| 旧表 / 旧端点 | 物理删除，无兼容层 |

## 1. 问题诊断（真源消解）

### 1.1 语义重叠

| 层 | 代码事实 | 问题 |
| --- | --- | --- |
| hub 模型 | `internal/org/models/service_tree.go`：`ServiceTree{OrgID uniqueIndex, Name}`，表 `service_trees`，**1:1 影子表** | 「组织」既是权限隔离边界，又是服务树根节点；一个组织只能有一棵树 |
| hub 创建 | `org/service/org.go:54-63`：建组织时自动建 `default` 树，第二写失败回收第一写 | 组织与服务树强耦合；组织创建被树写入拖累 |
| console | `ServiceTreeView.vue:128-138`：`loadOrgs()` 直接把 `GET /orgs` 当树根渲染；`:682` 文案「组织是服务树的根」 | 前端把两个语义焊死在树页 |
| 原型 | `CONSOLE-UI-prototype.html:539` `type:'org'`；`:1066`「＋ 新建 Org」；`:2576`「Org 为顶层租户」 | 同上 |
| 文档 | `DATA-MODEL.md:20` `Org ──1:1──▶ ServiceTree` | 设计真源把重叠固化 |

### 1.2 可见域缺口

| 路由 | 守卫 | 现状 |
| --- | --- | --- |
| `GET /runs`、`/runs/facets`、`/releases` | `ResolveOrgScope` → `WHERE org_id IN ctx.orgIDs` | ✅ 按组织过滤 |
| `GET /orgs`、`/orgs/:id/services`、`/services/:id/components` | **裸 `api`，无守卫** | ❌ 任何已登录用户看到全部组织与服务 |

用户决策③「普通用户只能看到自己绑定的那个组织」在服务树页**当前不成立**。

### 1.3 创建权限过严

| 路由 | 当前规则（`cmd/hub/guard_tables.go`） | 问题 |
| --- | --- | --- |
| `POST /api/v1/services` | `DomainKindPlatform` + `iam:user:manage` | 组织管理员建不了服务 |
| `POST /api/v1/components` | `DomainKindPlatform` + `component:component:create` | 同上，建组件也要平台权限 |

要让「服务群管理员 / 服务管理员」真正有意义，这两条路由必须接受「目标父资源的管理员身份」。

### 1.4 角色缺口

| 角色 | 现状 |
| --- | --- |
| 组织管理员 | ✅ `org_members.role=admin`，UI 在「平台管理 → 用户与权限 → 组织」弹窗 |
| 服务群管理员 | ❌ 无 |
| 服务管理员 | ❌ 无（只有组件级 `component_role_bindings`） |

## 2. 数据模型

### 2.1 `service_groups`（新表，替代 `service_trees`）

```go
// internal/catalog/models/service_group.go
type ServiceGroup struct {
    common.BaseNoSoftDelete                       // 无软删：沿用 service_trees 的 search JOIN 约束
    OrgID      uuid.UUID `gorm:"type:uuid;not null;index" json:"orgId"`
    Name       string    `gorm:"size:128;not null" json:"name"`
    Description string   `gorm:"size:512" json:"description,omitempty"`
}
// TableName: service_groups
```

- `OrgID` **普通索引**（非唯一）：一组织多服务群。
- **唯一约束**：`(org_id, name)` 复合唯一索引——同一组织内服务群不重名。
- 无软删：与 `service_trees` 一致，`search.go` 的 JOIN 对此表不加 `deleted_at`（它没有该列）。

### 2.2 `services.service_group_id`（列重命名）

```go
// internal/catalog/models/service.go
ServiceGroupID uuid.UUID `gorm:"type:uuid;not null;index" json:"serviceGroupId"`
```

- 原 `ServiceTreeID` / `service_tree_id` / `serviceTreeId` 全部消失。
- 不写迁移脚本：AutoMigrate 建新列，旧列按「测试环境清库」口径随 `DROP TABLE services` 重建处理（见 §8）。

### 2.3 `service_role_bindings`（新表，两级管理员共用）

```go
// internal/permission/models/service_role_binding.go
type ServiceRoleBinding struct {
    ID           uuid.UUID  `gorm:"type:uuid;primaryKey;default:gen_random_uuid()" json:"id"`
    ResourceType string     `gorm:"size:16;not null;index:idx_srb_scope" json:"resourceType"` // service_group | service
    ResourceID   uuid.UUID  `gorm:"type:uuid;not null;index:idx_srb_scope" json:"resourceId"`
    OrgID        *uuid.UUID `gorm:"type:uuid;index" json:"orgId,omitempty"`                   // 反规范化（写时从 service_groups 解析）
    SubjectType  string     `gorm:"size:16;not null" json:"subjectType"`                    // user | group
    SubjectID    string     `gorm:"size:256;not null;index" json:"subjectId"`               // sub | 组路径（显示）
    SubjectKCID  string     `gorm:"size:64;index" json:"-"`                                // 组 id（匹配键）
    Role         string     `gorm:"size:16;not null;default:admin" json:"role"`             // 首期只有 admin
    GrantedBy    *string    `gorm:"size:128" json:"grantedBy,omitempty"`
    GrantedAt    time.Time  `gorm:"not null;default:now()" json:"grantedAt"`
    ExpiresAt    *time.Time `json:"expiresAt,omitempty"`
}
```

| 设计点 | 取值 | 理由 |
| --- | --- | --- |
| 一张表 vs 两张表 | **一张表 + `resource_type` 判别** | 两级绑定语义完全同构（主体 / 角色 / 过期），拆两张表只是复制 |
| 匹配键 | group 按 `subject_kc_id`，user 按 `subject_id` | **完全对齐** `component_role_bindings`（`repository/binding.go:92-103`）；同 ID 组删后重建不继承授权 |
| 过期 | `expires_at IS NULL OR > now()` 在查询层过滤 | 复用 `ListMatching` 模式，过期行永不是权限源 |
| `OrgID` 反规范化 | 写时解析，索引 | 按 org 隔离查询不 JOIN；与 `component_role_bindings.org_id` 同手法 |
| 唯一约束 | `(resource_type, resource_id, subject_type, subject_id)` 唯一 | 重复绑定幂等（Upsert） |
| 删除级联 | 删 KC 用户 / 组时 `DeleteBySubjectID` | 与 `org_members` 同坑位同解法（坑 2） |

### 2.4 共享变量组改挂服务群

```go
// internal/component/models/variable_group.go
ServiceGroupID uuid.UUID `gorm:"type:uuid;not null;index;uniqueIndex:idx_variable_groups_group_name" json:"serviceGroupId"`
Name          string    `gorm:"size:128;not null;uniqueIndex:idx_variable_groups_group_name"`
```

| 项 | 现状 | 改法 |
| --- | --- | --- |
| 归属列 | `org_id NOT NULL`，唯一索引 `(org_id, name)` | `service_group_id NOT NULL`，唯一索引 `(service_group_id, name)` |
| 列表端点 | `GET /orgs/:id/variable-groups` | `GET /service-groups/:id/variable-groups` |
| 创建端点 | `POST /variable-groups` body 含 `orgId`，handler 校验非空 | `POST /variable-groups` body 含 `serviceGroupId`；**父是服务群 → 服务群管理员可建**（§5.3 `parent` 规则族） |
| 绑定到组件 | `component_variable_group_bindings` 不变 | 不变 |
| console | `VarsTab.vue` 组织下拉 → `listByOrg(orgId)` | **删组织下拉**；按当前组件 → 服务 → 服务群解析 `serviceGroupId`，`listByServiceGroup(id)`；创建弹窗不渲染组织字段 |

创建时用户不再选组织：组件的 `serviceGroupId` 由 `component → service` 派生，前端不传、后端从组件解析。**这是范围内唯一一个「用户手选组织」的业务入口**（全仓扫描见 §2.6）。

### 2.5 删除

| 表 | 处理 |
| --- | --- |
| `service_trees` | **DROP**（无兼容包袱） |
| `service_role_bindings` | AutoMigrate 新建 |

### 2.6 组织字段入口全仓扫描结论

扫描面：hub `internal/**`（handler 读取 `orgId` / `org_id` / `:org` 参数点、`OrgID:` 写点）、console `src/**`（`orgId` 绑定 / `orgApi.list` 消费点）。结论按「用户是否需要在界面上手选组织」分类：

| 入口 | 位置 | 分类 | 处置 |
| --- | --- | --- | --- |
| 共享变量组创建 | `component/handler/variable_group.go:62`、`VarsTab.vue:163` | **业务资源，用户手选组织** | **改挂服务群**（§2.4） |
| 组织成员绑定 | `org/handler/org_member.go:32,67` | 管理面（授组织成员身份，主体就是组织） | 不动 |
| 平台角色绑定 `?orgId=` 过滤 | `permission/handler/platform_binding.go:38` | 管理面（平台角色按 org 过滤） | 不动 |
| 组件创建 | `component/service/component.go:140` | 派生：`GetOrgID(component)` 写时反查 | 改 JOIN `service_groups`，用户不选 |
| 运行反规范化 | `run/service/pipeline_run.go:391,479` | 派生：`ResolveComponentOrg` 写时反查 | 改 JOIN，用户不选 |
| Keycloak 目录 `:org` 路径 | `permission/handler/keycloak_directory.go:685-748` | 身份目录（KC 组路径 `/org/...`） | 不动 |
| `ResourceCascade.vue` 组织下拉 | `ResourceCascade.vue:119` | **服务树选择器，根是组织** | 改三级：组织 → 服务群 → 服务 → 组件（§6.2） |
| `ServiceTreeView.vue` 组织下拉 | `ServiceTreeView.vue:412-478` | **服务树页本身** | 重写（§6.1） |
| `DashboardView.vue` 首组织 | `DashboardView.vue:37` | 取 `GET /orgs` 第一个作默认树 | 改取第一个可见服务群 |
| `VarsTab.vue` 组织下拉 | `VarsTab.vue:163` | 同变量组行 | 删下拉 |

**结论**：需要用户手选组织的业务入口**只有共享变量组**；其余为派生列或管理面。改造后业务界面上「组织」只出现在服务群的「所属组织」只读展示与创建服务群的下拉中。

### 2.7 关系图（落地后）

```
Org (orgs)                         ← 权限隔离边界；org_members 决定谁能看见
  └──1:N──▶ ServiceGroup (service_groups, org_id)   ← 服务树根节点；共享变量组也挂这里
               ├─1:N──▶ VariableGroup (variable_groups, service_group_id)
               └─1:N──▶ Service (services, service_group_id)
                            └──1:N──▶ Component (components, service_id)
                                         └──1:N──▶ Pipeline / Environment / Artifact …

service_role_bindings: (service_group | service, id) × (user | group) → admin
```

## 3. API 契约

### 3.1 服务群资源族（新）

| 方法 | 路径 | 守卫 | 语义 |
| --- | --- | --- | --- |
| `GET` | `/api/v1/service-groups` | `ResolveOrgScope(iam:user:manage)` | 列可见服务群；平台管理员全量，普通用户 `org_id IN`；支持 `?orgId=` 过滤；响应含 `orgName` / `orgSlug` |
| `GET` | `/api/v1/service-groups/:id` | 同上（service 层按 orgIDs 复核） | 详情 |
| `POST` | `/api/v1/service-groups` | `DomainWriteGuard` 新规则族 `parent`（见 §5.3） | 建；body `{name, orgId, description?}`；要求目标组织管理员或平台管理员 |
| `PUT` | `/api/v1/service-groups/:id` | 同上 | 改 name / description / **`orgId`**。改 `orgId` 时**同事务级联更新**该服务群下所有 `pipeline_runs.org_id` / `pipeline_approvals.org_id` / `component_role_bindings.org_id` / `service_role_bindings.org_id` 冗余列（§3.5）；未传 `orgId` 则保留 |
| `DELETE` | `/api/v1/service-groups/:id` | 同上 | 下仍有服务 → `409 + {reasons}`（§3.3）；同时删其 `service_role_bindings` |
| `GET` | `/api/v1/service-groups/:id/services` | `ResolveOrgScope` | 列该服务群下服务（替代 `/service-trees/:id/services`） |

### 3.2 两级管理员绑定（新）

| 方法 | 路径 | 守卫 | 语义 |
| --- | --- | --- | --- |
| `GET` | `/api/v1/service-groups/:id/role-bindings` | `ResolveOrgScope` | 列该服务群管理员 |
| `POST` | `/api/v1/service-groups/:id/role-bindings` | 组织管理员（该服务群所属组织）或平台 `iam:user:manage` | 加管理员；body `{subjectType, subjectId, expiresAt?}` |
| `DELETE` | `/api/v1/service-role-bindings/:id` | 同上 | 解绑 |
| `GET` | `/api/v1/services/:id/role-bindings` | `ResolveOrgScope` | 列该服务管理员 |
| `POST` | `/api/v1/services/:id/role-bindings` | 服务群管理员（该服务所属服务群）、组织管理员、或平台 | 加管理员 |
| `DELETE` | `/api/v1/service-role-bindings/:id` | 同上 | 解绑 |

- `POST .../role-bindings` 的守卫挂在**显式 handler 内**（非 `DomainWriteGuard` 规则表）：规则表按 `(method, path)` 匹配，表达不了「资源的管理员」这种需要查库的判定；handler 内调 `ServiceBindingService.CanManage(resourceType, id, subject, groups, orgIDs)`。
- 删除绑定统一走 `/service-role-bindings/:id`，handler 读出绑定行 → 得到 `(resource_type, resource_id)` → 复用同一 `CanManage`。

### 3.3 错误形态

| 场景 | HTTP | code | reasons |
| --- | --- | --- | --- |
| 建服务群时 `orgId` 不存在 / 无权 | 403 / 404 | `KindServiceGroup` seq 1 / 2 | — |
| 同组织内服务群重名 | 409 | seq 3 | `服务群「X」在组织「Y」下已存在` |
| 删服务群下仍有服务 | 409 | seq 4 | `服务群下仍有 N 个服务：svc-a、svc-b；请先删除或迁移` |
| 改服务群 `orgId` 时目标组织不存在 / 无权 | 403 / 404 | seq 5 | — |
| 非管理员建服务 / 组件 | 403 | 现有 `errForbidden` | — |

### 3.4 删除端点

| 端点 | 替代 |
| --- | --- |
| `GET /orgs/:id/service-tree` | `GET /service-groups?orgId=:id` |
| `GET /service-trees/:id/services` | `GET /service-groups/:id/services` |
| `GET /orgs/:id/services` | **保留**，内部改为 `JOIN service_groups` 按组织聚合（console 的 N-9 懒加载与 pytest 契约仍可用） |
| `GET /orgs/:id/variable-groups` | `GET /service-groups/:id/variable-groups` |

### 3.5 服务群换组织：冗余列级联

服务群 `org_id` 变更时，以下**写时冗余**的 `org_id` 列必须同事务跟进，否则「运行中心按组织过滤」「组件管理员按组织匹配」读到旧值：

| 表 | 冗余来源 | 级联范围 |
| --- | --- | --- |
| `pipeline_runs.org_id` | `denormalizeOwnership`（`internal/run/service/pipeline_run.go:473`） | `pipeline_id IN (该服务群下全部组件的流水线)`——表上**无 `component_id` 列**，经 `pipelines.component_id` 定位 |
| `pipeline_approvals.org_id` | `seedApprovals` | `component_id IN (该服务群下全部组件)` |
| `component_role_bindings.org_id` | `bindOwnerAsAdmin`（`internal/component/service/component.go:142`） | 同上 |
| `service_role_bindings.org_id` | 加管理员时解析（§2.3） | `resource_type IN ('service_group','service')` 且资源属于该服务群 |

实现：`ServiceGroupService.Update` 在检测到 `orgId` 变化时，于同一 `tx` 内执行四条 `UPDATE ... WHERE ...`；任一失败整体回滚。定义态资源（服务 / 组件 / 流水线 / 环境 / 制品）不存 `org_id`，归属经 JOIN 派生，无需级联。

## 4. 可见性

### 4.1 中间件扩展

现有 `ResolveOrgScope` 只挂三条运行列表路由。扩展到目录浏览链：

| 路由 | 改法 |
| --- | --- |
| `GET /orgs` | 挂 `ResolveOrgScope`；service 层 `List` 收 `orgIDs`：`OrgScopeAll` 全量，否则 `WHERE id IN` |
| `GET /orgs/:id` | 挂同上；handler 复核 `:id ∈ orgIDs`，不在 → 404（不泄露存在性） |
| `GET /service-groups`、`/service-groups/:id`、`/service-groups/:id/services` | 新路由直接挂 |
| `GET /orgs/:id/services`、`GET /services/:id/components`、`GET /services`、`GET /services/:id` | 挂 `ResolveOrgScope`；service 层落 `org_id IN`（services 经 `service_groups` JOIN；components 经 `services → service_groups`） |

**fail-closed 原则**：`OrgScopeIDs` 返回 `ok=false`（中间件未挂）时 service 层视为空集，不是全量——与现有 `/runs` 口径一致。

### 4.2 console 感知

- `GET /userinfo` 的 `orgs` / `orgAdmins` 字段已有，前端据此决定「＋ 创建服务群」时的组织下拉只列 `orgAdmins`（普通用户不显示创建按钮）。
- 服务树页根节点 = `GET /service-groups` 结果，每行显示 `name · orgName`（同组织多服务群时可区分）。

## 5. 授权模型

### 5.1 三级管理员

| 角色 | 作用域 | 存储 | 授予入口 |
| --- | --- | --- | --- |
| 组织管理员 | 整个组织（含全部服务群 / 服务 / 组件） | `org_members.role=admin` | 已有：「用户与权限 → 用户/用户组 → 组织」弹窗 |
| 服务群管理员 | 一个服务群及其下全部服务 / 组件 | `service_role_bindings(resource_type=service_group)` | **新**：服务树页选中服务群 → 详情卡「管理员」区 |
| 服务管理员 | 一个服务及其下全部组件 | `service_role_bindings(resource_type=service)` | **新**：服务树页选中服务 → 详情卡「管理员」区 |

**继承方向**：组织管理员 ⊃ 服务群管理员 ⊃ 服务管理员。上级身份自动覆盖下级权限，无需重复绑定。

### 5.2 权限矩阵

| 动作 | 组织管理员 | 服务群管理员 | 服务管理员 | 平台管理员 |
| --- | --- | --- | --- | --- |
| 在组织下建服务群 | ✅ | — | — | ✅ |
| 编辑 / 删除服务群 | ✅（本组织） | ✅（本服务群） | — | ✅ |
| 在服务群下建服务 | ✅ | ✅ | — | ✅ |
| 编辑 / 删除服务 | ✅ | ✅ | ✅（本服务） | ✅ |
| 在服务下建组件 | ✅ | ✅ | ✅ | ✅ |
| 给服务群加管理员 | ✅（本组织） | ✅（本服务群） | — | ✅ |
| 给服务加管理员 | ✅ | ✅（本服务群下的服务） | ✅（本服务） | ✅ |
| 解绑管理员 | 同「加」，且不能解平台管理员 | | | ✅ |
| 组件内操作（流水线 / 运行 / 环境） | 走现有 `component_role_bindings` 链，**不变** | | | |

### 5.3 `DomainWriteGuard` 新规则族 `parent`

现有规则族：`platform`（平台动作）/ `component`（组件两段链）。新增 **`parent`**：路由的「父资源」由 `BodyField` 指定，守卫解析父资源 → 查主体是否为该父资源（或其祖先）的管理员。

```go
// middleware/domain_guard.go 新增
const DomainKindParent = "parent"

type ParentResource string
const (
    ParentServiceGroup ParentResource = "service_group"   // 建 service 时：body.serviceGroupId
    ParentService      ParentResource = "service"          // 建 component 时：body.serviceId
)

// DomainRule 扩两个字段
Parent   ParentResource  // parent kind: 父资源类型
ParentOrg func(...)      // 不需要——ParentAdminChecker 内部解析

// 新接口
type ParentAdminChecker interface {
    // IsParentAdmin 报告主体是否对 parent 资源（或其祖先）持有管理员身份。
    IsParentAdmin(parent string, id uuid.UUID, subject string, groups []string, orgIDs []uuid.UUID) (bool, error)
}
```

判定链（`IsParentAdmin` 内部，短路）：

```
parent = service_group:
  ① org_id(service_group) ∈ orgIDs 且 org_members 有 admin 行     → true（组织管理员）
  ② service_role_bindings 有 (service_group, id) × (sub|group) 行   → true
  ③ 否则 false
parent = service:
  ① service_group_id(service) → org_id ∈ orgIDs 且 admin            → true
  ② service_role_bindings 有 (service_group, sg_id) 行              → true（服务群管理员）
  ③ service_role_bindings 有 (service, id) 行                       → true
  ④ 否则 false
```

**规则表变更**（`cmd/hub/guard_tables.go`）：

| 路由 | 现规则 | 新规则 |
| --- | --- | --- |
| `POST /api/v1/service-groups` | （新路由） | `Kind: parent, Parent: org, BodyField: orgId`——建服务群的父是组织；`domainResourceID` 已支持从 body 任意键取 uuid（`domain_guard.go:235-257`） |
| `PUT /api/v1/service-groups/:id` | （新） | `Kind: parent, Parent: service_group, Param: id` |
| `DELETE /api/v1/service-groups/:id` | （新） | 同上 |
| `POST /api/v1/services` | `platform user:manage` | **改为** `Kind: parent, Parent: service_group, BodyField: serviceGroupId` |
| `PUT /api/v1/services/:id` | `platform user:manage` | **改为** `Kind: parent, Parent: service, Param: id` |
| `DELETE /api/v1/services/:id` | `platform user:manage` | 同上 |
| `POST /api/v1/components` | `platform component:create` | **改为** `Kind: parent, Parent: service, BodyField: serviceId` |
| `POST /api/v1/variable-groups` | 组织级 CRUD（现有 `wrap` 组织管理员） | **改为** `Kind: parent, Parent: service_group, BodyField: serviceGroupId` |

`Parent` 枚举三值：`org` / `service_group` / `service`。判定链见 §5.3 上方；`parent` 规则族的 **fallback**：`IsParentAdmin` 为 false 时，继续检查平台权限（`iam:user:manage`）——平台管理员永远能做。这与 `ResolveOrgScope` 的「平台旁路」同构。

**`AssertMutationCoverage` 对账**：新路由全部进规则表或 `guardedRoutes`，census 不漏。

### 5.4 平台旁路一致性

三处平台旁路使用同一动作 `iam:user:manage`：`ResolveOrgScope`、`DomainWriteGuard platform`、新增 `parent` fallback。不引入新动作词。

## 6. console 设计

### 6.1 服务树页（`ServiceTreeView.vue`）

```
┌─ 服务树 ──────────────────────────────────────────┐
│ [🔍 搜索服务 / 组件 / 流水线]      [＋ 创建服务群]  │
│ ├─ ▾ 交易服务群 · core                              │
│ │   ├─ ▾ 交易服务                                   │
│ │   │   └─ ◦ comp-order                             │
│ │   └─ ▸ 风控服务                                   │
│ └─ ▸ 数据服务群 · data                               │
├──────────────────────────────────────────────────┤
│ 交易服务群 详情              [管理员: 2]            │
│ 类型        服务群                                  │
│ 所属组织    core（core-org）                        │
│ 服务数      2                                       │
│ ── 管理员 ──                                       │
│  用户  张三 (sub: a1b2…)      管理员   永久   [解绑] │
│  用户组 /team-a              管理员   永久   [解绑] │
│                          [＋ 添加管理员]            │
│ ── 操作 ──                                         │
│ [＋ 添加服务]  [编辑]  [🗑 删除服务群]              │
└──────────────────────────────────────────────────┘
```

| 节点类型 | 详情卡内容 | 操作 |
| --- | --- | --- |
| 服务群 | 类型 / 所属组织 / 服务数 / **管理员列表** | 添加服务、编辑、删除（下有服务 → 显示 409 reasons） |
| 服务 | Key / 所属服务群 / 负责人团队 / 描述 / 组件数 / **管理员列表** | 添加组件、编辑、删除 |
| 组件 | 仓库 / 默认分支 / 语言 | 进入组件详情、删除 |

- **创建服务群弹窗**：名称 * / 所属组织 *（下拉只列 `userinfo.orgAdmins`；平台管理员列全量）/ 描述。
- **创建组织**入口从服务树页**移除**——组织是管理面资源，归「平台管理 → 用户与权限 → 组织管理」。空态文案改为「还没有服务群。服务群是服务树的根，创建时选择所属组织。」
- **添加管理员弹窗**：复用 `PermissionsTab.vue` 结构（主体类型 seg → datalist 候选 → 过期时间可选）；角色固定为管理员，不提供选择。
- 「＋ 添加管理员」按钮仅对本人有管理权的节点显示（前端按 `userinfo.orgAdmins` + 绑定列表判断；服务端 403 兜底）。

### 6.2 API 层（`src/api/`）

| 文件 | 变更 |
| --- | --- |
| `serviceGroup.ts`（新） | `ServiceGroup` 类型、`list({orgId?})`、`get`、`create`、`update`、`remove`、`listServices(id)` |
| `catalog.ts` | `Service.serviceTreeId` → `serviceGroupId`；`list({serviceGroupId})` 路径改 `/service-groups/:id/services` |
| `org.ts` | 删 `ServiceTree` / `getServiceTree` |
| `permission.ts` | 新增 `serviceRoleBindings.list(resourceType, id)` / `create` / `remove` |
| `ResourceCascade.vue` | 四级改 组织 → 服务群 → 服务 → 组件；第二级 `serviceGroupApi.list({orgId})` |
| `DashboardView.vue` | 取第一个可见服务群 |
| `utils/search.ts` | Service 命中 path = 服务群名；`?group=` 替代 `?org=` |
| `AdminOrgsView.vue` | 删「1:1 服务树」文案 |

### 6.3 原型（`CONSOLE-UI-prototype.html`）

- `TREE` 根 `type:'service_group'`，加 `org` 字段；渲染 `label · org`。
- 「＋ 新建 Org」→「＋ 创建服务群」，弹窗加组织下拉。
- detail 卡「节点信息」下加「管理员」表 + 「＋ 添加管理员」。
- `openAddOrg` / `add-org` / `edit-node` 的 Org 分支全部改名。
- 变更日志（文件头 `CHANGELOG` 注释块）追加一条。

## 7. 文档同步清单

| 文件 | 改法 |
| --- | --- |
| `shared/DATA-MODEL.md` | §1 定义链改 `Org ──1:N──▶ ServiceGroup ──1:N──▶ Service`；§4 FK 表：`service_groups.org_id`、`services.service_group_id`，删 `service_trees` 行；§7 新增 `service_role_bindings` 表说明；§9.0 术语表加「服务群」 |
| `shared/ACCESS-CONTROL.md` | :63「建默认组织（DB orgs + 1:1 service tree）」去 service tree；:82「创建 = org 行 + 1:1 default service tree」改为纯 org 行；§3 组织归属段后加「服务群 / 服务管理员」小节指向本文档 |
| `shared/API-REFERENCE.md` | 删 `/orgs/:id/service-tree`、`/service-trees/:id/services`；加 `/service-groups` 族与 `/service-role-bindings` |
| `shared/ACCOUNT-PERMISSION-MODEL.md` | §4 两段链前加「父资源管理员旁路」一段，指向本文档 §5.3 |
| `TERMINOLOGY.md` | §3 新增「服务群（service group）」与「服务管理员 / 服务群管理员」词条 |
| `console/features/ui-09-backend-deps-api-contract.md` | :37-39 端点表更新 |
| `console/features/ui-03-information-architecture.md` | 服务树页层级说明改三级 |
| `console/features/ui-10-decision-records.md` | 追加决策记录 D-15（编号顺延） |
| `console/CONSOLE-UI-DESIGN.md` | :68「服务树页形态基线」改写 |
| `plans/PLANS.md` | §2 新增一行登记（实施完成前） |
| `ID-INDEX.md` | 若引入新编号族则登记 |

## 8. 测试与环境

### 8.1 hub 单测

| 测试 | 覆盖 |
| --- | --- |
| `service_group_test.go` | Create 校验 orgId 存在、同组织重名 409、Delete 下有服务 409 + reasons、Update 改 orgId 级联四表冗余列、Update 未传 orgId 保留原值 |
| `service_binding_test.go` | `IsParentAdmin` 四分支（组织管理员 / 服务群管理员 / 服务管理员 / 无）；过期行不算；group 按 kc_id 匹配 |
| `domain_guard_parent_test.go` | `parent` 规则族：有父管理员身份放行；无 → fallback 平台旁路；两者皆无 → 403 |
| `org_scope_catalog_test.go` | `/service-groups` 普通用户只见本组织；admin 全量；未挂中间件 → 空集 |
| 现有 `search_dryrun_test.go` | 断言 `service_groups AS sg` |
| 现有 `org_routes_test.go` | 删 `/service-tree` 断言 |

### 8.2 PG 真库测试

`service_role_bindings` 的 `ListMatching` 与 `IsParentAdmin` 走 `*_TEST_DSN`（独立库 `hub_service_group_test`，**禁止指向本机 CMDB**），Cleanup 只按 seed id + `Unscoped()`。

### 8.3 console

| 项 | 改法 |
| --- | --- |
| `scripts/service-tree-smoke.mjs` | 重写 4 处断言：fixture 根 `group`、`searchHitRoute` query `group`、`catalogApi.list({serviceGroupId:`、`kind === 'group'` 同步 `serviceGroupId` |
| `pnpm build`（vue-tsc） | 新类型通过 |
| `pnpm test` | 全绿 |

### 8.4 pytest

| 文件 | 改法 |
| --- | --- |
| `TestCase/api/conftest.py` | `e2e_service_tree` → `e2e_service_group`：`POST /service-groups {name, orgId: e2e_org.id}` |
| 7 处 `GET /orgs/:id/service-tree` 消费点 | 改为 fixture 注入或 `GET /service-groups?orgId=` |
| `test_api_business_tree_cascade.py` | 级联链 org → service-group → service |
| `test_api_page_contract_smoke.py` | org→service-groups 导航契约 |
| `TestCase/ui/test_ui_business_flows.py` | 「组织 → 服务 → 组件」公理改「服务群 → 服务 → 组件」；UI 展开的是服务群节点 |

### 8.5 seed SQL

| 文件 | 改法 |
| --- | --- |
| `00_orgs.sql` | `service_trees` 插入段改为 `service_groups`（前缀 `a2` 保留语义，表名换） |
| `01_services.sql` | `service_tree_id` → `service_group_id` |
| `README.md` | 文件对照表、前缀表、TRUNCATE 语句同步 |

### 8.6 本机环境（Docker Desktop k8s）

**清库**（测试环境按需清理，用户已授权；仍先备份）：

```bash
# 1. 备份
kubectl -n sdp-workflow exec deploy/postgres -- pg_dump -U postgresql -d CMDB > tmp/service-group/cmdb-backup-$(date +%Y%m%d%H%M%S).sql
# 2. 清表（AutoMigrate 会重建）
kubectl -n sdp-workflow exec -it deploy/postgres -- psql -U postgresql -d CMDB -c "
  TRUNCATE service_role_bindings, variable_groups, component_variable_group_bindings, artifacts, task_runs, pipeline_runs, pipeline_approvals,
  component_env_configs, component_role_bindings, environments, pipelines, components,
  services, service_trees, orgs, org_members, rollout_runs, dispatch_jobs CASCADE;
  DROP TABLE service_trees, variable_groups;"
# 3. 重建 hub 镜像并 helm upgrade（见 BUILD-TO-E2E-RUNBOOK.md §4.4）
```

**不做**：数据迁移脚本（无 release 版本，用户拍板）。

## 9. 风险与缓解

| # | 风险 | 缓解 |
| --- | --- | --- |
| 1 | `GET /orgs` 加可见域后，`AdminOrgsView`（平台管理页）依赖全量列表 | 平台管理员走 `OrgScopeAll` 旁路，不受影响；e2e 验证 |
| 2 | `POST /services` 从平台权限放宽到父管理员，可能放过无授权请求 | `parent` 规则 fail-closed：`IsParentAdmin` false 且无平台权限 → 403；PG 真库测试 + 反向验证（去掉 `parent` 规则 → 测试必红） |
| 3 | `ResourceCascade.vue` 消费方可能依赖 tree id | Phase 3 首步 grep 消费方 |
| 4 | `e2e-ops-tree.mjs` 按 `Default` 组织名 pick 根节点 | 改按服务群名 pick；seed 脚本同步 |
| 5 | 删 `service_trees` 后 `search.go` 注释与 `search_dryrun_test` 不同步 | 同一提交内改 |
| 6 | 服务群换组织时冗余 `org_id` 漏级联 → 运行中心 / 绑定按旧组织过滤 | `Update` 同事务四表 UPDATE + 单测「换组织后旧 run 的 `org_id` 跟进」；反向验证：注释掉级联 → 测试必红 |
| 7 | 变量组唯一索引从 `(org_id, name)` 换成 `(service_group_id, name)`，AutoMigrate 不会删旧索引 | 清库口径（§8.6）随 `DROP TABLE variable_groups` 重建；实施后 `\\d variable_groups` 核对只剩新索引 |

## 10. 不做与后续

| 项 | 裁定 |
| --- | --- |
| 服务群跨组织共享（`allowed_orgs`） | 首期单组织归属；出现真实需求再立项 |
| 服务群 / 服务级细粒度角色（viewer / editor） | 首期只有 `admin`；需要时复用 `component_roles` 模型扩展 |
| 组织管理员 UI 改动 | 已有能力，不动 |
| 组件级权限继承服务管理员 | 组件内操作仍走 `component_role_bindings`；服务管理员建组件后自动成为组件 owner（现有 `owner_sub` 机制），从而获得组件管理员——**无需额外继承逻辑** |

## 11. 实施顺序

| 步 | 内容 | gate |
| --- | --- | --- |
| 1 | hub 模型 + repo + AutoMigrate | `go build` |
| 2 | hub 服务群 service + handler + 路由 + census | `go test ./internal/catalog/... ./internal/org/...` |
| 3 | hub `service_role_bindings` + `IsParentAdmin` + `parent` 规则族 | `go test ./internal/permission/... ./internal/middleware/...` |
| 4 | hub 可见域扩展 + JOIN 改名（component / search / pipeline_run）+ 删旧端点 | `go vet ./... && go test ./...` |
| 5 | hub seed SQL + `make swagger-sync && make swagger-check` | CI 绿 |
| 6 | console API 层 + ServiceTreeView 重写 + ResourceCascade / Dashboard / search / **VarsTab 删组织下拉** | `pnpm build && pnpm test` |
| 7 | 原型 + 文档 | `pnpm contract:check`（docs） |
| 8 | pytest fixture + 用例 | `.venv/bin/python -m pytest --collect-only` |
| 9 | 本机清库 + 重建镜像 + helm upgrade + 冒烟 | 服务树页创建服务群 → 建服务 → 建组件 → 普通用户只见本组织 |
