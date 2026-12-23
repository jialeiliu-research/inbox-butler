# InboxButler

[English](README.md) | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Tests](https://github.com/jialeiliu-research/inbox-butler/actions/workflows/tests.yml/badge.svg)](https://github.com/jialeiliu-research/inbox-butler/actions/workflows/tests.yml)

你的 Gmail 邮箱管家：在一个 Python CLI 中完成邮件分类、原文简报与确认执行。

**基础版本：** 已具备可运行的离线流程、可选模型客户端和 MCP 接口检查。真实 Gmail 联调与模型效果提升留待后续逐步优化。

[阅读中英文工程案例](docs/case-study.md)：真实需求、个人贡献、设计取舍与验证依据。

![流程：读取快照、分类与原文证据、确认计划、精确执行、重新核验](docs/images/workflow.svg)

**目前仅支持 Gmail。** 本版本仅面向 Gmail，不支持其他邮箱服务。离线演示已验证；真实 Gmail 仍需配置网关，尚未完成联调。

## 一分钟运行

Python 3.10+，离线演示仅使用标准库。在项目目录运行：

    python mail_agent.py demo

打开 .runs/demo/brief.md 查看简报，plan.json 查看计划，execution.json 查看核验结果。演示仅操作独立的模拟邮箱，并自动确认模拟计划。

## 从邮件到可核验的操作

| 阶段 | 产物 |
| --- | --- |
| 分析 | 九类邮件分类、原文摘录和重要邮件简报 |
| 审阅 | 绑定账号、消息 ID、范围和快照的确认摘要 |
| 执行 | 添加分类标签、标记已读，并重新读取核验 |

默认保护重要邮件；显式 all-inbox 范围可将符合条件的收件箱邮件标为已读。邮件变化时要求重新审阅，不扩展到同线程其他邮件，不归档或删除。退订入口仅列出供审阅。

## 可复现的模拟结果

![模拟结果：八封分类符合预期、八段原文证据、两次标记已读核验、零次重要邮件低价值误判](docs/images/synthetic-results.svg)

    python -m unittest discover -s tests -v

29 项回归测试覆盖 OAuth、确认摘要、快照变化、重要邮件保护、混合线程、MCP 检查与传输、模型证据校验、评估完整性和 Windows 命令行输出。

运行更广的合成挑战样本：

    python mail_agent.py demo --fixture examples/evaluation.json --run .runs/challenge

未修改的规则基线分类正确 14/18（77.8%），错误涉及密码重置、申请回执、订单确认与论文资讯。18 个标记已读决策全部符合样本预期。evaluation.json 列出具体分类错误、各类别结果和标记已读错误。这是独立编写的合成挑战集，不是保留评估集或真实邮箱基准。

## 当前实现范围

| 能力 | 状态 |
| --- | --- |
| 模拟邮箱完整流程 | 已验证 |
| OAuth 回调辅助工具 | 委托 Codex 管理登录和凭证 |
| HTTP MCP 网关接口 | 已通过模拟契约测试；真实 Gmail 尚未联调 |
| 模型分类 | 支持可选 OpenAI 兼容 API 调用和 JSON 导入；默认规则基线；真实模型效果尚未验证 |
| 自动退订 | 未实现 |

认证和邮件处理共享 CLI，但不会自动共享凭证。图中成绩来自八封合成样本，不代表真实邮箱准确率或 LLM 收益。

<details>
<summary><strong>展开：认证、执行命令、MCP 接口与模型输出格式</strong></summary>

## 审阅与执行

先复制模拟文件，保留原始样本。以下为 PowerShell 示例：

    New-Item -ItemType Directory -Force .runs/review
    Copy-Item examples/mailbox.json .runs/review/mailbox.json
    python mail_agent.py prepare --fixture .runs/review/mailbox.json --run .runs/review

阅读 .runs/review/brief.md 和 plan.json，再将下面的 REVIEWED_DIGEST 替换为已审阅计划中的 approvalDigest：

    python mail_agent.py execute --fixture .runs/review/mailbox.json --run .runs/review --approve REVIEWED_DIGEST

默认 low-value 范围将营销订阅、超过 30 天的职位推荐和超过七天的社交通知标为已读，并保护重要分类及带 IMPORTANT/STARRED 标签的邮件。符合范围的收件箱邮件会添加分类标签，即使仍保留未读。SPAM、TRASH、SENT 和 DRAFT 中的邮件会被排除。

如需将所有符合条件的收件箱邮件标为已读，包括重要邮件，请显式使用 --scope all-inbox 重新生成并审阅计划。收件箱之外的邮件不进入操作范围。

如果邮箱发生变化或执行部分失败，请重新生成和审阅计划。工具不会将旧计划自动续跑到新的邮箱快照上。

## MCP 认证

    python mail_agent.py auth doctor
    python mail_agent.py auth login gmail --callback-url http://127.0.0.1:5302/callback

原 auth_helper.py 入口继续可用。工具先启动本地回调接收器，再打开浏览器；验证 OAuth state、拒绝重复回调，并将回调交给 Codex。PKCE、令牌交换与凭证保存由 Codex 负责。工具不保存令牌，也不修改全局配置。

请先在 Codex 中配置 MCP 服务。Google OAuth 客户端需要按要求登记完全一致的回调 URI；账号登录和授权同意仍由用户完成。浏览器显示收到回调不等于认证成功，需要检查终端结果及只读 MCP 调用。API Key 服务不属于此 OAuth 登录流程。

## HTTP MCP 网关

读取邮件之前，可先检查已配置的服务：

    python mail_agent.py inspect-mcp --mcp-config mcp-config.json

此命令仅初始化连接并分页查询 tools/list，列出工具定义及缺失的网关工具名称，不调用邮件工具，也不能证明邮箱接口兼容。凭证仍需通过配置指定的环境变量提供。传输禁止重定向、限制响应大小并核对请求 ID。

创建私有配置 mcp-config.json：

    {
      "url": "https://your-gateway.example/mcp",
      "tokenEnv": "MCP_ACCESS_TOKEN"
    }

通过本地凭证管理方式设置对应环境变量，然后执行：

    python mail_agent.py prepare --mcp-config mcp-config.json --run .runs/live
    python mail_agent.py execute --mcp-config mcp-config.json --run .runs/live --approve REVIEWED_DIGEST

适配器要求 HTTPS MCP 网关提供以下工具：

| 工具 | 接口要求 |
| --- | --- |
| mailbox_snapshot | 返回 account、完整 messages 和 paginationComplete=true；邮件包含精确 ID、原文及 labelIds |
| mailbox_modify_message | 接收 messageId、addLabelNames 和 removeLabelIds；网关负责将标签名称映射为服务端标签 ID |

实现见 gmail_agent/backend.py。适配器已通过模拟接口测试，尚未连接真实 Gmail 服务。现有 Gmail MCP 可能使用其他工具名称和参数，需要额外网关适配。Codex 管理的 OAuth 凭证不会自动导出给 Python 客户端：认证与邮件操作共享命令行入口，但不会自动共享凭证。工具不会自动切换至 Gmail REST API，也不会绕过 MCP 的确认要求。

## 模型输出与评估

如需调用模型，创建私有 model-config.json，显式指定服务端点：

    {
      "url": "https://your-model.example/v1/chat/completions",
      "model": "your-model-name",
      "apiKeyEnv": "MAIL_MODEL_API_KEY",
      "batchSize": 10
    }

通过本地凭证管理方式设置对应 API Key 环境变量，然后运行：

    python mail_agent.py demo --model-config model-config.json --run .runs/model-demo

此命令会将模拟邮件原文发送到指定模型服务。如需用于真实邮箱准备，显式同时指定 --model-config 与 --mcp-config；真实邮件原文会发送到该服务。模型调用为可选功能，使用 HTTPS、禁止重定向，按批次和原文长度限制请求，不自动截断或切换到规则分类。响应不完整或证据不符会终止准备。服务需兼容 Chat Completions 的 JSON 输出。

classification.json 记录分类模式、模型、请求次数、耗时及服务返回的 token 用量，不推算费用。模型分类不会取消规则已识别的重要邮件或 IMPORTANT/STARRED 标签的保护。模型入口已通过模拟服务测试，尚未调用真实模型，不宣称准确率提升。

prepare 和 demo 支持通过 --ai-response PATH 导入模型生成的 JSON：

    {
      "items": [
        {"id": "job", "category": "职位推荐", "evidence": "A job recommendation."}
      ]
    }

以上仅展示格式。实际响应必须完整覆盖所有输入邮件 ID，且每个 ID 恰好出现一次。每项只能包含 id、category、evidence；分类必须使用 gmail_agent/core.py 定义的中文取值，证据必须是输入原文的精确子串。校验失败会在生成计划前拒绝。模型不能提供执行动作字段。

对已有模拟运行重新生成评估：

    python mail_agent.py evaluate --fixture examples/mailbox.json --run .runs/demo

当前八封模拟邮件的规则基线结果：分类符合预期 8/8，原文证据 8/8，重要邮件误判为低价值的次数为零，两次标记已读操作通过核验。这些小规模模拟结果不能代表真实邮箱准确率或大模型带来的性能提升。模型运行在 evaluation.json 中单独标记；重要邮件错误指标根据样本预期类别核对。

## 项目结构

    auth_helper.py          OAuth 回调辅助工具
    mail_agent.py           统一命令行入口
    gmail_agent/core.py     分类、证据、简报与计划
    gmail_agent/backend.py 模拟邮箱与 HTTP MCP 后端
    gmail_agent/model.py   可选模型调用与原文证据校验
    gmail_agent/pipeline.py 确认执行与评估
    examples/mailbox.json  模拟邮件及预期分类
    tests/                 认证与邮件流程回归测试

</details>

## 许可证与数据

[MIT License](LICENSE) · Copyright (c) 2026 Jialei Liu。仅发布源码、文档、模拟样本和测试；真实邮件、凭证和运行记录不进入仓库。
