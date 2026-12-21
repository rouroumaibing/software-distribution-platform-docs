# software-distribution-platform-docs

软件发布平台 · **统一设计文档库**（设计文档的单一真相源）

## 1. 本仓库与代码仓库的关系

平台由多个**相互独立的 git 仓库**组成，各自只管自己的**代码**；设计文档统一收口到本仓库。

| 仓库                                        | 仓库地址（代码库级别）                                                               | 角色                                               | 设计文档现归属       |
| ----------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------ | ------------- |
| `software-distribution-platform-console`  | <https://github.com/rouroumaibing/software-distribution-platform-console> | 前端控制台（Vue3 + Pinia + Vue Router + OIDC/Keycloak） | 本库 `console/` |
| `software-distribution-platform-hub`      | <https://github.com/rouroumaibing/software-distribution-platform-hub>     | 控制面 / 领域模型 / 数据模型 / API（Go）                      | 本库 `hub/`     |
| `software-distribution-platform-runner`（**已 Archive**） | <https://github.com/rouroumaibing/software-distribution-platform-runner> | 原执行器仓；exec 闭包已迁入 hub `internal/runner/exec/`，不再独立维护 |
| `software-distribution-platform-pytest` | <https://github.com/rouroumaibing/software-distribution-platform-pytest> | 部署用例 + E2E 测试（pytest；云上部署入口、`node_pool.yaml` 环境真源） | 部署与运维文档在本库 `shared/`（[BUILD-TOOLCHAIN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/BUILD-TOOLCHAIN.md) / [CERTIFICATES.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CERTIFICATES.md) / [NETWORKING-GATEWAY.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/NETWORKING-GATEWAY.md)） |
| `software-distribution-platform-docs`（本库） | <https://github.com/rouroumaibing/software-distribution-platform-docs>    | 设计文档单一真相源                                        | ——            |
| `software-distribution-platform-example`   | <https://github.com/rouroumaibing/software-distribution-platform-example> | 案例库（示例软件构建与部署样例；可经平台发布，也可直接 k8s 部署）          | 独立仓库，本库不纳入    |

- **本库只放设计文档**，不放代码。
- hub 仓库 `swagger/` 下的 `docs.go` / `swagger.json` / `swagger.yaml` 是 swaggo **自动生成的 API 文档，非设计文档**，仍留在 hub 仓库，不纳入本库（`make swagger-sync` 生成）。
- 设计文档的修改只在本库进行；各代码仓库的 `docs/design/` 仅保留指针指回本仓库、不再承载内容（单一真相源原则，防止双源漂移）。

## 2. 代码库级别关联（Directory ↔ Repository）

跨文档引用一律使用各仓库的 GitHub 链接（blob 路径），**不使用相对路径（`../`）或绝对文件路径**。

| 本库目录             | 对应代码仓库                                                                    | 说明           |
| ---------------- | ------------------------------------------------------------------------- | ------------ |
| `console/`       | <https://github.com/rouroumaibing/software-distribution-platform-console> | 前端代码仓库       |
| `hub/`           | <https://github.com/rouroumaibing/software-distribution-platform-hub>     | 控制面代码仓库      |
| （本库根 / `plans/`） | <https://github.com/rouroumaibing/software-distribution-platform-docs>    | 统一设计文档仓库（本库） |

常用文档的 GitHub 链接：

- console 设计文档：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md>
- hub 数据模型：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md>
- hub 内置执行架构：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/exec-architecture.md>
- hub Backlog：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-BACKLOG.md>
- hub 下发队列 ADR：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-dispatch-durable-queue.md>
- 平台状态权威：未落地 = <https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md>；已落地 = <https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/DONE.md>

## 3. 目录结构

> 本节只列各域入口与全仓入口；具体文件清单以各域 `index.md` / `shared/README.md` 为准，状态以 `plans/PLANS.md`（未落地）/ `plans/DONE.md`（已落地）为准。

```
software-distribution-platform-docs/
├── README.md                      # 本索引 + 文档体系规则（§6）
├── AGENTS.md                      # 本仓 AI 协作约定（三方一致 / 契约 gate / pin 纪律）
├── TERMINOLOGY.md                 # 术语规范（全仓唯一入口）
├── ID-INDEX.md                    # 编号 → 权威文件映射（全仓唯一入口）
├── console/
│   ├── index.md                   # console 域入口索引
│   ├── CONSOLE-UI-DESIGN.md       # 前端设计索引 stub（§0 边界 + §0.4 章节→文件映射）
│   ├── CONSOLE-UI-prototype.html  # 可交互原型（含 @sdp-contract 生成块）
│   └── features/                  # 前端设计规格（ui-01 ~ ui-12，章节号与原 CONSOLE-UI-DESIGN 一致）
├── hub/
│   ├── index.md                   # hub 域入口索引
│   ├── features/                  # hub 既成设计事实（exec-architecture / coordination-design）
│   ├── STORY-BACKLOG.md           # B-/C- 编号定义
│   ├── STORY-TEMPLATE.md
│   └── user-stories.md
├── shared/
│   ├── README.md                  # 跨组件文档目录（住户清单权威）
│   ├── features/                  # 跨组件 feature 规格
│   ├── governance/                # redlines 同构键权威源 + 同步脚本 + gate 回流记录
│   └── pins/                      # 跨仓 CI 检出点（console.pin / hub.pin）
└── plans/
    ├── PLANS.md                   # 未落地状态权威（#N / O-N 编号登记）+ 刻意不做
    ├── DONE.md                    # 已落地清单（域级，含证据落点）
    ├── CLOUD-GATE-CHECKLIST.md    # 云上验收 gate 待确认清单（执行编排）
    ├── console-ui-verification-testcases.md
    └── PERF-REASSESS-2026-12-18.md
```

## 4. 文档索引

全仓入口与各域入口页；shared 住户清单以 [`shared/README.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/README.md) 为唯一权威，本表不重复维护。

| 入口 | 内容 |
| --- | --- |
| [TERMINOLOGY.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/TERMINOLOGY.md) | **术语规范**：Environment 四义 / target 映射 / Service·component·组件 / Release·Deploy·Rollout·Canary / pipeline run·task·job |
| [ID-INDEX.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/ID-INDEX.md) | **编号 → 权威文件映射**：B-/C-/N-/G-/O-/§ 编号族与高频单号落点 |
| [console/index.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/index.md) | **console 域入口索引**（事实源 stub / features / plans / 跨域引用） |
| [console/CONSOLE-UI-DESIGN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md) | **前端设计索引 stub**：§0 文档边界与章节约定 + §0.4 章节→文件映射 |
| [console/CONSOLE-UI-prototype.html](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-prototype.html) | 可交互原型（`@sdp-contract` 生成块由 console 仓 `pnpm contract:sync` 写入） |
| [hub/index.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/index.md) | **hub 域入口索引**（自有 Story + 消费的 shared 住户清单 + 按需建立 features/plans 的约定） |
| [shared/README.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/README.md) | **跨组件文档目录**（住户清单权威 + 维护纪律 + 不入住说明） |
| [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) | **未落地状态权威**（唯一）：未完成清单 + 刻意不做 |
| [plans/DONE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/DONE.md) | **已落地状态权威**（唯一）：域级清单 + 证据落点 |
| [plans/CLOUD-GATE-CHECKLIST.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/CLOUD-GATE-CHECKLIST.md) | 云上验收 gate 待确认清单（执行编排） |
| [plans/console-ui-verification-testcases.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/console-ui-verification-testcases.md) | UI 验证测试用例计划（行为交互 / 五态异常 / 视觉基线 / 业务链路） |
| [plans/PERF-REASSESS-2026-12-18.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PERF-REASSESS-2026-12-18.md) | 全链路提速重新评估（[hub#39](https://github.com/rouroumaibing/software-distribution-platform-hub/issues/39)） |

## 5. 跨组件对齐（重点：跨组件概念必须保持一致）

整体目标（北极星）/ 授权模型（G7）/ 执行模型与进展回收 / 三层边界与部署形态 / 术语消歧 / 目标接入六块对齐内容的**完整视图 → [shared/CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)**。

同步纪律：修改任一对齐概念时，**先改各域权威文档，再同步 shared 对齐视图**；两边不一致时以各域权威文档为准。

## 6. 文档组织与体系规则

- 设计文档已从各代码仓库的 `docs/design/` 统一收口到本仓库，作为**单一真源**；本库只放设计文档，不放代码。
- 文档内部互引统一使用 GitHub blob 链接（代码库级别），不使用相对路径或绝对文件路径。
- `hub/assets/` 下的架构图源（9 png + 1 pptx）为**独立图源（待接入，可选）**，当前未被任何 md 引用；具体文件名见 hub/assets/ 目录。后续接入到 DATA-MODEL / hub STORY 等文档时再补引用，避免静默腐烂。

### 6.1 文档形态论（定稿）

> 计划文档天然腐烂（描述"应该是什么"，会过时）；设计文档描述既成事实，不腐烂。目录结构按此分拣，**放错目录一眼可见**。

| 层 | 位置 | 收什么 | 追加/维护纪律 |
| --- | --- | --- | --- |
| 全局状态权威（未落地） | `plans/PLANS.md` | 未完成登记（`#N` / `O-N` 编号，含双向钢人结论）+ 刻意不做裁定；**唯一未完成状态权威** | 先改 PLANS.md 再动域文档；域文档不自持状态标记 |
| 全局状态权威（已落地） | `plans/DONE.md` | 已落地清单（域级一行 + 证据落点，【未运行验证】显式标注）；**唯一完成状态权威** | 验收 gate 全闭才移入；行为规格不在本文件 |
| feature | `<域>/features/` | 已完成/既成事实的设计文档，**一主题一文件** | **双区制**：正文规格区就地改写以反映现状；决策记录与变更历史是档案区，只追加。章节号一经分配永久不变 |
| 活跃计划 | `<域>/plans/` | 只收**带实质设计内容的进行中计划**（有实施路径与验收 Gate） | 收口后归档/删除，结论迁 feature 文件 |
| 裸待办 | 仅 PLANS.md | 无设计内容的待办条目 | **禁止**为待办建文档；开工且产生设计内容后才建 plans/ 文件 |
| 真全局文档 | `shared/` | 横跨 ≥2 组件的跨组件文档（整体迁入，不拆分、不设主从） | 判据与住户清单见 `shared/README.md`；住户数不在本表维护（详见 shared/README） |

### 6.2 归属原则：范围优先

- **判据 = 治理范围**：内容横跨 ≥2 个组件（hub / console / 身份基础设施）的文档，**整体迁入 `shared/`**，不以"变更权威在谁"为由留在某组件目录下，也**不做契约/实现拆分、不设主从**。
- 权限 / 删除 / 数据模型等虽由 hub 代码先行变更，但治理的是多端行为，按范围判据归 shared/。
- 各概念的**行为权威仍在实现它的代码**（权限强制点在 hub、schema SSOT=AutoMigrate 等）——文档内的「权威实现在 hub」标注是事实陈述，不是归属主张。
- 每域 `index.md` 是该域唯一入口页：收录本域自有文档 + 本域消费的 shared 住户交叉引用。域内文档增删必须同步 index。

### 6.3 大文件拆分先例（CONSOLE-UI-DESIGN）

1686 行单文件超出可解析上限 → 按章节拆入 `console/features/`（`ui-01`~`ui-11`），原文件保留为**索引 stub**（§0 文档边界与章节约定 + §0.4 章节→文件映射）。拆分三原则：**章节号全局唯一且不变**（外部文本引用 `§N.x` 仍有效；console 仓 `scripts/*.mjs` 按 `§N.x` 断言本目录文档）、**外部引用落点不变**（stub 文件名保留）、**维护规则随文件下放**（双区制：规格区就地改写、档案区只追加，见 `console/features/` 各文件头）。后续大文件（>1000 行）达阈值时照此办理。
