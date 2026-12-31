# Hub REST API 参考与 old→new 接口对账

> **权威端点清单（单一真相源）**。本文档由直接读取 `software-distribution-platform-hub/cmd/hub/main.go` 与各 `internal/*/handler/*.go` 的 `RegisterRoutes` 得出（非推测，核对日期）。
> Swagger（`hub/swagger/docs.go` / `swagger.json` / `swagger.yaml`）是同一清单的自动生成产物，不在此重复。
> 关联文档：`shared/DATA-MODEL.md`（数据模型）、`shared/DELETE-CONTRACT.md`（删除契约）、`console/CONSOLE-UI-DESIGN.md`（前端 IA / 运行中心）、[hub/features/exec-architecture.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/exec-architecture.md)（执行通道契约）。

---

## 0. 总览

- **基路径**：`/api/v1`（由 `main.go` 的 `api := r.Group("/api/v1")` 统一承载）。除本地制品签名路由外，**所有 REST 端点都在该组下**。本文 path 省略 `/api/v1` 前缀，与 `DATA-MODEL.md` 约定一致。
- **鉴权**：Keycloak OIDC 中间件恒开（`middleware.Authenticator` + `UserContext`；fail-closed：`KEYCLOAK_ISSUER` / `KEYCLOAK_ADMIN_CLIENT_SECRET` 缺失即启动失败）。组件级路由由 `RequireResourceOwnership` + `RequirePermission` 双守卫包裹。
- **执行回调**：`POST /api/v1/runs/:id/exec-callback`——hub 拉起的 exec Job 容器经 https 回灌状态 / 日志 / 段终结；Bearer = per-run token（`sdp_run_` 前缀），中间件校验 token 作用域且 RunID 必须等于路径 id。机器路由，不在用户面清单。
- **通用 CRUD 形状**：`services` / `targets` / `environments` 经 `common.RegisterCRUD[T]` 生成 `POST /x` · `GET /x/:id` · `PUT /x/:id` · `DELETE /x/:id`；列表端点是否额外暴露见各资源说明。`orgs` 是例外——显式注册（`org/handler/org.go`）：读写面挂 `api` 组，`DELETE /orgs/:id` 单独挂平台管理员组（删除是平台级高危动作）。

---

## 1. old 后端 API 组成（`old/` 下两套，两次演进）

### 1.1 `go-devops`（beego，最旧）
- 鉴权 `/api/auth/*`：`/login`(PWD) `/register` `/refresh` `/logout` `/sms` `/sms/login` `/wechat/check` `/wechat/callback` `/qq/callback`（无 `/users`(CRUD) 与 `/users/:id`——hub 不存 `users` 表，D3）
- 资源 `/api/*`：`/servicetree`(CRUD) · `/component`(CRUD + `/:id/pipelines|environments|products|changes|parameters|parameters/:environment_id`) · `/pipeline`(CRUD + `/:id/jobs` 触发/查询) · `/environment` · `/product` · `/change`（均 CRUD）
- 系统 `/api/version` · `/api/healthz`

### 1.2 `go-devops-gin`（gin，过渡版，最接近现 hub）
- 公开 `/api`：`/health` · `/version` · `/login` · `/register` + swagger
- 鉴权组 `/api/v1`：`/servicetree`(CRUD + `/:id/children`) · `/service/component`(CRUD + `/pipeline|/env|/product|/changelog|/parameter|/parameter/:id`) · `/service/pipeline` · `/service/env` · `/service/product` · `/service/change`（均 CRUD）
- **没有** orgs / services / targets / runs / releases / artifacts / 权限 等现 hub 概念。

> 结论：`go-devops-gin` 是现 hub 的直系前身——已把服务树抬到 `/api/v1/servicetree`、把 component/pipeline/env/product/change 收在 `/api/v1/service/*` 下，但资源模型仍停留在"扁平 + service 前缀"阶段。

---

## 2. 现 hub 端点清单（代码实测，按资源分组）

### 组织 / 服务群 / 服务
> 服务树的根是**服务群**（`service_groups`，经 `org_id` 归属组织）；组织只是隔离边界。设计见 [features/service-group.md](features/service-group.md)。`/orgs/:id/service-tree` 与 `/service-trees/*` 端点已删除。
- `POST /orgs` · `GET /orgs`（列表，可见域过滤）· `GET /orgs/:id` · `PUT /orgs/:id` · `DELETE /orgs/:id`（只软删 org 行，不级联服务群 / 服务）
- `POST /service-groups`（body `{name, orgId, description?}`；orgId 须存在；同组织内重名 409）· `GET /service-groups`（可见域：普通用户只见本组织，`?orgId=` 可再过滤；平台管理员全量；响应带 `orgName`）· `GET /service-groups/:id` · `PUT /service-groups/:id`（**部分更新**：只传要改的键；改 `orgId` 同事务级联该群下 `pipeline_runs` / `pipeline_approvals` / `component_role_bindings` / `service_role_bindings` 的冗余 `org_id`）· `DELETE /service-groups/:id`（下仍有服务 → `409 + {reasons:[服务名…]}`，**不级联**）
- `GET /service-groups/:id/services`（列出某服务群下的 service；console 服务树页懒加载用）
- `GET /orgs/:id/services`（按组织列其下全部服务群的服务，JOIN `service_groups`）
- `GET /services`（全局列表，按调用者组织可见域过滤）· `POST /services`（body 带 `serviceGroupId`，**不携带组织**——组织经服务群继承）· `GET /services/:id` · `PUT /services/:id` · `DELETE /services/:id`
- 写守卫：`POST/PUT/DELETE /service-groups`、`POST /services`、`POST /components`、`POST /variable-groups` 走 `parent` 规则族——组织管理员 / 服务群管理员 / 服务管理员任一即可，否则回退平台级 `iam:user:manage`。

### 服务群 / 服务管理员授权（`service_role_bindings`）
- `GET /service-groups/:id/role-bindings` · `POST /service-groups/:id/role-bindings`（body `{subjectType, subjectId, expiresAt?}`，角色固定 `admin`）
- `GET /services/:id/role-bindings` · `POST /services/:id/role-bindings`
- `DELETE /service-role-bindings/:id`
- 写守卫在 handler（`CanManage`）：调用方须是该资源的管理员（组织管理员 → 服务群管理员 → 服务管理员），否则回退平台级 `iam:user:manage`；都不满足 403。

### 环境对接（D-15：环境是唯一对接单元）

- **语义见 `DATA-MODEL.md` §9**：`environments` 一行 = 一个对接环境，挂在一个组件下；接入通道 `access` = `kubeconfig` / `ssh`，凭据经 `access_config.kubeCredRef` / `access_config.sshSecretRef` 指向 `credentials` 行（**环境行不含凭据值**）。`targets` 表与 `/targets` API 已随 hub#117 PR-2 删除，建环境不再有前置注册步骤。环境侧无常驻组件，hub 在自身集群拉起一次性 exec Job 出站连到环境。
- `access`（两态必填）：创建 / 更新时校验，`agent` 与空值 400。
- **单机版**（平台与环境同集群）下环境行里的 kubeconfig 指向的集群**恰好也是平台自身所在集群**，仍是**一行**、不新增对象（`DATA-MODEL.md` §9.3）。

**凭据 / 连接测试 / 版本矩阵端点**（通道归属见 `DATA-MODEL.md` §9.5）

| 端点 | 用途 | 通道 | 代码落点 |
| --- | --- | --- | --- |
| `POST /credentials` · `GET /credentials` · `GET /credentials/:id` · `PUT /credentials/:id` · `DELETE /credentials/:id` | 凭据托管：**AES-GCM 信封加密落库**（`internal/credentials/codec`，密钥 `CREDENTIAL_ENCRYPTION_KEY`），API 只回显 `xxxSet: bool`、永不返回明文；`10_credentials.sql` 幂等种子 | `kubeconfig` / `ssh` | `internal/credentials` |
| `POST /credentials/parse-kubeconfig` | 解析粘贴的 kubeconfig（请求体 `{"raw": "<kubeconfig 原文>"}`），回显 `server` / `caPresent` / `insecureSkipTLS` / `authMethod` / `currentContext` / `defaultNamespace` + `errors`（**拒绝 `exec:` 插件**、缺认证材料；结构化解析，hub 无 client-go） | `kubeconfig` | `internal/credentials/handler` `ParseKubeconfig` |
| `POST /environments/:id/test` | 连接测试（逐项 checklist，见 console §7.12.5）：配置完整性项结构校验，连通性项返回 `skip`（hub 自身无出站能力，可达性由 exec Job 执行时验证），结果持久化到 env | 全部 | `EnvironmentService.Test` / `TestReport` |
| `GET /package-versions` | **版本矩阵**：返回 `console` / `hub` 两个版本号（执行体版本由 hub chart `execImage` 独立指定）。读 `package-versions` ConfigMap 注入的 `PACKAGE_VERSION_{CONSOLE,HUB}` env；两值由**人工维护**在 `build/hub/versions.yaml`，遵循 SemVer 2.0.0；dev 无 CM 时回 `dev` | 全部 | `internal/packageversion` |

> ⚠️ **安全提示**：`kubeconfig` / `ssh` 通道下 **hub 持有"进入目标"的凭据**（加密落 hub DB）。风险**按条线性叠加**：凭据与条目**一一对应**、无共享万能凭据，单条失守不横向扩散到其他目标；但 hub DB 整体失守时全部直连目标同时暴露（`DATA-MODEL.md` §9.5 / §9.7）。

### 组件 / 配置 / 环境 / 制品 / 权限绑定
- `POST /components` · `GET /components/:id` · `PUT /components/:id` · `DELETE /components/:id`
- `GET /services/:id/components`（按 service 列组件，行形态为裸 `Component`；**无跨 service 的全局组件列表端点**——运行中心的组件下拉走 `GET /runs/facets`，归属名随 `GET /runs` 行返回）
- `GET /components/:id/env-configs/:envId` · `PUT /components/:id/env-configs/:envId`（环境级有效配置文档；旧 `configs/:key` + `environmentId` query 形态随迁移 0027 退役）
- `GET /components/:id/env-configs/:envId/versions` · `GET /components/:id/env-configs/:envId/versions/:version` · `GET /components/:id/env-configs/:envId/diff?from=&to=`
- `GET /components/:id/chart-values`（Helm values 文档）
- `GET /components/:id/environments`
- `GET /components/:id/pipelines`
- `GET /components/:id/artifacts`
- `POST /components/:id/role-bindings` · `GET /components/:id/role-bindings` · `DELETE /role-bindings/:id`
- `GET /components/:id/capabilities`（权限自报告：返回当前 subject 对该组件的有效 action 列表 `{actions: string[]}`；与权限中间件同一 `ResolveComponentActions` 合并逻辑（owner 旁路 + bindings），UI 降级与 403 永不背离；401/400 契约同 userinfo；component:component:read 门禁，路由在 main.go 挂 wrap 不进 swagger，**刻意不注册进 handler RegisterRoutes**）

### 环境（environment/handler/environment.go）
- `POST /environments` · `GET /environments/:id` · `PUT /environments/:id` · `DELETE /environments/:id`（经 `common.RegisterCRUD[models.Environment]` 注册；**无全局 `GET /environments` 列表端点**，列表走组件作用域）
- `GET /components/:id/environments`（按组件列环境）
- `POST /environments/:id/test`（见上方「凭据 / 直连 / 接入编排端点」表；旧 `POST /environments/:id/exec` 已删除，执行统一下沉为 dispatch 队列）

### 环境组（environmentgroup/handler/environment_group.go）
- `POST /environment-groups` · `GET /environment-groups/:id` · `PUT /environment-groups/:id` · `DELETE /environment-groups/:id`
- `GET /components/:id/environment-groups`（按组件列环境组；`GET /environment-groups` 虽注册但恒返回空列表——环境组始终经组件作用域访问）

### 流水线 / 阶段 / 任务
- `POST /pipelines` · `GET /pipelines`（列表）· `GET /pipelines/:id` · `PUT /pipelines/:id` · `DELETE /pipelines/:id`
- `GET /components/:id/pipelines`
- `POST /pipelines/:id/stages` · `GET /pipelines/:id/stages`
- `PUT /stages/:id` · `DELETE /stages/:id`
- `POST /stages/:stageId/tasks` · `GET /stages/:stageId/tasks`
- `PUT /tasks/:id`（**partial PUT 语义**：只覆盖 body 中**实际出现**的顶层键，未出现的键沿用库中现值——console 拖拽排序只发 `{displayOrder}`；`stageId` / `createdAt` 永不接受 body。hub `20f45dc`） · `DELETE /tasks/:id`

### 流水线定义版本（历史 / 对比 / 回滚，C-09）
- `GET /pipelines/:id/versions`（列表，新→旧；`?limit=` 默认 50、上限 200，**超限返回 400 而不是静默夹取**；列表**不含快照体**）
- `GET /pipelines/:id/versions/:version`（单版快照体）
- `GET /pipelines/:id/versions/:version/diff?against=<基准版号>`（以 `against` 为基准看 `:version` 改了什么；**方向性**：`:version` 更旧时 added/removed 互换。两者都必填。任务的 `type` 是用户意图、按字段原样对比：diff 里出现 `type` 变化即表示该任务的意图被改过，读作「同一位置换了另一种任务」而非「配置微调」）
- `POST /pipelines/:id/versions/:version/rollback`（把**结构**回填到该版，并**记为新的一版**）

**语义（与实现一致，勿按其它工具的心智模型推断）**
- 版本在**结构性保存**时自动留档：阶段 / 子任务的增删改都会触发快照；只改元信息（name/kind/description）不产生新版本。
- **唯一**的版本号推进点是该服务；body 与上一版**逐字相同**时**去重**（console 一次「保存」会发多条 no-op PUT，不去重会刷出一串空版本）。
- diff **按对象名**（阶段名 / 子任务名）对齐，不按行 id —— id 跨版本必然变化。
- **回滚是追加语义**：只重建阶段与子任务，**不改**流水线元信息（name 受组件内 partial unique index 约束，改名回滚会撞键）；**旧版本行永不删除或改写**。响应 `{pipelineId, restoredVersion, newVersion, stages, tasks}`（`stages` / `tasks` 为重建的条数）。

### 组件级角色（§7.3 / B-11 自定义角色）
- `GET /component-roles` · `GET /component-roles/:id`（**读**：挂裸 `api`，供 console 角色选择器；任何有组件级权限的用户都可见）
- `POST /component-roles` · `PUT /component-roles/:id` · `DELETE /component-roles/:id`（**写**：开启鉴权后要求**平台级** `iam:user:manage` —— 角色是权限来源，能改角色 = 能给自己加权限）

**语义**
- `orgId` 为空 = 内置角色（`component-viewer` / `-editor` / `-approver` / `-admin`，**不可改不可删**）；非空 = 组织自定义角色。
- 唯一性：自定义角色 **(org_id, name)** 在组织内唯一；内置角色 **name 全局唯一**。请求体里的 `id` / `isSystem` / `createdAt` 由服务端拥有，传入即被忽略（无法伪造内置角色）。
- `orgId` **不可通过 PUT 迁移**：挪组织会静默改变"它授权谁"。
- `actions` 必须是**非空**的字符串 JSON 数组（空数组 = 谁也不授权，属误配，直接 400）。
- 删除仍有绑定时 `409 + {reasons}`（带引用条数），拒绝而非留下指向不存在角色的孤儿绑定。

### 流水线请求体（创建 / 更新）

console 编排器「保存」时生成的标准请求体，统一映射：
- **新建**：`POST /pipelines`（body 不含 `id`）
- **更新**：`PUT /pipelines/:id`（body 同结构；`:id` 取 `GET /pipelines` 返回的流水线主键）

该 contract 由 `console/CONSOLE-UI-prototype.html` 的 `buildPipelineRequest()` 生成（JSON / YAML 可切换预览），字段名与 `internal/pipeline/models`（pipeline.go / stage.go / task_template.go）对齐。

**请求体字段**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `componentId` | string(uuid) | 所属组件 uuid（→ `components.id`；组件详情页查询作用域主键，见 console 重设计文档 uuid 改造） |
| `name` | string | 流水线名称（组件内唯一，→ `pipelines.name`） |
| `kind` | string | `build` \| `release` \| `custom`（驱动默认 DAG 模板，见 `DATA-MODEL.md`） |
| `concurrencyPolicy` | string | 同 pipeline 并发/排队策略（O-41，迁移 0023）：`allow`（默认，多 run 并发）\| `queue`（活跃 run 达上限 `RUN_CONCURRENCY_LIMIT`（默认 4）后新 run 落 `PendingQueue` 排队，前序终态后被唤醒）\| `forbid`（存在活跃 run 时新触发 `409` 拒绝）。空值归一为 `allow`，非法值 400 |
| `description` | string? | 描述；空则省略 |
| `stages[]` | array | 阶段列表，**按 `sequence` 顺序执行** |
| `stages[].name` | string | 阶段名（→ `pipeline_stages.name`） |
| `stages[].sequence` | int | 执行顺序，从 1 递增 |
| `stages[].executionMode` | string | `parallel` \| `serial`：阶段内子任务并行 / 串行（→ `pipeline_stages.execution_mode`，迁移 `0010`）。`serial` 时 `buildSpec` 为阶段内任务派生「同阶段紧邻前驱」依赖链（手写 `DependsOn` 完全优先）；`parallel` 不派生阶段内依赖 |
| `stages[].tasks[]` | array | 子任务，**按 `displayOrder` 排序** |
| `stages[].tasks[].type` | string | `Build` \| `Release` \| `Approval`（→ `pipeline_task_templates.type`，执行体按此分支）。**派生字段，产品层不暴露为「类型」**：有 `release_config`/`rollout_config` → `Release`（产品语言＝「发布任务」，即阶段任务在做什么），有 `approval_config` → `Approval`（产品语言＝「人工审核阶段」），否则 `Build`（产品语言＝「构建/运行任务」）。三者均为对阶段任务的描述，并非用户可选的类别；`type` 仅作请求体序列化产物进入 hub 供 runner 派发（用户拍板：UI 不出现 Build/Release/Approval 原词、改用产品语言描述；不引入模版目录） |
| `stages[].tasks[].name` | string | 子任务展示名（→ `pipeline_task_templates.name`） |
| `stages[].tasks[].displayOrder` | int | 阶段内顺序，从 1 递增 |
| `stages[].tasks[].image` | string? | Build 类型：镜像（如 `localhost:5000/toolchain/go:1.22`） |
| `stages[].tasks[].command` | string[]? | 命令，数组形式（如 `["go","test","./..."]`） |
| `stages[].tasks[].args` | string[]? | 参数，数组形式 |
| `stages[].tasks[].timeoutSeconds` | int? | 超时（秒） |

**示例（JSON）**
```json
{
  "componentId": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "name": "日常流水线",
  "kind": "build",
  "description": "编译、构建镜像与单元自测",
  "stages": [
    {
      "name": "构建",
      "sequence": 1,
      "executionMode": "parallel",
      "tasks": [
        {"type": "Build", "name": "compile & test", "displayOrder": 1, "image": "localhost:5000/toolchain/go:1.22", "command": ["go","test","./..."]},
        {"type": "Build", "name": "docker build", "displayOrder": 2, "image": "localhost:5000/toolchain/go:1.22", "command": ["docker","build","."]}
      ]
    },
    {
      "name": "测试",
      "sequence": 2,
      "executionMode": "serial",
      "tasks": [
        {"type": "Build", "name": "pytest -q", "displayOrder": 1, "image": "localhost:5000/toolchain/python:3.12", "command": ["pytest","-q"]}
      ]
    }
  ]
}
```

**与 hub 实际端点的对账（重要）**：现 hub `POST /pipelines`（见上）为**扁平创建**——对应 handler 仅取 `componentId / name / kind / description`，阶段 / 任务经 `POST /pipelines/:id/stages` → `POST /stages/:stageId/tasks` 级联写入（与 §2 端点清单一致）。因此 console 发出的完整 DAG body **当前不能直接被单个 `POST /pipelines` 消费**，需由 console 展开为「先 `POST /pipelines` 建壳 → 再逐个 `POST /pipelines/:id/stages` + `POST /stages/:stageId/tasks` 填充」，或待补「整 DAG 一次提交」端点（见 `console/CONSOLE-UI-DESIGN.md` 附 A · N-7 / NOTE.editor）。本文仅定义 **contract（请求体形状）**；落地形态以 `hub/internal/pipeline/handler/pipeline.go` 代码为准。

### 运行 / 审批 / 回滚
- `POST /pipelines/:id/runs`（触发）· `GET /pipelines/:id/runs`
  - **选环境触发（hub#117，D-15）**：触发体用 `environmentId`（单环境）或 `environmentIds`（多环境扇出，hub 每环境建一个 run）；不命名环境 → `400`（`targetId` / `targetIds` 已随 PR-2 删除）。环境路径的校验：环境不存在 → `404`；环境不属于流水线组件 → `400`；接入方式与流水线 `envType` 不一致（`kubeconfig↔kubernetes`，`ssh↔vm`）→ `400`。多环境扇出先全量校验再建 run，任一失败不留下半个扇出。
  - `POST /environments` 只提交环境字段（含 `access` / `accessConfig`），凭据经 `accessConfig.kubeCredRef` / `sshSecretRef` 引用；console 环境向导不再让用户选目标。
  - 触发体可选 `timeoutSeconds`（O-39 运行级超时，迁移 0021 落 `pipeline_runs.timeout_seconds`）：run 开始后超过该秒数仍非终态，hub 清扫作业（常开后台循环，固定 60s 周期）将其置 `Failed`（Message=`PipelineRunTimeout`）。0/缺省 = 用 hub 内置默认（`RUN_DEFAULT_TIMEOUT`，默认 1h）。
  - 并发守卫（O-41）：pipeline `concurrencyPolicy=forbid` 且存在活跃 run 时触发 `409 + {reasons}`；`queue` 超上限时触发成功但 run 落 `PendingQueue` 阶段（新增运行阶段），前序 run 终态后由清扫作业唤醒回 `Pending` 并释放 held dispatch job。`PendingQueue` 不占并发容量；排队 run 可直接 `POST /runs/:id/cancel`（hub 侧本地终态 + 退役 held job，无需 runner 在线）。
- `GET /runs` · `GET /runs/:id` · `GET /runs/:id/tasks` · `GET /runs/:id/progress` · `GET /runs/:id/stage-progress` · `GET /runs/:id/log` · `GET /runs/:id/tasks/:name/log` · `GET /runs/:id/tasks/:name/attempts`
  - `GET /runs/:id/tasks/:name/attempts`（**任务执行历史代际**）：返回该任务重跑前被归档的旧代快照数组（`{attempts:[{id,taskRunId,uid,phase,exitCode,retryCount,startTime,completionTime,message,operator,createdAt}]}`，按 `created_at asc`）。**只含历史代**；当前代仍在 `GET /runs/:id/tasks` 的 TaskRun 行里（当前态 / 历史分离）。`uid` 是 TaskRun CR 的 Kubernetes UID，作为代际身份；编号「第 N 次」由数组顺序派生，不作为权威字段存储。老 hub 无此路由时 console 静默降级为空列表。
  - `GET /runs` 支持过滤：`phase`（精确匹配）、`componentId`、`createdAfter`（RFC3339，**新增**，#15 运行时间窗；非法格式 → 400）、`triggeredBy`、`assignee=me`（只接受 `me`，其他值 → 400）。**行形态 = `PipelineRun` + 服务端 JOIN 的归属名** `{pipelineName, componentId, componentName, componentKey, serviceId, serviceName, orgName}`——console 运行中心直接用行内字段渲染，不再另拉全局索引；归属链任一环已软删时名字为空串、id 为零 UUID，调用方渲染占位。可见域由 `ResolveOrgScope` 决定（平台管理员全量 / 普通用户按所属 org）。
  - `GET /runs/facets`（**运行中心「组件」下拉**）：接受与 `GET /runs` 相同的过滤参数（`componentId` 被忽略），返回去重的 `{items:[{componentId, componentName, serviceId, serviceName, orgId, orgName}], total}`。与列表同一可见域、同一过滤器——下拉里只出现当前筛选条件下有运行记录的组件，不会选到空页。
- `POST /runs/:id/redispatch` · `POST /runs/:id/tasks/:name/rollout`
- `POST /runs/:id/cancel`（**取消运行**：Runner 把 PipelineRun 置 `Cancelled` 并清掉在途 TaskRun；仅 `Pending`/`Running`/`WaitingApproval` 可取消，终态 → `409` + `{reasons}` `ERR.09409001`）
- `POST /runs/:id/tasks/:name/rerun`（**单任务重跑**：只重跑该任务及其下游，不重投整个 run。**会把 `Failed`/`Succeeded` 的运行拉回 `Running`** —— 否则 reconciler 对终态短路，重跑静默无效；`Cancelled` 的运行不会复活）
  - **代际与 token**：hub 受理时 CAS 翻转 run phase、best-effort 铸造**新的 per-run token** 放入 resume 段 payload，并把目标 TaskRun 行归档 + 置 `awaiting_generation`（供 `exec-callback` 挡掉携带旧 token 的尾帧）。铸造失败时拒绝受理，不产生半更新状态。
- `POST /runs/:id/redispatch`（**整 run 重投**：复用同名 PipelineRun CR 幂等，不产生新 TaskRun 代际）与单任务 rerun 是两个颗粒度。redispatch 复制上次 apply payload 时同样**重新铸造 per-run token**，避免长 run 重投撞上首代 token 的 `exp`。
- `POST /pipelines/:id/runs/:runId/tasks/:taskName/decision`（审批）

### 通知中心（新增，#7）
- `GET /notifications`（登录态；`internal/notification`）：聚合待审批运行为通知流（`pipeline_approvals.status='Pending'`，oldest first，上限 100、默认 50）。响应经 `common.OK` 统一封装为两层 envelope：`{ data: { data: [ { id, type:"approval", title, body, link, createdAt } ], total, unreadCount } }`——外层 `data` 是 `Envelope`，内层 `data` 才是通知数组，`unreadCount` 在内层由服务端时钟计算。console 侧 `notificationApi.list()` 取 `r.data.data`，与 `subscriptionApi` 的解包层级一致（少解一层会把对象当数组调用 `filter` → MainLayout 的 `unread` computed 崩溃 → 白屏）。`link` 是 SPA 内路由（`/pipelines/:pid/runs/:runId`）。后续新增通知来源（如集群离线告警）只扩 `notification.Service.List`，前端契约不变。

**触发期策略校验（B-11，均在 `buildSpec` 之后、创建 Run 之前）**
- **生产强审批**：目标是生产环境时要求该流水线含审批门；不满足 → `409 + {reasons}`（`ERR.08409005`）。**fail-closed** —— 目标环境类型解析不出来时**拒绝触发**，而不是放行（放行等于静默绕过审批）。console `TriggerRunDialog` 把该结构化拒绝**原样渲染**在对话框内，不只弹一句 toast。
- **审批超时**：等待审批超过该任务审批配置的时限后自动判超时；作业 `APPROVAL_TIMEOUT_INTERVAL`（默认 `60s`）扫描。**hub 本地判负**：审批决定写 `Cancelled`，并由 hub 本地 `advance()` 推进（控制指令不入队）。运维主体记为 `system:approval-timeout`。

### 跨资源搜索
- `GET /search?q=&type=&limit=`（console 服务树页内搜索的数据源；顶栏 ⌘K 浮层已随 D-13 移除）
  - `q`：关键词，**与 `name` 和 `key` 做 `ILIKE` 匹配**（大小写不敏感；`%` / `_` / `\` 会被转义，不会当成通配符）。`q` 为空返回 `[]` —— **不做全表扫描**（"打开浮层即可浏览"是客户端行为）。
  - `type`：逗号分隔，取值 `service` / `component` / `pipeline`；缺省或为空 = 三类全搜。未知取值**返回 400**（`ERR.01400002`），不静默忽略。
  - `limit`：**每类各取**条数，默认 20、上限 50（超过返回 400，`ERR.01400003`）。故响应最多 `len(type) × limit` 条。
  - 响应：`{ data: [ { type, id, name, path, keyword? } ] }`。`path` 是**展示用**的所属层级（`组织` / `组织 / 服务` / `组织 / 服务 / 组件`），用于区分同名资源（console `CONSOLE-UI-DESIGN.md` §4.1 的硬要求）。`keyword` 是参与匹配但不展示的别名（service.key / component.key）。
  - 排序：每类内 `精确命中 > 名称前缀 > 名称包含`，同档按名称升序（`utils/search.ts` 的客户端分档打分与此同源）。
  - 软删资源不出现（`orgs` / `services` / `components` / `pipelines` 逐表过滤 `deleted_at IS NULL`；`service_groups` 无 `deleted_at` 列，仅作 JOIN 桥——搜索路径 `服务群 / 服务` 由 `services JOIN service_groups AS sg` 生成）。
  - **不做权限过滤**（刻意）：只回导航信息（类型 / 名称 / 路径 / id），资源访问仍由各详情端点把关。收窄需等账号权限模型的 D1–D6 拍板（见 `console/CONSOLE-UI-DESIGN.md` 附 I.5）。
  - 实现：`internal/search`（models / repository / service / handler）；查询形状由 DB-free 回归测试钉住（`internal/search/repository/search_dryrun_test.go`）。

### 发布
- `POST /releases` · `GET /releases`（列表）· `GET /releases/:id` · `PUT /releases/:id` · `DELETE /releases/:id`
- `GET /releases` 过滤（**新增**，#14）：`pipelineRunId`（原有）+ `scope=global`（仅取值，其他 → 400）+ `state`（发布视图语义键：`running`→Progressing / `paused`→Paused / `succeeded`→Healthy；非法键 → 400）。`state` 与 Rollout 任务级 Phase 的映射收敛在 `internal/run/service/release.go` 的 `mapReleaseState`。列表按组织可见域过滤（经 task_runs → pipeline_runs.org_id 关联；OrgScopeAll 不过滤，普通用户仅见可见 org，SSE 快照流同口径）。可见域由 `ResolveOrgScope` 中间件注入 ctx——`GET /releases` 与 `GET /releases/snapshot/stream` 都经 `ReleaseHandler.RegisterListRoute` 挂在 `scoped` 组、前置该中间件（hub `5fbf64f`）；handler 读不到 scope 会 fail-closed 返回空集，不得改回裸挂载。

### 制品
- `GET /components/:id/artifacts` · `GET /artifacts/:id` · `GET /artifacts/:id/download` · `POST /artifacts/upload-url` · `POST /artifacts/storage-url` · `DELETE /artifacts/:id`
- `POST /artifacts/storage-url`（G-6）：按 storage key 签发 GET URL（**不要求登记过制品行**），exec Job 的 consume init 容器用它跨流水线任务搬运产物。用 POST 而非 GET 是为避免与 `/artifacts/:id` 在 gin 路由树上冲突。
- **upload-url / storage-url 签发契约**：两端点请求体均为 `{"key": "...", "runId": "<uuid>"}`（`runId` = hub `pipeline_runs` 行 ID；exec consume 脚本在 `SDP_RUN_ID` 存在时同批携带）。鉴权（fail-closed）：per-run token（`SDP_RUN_TOKEN`）随 `Authorization: Bearer` 携带，hub 校验 token 与 `runId` 匹配；无 token 或不匹配即 401/403。
- 旧版 HMAC 签名路由（绕过 `/api/v1` 鉴权，浏览器凭签名直下）仅为 exec consume 通道保留，console 制品下载不使用。
- **下载（跟随响应）**：`GET /artifacts/:id/download` 鉴权后直接跟随响应——对象存储后端 `302` 到短时效预签名 URL（大文件流量不经 hub），文件系统后端由 hub 流式回传二进制（`Content-Disposition: attachment` + `ETag`）。console 以 XHR blob 接收后本地导出（对象存储凭据只出现在 XHR 请求内），失败 toast。
- **孤儿对象对账（B-16 对账，周期性、仅报告）**：非 HTTP 端点，是 hub 内后台作业。`ARTIFACT_RECONCILE_INTERVAL`（默认 `0` = **关闭**）> 0 时按该间隔扫描，比对 DB 的 `storage_key` 与对象存储的实际对象，报告"有行无对象 / 有对象无行"。**只报告，绝不删除**（孤儿可能来自进行中的上传）。`ARTIFACT_RECONCILE_PREFIX` 可限定扫描前缀。**驱动未实现 `Enumerator` 接口时不报"干净"，而是告警"未启用对账"** —— 避免把"查不了"读成"没问题"。
- **保留期 GC（B-16 收口，`expires_at` 生效）**：非 HTTP 端点，hub 内后台作业（`artifact/service/gc.go`）。`ARTIFACT_GC_INTERVAL`（默认 `0` = **关闭**）> 0 时按该间隔执行一轮；每轮取 `expires_at IS NOT NULL AND expires_at < now()` 的制品（**最久远优先**），条数由 `ARTIFACT_GC_BATCH` 封顶（默认 `100`）。删除顺序 = **先对象、后元数据行**：对象删成功 ⇒ 删行；对象删失败 ⇒ 行**保留**并标记 `cleanup_state='pending_deletion'`，**下一轮自动重试**（行不删所以重试得到机会；两个驱动的 `Delete` 对不存在的键都幂等）。行删除失败单独计数，不改报成功。
  - **与上一条对账的区别（刻意不同解）**：对账的输入（DB 行集合 vs 对象集合的差集）**有合法歧义** —— 归档任务刚上传完、行还没落库的瞬间"有对象无行"完全正常，故只报告；GC 的输入是运维自己写下的 `expires_at` 声明，**没有歧义**，故允许真删。**危险的是推断，不是执行**。
  - **列表语义**：`cleanup_state='pending_deletion'` 的行**不出现在** `GET /components/:id/artifacts`（逻辑已删，不提供下载）；但它们**仍然参与**对账（对象还在，排除它们会把真实对象误报成"孤儿"）。`GET /artifacts/:id` 仍可读到该行（含 `cleanupState` 字段）。

### 平台设置（对象存储切换）
- `GET /platform/settings/object-storage` · `PUT /platform/settings/object-storage` · `POST /platform/settings/object-storage/test`
- 三条端点挂平台管理组（`iam:user:manage`）。GET 返回连接元数据 + `credentialsSet` / `revision`；凭据永不回显，未保存过管理员配置时返回空数据（沿用 chart bootstrap 配置）。
- PUT body：`profile` / `driver`（固定 `s3`）/ `endpoint` / `bucket` / `region` / `secure` / `autoCreateBucket` / `accessKey` / `secretKey` / `sessionToken`。凭据字段留空表示沿用已存值；先校验连接（必要时建桶），成功后才落库并立即切换本副本。AK/SK 以 AES-GCM 密文存 `platform_settings`，密钥来自 hub 进程环境变量 `ARTIFACT_STORE_ENC_KEY`。
- POST `/test` 只做连通性校验（HEAD bucket，只读），不落库、不切换。
- 多副本下其他 hub 实例每 30 秒比较配置 `revision` 并收敛到新客户端。行为规格与边界见 `shared/features/object-storage-switch.md`。

### 权限（主体 / 角色 / 组件角色 / 绑定）
- `GET /roles` · `GET /component-roles` · `GET /component-roles/:id`
- ⚠️ **hub 自身不存用户表**（D3）：绑定主体一律以 Keycloak `sub` / 组路径出现（§5.3）。主体目录来自下面的**目录代理**端点（N-34）；目录代理不可用时（KC 未配置 / 无 `iam:user:manage`）控制台授权表单退化为「**下拉已绑定主体 + 手输 `sub`**」。`GET /roles` 保留但**不可用于新建绑定**（无 `role_id` 列）。
- **组件级自定义角色**：`POST /component-roles` · `PUT /component-roles/:id` · `DELETE /component-roles/:id`。**读**挂裸 `api`（console 角色选择器要用）；**写**与平台级角色同组，开启鉴权后要求平台级 `iam:user:manage`（角色是权限来源，能改角色 = 能给自己加权限）。`orgId` 为空 = 内置（不可改不可删）、非空 = 组织自定义；唯一性 `(org_id, name)`（内置角色名全局唯一）；`orgId` 不可通过 PUT 迁移；`actions` 必须非空；仍被绑定引用时删 `409 + {reasons}`。详见 §2「组件级角色」。
- `POST/GET/DELETE /components/:id/role-bindings`（见上）
- **平台级**：`GET/POST /platform-roles` · `GET/PUT/DELETE /platform-roles/:id` · `GET/POST /platform-role-bindings` · `DELETE /platform-role-bindings/:id`（`GET` 支持 `?orgId=` / `?subjectType=` / `?subjectId=`，且**一并返回已过期的绑定**以便清理）。内置角色（`isSystem`）不可改不可删；角色仍被绑定引用时删除返回 `409 + {reasons}`；主体按 §5.3 校验（`user` = token `sub`；`group` = claim **逐字**、带前导斜杠；`/org:` 为保留前缀，不得作绑定主体）。
- ✅ **用户/组目录代理**（N-34，D3 重估后的管理面）：`GET/POST /keycloak/users` · `PUT /keycloak/users/:id`（启停 / 邮箱）· `PUT /keycloak/users/:id/password`（重置；body 省略 = 生成 16 位临时口令，**响应返回一次**，临时凭证 + `requiredActions=[UPDATE_PASSWORD]` 首登强制改密）· `GET/POST /keycloak/groups` · `GET /keycloak/groups/:id` · `GET/PUT/DELETE /keycloak/groups/:id/members(/:userId)`。经 `internal/keycloak` Admin 客户端代理（SA 凭据集：`manage-users` / `query-groups` / `query-users` / `view-users`）；挂平台组（`iam:user:manage`）；`/org:*` 组对代理只读（建组 `403`、成员变更 `403`，由 handler 强制）；KC 未配置时不挂载。**过期绑定清理无专用端点**（N-35 消解）：`BindingReaper` 定期回收 + 上述绑定 `DELETE` 逐条清理（删除不筛过期）。
- ✅ **权限模型四表 / 审计 / 申请流**（第八批，`ACCOUNT-PERMISSION-MODEL.md` §3 / §5.1③ / §6 / §7.2）：
  - `GET/PUT/DELETE /resource-ownership`（`?resourceType=&resourceId=`）—— 资源归属**权威源**（§3）；`PUT` 体 `{resourceType, resourceId, ownerOrg, allowedOrgs[]}`。
  - `GET/PUT /role-api-mappings`（`?roleKind=platform|component&roleId=`）· `DELETE /role-api-mappings/:id` —— 「角色 → 接口」映射的**可审阅注册表**（§5.1③）；`PUT` 体 `{roleKind, roleId, actions[]}`（整体替换），启动时 `SyncFromRoles` 与角色定义对账。
  - `POST/GET /permission-requests`（`?status=`）· `POST /permission-requests/:id/approve` · `POST /permission-requests/:id/reject` —— 权限申请审批流（§7.2）；**通过时写绑定并带 `expires_at`**。
  - `GET /userinfo` —— 当前主体的 `subject` / `username` / `groups` / `orgs`（`/org:` 载体解析）/ `roles`（§8 #3）。**仅 UX 用，非安全边界**。
  - **守卫（§11 步骤 4）**：以上平台级路由在**开启鉴权后**统一要求平台级 `iam:user:manage`（种子 `/admin` 组 → `admin` 角色即含该动作）；鉴权关闭（dev）时仍裸挂。
  - **审计**：所有 `POST/PUT/PATCH/DELETE` 由 `middleware/audit.go` 统一写 `audit_log`（§6），业务代码零手写。

### 执行回调（exec-callback）
- `POST /api/v1/runs/:id/exec-callback`：exec Job 容器回灌（status / log_chunk / segment_done），per-run token 鉴权。

### /api/v1 之外的非业务端点（main.go，补录）
- `GET /healthz` / `GET /readyz`（**始终挂载**，`cmd/hub/main.go` 的 `r.GET(…)`，实现 `internal/health`）：Kubernetes 探针端点，均免鉴权、不进 swagger（与 `/metrics` 同一立场）。`/healthz`=存活（纯进程，不碰 DB——外部依赖故障不得触发重启风暴）；`/readyz`=就绪（DB ping，不可达返 503，经 probe 把副本从网关后端池摘除）。业务端点均挂权限中间件，不能作探针目标。hub chart 据此声明 startup/readiness/liveness 三探针（`build/hub/…/templates/deployment-hub.yaml`）。
- `GET /metrics`（**始终挂载**，`cmd/hub/main.go` 的 `r.GET("/metrics", …)`）：B-09 hub 侧指标面，经 `metrics.GinMiddleware()` 采集每请求计数与延迟，`metrics.GinHandler()` 暴露。
- `ANY /debug/pprof/*any`（**默认关闭**，`cfg.PprofEnabled` 开启时挂载，`cmd/hub/main.go` 的 `r.Any("/debug/pprof/*any", …)`）：转接 `http.DefaultServeMux` 上的 pprof 处理器。
- `GET /swagger/*any`（**默认关闭**，`cfg.SwaggerEnabled` 开启时挂载，`cmd/hub/main.go` 的 `r.GET("/swagger/*any", …)`）：Swagger UI（`/swagger/index.html`），建议仅在 dev/staging 开启。
- 本地制品存储驱动另有根引擎 HMAC 签名路由（见「制品」小节），同样不在 `/api/v1` 组下。

---

## 3. old → new 映射

| old（gin / beego） | new hub | 说明 |
| --- | --- | --- |
| `/api/servicetree`(CRUD) | `POST/GET/PUT/DELETE /service-groups` + `GET /service-groups/:id/services` + `POST/GET/PUT/DELETE /services` | 服务树由"独立树资源"变为"服务群（根，经 `org_id` 归属组织）→ 服务 → 组件"三层，换组织走 `PUT /service-groups/:id` 的 `orgId`；`/orgs/:id/service-tree` 与 `/service-trees/*` 已删除；节点删除见 §4 |
| `/api/component`(CRUD) | `POST/GET/PUT/DELETE /components` + `GET /services/:id/components` | 组件恒属于 service |
| `/api/component/:id/pipelines` | `GET /components/:id/pipelines` | 保留（路径改复数） |
| `/api/component/:id/environments` | `GET /components/:id/environments` + `POST/GET/PUT/DELETE /environments`（CRUD）+ `POST /environments/:id/test` / `exec` | 保留；环境除组件作用域查询外另有顶层 `/environments` 端点（旧 `/api/environment` 的 CRUD 对应物） |
| `/api/component/:id/products` | —（删除） | 产品分组在现模型无对应，见 §5 |
| `/api/component/:id/changes` | —（删除） | 变更日志由 runs/releases 历史覆盖，见 §5 |
| `/api/component/:id/parameters`(env 作用域) | `GET/PUT /components/:id/env-configs/:envId` | 环境作用域一等子资源保留；形态从逐 key 改为整份配置文档 + 版本/diff |
| `/api/pipeline`(CRUD) + `/:id/jobs` | `POST/GET/PUT/DELETE /pipelines` + `POST/GET /pipelines/:id/runs` | jobs→runs，且 runs 升级为完整执行态子系统 |
| `/api/environment`(CRUD) | `POST/GET/PUT/DELETE /environments` + `GET /components/:id/environments` | 环境经 `common.RegisterCRUD` 有顶层端点（组件作用域列表另保留）；另含 `test` 动作端点（`exec` 已删除） |
| `/api/product` `/api/change`(CRUD) | — | 删除，见 §5 |
| `/api/auth/*`(login/register/sms/wechat/qq) | Keycloak OIDC（外部 IdP） | 自建认证下沉到 IdP；hub **不存用户表**（D3）⇒ 无用户目录端点，主体按 `sub` 标识 |
| — | `orgs` / `targets` / `stages` / `tasks` / `runs` / `releases` / `artifacts` / `role-bindings` | 现 hub 新增能力（多租户 / 接入 / 编排 / 执行 / 发布 / 制品 / RBAC） |

---

## 4. 删除端点契约（与 `DELETE-CONTRACT.md` 对齐）

- **服务树节点删除**：现 hub **无 `DELETE /api/servicetree/:id`**（该路由不存在）。树节点 ∈ {ServiceGroup, Service, Component}：`DELETE /service-groups/:id`（根，**不级联**——下仍有服务则 `409 + {reasons}`，reasons 列出最多 5 个服务名，须先删除或迁移）、`DELETE /services/:id`（service 节点，级联其 components）、`DELETE /components/:id`（叶子）。级联校验 + `409 + {reasons}` 模式不变（详见 `shared/DELETE-CONTRACT.md`）。
- **流水线删除**：`DELETE /pipelines/:id`（✅ 级联校验**已落地**，核对 `pipeline/service/pipeline.go`：删除前 `CountActiveByPipeline` 统计活跃 run（`Pending`/`Running`/`WaitingApproval`），存在则 `409 + {reasons}`；**历史终态 run（Succeeded/Failed/Cancelled）不阻止删除**。同契约）。

---

## 5. 被删除 / 下沉的资源与合理性（详见 §7 钢人论证）

- **product / change**：first-class 资源在现 hub 被移除；change 由 runs/releases 历史取代，product 分组暂无对应。若 console 需要产品级 / 变更历史视图，这是当前缺口（须决策是否补回）。
- **parameters → env-configs**：环境作用域一等子资源语义保留（`:envId` 路径参数）；形态从逐 key 键值改为整份配置文档 + 版本 / diff。中途曾降级为 `configs/:key + environmentId` query，已随迁移 0027 收口。
- **auth 自建 → Keycloak**：登录 / 注册 / 短信 / 微信 / QQ 登录全部下沉到 IdP；hub 只做 OIDC 校验 + 内部 RBAC。

---

## 6. 已知缺口（backlog，非文档错误）

- `POST /environments/:id/test`：连通性项返回 `skip`，真实可达性只在 exec Job 执行时验证。
- SSH 通道执行的逐条命令无独立审计表（`task_runs` 状态回流可依）。

---

## 7. 设计合理性：双向钢人论证（old vs hub）

**命题**：现 hub 的资源导向、复数名词、父作用域子路由的 REST 设计，相比 old 的扁平 `/api/<资源>` 或 gin 的 `/api/v1/service/<资源>` 分组，是否更合理？

### 正方（现 hub 更合理）
1. **与导航层级同构**：console 懒加载链 `service group → service → component` 精确对应 `GET /service-groups` → `/service-groups/:id/services`（或 `/services?serviceGroupId=`）→ `/components`，父作用域子路由（`/components/:id/environments`、`/components/:id/pipelines`）让"组件页管理其全部资源"成为 API 事实（`DATA-MODEL.md` §3 不变式）。old 把 component/pipeline/env 挂在 `/api/component/:id/...` 与 `/api/pipeline` 两个平行平面，组件页聚合需跨多个根资源拼装。
2. **复数资源 + 统一 CRUD 形状**：hub 用 `common.RegisterCRUD[T](rg, "/x", svc)` 统一生成 `POST/GET/:id/PUT/:id/DELETE/:id`（如 `services` / `targets` / `environments`；`orgs` 因 DELETE 需单独挂平台守卫组而显式注册），新增资源成本极低、契约一致；old beego 每个资源手写 `beego.Router` 四行，gin 版虽分组仍逐路由手写，易漂移。
3. **能力是严格超集**：orgs（多租户）、targets（接入目标生命周期）、stages/tasks（编排 DAG）、runs（快照式执行态）、releases（发布）、artifacts（制品存储）、role-bindings（RBAC）全是 old 没有；pipeline `jobs` 升级为完整 runs 子系统（下发 / 状态回流 / 重派 / 审批 / 回滚），覆盖"构建 → 测试 → 发布到多环境"的北极星目标（`README.md` §5.1）。
4. **鉴权内聚**：权限判定落在 hub 路由 / 中间件（`RequirePermission` + §7 两层 RBAC），组件级 action 与资源 URL 直接对应（`POST /components/:id/pipelines` → `pipeline:pipeline:create@component_id`）；old 把登录 / 注册 / 短信 / 微信 / QQ 散在 `/api/auth/*`，授权与资源割裂。

### 反方（old 有可取之处 / 现 hub 的代价）
1. **product / change 被砍是能力回退**：old 把"产品"和"变更日志"作为一等实体，现 hub 完全移除——若 console 需要"某产品下所有组件 / 某组件的历史变更"视图，现模型无原生支撑，要靠 runs/releases 历史反推，查询成本高。
2. **自建 auth 下沉到 Keycloak 牺牲自包含**：old 一套 `/api/auth/*` 即可自注册 / 登录 / 短信 / 第三方，现 hub 强依赖外部 IdP 才能跑通登录；离线 / 内网无 IdP 时需额外部署 Keycloak，部署面变大（dev 模式靠免认证绕过，生产必须具备）。
3. **服务树从"单树资源"拆成 服务群 → 服务 → 组件 三层**（组织只做隔离边界，不是树根），删除 / 移动节点的级联语义变复杂（见 §4）；old 一个 `DELETE /api/servicetree/:id` 递归清整棵子树，现 hub 删服务群**不级联**（下有服务即 `409`），须先删服务 / 组件——409 级联校验与同事务 guard 复检已落地（见下方钢人结论修正），剩余代价是语义复杂度高于单端点递归删除，而非能力缺失。
4. **参数（parameters）一度从 env 作用域的一等子资源降级为 key + `environmentId` query 的 configs**（旧 `/api/component/:id/parameters/:environment_id` 直读某环境的语义一度丢失）；该降级已在后续版本回退为 `env-configs/:envId` 一等子资源，此条仅作历史记录。

### 钢人结论
- **方向正确**：现 hub 的资源导向 + 父作用域 + 复数统一 CRUD，是支撑"多租户 + 组件为锚 + 运行 / 发布编排"目标的更优形态，且与 console 导航、RBAC action 一一对应；old 的扁平 / 分组 URL 与散落 auth 不适合该目标。
- **两类真实代价须记录而非忽视**：
  - **能力回退（需决策）**：product / change 是否需要在现模型补回（产品分组、变更历史视图）——若 console 路线图需要，应在 hub 加 `products` 或在 component 加 `changelog` 视图；当前当作"有意精简"，但须在 console 文档显式说明不再提供产品 / 变更一级入口，避免旧前端 / 用户预期落空。
  - 已补齐的缺口：service / component 级联 409 校验（`DELETE-CONTRACT.md` §6.6）、`platform_roles` 端点（本文件「权限」小节 / `STORY-BACKLOG.md` C-10）。
