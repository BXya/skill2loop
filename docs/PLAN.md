# skill2loop 计划

## 背景判断

我们要做的不是普通 prompt optimizer，而是一个 skill 使用后的学习闭环。它需要把每次执行留下来的证据组织起来，然后判断优化应该发生在 Skill、Harness、Agent、Assets/Scripts 还是 Eval。

## 第一阶段：本地可运行 MVP

预计用时：2-4 小时。

目标：

- 创建桌面 repo `skill2loop`
- 建立最小数据模型
- 能 ingest 一段 session fixture
- 能生成 per-skill metrics
- 能从用户反馈生成 eval seed
- 能生成一份优化 proposal
- 有测试和验收清单

你需要审核：

- 数据结构是否符合你对 Loop Engineering 的理解
- metrics 有没有抓住“loop 是否进步”
- feedback -> eval 的转换是否合理
- 归因分类是否足够克制，没有把所有问题都塞进 skill

## 第二阶段：真实 session 接入

预计用时：0.5-1 天。

目标：

- 接 Codex `Stop` hook 或 Claude Code hook
- 自动读取 `transcript_path`
- 识别本轮调用过的 skill
- 把真实 session 自动落成 episode

关键风险：

- 当前 Codex 还没有稳定的 `PostSkillUse` hook，可能需要 transcript 解析或 skill 内打点作为过渡。

你需要审核：

- 自动识别 skill 的准确率
- transcript 摘要是否保留了足够证据
- 是否会误收集隐私或无关噪音

## 第三阶段：Eval 和 Proposal Gate

预计用时：1-2 天。

目标：

- 从多个 episode 自动生成 eval set
- 支持 old skill vs proposed skill 回归测试
- proposal 里附带 evidence、expected impact、risk
- 人工 approve 后再合并

你需要审核：

- eval 是否真的覆盖失败模式
- patch 是否过拟合某个案例
- 哪些改动可以自动合并，哪些必须人工确认

## 第四阶段：产品化

预计用时：3-5 天。

目标：

- Review UI
- skill 版本管理
- 多 agent / 多模型接入
- metric dashboard
- scheduled dream job

你需要审核：

- 最终交互方式是否适合日常使用
- proposal 数量是否可控
- 是否真的减少你的重复沟通成本

## 当前验收节奏建议

第一轮你可以在 MVP 完成后进来审核一次。重点看 `docs/ACCEPTANCE.md` 里的验收项，不需要看每一行代码。

如果第一轮方向对，再进入第二阶段接真实 hook；如果方向不对，优先改数据结构和归因逻辑，因为这是地基。
