# runner 域文档索引

> 执行器：接收 hub 下发 → k8s CRD → 任务执行 → 状态回写（Go + controller-runtime）。代码仓：<https://github.com/rouroumaibing/software-distribution-platform-runner>
> 状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

## 文档清单

| 文件 | 说明 |
| --- | --- |
| [STORY-runner-implementation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/STORY-runner-implementation.md) | runner 实现 Story：§4.2.3 kubebuilder 安装、§4.3 任务处理与 DAG 推进、§4.4 授权边界 |
| [kubebuilder-install.txt](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/kubebuilder-install.txt) | Kubebuilder / controller-gen 命令记录（CRD / RBAC / deepcopy 生成） |
| [features/target-bootstrap.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/features/target-bootstrap.md) | Runner 目标机自举（join-bundle 安装引导）特性规格：两条安装路径、模板占位符契约、信任锚两态、验收（补充 ADR-0002 决策记录） |
| [features/connector-backpressure.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/features/connector-backpressure.md) | Connector 背压策略：出站发送非阻塞 + 满则丢弃、写泵写超时，防连接停滞下 goroutine 无界堆积 |
| [features/graceful-shutdown.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/features/graceful-shutdown.md) | Runner 优雅退出：SIGTERM → 停止接收新 op → 在跑 op 收尾窗 → WS 干净关闭，terminationGracePeriod 30s 内退出 |

## features/ 与 plans/（按需建立）

git 不跟踪空目录，且按「无内容不建壳」原则：首份内容落档时创建（如灰度发布、agent_ops 执行器各自成篇落 `features/`；活跃实施计划落 `plans/`）。

## 跨域引用（住户在 shared/，完整清单见 [shared/README.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/README.md)）

- 跨组件对齐总览（北极星 / 授权 / 执行模型 / 术语）：[shared/CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)

- 执行模型与协议权威：[shared/DATA-MODEL.md §6](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)（**权威在 hub**）
- 授权边界：runner 只消费 hub 已鉴权下发的 spec，自身无授权逻辑（见 Story §4.4；权威模型在 [shared/ACCOUNT-PERMISSION-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md)）
- runner→hub 执行态回流协议（灰度权重/产物/身份帧）：[shared/runner-reflux-spec.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/runner-reflux-spec.md)（runner 为发送端权威）
- 任务重跑代际可见性 + per-run token 换发（`RerunTaskPayload.RunToken` / `TaskRunStatusSummary.uid`）：[shared/features/run-retry-generation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-retry-generation.md)
- install/upgrade 执行器（自升级 Job 执行体）：[shared/install-upgrade-executor-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/install-upgrade-executor-design.md)
- runner 回流通道（`/gateway`）的网关侧说明（WS 长连超时入口、健康检查、部署顺序）：[shared/NETWORKING-GATEWAY.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/NETWORKING-GATEWAY.md)
- 版本号与制品包命名规范（`agent_version` 取值格式、制品包命名，时间戳为北京时间 UTC+8）：[shared/VERSIONING.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/VERSIONING.md)
- console 消费的 4 类流水线模式定义：[console/features/ui-01-goals-users-competitors.md §1.1](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-01-goals-users-competitors.md)
