# VERSIONING.md — 平台版本号与制品包命名规范

> 横跨范围：hub / console / runner 三组件的**产品版本号规则**与**制品包命名规则**。本文件是版本号与命名的**统一权威**；各仓 `build/` 脚本、CI、hub 制品台账为落地实现。版本号的取数来源与展示端点见 [release-governance.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/release-governance.md)（O-38 可部署版本端点）。

## 1. 版本号规则（SemVer 语法）

- 版本号格式：`MAJOR.MINOR.PATCH`，如 `26.12.0`。语法合规 SemVer，可被标准工具链解析。
- 语义节奏（SemVer 语法 + 年月发布节奏的组合）：

| 段 | 语义 | 示例 |
| --- | --- | --- |
| MAJOR | 年度大版本（2026 年 = `26`）；含不兼容变更的版本随年度大版本发布 | `26.x.y` → `27.x.y` |
| MINOR | 月度特性批次（2026 年 12 月 = `26.12`） | `26.12.0` |
| PATCH | 同批次内的缺陷修复，逐次递增 | `26.12.0` → `26.12.1` |

- **三组件同车交付**：hub / console / runner 使用**同一版本号**整体发布（如 26.12.0 套装）；组件间兼容以「整套版本」为单位，兼容性断点经发布说明与 MAJOR/MINOR 升级传达。
- 版本号校验正则（CI 与 hub 台账共用）：

```
^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$
```

## 2. 制品包命名规则

- 命名骨架：`{组件名}_{版本号}_{架构}_{时间戳}.tar.gz`

```
hub_26.12.0_amd64_20261130164426.tar.gz
hub_26.12.0_arm64_20261130164426.tar.gz
console_26.12.0_amd64_20261130164426.tar.gz
console_26.12.0_arm64_20261130164426.tar.gz
runner_26.12.0_amd64_20261130164426.tar.gz
runner_26.12.0_arm64_20261130164426.tar.gz
```

- 字段约束：

| 字段 | 取值 | 说明 |
| --- | --- | --- |
| 组件名 | `hub` / `console` / `runner` | 三组件固定枚举 |
| 版本号 | §1 格式，如 `26.12.0` | 与 §1 校验正则一致 |
| 架构 | `amd64` / `arm64` | 与 Go `GOARCH` 取值一致 |
| 时间戳 | `YYYYMMDDHHMMSS`，**北京时间（UTC+8）**，秒级 | 构建时刻；秒级粒度保证同版本多次构建不重名 |

- 命名校验正则（构建产物发布前校验）：

```
^(hub|console|runner)_(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)_(amd64|arm64)_[0-9]{14}\.tar\.gz$
```

- 字段顺序为「稳定字段在前、粒度递增字段在后」：按组件名/版本/架构 glob（如 `hub_26.12.0_amd64_*`）与字典序排序均有效。
- 大版本聚合包（三组件同车交付的打包形态，由 hub 仓 `scripts/release.sh` 产出）：`sdp_{版本}_{架构}_{北京时间秒级时间戳}.tar.gz`，内含同版本同架构的三组件交付包 + `SHA256SUMS.txt` + `scripts/`（节点运维脚本附带）。

## 3. 版本身份与制品身份

- **版本身份** = `MAJOR.MINOR.PATCH` 字符串（如 `26.12.0`），是 hub 制品台账、`GET /components/:id/versions` 端点、runner 回流 `agent_version` 共用的同一字符串（回流协议见 [runner-reflux-spec.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/runner-reflux-spec.md)）。
- **制品身份** = 完整文件名（含时间戳）。同一版本允许存在多个构建制品（多次构建/重编译），以完整文件名区分，互不冲突。
- 同版本多制品在台账与 versions 端点中表现为多行记录：版本身份相同，构建时间（由时间戳推导）不同；console 展示时以「版本号 + 构建时间」区分。
- 制品文件名与内容的一致性由发布流程的 checksum 清单佐证；文件名时间戳即构建批次号。
- **镜像 tag** = `{版本}.{构建时间戳}`（如 `26.12.0.20261202160413`，build.sh 由同一 buildStamp 派生包名与 tag）——不可变 tag：每次构建产出唯一 tag，引用唯一确定内容，节点 `pullPolicy: IfNotPresent` 为正确契约（第三方依赖镜像除外，其 tag 沿用上游不可变版本）。部署面与包内 chart `imageAddr` 的一致性由部署用例 A5 断言（running 镜像 == 包内声明）。

## 4. 变更历史

| 日期 | 决策 |
| --- | --- |
| 2026-11-30 | 首版裁定：大版本号采用 SemVer 语法（`26.12.0` 起步，MAJOR 兼作年度代际）；制品包命名定为 `{组件}_{版本}_{架构}_{北京时间（UTC+8）秒级时间戳}.tar.gz`，制品身份=完整文件名，同版本多次构建不冲突。 |
| 2026-12-03 | 镜像 tag 不可变化：tag=`{版本}.{构建时间戳}`，与包名同一 buildStamp 派生；pullPolicy 全线回归 IfNotPresent（退役 Always 强拉补丁），部署用例 A5 升级为 running 镜像==包内 chart 声明。 |
