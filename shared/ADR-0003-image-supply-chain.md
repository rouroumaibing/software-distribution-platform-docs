# ADR-0003：第三方镜像供应路线（bitnami 归档善后 + public-images 单一真源）

- 状态：短期方案已采纳并落地（2026-12-02）；中期路线（goharbor 官方镜像源）已定向、待排期
- 关联：hub 仓 `scripts/sdp-node-ops.sh`（stock 子命令=备货入口，含 job-images 模式；离线镜像 tar 为部署节点本地执行现场资产）、pytest `test_deploy_sdp.py`（`render_harbor_values`/`stock_registry_images`/`ensure_bundle_images`；bitnamilegacy repository + `allowInsecureImages` 语义承接）。env 仓 `public-images/`/`harbor/values.yaml` 原真源已随 env 仓退役（内嵌模板/节点本地承接）
- 落码：hub `scripts/sdp-node-ops.sh` stock（`--only tars` / `--only job-images` / keycloak 离线优先 / PG_TAR 缺省指向 IMAGES_DIR）

## 1. 背景与问题

2026 年 8 月 Broadcom 宣布 bitnami Bitnami Containers / Bitnami Charts 归档策略变更后，`docker.io/bitnami/*` 全线冻结并迁往 `docker.io/bitnamilegacy/*`（继续可拉取但**永不更新**，且官方声明不保证长期可用）。平台受影响面：harbor chart（bitnami 版，13 个镜像）+ keycloak 子 chart + kubectl job 镜像（`bitnami/kubectl:1.30` 上游 tag 已 404）+ PostgreSQL/Redis/nginx 等周边。

由此产生的临时方案（2026-10-19 起）：values 全量改 `bitnamilegacy/*` + `global.security.allowInsecureImages: true`（跳过 bitnami 签名校验）。风险按腐化速度排序时曾排第一：归档仓库一旦下线，**新环境部署立即阻塞**。

## 2. 第一性分析

问题的本质不是"bitnami 消失"，而是**镜像供应没有离线真源**：部署链四个消费方（kind 本地、pytest 云上、prod-deploy、runner job 镜像）各自面对上游可达性，任何一处上游波动都变成部署事故。供应问题的解不是"找一个更稳的上游"（任何外部上游都会波动），而是**把已验证的镜像固化为自己的资产**——上游只需在"取新版本"时可达一次。

跨领域同款模式：OS 发行版的镜像仓库（镜像即资产）、Debian archive 快照（snapshot.debian.org）、Nix cache 固定、企业内部 registry mirror 的"air-gapped bundle"惯例。共同点：外部源只做一次"引入"，之后部署只依赖自有资产。

## 3. 备选方案与钢人

| 方案 | 内容 | 钢人 / 反钢人 |
| --- | --- | --- |
| A. public-images 单一真源（**已落地**） | env 仓根 gitignored 目录固化全部第三方镜像 docker save tar（17 个，md5 可审计）；`stock-images.sh --only tars` 一条命令备入任意目标 registry；job 镜像上游映射同脚本固化（kubectl 缺省源已切 bitnamilegacy 残留，官方替代 registry.k8s.io/kubectl 可覆盖） | ✔ 部署零外部依赖、一次引入永久可用、单一真源消灭四处分叉 / ✘ 版本冻结（升级需人工引入新 tar）；tar 需一次性传部署机；多架构 copy 仍受 runtime pull/push 单平台限制 |
| B. 换 maintained 非 bitnami 源（**中期路线**） | harbor 换 **goharbor/harbor-helm 官方 chart**（官方镜像 `goharbor/*`：Apache-2.0、multi-arch、与 harbor 版本同步发布）；keycloak 用 `keycloak/keycloak` 官方 chart（quay.io 官方镜像） | ✔ 彻底消灭归档依赖与 allowInsecureImages 旁路，回到 maintained 上游 / ✘ chart 换血 = values 结构全变、storage/网关/凭据接线重做，属独立改造工程；官方 chart 无 bitnami 版的 postgresql/redis 子 chart（harbor 内嵌组件镜像官方自带，不受影响） |
| C. 镜像 Dockerfile 固化进仓自建 | 从源码构建 harbor 全家桶 | ✘ 否决：harbor 组件构建链复杂度等于维护一个下游发行版，投入产出不成比例（与存储设计里否决"自研低配 MinIO"同判据） |

## 4. 结论（分阶段）

1. **短期（已落地 2026-12-02）**：public-images 单一真源 + stock-images.sh 备货链。归档仓下线的部署阻塞风险已解除（镜像已在手），残余风险收敛为"**新 bitnamilegacy 版本不可得**"（版本冻结）——对 pin 版本的部署物料无影响，对升级路径有影响。
2. **中期（已定向、待排期）**：换 goharbor 官方 chart + quay.io 官方 keycloak 镜像，回归 maintained 上游，同时摘掉 `allowInsecureImages` 旁路（旁路是镜像来源属性——bitnami 签名缺失——public-images 化解不了它，换官方源才能根治）。触发条件：harbor 需要升级版本、或 allowInsecureImages 进入审计范围。
3. `values.yaml` 的 bitnamilegacy repository 与 `allowInsecureImages` 在过渡期保留不动（镜像本体属性，非网络依赖）。

## 变更历史

| 日期 | 变更内容 | 原因 |
| --- | --- | --- |
| 2026-12-03 | runner chart `jobImages.kubectl` 死引用止血（`bitnami/kubectl:1.30` 上游 404 → `bitnamilegacy/kubectl:1.30`，与备货缺省同源）；官方 `registry.k8s.io/kubectl` 实测无 shell（entrypoint=/bin/kubectl），而 Job 消费命令是 `sh -c` 包装——kubectl 切官方须先落自建工具镜像，约束写入 runner chart values / job_builder / sdp-node-ops.sh 三处；新增 `env/local-kind-dev/pull-official-images.sh`（goharbor 官方全家桶 + 官方 kubectl 拉取固化，第二货源预置） | 用户指令"官方下载地址"落地时探索发现 kubectl 官方镜像与消费命令不兼容；goharbor harbor-core/nginx-photon/kubectl 已实证可达 |
| 2026-12-03 | runner Job 镜像收敛到 runner 自身镜像（第一性：Job 镜像必要性只有"shell+工具二进制"；runner pod 已拉过同镜像，Job 启动零拉取）：Dockerfile 内置官方 kubectl/helm 二进制（dl.k8s.io / get.helm.sh，`-fSLo` fail-fast，可 `--build-arg` 镜像覆盖）+ apt git/curl；chart `jobImages.*` 留空由模板 default 取 imageAddr（不可变 tag 单一真源）；`sdp-node-ops.sh --only job-images` 备货退役；pytest A-images 断言退役（A5 等值断言覆盖）；git/curl/helm/kubectl 四 job 镜像 tar 留置 public-images 待清理授权 | 用户拍板（AskUserQuestion 三选一）；官方 registry.k8s.io/kubectl 无 shell 不可直接作 Job 镜像，收敛方案绕开该约束 |
