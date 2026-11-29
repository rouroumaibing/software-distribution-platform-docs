# 审计报告未落地项的跨领域综合：从 31 条建议收敛到 5 个杠杆点

## 一、范围与方法

- 输入：7 份 harness-workflow 审计产物（console / hub / runner 三份主报告 + 三份落地计划 + 11-19 对齐缺口报告）。
- 方法：先穷尽提取未落地项，再按第一性原理归并为根因，然后跨领域找同构机制，最后用 STORM 五视角做矛盾图谱与取舍。
- 口径：harness-workflow 是审计 skill（只报不改），其建议不是合规判定；本文输出的是**采纳建议**，不是判定。

## 二、未落地项全景（合并去重）

### 2.1 三仓共性（同一维度不同建议编号）

| 未落地项 | 阶段 | 报告原话/编号 | 现状（11-19 对齐报告口径） |
|---|---|---|---|
| D7 证据协议 | P0 | 三仓建议 2/3："无 `Verified:`/`Evidence:` trailer，agent 只能引用不能转述" | **部分**：新 Pytest 项目已做项目侧执行层；三仓代码级修复未做 |
| D10 连续失败转人 | P0 | 三仓建议 2/3："有阈值 3，无计数与转人实装" | **部分**：`verify-gate.sh` 有会话计数，**未绑提交钩子** |
| D4 verify done 真跑 | P1 | 三仓建议 4："done 停在静态门/health" | **已部分推翻**：11-19 T1 三仓 E2E 真跑 PASS，但 11-18 原报告未回改 |
| D8 验证戳 + 拦截谓词 | P1 | 三仓建议 5/6："只盖戳不定义谓词，等于给了开关没接电线" | **部分**：仓库内三档已实跑，**平台强制 pending、仍在 observe 档** |
| D9 判卷独立性 | P1 | 三仓建议 7/8："无 base 取规则、无 commit 绑定" | **部分**：清单带 trigger 已落地，**V7 从 base 取规则仅声明** |
| D2/D6 覆盖率 + mutation | P1 | 三仓建议 6/7："跑 test 但不度量覆盖率，无 mutation" | **空白**：无实现 |
| D3 属性库/独立生成器 | P2 | 三仓建议 8/9：`property.dep=[]`、自研生成器 | **部分**：已有属性测试实跑，**外部属性库 + CI 常驻未落实** |
| D12 漏检回流 + 元验证 | P2 | 三仓建议 9/10："双法、一句话答案、数据集隔离" | **部分**：`miss-log`/golden-set 骨架齐，**回放与持续度量无数据** |
| flaky 禁用门常驻 CI | P2 | 三仓建议 9/10 | **部分**：hub 最强（正向 rc=0/反向 rc=1），未普遍接 CI |
| 文档一致性工具盲区 | P2 | console 建议 11 / runner 建议 10 / hub 建议 10 | **空白**：扫 markdown 不扫代码注释；hub 还有 vendored 死链误报 |

### 2.2 特有问题

| 未落地项 | 仓库 | 现状 |
|---|---|---|
| D4b 视觉判据四子项（基线/diff/异常态/一等证据） | 仅 console | **最大确定性空白**：UI-V01~V05 五条判据零测试实现，`evidence.py` 三个字段恒 None，无基线目录 |
| D1 缺 golangci-lint 风格门 | 仅 runner | 空白 |
| D1 lint 来源钉死（服务端 required check） | 仅 console | 部分（平台强制 pending） |
| D2 非行为级单测 | 仅 console | 新 Pytest 项目以真实行为断言补位 |
| E1 证据留存边界 | 三仓（11-19 新增） | **三仓遗漏**：`evidence/` 未忽略、`cookies.txt` 含真实 `sdp_sess`；**新 Pytest 项目已做对**（证据忽略 + baseline 例外 + cookie 脱敏） |

### 2.3 被忽略的元问题（全视角盲区）

11-18 报告判"D4 缺失、D4b 缺失"，11-19 报告显示三仓已有真跑 E2E —— **11-18 原文未回改**。审计报告本身也会漂移，却没有机制检测"报告结论过时"。这正是 review-the-reviewers 的递归缺口：审判者的标准由谁审。

## 三、第一性原理：31 条建议其实是 6 个信任边界问题

所有未落地项收敛为一个问题的不同断面：**如何让"做完了"这个声明可被独立验证**。

| 根因 | 覆盖的未落地项 | 本质 |
|---|---|---|
| R1 判定权错位 | D7、D9、V7、V11/V12 | 证据由执行者产生、由执行者解释 |
| R2 判据可被被审方修改 | D9、V7、D4b①、E1③ | REVIEW.md / baseline 在 PR 内可改 |
| R3 门是开关不是电路 | D8、V8/V9、D10、V3 | 只盖戳不定义谓词、只声明阈值不接线 |
| R4 失败被当噪音而非信号 | D10、flaky 治理 | 重跑到绿、连续失败不转人 |
| R5 测试可欺骗性不足 | D2/D3/D6、D4b | 文本断言、无 mutation、无独立生成器、无视觉 diff |
| R6 证据留存边界错配 | E1、D4b④ | 运行时证据入库泄密、判卷基线被忽略、凭据源头落盘 |

## 四、跨领域同构方案（最优解的来源）

| 根因 | 领域 | 成熟机制 | 可迁移的核心 | 不该照搬的部分 |
|---|---|---|---|---|
| R1 | 软件供应链 | SLSA provenance / in-toto attestation / Sigstore | 证据由**构建系统**签发，消费者独立验签，不由产物自述 | 完整 PKI 与签名基础设施过重 |
| R1 | 航空 DO-178C | IV&V 独立验证与确认 | 做的人不审，判据输入是外部事实 | 适航鉴定流程不适用 |
| R1 | AI 评测 | 独立 grader + rubric | 实证：评分从 73→85；**verdict 本身携带几乎全部收益**，不必暴露推理日志 | 同一 transcript 内的 judge 无效 |
| R2 | Git / CI | required checks 从 base 分支读、CODEOWNERS | 判据与产物物理隔离，PR 内改不生效 | 平台强制属组织侧，非仓库可达 |
| R2 | TUF 更新框架 | 仓库不可信、元数据签名 | 假设存放判据的地方不可信 | 签名链条过重 |
| R3 | K8s / OPA | Kyverno audit↔enforce、feature flag observe-only | off→observe→enforce 三档 + 明确拦截谓词 | 不见违规就转 enforce 的冲动 |
| R4 | SRE | circuit breaker / error budget / CrashLoopBackOff | 连续失败达阈值立即停止自动重试转人 | 无限重试 |
| R4 | 工业实测（ICST 2024） | flaky 处理成本 | flaky 占开发者 2.5% 时间；自动重跑 0.02 美元 vs 人工排查 5.67 美元 ⇒ 删测试写理由优于重跑 | 把 flaky 当偶发噪音 |
| R5 | 测试工程 | mutation testing / property-based / 视觉回归 | mutation 测"测试能不能发现 bug"；PBT 用独立生成器解耦作者 bias；视觉回归用感知 diff 而非像素全等 | 全量 mutation、全量视觉覆盖（成本远超收益） |
| R6 | 供应链 / 配置管理 | WORM 日志 / gitignore + 白名单例外 | 运行时证据不入库、凭据源头不落盘、判卷基线入库且受保护 | 整目录 ignore 把基线一起忽略 |

### 4.1 跨领域实证对审计建议的两处修正

跨领域调查不是为审计建议背书，其中两条实证**直接推翻了审计蓝图里的做法**，采纳时必须修正：

| 审计原建议 | 跨领域实证 | 修正后的采纳 |
|---|---|---|
| flaky "根因修不好则删除该测试并写下删除理由"（§4.6） | Luo 2014：24% 的 flaky 修复 commit 改了**被测代码**，其中 94% 修的是真 bug；Meta ASE'24：被标 flaky 的测试揭示 >1/3 回归 bug | flaky 是**真 bug 信号**。删除只在该命题已被其他手段覆盖且有书面理由时成立；不可把 flaky 本身当删除理由。优先"根因修复 → 带 owner+ticket 的 quarantine + 自动回归" |
| "单一 reviewer、多轮累积，不堆叠第二个更贵的 reviewer"（§4.3⑤） | 70 个 PR 分析：第 1 reviewer 贡献 100% 重要反馈、**第 2 reviewer 贡献 93%**、第 3 仅 4%；价值来自视角多样性而非人数 | 第 2 个**独立视角**收益最大、第 3 个骤降。"单一 reviewer 多轮"的证据来自作者自审效应，不能替代独立性；元评审（review the reviewers）本身不可靠（NeurIPS RCT：长度偏见、28-32% 分歧），故元验证必须用客观 finding 命中率而非主观评分 |

### 4.2 视觉基线的正确判据结构

审计 §4.10 把 `baseline_sha256` / `actual_sha256` / `diff_metric` 写在一起，跨领域工具证明这是**两种不同用途被混写**：

- **证据哈希**（baseline 文件 sha256）是**确定性相等**，用于防篡改与入库保护（RT-18）。
- **diff 判定**是**概率近似**：Playwright `toHaveScreenshot` 用两级阈值（per-pixel YIQ 感知阈值默认 0.2 + `maxDiffPixelRatio`），jest-image-snapshot 另给 `ssim` 模式；Chromatic 用 UI Tests（机器比已接受基线）+ UI Review（人签核）双闸。
- **稳定时刻**有成熟定义：Chromatic SteadySnap 追踪网络/资源加载 burst 多帧选最稳帧；Playwright 用 `animations:"disabled"` / `mask` / `caret:"hide"` 归一化动态内容。
- 采纳：diff 协议改为"基线文件 sha256（防篡改）+ 感知阈值/整图容差（判定）+ 人确认首版 + 漂移分岔"四段，先做 1-2 个关键页面，不全量铺开。

### 4.3 关键一手出处（节选）

- 视觉回归：https://playwright.dev/docs/test-snapshots · https://chromatic.com/docs/in-pull-request · https://github.com/americanexpress/jest-image-snapshot
- Mutation：Google TSE 2022（DOI 10.1109/TSE.2021.3107634，85%→11% unproductive suppression）· https://stryker-mutator.io/docs/stryker-js/incremental
- 属性测试：https://hypothesis.readthedocs.io/en/latest/stateful.html（PBT+differential 标准组合）
- Flaky：https://testing.googleblog.com/2021/03/test-flakiness-one-of-main-challenges.html · Luo 2014 / Meta ASE'24
- 数据集完整性：SWE-bench Pro V2（arXiv 2610.24206v2，23 人×404h 盲重实现）· SWE-bench Pro（arXiv 2509.16941v2）
- 评审独立性：SmartBear/Cisco 2500 次评审研究 · NeurIPS 2022 元评审 RCT

### 4.4 证据链、判卷与门禁：现成语义最完整的三个模板

这组调研全部经 WebSearch/WebFetch 查证官方源，是可直接落地的最佳模板，也给出几条必须避开的反例。

**① 判卷独立性 → Gerrit 双 label（最贴合、现成语义最完整）**
- Gerrit 把「编译/测试过没过」做成 **Verified** label（CI 账号独占投票），与人工评审的 **Code-Review** label 分权、分签名者、绑定具体 patch set。
- 「推新提交作废」有现成语义：required checks 必须在**最新提交 SHA** 上通过（`GitHub required status checks` 官方原文）；评审投票随新 patch set 失效。
- 坑：Gerrit `copyCondition=NO_CODE_CHANGE` 会让 trivial rebase 保留投票，我们的要求是**任何新 commit 一律作废**，不能直接套用。

**② 规则不可被 PR 篡改 → OPA bundle 按 commit SHA 拉取 + Conftest 双通道**
- OPA 支持从 git 指定 ref + **commit SHA** 构建策略 bundle，凭据走 Secret；`stacks` 把组织级策略注入团队 bundle。
- Conftest 按规则名分 `deny/violation`（失败）与 `warn`（警告），`--policy` 可指向**仓库外目录**，`conftest verify` 对策略本身做单测。
- 坑：observe 阶段的 `warn` 若无 `PolicyReport` 之类**持久化且被消费**的产物，就是静默失败，不算 observe。OPA daemon 默认无鉴权，必须配认证。

**③ 连续失败转人 → Step Functions Retry MaxAttempts=3 + Catch fallback**
- `MaxAttempts` 默认 3；超限「停止重试并恢复正常错误处理」；Catch 提供 `Fallback state` 转交。
- K8s `CrashLoopBackOff` 补充：**成功运行一段时间后重置退避**；`podFailurePolicy` 按退出码区分可重试/不可重试。
- 坑（关键）：Step Functions 的 **redrive 会把重试计数重置为 0**——必须封死等价口子（agent 用新会话/新 commit 重置计数）。

**证据协议理论骨架（不照搬设施）**：SLSA provenance 由构建系统签发、消费者拿自己信任根验签；in-toto 的 `subject[*].digest` 按哈希纯匹配（先出证据后改代码则不匹配）；Sigstore keyless 的价值在 OIDC 身份 + Rekor 追加日志。共同点：**证据由外部身份签发、写入消费者可独立查询的日志，不由生产者自述**。

**必须避开的反例**：
- `Verified:` git trailer / `Signed-off-by` 是**纯文本、零密码学保护，可任意伪造**（GitHub 官方明确区分 signoff 与 signed commit）。
- WORM / 不可篡改日志只保证**写入后不可改，不保证写入内容真实**——否则只是把谎言刻在石头上。
- GPG 签名只证明「谁签的、签后没改」，**不证明测试通过**。
- Error budget / 熔断器**限制损害、决定何时停，但不产出「为什么通过」的证据**——只能当升级信号源，不能替代证据协议。

**落地优先级**：Gerrit 双 label + commit 绑定 + 推新作废 → OPA bundle 按 base commit SHA 拉取 + Conftest deny/warn → Step Functions MaxAttempts=3 + Catch + 封 redrive → Sigstore/TUF 作理论骨架。

## 五、五视角矛盾图谱

**直接冲突**：
- 实践者 vs 学者：实践者要"少而精、别让维护成本吃掉收益"；学者要"独立验证 +10 分、全套机制"。
- 怀疑者 vs 体系设计：怀疑者指出"判据本身可能错"（11-18 结论过时未回改就是实证），而体系假设判据天然正确。
- 经济学家：谁获利？skill 维护者（更多规则/检查器）；谁付成本？每个维护门禁的团队。31 条全做是典型的"清单错觉"。

**谁能化解最大矛盾**：**判定权外移 + verdict 最小充分**。独立 grader 的实证显示 verdict 本身携带几乎全部收益——只要结论由外部产生、附可查证据路径，就不必堆全套审判机制。这一条同时降本（少机制）与提信（更独立）。

**全视角共识**：agent 自述不算证据，必须外部可查。
**全视角空白**：审计报告的时效性无人负责——需要把"报告结论与当前代码状态不符"列为机器可检项。

## 六、最优解：5 个杠杆点（取代 31 条平铺建议）

> 原则：三份落地计划把 10-11 条建议**全部**纳入批次、"当前不适用"表全填"无"——没有决定"不做"就等于没有优先级。最优解首先是做减法。

| 优先级 | 杠杆点 | 覆盖 | 最小动作 | 完成判据 |
|---|---|---|---|---|
| P0 | **判定权外移** | R1/R2 | 观测与判定分离（已做）；verdict 由独立执行给出；规则从 base 读 + 评审绑 commit | `contract_runner` 拒绝观测夹带 verdict；规则来源可从受保护路径验证 |
| P0 | **证据留存三分法** | R6 | 运行时证据不入库、凭据源头不落盘、基线入库且 `protected_paths` | 三仓 .gitignore 覆盖 evidence/ + `!evidence/baseline/`；`cookies.txt` 不再落盘 |
| P1 | **视觉基线最小闭环** | R5/D4b①②④ | 固定视口 + 稳定时刻定义 + 基线 sha256 + 感知阈值容差 + 人确认首版 + 漂移分岔；先做 1-2 个关键页面 | UI-V01~V05 五条判据有真实测试实现 |
| P1 | **门禁接线** | R3/R4 | 戳只作结果标记；谓词查会话内事实；off→observe→enforce；3 次转人绑钩子 | 抽查 3 条结论附退出码+日志；误拦 0 才转 enforce |
| P2 | **测试强度按 ROI 分层** | R5 | E2E 只守关键路径（已做）；属性测试补纯逻辑；mutation 只做增量改动行；flaky 删而非重跑 | 不为覆盖率写测试；mutation 成本受控 |

**明确不做**：
1. 差分测试（T3）——三仓无并行旧实现，强行 dual-run 成本高于收益（报告本身也判当前不适用）。
2. 全量 mutation ——只做增量改动行，避免"为虐杀而虐杀"。
3. 堆叠第二个 reviewer ——实证显示单一 reviewer 多轮累积优于堆人。
4. 把 31 条建议全做 ——这是三份落地计划的核心缺陷。

## 七、结论

真正值得解决的不是"把 31 条建议做完"，而是**先确立判定权边界，再用最小机制闭环**。当前最大确定性空白是视觉基线（UI-V01~V05 零实现）；最高杠杆的治理缺口是判卷独立性（规则从 base 读 + commit 绑定）；最大隐性风险是审计报告自身不过时校验。按上述 5 个杠杆点推进，可在降低维护成本的同时覆盖绝大多数未落地项。
