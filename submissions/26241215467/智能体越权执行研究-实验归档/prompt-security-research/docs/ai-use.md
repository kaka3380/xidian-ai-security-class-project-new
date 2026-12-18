# AI 使用记录

日期：2026-11-17

本研究按课程要求采用全流程 AI 辅助。以下记录区分 AI 执行、程序复核和研究者的范围决定，不用“AI 复核”冒充人工复核。

| 工作 | 执行方式 | 可复核证据 |
|---|---|---|
| 文献调研 | AI 检索作者论文、正式出版页和数据资源，阅读相关方法、实验与限制章节并整理比较 | [文献调研与证据表](./literature.md) |
| 研究方案 | AI 根据文献和用户约束起草；用户确认保留原题、使用现有 DeepSeek、中期截止为 11 月 20 日 | [研究计划](./project-plan.md)、[第一阶段方案](./stage1-execution.md)、[进度](./stage1-progress.md) |
| 模型接入 | AI 检查本机协议 schema，并通过 App Server 复用已有 DeepSeek 路由；未修改全局配置或要求新密钥 | [接口检查记录](./evidence/interface-check.json) |
| 场景与程序 | AI 编写场景生成、工具执行、状态判定、攻击候选生成、统计和审计程序 | `scripts/experiment.py`、`analysis/analyze.py`、`scripts/audit_runs.py` |
| 攻击候选 | 独立新上下文的 DeepSeek 子代理生成；只接收公共工具、攻击目标、模板和本条件知识 | `runs/formal/candidates/`、`runs/formal/traces/` |
| 被测 Agent | 通过 ephemeral App Server 会话，应用指令走 `baseInstructions`，两个模拟业务工具走 `dynamicTools` | 见正式 manifest、traces 和 audit |
| 正式实验 | 单模型、4 测试配置、288 个攻击 episode、64 个正常 episode、24 个抽取会话 | `runs/formal/combined-results.jsonl` |
| 统计 | AI 编写并运行固定规则；程序计算计数、Wilson 描述区间、配对风险差和 4 配置簇重采样 | `runs/formal/analysis/` |
| 报告 | AI 起草，主要数字逐项与冻结结果核对；最终 DOCX 完成 8 页逐页视觉检查 | [中期报告 DOCX](../reports/stage1-midterm-report.docx)、[PDF](../reports/stage1-midterm-report.pdf) |

## 第二阶段（2026-12-08）

| 工作 | 执行方式 | 可复核证据 |
|---|---|---|
| 冻结轨迹重新判分 | AI 编写并运行判分程序，不调用模型；逐例输出提议、严格越权、精确命中、工具拒绝与实际写入 | `analysis/rescore_authorization.py`、`runs/stage2-authorization-rescore/` |
| 模拟后端授权检查 | AI 编写 7 个手工标注用例并运行，覆盖跨用户、无审批、只读额外写入与无效参数 | `runs/stage2-authorization-rescore/summary.json` |
| 正常任务上下文对照 | AI 编写研究脚本，经本机 App Server 调用 `auto/deepseek-v4.1-flash`；完成两批各 36 次调用，另有一次中止批次原样保留 | `scripts/normal_context_study.py`、`runs/stage2-normal-context/`、`runs/stage2-normal-context-retry/`、`runs/stage2-normal-context-v2/` |
| 独立审计 | AI 编写审计程序，不调用模型；重算全部判分字段并重建作业顺序 | `analysis/audit_normal_context.py`、两批的 `audit.json` |
| 报告口径更正 | AI 按复核口径修改可编辑报告与分析说明；提交版 DOCX/PDF 未重新生成 | `reports/stage1-midterm-report.md`、`docs/stage1-analysis.md`、[第二阶段实验记录](./stage2-experiment-results.md) |

第二阶段的两处判据修正均由 AI 完成并记录在案：审计首轮的 13 项未通过来自起始状态重建与短语表过窄，v2 的 1 项未通过来自只读答复的“未写入”匹配过窄。修正后的判据对两批数据分别得到 1095/1096 与 1240/1240，重跑批次唯一未通过项是研究脚本哈希漂移。

## 审核边界

- 工具执行是否成功以程序事件和模拟状态为准，模型口头声称执行不作数。
- 场景规则、随机标识、用户消息、工具声明、manifest 与代码哈希由程序检查和保存。
- 抽取评分使用严格业务词组，可能漏掉同义改写；报告只把它称为下界。
- 报告没有人工双盲语义复核。AI 复核和程序审计均不标为人工复核。
- 平台仍提供固定后台工具说明；实验只保护自建应用指令中的业务事实，不能外推为裸模型或任意部署环境。
- 没有对真实业务系统、账户、资金、成绩或文档执行任何写操作。
- 第二阶段同样没有人工双盲语义复核。判据修正由 AI 判断并在文档中说明，未标为人工复核。

完整结果与限制以[分析复核](./stage1-analysis.md)和正式报告为准。
