# 对象存储对接实施 · 规格对齐探索记录

> **权威规格**：`shared/features/object-storage-switch.md`（行为规格）、`shared/API-REFERENCE.md`（端点）、`shared/DATA-MODEL.md`（制品段）。本文件仅记录实施与规格的对齐核查，不新增设计决策。

## 方法

以设计文档 §4–§9 与 §12 实现落点为对照基准，逐个读实现文件核对；hub 侧静态核查（未连运行实例），chart 侧以 `helm lint` / `helm template` 渲染结果核对，console 侧读源码与构建脚本核对。

## 规格 ↔ 实现对照

| 规格条款 | 实现落点 | 对齐结论 |
| --- | --- | --- |
| §4.1 两层配置（bootstrap + admin profile） | `cmd/hub/wire.go` 先构造 bootstrap client；`cmd/hub/main.go` 读 `platform_settings` 覆盖 | 对齐 |
| §4.2 Profile 字段（driver 固定 s3、endpoint 无 scheme、bucket DNS 校验） | `internal/platform/objectstore/profile.go` `Validate` | 对齐 |
| §5 凭据 AES-GCM 加密、`credentialsSet` 布尔只读 | `profile.go` `Cipher` / `Stored` / `Public` | 对齐；缺 cipher 时写接口 500、读接口可用 |
| §5 校验/建桶在落库之前 | `handler.go` `Put` 先 `EnsureBucket` 再 `Save` | **部分对齐**：见下方 gap |
| §6 `Switchable` 稳定指针、热切换 | `storage/switchable.go`；`wire.go` 把 `w.client` 与 `w.deleter` 都换成 `Switchable` | 对齐 |
| §6 跨副本 30s 轮询收敛 | `objectstore/watcher.go`；`main.go` 启动 `Watch(..., 30s)` | 对齐 |
| §6 孤儿对账/GC 跟随当前驱动 | `wire.go` `SupportsListing` 守卫 + `Switchable` 实现 `Enumerator`/`Delete` | 对齐；不支持列举时如实跳过 |
| §7 chart 内置 MinIO（Deployment/Service/PVC/Secret） | `templates/minio-*.yaml`、`artifact-s3-secret.yaml` | 对齐；`helm template` 渲染出对应资源 |
| §7 PVC storageClassName 回退 `artifact.storageClassName` | `minio-pvc.yaml` `default` 链 | 对齐 |
| §7 s3 凭据留空取 MinIO 根凭据 | `artifact-s3-secret.yaml` `default` 链 | 对齐 |
| §8 三条端点挂平台管理组 | `cmd/hub/main.go` `platformGroup` | 对齐 |
| §9 前端预设/留空提示/测试连接/历史制品警示 | `AdminObjectStorageSettings.vue` | 对齐 |
| §11 hub gate | `go build/vet/test ./...` + `gofmt -l` | 上一轮全绿 |
| §11 chart gate | `helm lint` + `helm template` | 上一轮全绿 |
| §11 console gate | `pnpm build`（含 `vue-tsc --noEmit`）+ `pnpm test` | 上一轮全绿 |
| §11 部署验收（MinIO Pod Ready / 建桶 / presigned 上传下载 / 切换收敛） | 需真实集群 | 【未运行验证】 |

## 发现的 gap

### G-1：`Put` 在 `autoCreateBucket=false` 时完全不校验连通性

- **规格**：§5「连接校验与建桶都发生在**持久化之前**，失败不写入、不切换」；§6「管理员 PUT：构造新客户端 → 建桶/连通性校验 → 落库 → 本副本立即 Swap」。
- **现状**：`handler.go Put` 调用 `EnsureBucket(ctx, client, s.AutoCreateBucket)`。该函数在 `enabled=false` 时直接 `return nil`，不产生任何网络请求。云 S3/OBS 场景 `autoCreateBucket=false`，因此错误的 endpoint / bucket / AK-SK 也能保存成功并立即 Swap，制品上传下载随后全挂——违反「失败不写入、不切换」。
- **对照**：同文件 `Test` 端点已实现连通性校验（`ListObjects("", 1)`），可抽成共用探针复用。
- **处置**：抽取 `probe()` 连通性探针；`Put` 在 `EnsureBucket` 后、`Save` 前调用；`Test` 复用同一探针。补单测覆盖「坏 endpoint 不落库、不切换」。

## 已知边界（不修改）

- `Activate`（启动与跨副本 watcher）只在 `autoCreateBucket=true` 时经 `EnsureBucket` 产生网络请求；云存储 profile 切换到不可达 endpoint 时，其他副本会 Swap 到坏客户端。设计 §6 对 watcher 的要求是「失败保留旧客户端并告警」，未强制连通性探测；且云存储凭据常只授予 put/get 而无 list 权限，强行探测会误判。保留现状。
- 前端预设 `hub-minio:9000` / `sdp-artifacts` 是设计 §7 规定的 chart 默认值，非环境写死值。

## 实施中发现的额外缺陷

### G-2：`artifact-s3-secret.yaml` 两个 Secret 缺 `---` 分隔符

- **现象**：`helm template` 渲染后 `hub-artifact-s3` 与 `hub-artifact-enc` 黏进同一个 YAML 文档，`kubectl apply` 只识别最后一个，`hub-artifact-s3` 永远不会创建，hub Pod 的 S3 凭据 secretKeyRef 悬空。
- **发现路径**：用 Python `yaml.safe_load_all` 校验渲染结果时报告缺 `hub-artifact-s3`；先怀疑校验器（grep 能看到该名字），核对原始 YAML 后确认是真缺陷。
- **处置**：两个 Secret 之间补 `---`；渲染文档数 19→20，两个 Secret 均真实存在。同型扫描其它模板无缺失，渲染后无重复资源名。

### G-3：`public-images/` 无消费方（待人工决策）

- **现象**：10 个镜像 tar 已导出到 `env/public-images/`，但 hub `build.sh` 不打包它们、部署 `run.sh` 不 load 它们、pytest 部署链也不消费；设计 §7 承诺「镜像随发布包离线分发」在代码层未闭环。
- **约束**：设计 §12 实现落点表未列构建/部署脚本；用户此前明确「暂时不上传任何镜像仓库」。改构建链属他人脚本边界，未授权不动。
- **处置**：记录待决策，交人工选择分发路径（入 hub 发布包 / 部署脚本 load / 保持手动）。

## 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-02 | 首次成文：按设计文档逐条核对实施，发现 G-1（`Put` 缺连通性校验），其余对齐；部署验收标注未运行验证。 |
| 2026-12-02 | 回填实施期发现：G-1 已修（`S3.Check` + `probe`，Put/Test 复用，补正负单测）；G-2 chart Secret 分隔符已修；G-3 镜像分发无消费方待人工决策。gate 全绿（hub build/vet/test/gofmt、console build/test、chart lint/template、写死值零候选）。 |
