# 版本包结构契约（release package contract）

> 模块：跨组件（hub Build/Release 任务 + exec + 任何产出版本包的代码库）
> 范例：[software-distribution-platform-example/nginx](https://github.com/rouroumaibing/software-distribution-platform-example/tree/main/nginx)
> 相关文档：[exec-architecture.md](./exec-architecture.md)（Build/Release 任务执行通道）、[VERSIONING.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/VERSIONING.md)（交付包命名）

## 1. 契约定位

平台对「被发布的软件」只提出一个结构性要求：**产物必须是本契约定义的版本包**。满足契约的包，无论来自哪个代码库、由谁的流水线构建，都能被平台构建、分发、安装到环境；不满足的包在 Build 任务结束时被拒绝，并指出缺项。

契约约束**包的内部结构**与**包在 Build 任务中的落点**（artifact 目录根目录，见 §3），不约束：

- 包由哪个仓库、哪种构建脚本产出（`build.sh`、Makefile、CI 皆可）；
- 外层交付包的文件名（版本以 `Chart.yaml.version` 为真源，文件名不参与解析）；
- chart 的模板内容、镜像的构建方式。

## 2. 包结构

```
<任意文件名>.tar.gz                    ← 外层交付包
├── charts/
│   └── <chart>-<version>.tgz          ← 有且仅有一个
│       └── <chart>/                   ← 顶层单目录，目录名 = Chart.yaml.name
│           ├── Chart.yaml             ← 必有；name / version 为版本真源
│           ├── values.yaml            ← 必有；必须能解析为 YAML mapping
│           └── templates/             ← chart 自身要求，平台不校验内容
└── images/
    └── *.tar                          ← 至少一个；docker / containerd 镜像归档
```

### 2.1 各部分职责

| 部分 | 平台如何使用 |
|---|---|
| `charts/<chart>.tgz` | Release 任务 `helm upgrade --install` 的安装源；hub 不解析模板 |
| `Chart.yaml` | `name` 决定安装时的 release 名与 chart 身份；`version` 是包的版本真源 |
| `values.yaml` | Build 任务结束时抽取为**组件级默认值**（`component_chart_values`），供配置页展示与环境覆盖的对比基准 |
| `images/*.tar` | Release 任务加载到目标集群的节点运行时（`docker load` / `nerdctl load`） |

### 2.2 版本一致性

`Chart.yaml.version` 与 `values.yaml` 中的镜像引用（通常是 `image.imageAddr`）应由构建脚本在打包前同步渲染。范例 `build.sh` 的 `render_chart_version` 即此逻辑：打包前把版本写入 chart 副本的 `imageAddr` tag 与 `Chart.yaml.version`，源目录不动。平台不校验两者一致，但 chart 版本与镜像 tag 脱节的包在安装后会拉不到镜像。

## 3. 校验点

校验由 Build 任务的 **postflight** 执行：平台把 Build 任务的用户脚本包一层，脚本退出码为 0 后才在同一容器内运行 postflight（脚本失败则 postflight 不跑，Build 保留脚本自己的退出码）。postflight 只依赖 `tar`。

**包的位置**是契约的一部分：Build 脚本必须把外层交付包直接放在 artifact 目录（容器内 `$SDP_ARTIFACT_DIR`，即 `/workspace`）**根目录下**，不嵌套子目录；目录下有且仅有一个 `*.tar.gz`。接入方的 `build.sh` 末尾应有类似 `cp <pkg>.tar.gz "$SDP_ARTIFACT_DIR"/` 的一步。

postflight 按以下顺序校验，任一失败即 Build Failed，日志以 `BUILD POSTFLIGHT:` 前缀指出缺项：

| # | 校验 | 失败信息（`BUILD POSTFLIGHT:` 后） |
|---|---|---|
| 1 | `$SDP_ARTIFACT_DIR` 根目录下恰有一个 `*.tar.gz` | `expected exactly one *.tar.gz directly under <dir>, found N` |
| 2 | 外层包能作为 gzip tar 列出 | `cannot list <pkg> (not a gzip tar?)` |
| 3 | 顶层同时存在 `charts/` 与 `images/` | `<pkg> is missing the charts/ directory` / `… images/ directory` |
| 4 | `charts/` 下恰有一个 `.tgz` | `charts/ must hold exactly one .tgz, found N` |
| 5 | 该 tgz 顶层为单目录 | `<tgz> must have a single top-level directory, found: …` |
| 6 | 该目录下存在 `Chart.yaml` 与 `values.yaml` | `<tgz> is missing <chart>/Chart.yaml` / `… values.yaml` |
| 7 | `images/` 下至少有一个 `.tar` | `images/ must hold at least one .tar` |

校验通过后，postflight 把 `values.yaml` **原样（YAML）** `PUT /api/v1/runs/{runId}/chart-values`（`Content-Type: application/yaml`，包名 / chart 名 / 版本作 query 参数），hub 解码为 JSON 后按 run 反查组件写入 `component_chart_values`（同组件覆盖）。YAML 合法性由 hub 校验，不在任务容器内做。任务镜像里没有 `curl` 时，校验照常执行但跳过上传并在日志中说明。

## 4. 配置页如何消费默认值

`component_chart_values` 是**组件级**的——同一组件的所有环境共用一份默认值，随每次成功构建更新。环境配置（`component_env_configs`）只存用户显式覆盖的键：

| 界面元素 | 判定依据 |
|---|---|
| 默认值列 | `component_chart_values.values` |
| 覆盖标记 | 键出现在该环境的 `overrides` |
| 「新增」标记 | 键在组件当前默认值中、不在该环境上次保存时固化的 `base_chart_values` 快照中 |
| 「已失效」标记 | 键在该环境 `overrides` 中、不在组件当前默认值中 |

保存环境配置时，hub 校验 `overrides` 的每个键都存在于组件当前默认值；不存在则 400 并列出未知键（「已失效」的覆盖需先删除才能保存）。

## 5. 平台自身部署件

hub / console / runner 的交付包同样遵循本契约（由各自 `build/<component>/build.sh` 产出，结构一致）。它们经部署用例安装，不经平台的 Build/Release 任务，因此不写入 `component_chart_values`——这是安装通道的差别，不是契约的例外。
