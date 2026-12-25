# PERMISSION-ACTION-VOCABULARY — 权限点词表（服务 → 资源 → 动作）

> 状态：现行规范。本文是平台权限点的唯一命名权威：新增/修改任何权限点必须先改本文，再动代码。
> 交叉引用：`shared/ACCOUNT-PERMISSION-MODEL.md`（权限模型与绑定语义）、`shared/features/org-all-scope.md`（组织维度全量作用域）。

## 1. 决策记录

- **命名格式**：`服务:资源:动作` 三段式（如 `iam:user:manage`）。跨领域依据：华为云 IAM（`iam:role:create`）、GCP IAM（`storage.buckets.create`）、Azure RBAC（`Microsoft.Compute/virtualMachines/write`）均为三段式；AWS/阿里云 RAM 的 `service:Action` 是两段退化形态，资源靠 ARN 表达。三段式让"哪个服务的哪个资源"在权限点字符串里自解释，不依赖外部资源模型。
- **通配能力**：匹配器支持段级通配（`component:component:*`、`component:*:*`）与整体 `*`，在授权期解释、**绝不物化成具体行**（K8s RBAC / AWS 策略评估同构；与 ORG-ALL-SCOPE 的 NULL 全量行共享"不做物化展开"公理）。
- **内置角色不用通配**（2026-12-13 用户裁定）：内置 admin 的动作集**显式枚举全部权限点**，不用 `admin:*:*`。理由：通配兜底会让新增权限点被静默继承——放权应当是有意识的注册动作（词表文档 + 角色种子 + 前端清单同步），而不是被动扩散。自定义角色允许按需显式授予段级通配（如 `component:component:*`），但同样不默认。

## 2. 命名规约

- 三段冒号分隔：`<service>:<resource>:<action>`；每段小写、短横线分词、非空。
- **服务段** = 平台自身模块（hub module / console 产品面），不是服务树里的业务演示数据（`01_services.sql` 是演示租户数据，与本词表无关）。
- **资源段** = 服务内的领域名词，允许与服务段同名（`component:component:read`，AWS `iam:CreateRole` 同型冗余是惯例而非坏味道）。
- **动作段** = 受限动词表（§4），不自由发明。
- 存储位置：`platform_roles.actions` / `component_roles.actions` JSON 列 + `role_api_mappings` 审计表；代码唯一真源 = hub `internal/permission/models/role.go` 常量。

## 3. 服务 → 资源 → 动作 全量清单

"已接线" = enforcement 真实检查（hub 路由中间件 / console 守卫）；"预留" = 常量与种子已定、门控未挂，接线时沿用本词表不另造点。

### component 组件服务（组件维度，绑定作用域 = 单个组件）

| 资源 | 动作 | 权限点 | 状态 | 接线证据 |
|---|---|---|---|---|
| component 组件本体 | read / create / update / delete / manage（全权） | `component:component:read|create|update|delete|manage` | 已接线 | `cmd/hub/main.go` scoped 路由（/components/:id/**）；`RequireAuditAccess` 组件档复用 manage |
| config 配置项 / config-version 配置版本 / variable-group-binding 变量组绑定 | read / update | `config:config:read` / `config:config:update` | 已接线 | /components/:id/configs**、/config-versions**、/variable-group-bindings |
| pipeline 流水线（含 trigger 触发器、run 运行） | read / create / update / delete / trigger | `pipeline:pipeline:read|create|update|delete|trigger` | 已接线 | /pipelines/:id/**、/runs/:id/**（run 路由复用 trigger） |
| approval 运行审批决策 | approve | `pipeline:approval:approve` | 已接线 | POST /pipelines/:id/runs/:runId/tasks/:taskName/decision |
| artifact 制品 | read / download | `artifact:artifact:read|download` | 预留 | 常量与四组件角色种子已有；制品路由门控未挂 |

### platform 平台维度（绑定作用域 = 全局或组织）

| 服务 | 资源 | 动作 | 权限点 | 状态 | 接线证据 |
|---|---|---|---|---|---|
| console 控制台 | overview / servicetree / settings 页面 | view（页面可见） | `console:overview:view` `console:servicetree:view` `console:settings:view` | 已接线 | console 菜单/路由守卫消费 |
| iam 身份与权限 | user / group / role / binding / permission-request / audit(平台档) | manage | `iam:user:manage` | 已接线 | `platformGroup`（目录、角色、绑定、审批、平台设置全部路由）+ `RequireAuditAccess` 平台档 |
| ops 平台运维 | target 接入目标（创建 / 修改 / 删除） | manage | `ops:ops:manage` | 已接线 | `cmd/hub/guard_tables.go` 接入域三条 targets 写路由（POST/PUT/DELETE `/api/v1/targets[/:id]`）；原 agent-op 自升级审批随 hub c1928ba 退役，不再有消费方 |
| org 组织 | org / member | manage | `org:org:manage` | 预留 | 种子已有；org 路由当前未挂 RequirePermission（orgsvc 内部守卫承担删除保护） |
| component 组件（平台级接入） | component | create | `component:component:create` | 预留 | 原 admin 种子的平台级"接入组件"动作，1:1 迁移 |
| environment 环境 | environment | create | `environment:environment:create` | 预留 | 原 admin 种子 1:1 迁移 |

### audit 审计的特别说明

审计读取不设独立权限点：平台档复用 `iam:user:manage`，组件档复用 `component:component:manage`（强制 `?componentId=` 过滤）。见 `internal/middleware/audit.go` RequireAuditAccess。

## 4. 动作词表（封闭集合）

| 动词 | 语义 | 典型资源 |
|---|---|---|
| read | 读取 / 列出 | component、config、pipeline、artifact |
| create | 创建 | component、pipeline、environment |
| update | 修改 | component、config、pipeline |
| delete | 删除 | component、pipeline |
| manage | 全权（含敏感副通道，如审计、审批策略） | component、org、iam、target |
| view | 页面可见性（仅 console 服务） | overview、servicetree、settings |
| trigger | 执行类动作（触发/重跑/取消/重派） | pipeline |
| approve | 审批决策 | approval |
| download | 制品取用 | artifact |

新增动词必须在 §4 登记；新增权限点必须同步四处：hub 常量（`role.go`）、本词表、内置角色种子（`bootstrap.go` + `09_rbac_multiorg.sql`）、console 权限清单（`permission.ts`）。

## 5. 内置角色动作集（显式枚举，禁止通配）

| 角色 | 维度 | actions |
|---|---|---|
| admin（平台管理员） | platform | `console:overview:view` `console:servicetree:view` `console:settings:view` `org:org:manage` `iam:user:manage` `ops:ops:manage` `component:component:create` `environment:environment:create` |
| viewer（平台只读） | platform | `console:overview:view` `console:servicetree:view` `console:settings:view` |
| component-viewer | component | `component:component:read` `pipeline:pipeline:read` `config:config:read` `artifact:artifact:read` |
| component-editor | component | viewer 全集 + `component:component:update` `pipeline:pipeline:create` `pipeline:pipeline:update` `pipeline:pipeline:delete` `pipeline:pipeline:trigger` `config:config:update` `artifact:artifact:download` |
| component-approver | component | `component:component:read` `pipeline:pipeline:read` `pipeline:approval:approve` `artifact:artifact:read` |
| component-admin | component | 组件维度全部 15 点（component 5 + pipeline 5 + approval 1 + config 2 + artifact 2） |

组件维度含 preview 语义：editor/admin 能 trigger，审批闸由 `pipeline:approval:approve` 单独把守（approver 持有）。

## 6. 匹配语义

`models.MatchAction(granted, requested)`：逐段比对，授予段 `*` 匹配任意值；授予串整体 `*` 授予一切；段数不齐拒绝。单测：`internal/permission/models/role_match_test.go`（12 例）+ 词表常量格式守卫（每个常量必须合法三段式）。

## 7. 历史兼容

- V1 词表（`view/edit/create/delete/manage_permissions`，`roles` 表）仅存量迁移窗口保留，见 ACCOUNT-PERMISSION-MODEL §7。
- 旧两段/混杂词表（`component:read`、`page:overview:view`、`user:manage` 等）已被本词表整体替换；本地环境按全新安装回收，无存量迁移路径。

## 8. 变更历史

| 日期 | 变更 | 触发 |
|---|---|---|
| 2026-12-25 | §3 platform 维度 `ops` 行：资源由「agent-op（自升级审批）」改为「target 接入目标」、状态由「预留 / 无接线」改为「已接线」，接线证据指向 `guard_tables.go` 三条 targets 写路由；§4 `manage` 典型资源 `ops`→`target` | docs#7：agent-op 随 hub c1928ba 退役后该行描述失效，且 `ops:ops:manage` 实为 targets 写守卫，原状态列失实 |
