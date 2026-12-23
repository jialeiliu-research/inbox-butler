# InboxButler: from a personal workflow to an open-source tool

[English](#english) · [简体中文](#简体中文)

## English

### The problem

InboxButler grew out of organizing my own Gmail inbox. Classification was only part of the work: I also needed to understand important messages, distinguish an application receipt from a rejection, review proposed changes, and verify what actually happened.

The project turns that workflow into a Python CLI: read a snapshot, classify messages, quote source evidence, prepare a reviewed plan, apply exact-message actions, and read again to verify labels. Gmail is the only email provider currently in scope.

### My contribution

I led the workflow design and delivery, including the OAuth callback helper, classification and evidence-validation pipeline, reviewed execution, MCP adapter and inspection, synthetic evaluation, and bilingual documentation. The implementation was developed with AI coding assistance.

The engineering focus is the connection between model output and an accountable action. A model may propose a category and quote evidence; it cannot produce executable action fields or approve the plan.

![Workflow](images/workflow.svg)

### Design decisions

| Decision | Reason |
| --- | --- |
| Keep source quotes alongside classifications | Reviewers can inspect the basis of a briefing rather than rely on a fluent explanation |
| Bind approval to account, backend, IDs, actions, and snapshot | Changes to a reviewed plan are detected before execution |
| Act on message IDs, not whole threads | A thread may include unread messages outside the selected inbox scope |
| Preserve rule-detected important messages and starred labels | Model classification cannot remove those established protections |
| Verify labels with a fresh read | An accepted request alone does not prove the resulting mailbox state |
| Keep a rule baseline and optional model calls | Model contributions can be evaluated instead of assumed |

The OAuth helper delegates token exchange and storage to Codex. The Python MCP client does not automatically receive Codex-managed credentials. Tool inspection lists actual server definitions without reading mail; a compatible gateway is still required for the current mailbox contract.

### What the evidence shows

The foundation release has 29 passing regression tests, and its published GitHub Actions run passed. The eight-message demo matches all expected categories. A separately authored 18-message synthetic challenge set exposes four rule-classification errors: 14/18 correct (77.8%). All 18 mark-read decisions match fixture expectations.

Those errors include password resets, application receipts, order confirmations, and paper newsletters. Recording them is more useful than presenting the small demo as a general accuracy claim.

### Limits and next steps

The published tool has not been verified end to end against live Gmail, and the model client has been tested with a fake provider rather than a live LLM. Automatic unsubscribe submission is not implemented. Exact source quoting does not establish semantic correctness, and the synthetic challenge set is not a held-out or real-mail benchmark. Snapshot checking is not a mailbox-wide transaction lock.

The next stages are live integration, a separate evaluation set, and measured comparison between rules and model classification. The current release provides a reproducible engineering foundation; it does not establish productivity gains or commercial adoption.

### Reproduce

    python mail_agent.py demo
    python mail_agent.py demo --fixture examples/evaluation.json --run .runs/challenge
    python -m unittest discover -s tests -v

[Source repository](https://github.com/jialeiliu-research/inbox-butler) · [Verified foundation CI](https://github.com/jialeiliu-research/inbox-butler/actions/runs/51302448268) · [MIT License](../LICENSE)

## 简体中文

### 从真实需求出发

InboxButler 起源于整理我自己的 Gmail 邮箱。分类只是其中一步：我还需要读懂重要邮件，区分申请回执与拒信，审阅修改计划，并确认操作后的实际结果。

项目将这一流程变成 Python CLI：读取快照、分类、提取原文证据、生成待确认计划、按精确邮件 ID 执行，再重新读取核验。目前仅面向 Gmail。

### 我的贡献

我主导流程设计与交付，涵盖 OAuth 回调辅助、分类与证据校验、确认执行、MCP 适配及接口检查、合成评估和中英文文档。实现过程中使用了 AI 编程辅助。

工程重点是把模型输出连接到可核对的操作。模型可以给出分类和原文证据，但不能生成执行动作字段，也不能批准计划。

### 关键取舍

| 设计 | 原因 |
| --- | --- |
| 分类附带原文摘录 | 让审阅者看到依据，而不只是一段流畅解释 |
| 确认绑定账号、后端、ID、动作和快照 | 执行前检测计划是否被改变 |
| 按消息 ID 操作，不直接扩展到整个线程 | 同线程可能包含范围之外的未读邮件 |
| 保留规则识别的重要邮件和星标保护 | 模型分类不能取消已经建立的保护 |
| 操作后重新读取标签 | 请求被接受不等于邮箱结果正确 |
| 保留规则基线，按需调用模型 | 用评估判断模型贡献，而不是预设收益 |

OAuth 辅助工具将令牌交换和保存交给 Codex；Python MCP 客户端不会自动获得这些凭证。接口检查只列出服务实际提供的工具，不读取邮件。当前邮箱操作契约仍需要兼容网关。

### 结果与边界

基础版的 29 项回归测试及对应 GitHub 自动检查均通过。八封演示邮件全部符合预期；独立编写的 18 封合成挑战样本暴露了四个规则分类错误，正确率为 14/18（77.8%）。18 个标记已读决策全部符合样本预期。

错误涉及密码重置、申请回执、订单确认和论文资讯。把错误记录清楚，比用小规模演示宣称普遍准确更有价值。

真实 Gmail 端到端联调尚未完成，模型客户端使用模拟服务验证，未证明真实模型效果；自动提交退订尚未实现。原文引用正确不等于语义判断正确，合成挑战集不等于保留评估集或真实邮箱基准，快照检查也不是全邮箱事务锁。

后续将逐步完善真实集成、独立评估与规则和模型对比。当前成果是可复现的工程基础，不代表已经验证效率收益或商业采用。

### 复现与查看

    python mail_agent.py demo
    python mail_agent.py demo --fixture examples/evaluation.json --run .runs/challenge
    python -m unittest discover -s tests -v

[开源仓库](https://github.com/jialeiliu-research/inbox-butler) · [基础版自动测试](https://github.com/jialeiliu-research/inbox-butler/actions/runs/51302448268) · [MIT License](../LICENSE)
