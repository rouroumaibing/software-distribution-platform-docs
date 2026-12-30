> **来源**：plans/HARBOR-REGISTRY-INTEGRATION-2026-09-28.md（已删档，git 历史可查）（harbor 默认对接现状）、plans/HARBOR-DEPENDENCY-GAP-2026-10-20.md（已删档，git 历史可查）（镜像仓库可替换 Gap 跟踪）；状态权威为 [plans/PLANS.md O-22](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md)。
> **拆分说明**：两份 GAP 文档是**对接现状/缺口跟踪**（结论 + 剩余 open 项 + 解耦改点清单），本文件是**行为规格**（镜像仓库如何被配置为可替换后端、默认与边界）。② Build→Harbor 对接为开放留守项，不进本规格。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 shared 域的 ADR（`shared/ADR-*.md`）与 [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 1. 问题与目标

镜像仓库不作为**必装/必用**的钉死点。目标：镜像仓库作为**可替换后端**，平台默认用 harbor 但不强制；运维可经配置切到任意兼容 OCI Distribution 的仓库（私有 harbor、云厂商镜像仓库、公网 harbor、纯 docker registry）。

**核心方案**：全部镜像引用收敛为显式配置入口（env：`HARBOR_REGISTRY`/`HARBOR_PROJECT`/`SDP_JOB_IMAGE_*`；chart：`image.imageAddr`/`image.imagePullSecrets`/hub `execImage`），平台代码只依赖 OCI Distribution 拉/推语义，harbor 仅为默认值而非依赖。

## 2. 范围

### 2.1 In-scope
- 执行体任务默认镜像四件（`git`/`artifact`/`helm`/`kubectl`）支持经环境变量覆盖。
- hub / console 组件镜像地址经 `imageAddr` 覆盖；exec 镜像（执行体入口）经 hub chart `execImage` 覆盖。
- 证书信任（ca-trust）与镜像拉取凭据经 chart `imagePullSecrets` 注入。

### 2.2 Out-of-scope
- **② Build→Harbor 对接**：registry 配置入口 + `REGISTRY_*` 注入 + docker login 凭据 + image 制品命名约定——首个真实构建推送需求出现再拍板 scope（PLANS.md O-22② 维持登记，B2 决议：不开发）。
- harbor 正规 CA 根治 + sdp 项目转 private（PLANS.md O-29，chart `imagePullSecrets` 支持未实现）。

## 3. 可配置入口（替换点）

| 维度 | 变量 / 字段 | 默认 | 说明 |
|------|------------|------|------|
| registry 地址 | `HARBOR_REGISTRY` / `HARBOR_PROJECT` | `harbor.sdpworkflow.com` / `sdp` | 仓库域名与项目名 |
| 任务镜像（4 件） | `SDP_JOB_IMAGE_GIT` / `_ARTIFACT` / `_HELM` / `_KUBECTL` | 先回退 `SDP_EXEC_IMAGE`，再回退编译期常量 | 四件解析链一致（`SDP_JOB_IMAGE_<TOOL>` → `SDP_EXEC_IMAGE` → 常量）；exec 镜像自带 git / curl / sh / helm / kubectl，部署态默认全部复用 exec 镜像，registry 无需另有工具镜像。hub `0c76663` 之前 git / curl 跳过 `SDP_EXEC_IMAGE` 直接落 harbor 常量，无 harbor 的部署里 checkout / consume init 容器会 ImagePullBackOff |
| exec 镜像 | hub chart `execImage`（required，`--set execImage=...`） | **无（必填）** | hub 拉起的 exec Job 所用镜像（执行体入口 `cmd/runner`）；裸 chart 渲染不传即 `helm template` 报错 |
| 组件镜像 | chart `image.imageAddr`（required，`--set image.imageAddr=...`） | **无（必填）** | hub / console 部署镜像；仓库地址属部署环境而非 chart 属性，不再内置 harbor 默认 |
| 拉取凭据 | chart `image.imagePullSecrets` | `default-secret` | 无鉴权场景留空不渲染 |

> 组件镜像已改扁平命名 `harbor.sdpworkflow.com/sdp/*`，覆盖位不变（PLANS.md O-22① 收口）。

## 4. 默认与可替换边界

- **默认 = harbor**：新部署开箱即用，无需配置。
- **可替换 ≠ 强制 harbor API**：平台不依赖 harbor 专属 API；只依赖 OCI Distribution 拉/推语义。
- **bootstrap 中转**：`localhost:5000` 仅本地 kind 引导用，非生产路径。
- **ca-trust 解耦**：自签 CA 经 ca-trust DaemonSet 分发（已清理删除），正规 CA 引入后该机制消失（PLANS.md O-27/O-29）。

## 5. 代码证据（实测）

| 行为 | 位置 |
|------|------|
| 任务镜像四件覆盖位 | hub `internal/runner/exec/execmode/kube.go`（`envOr("SDP_JOB_IMAGE_*", executor.Default*Image)`）→ `internal/runner/exec/jobbuild/job_builder.go` |
| exec 镜像 | hub chart `build/hub/charts/software-distribution-platform-hub/values.yaml`（`execImage`）→ hub env `EXEC_IMAGE`（`internal/config/config.go`，缺失即启动 fatal） |
| 组件镜像 `imageAddr` 覆盖 | hub / console chart `image.imageAddr` |
| 拉取凭据 `imagePullSecrets` | 同上 `image.imagePullSecrets` |
| 镜像入库（harbor） | PLANS.md O-22①（各组件镜像经 node containerd 推入 harbor，云上部署验证） |

## 6. 留守项（开放）

- **O-22② Build→Harbor 对接**：registry 配置入口 + `REGISTRY_*` 注入 + docker login 凭据 + image 制品命名约定。触发 = 首个真实"构建产物推送到可配置 registry"需求。B2 决议：维持登记，不开发。
- **O-29 harbor 正规 CA + sdp 转 private**：chart `imagePullSecrets` 支持未实现，阻塞 private registry 拉取。

## 7. 测试与验收

- **静态**：values 覆盖位与 chart 注入点齐全；`helm template` 全绿（hub / console chart 均带 `imageAddr` / `execImage` required 守门，裸渲染不传即明确报错）。
- **部署**：全栈 5 pod 自 harbor 拉取 Running（云上已验）。
- **可替换验证**：`helm template` 层已验（`imageAddr` / `execImage` 指向非 harbor 仓库可渲染通过，输出零 harbor 残留）；集群拉取 + `imagePullSecrets` 端到端属运维验收，待首个非 harbor 仓库需求时补。

## 8. 决策记录（指针）

harbor 默认对接结论、可替换判定、解耦改点清单见 HARBOR-REGISTRY-INTEGRATION-2026-09-28.md（已删档，git 历史可查） 与 HARBOR-DEPENDENCY-GAP-2026-10-20.md（已删档，git 历史可查）。

## 9. 实现记录

- **hub chart**：`build/hub/charts/software-distribution-platform-hub/values.yaml`（`execImage`、`image.imageAddr`、`image.imagePullSecrets`）
- **权威状态**：`plans/PLANS.md O-22`（①③ 收口；② 留守）
