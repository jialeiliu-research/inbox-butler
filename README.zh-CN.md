# Personal MCP Mail Agent

[English](README.md) | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

一个将 MCP 认证、邮件分类、原文简报、确认执行和离线评估整合到同一 Python 命令行入口的个人工程工具。

项目已经实现完整的模拟邮件流程和明确的 HTTP MCP 网关适配接口。真实 Gmail 尚未联调。默认分类使用规则基线，暂未实现自动调用大模型及自动提交退订。

## 快速开始

需要 Python 3.10+。离线流程仅使用标准库，无须安装额外依赖。请在项目目录执行命令；认证功能另外需要 Codex CLI。

    python mail_agent.py demo
    python -m unittest discover -s tests -v

演示将八封模拟邮件复制到 .runs/demo，生成简报和计划，自动确认这份模拟计划，然后执行并核验结果。整个过程不会连接 Gmail。

| .runs/demo 中的文件 | 用途 |
| --- | --- |
| brief.md | 重要邮件原文摘录、退订入口及确认摘要 |
| plan.json | 精确邮件 ID、分类标签和标记已读决策 |
| snapshot.json / analysis.json | 输入快照及分类依据 |
| execution.json | 已完成操作及重新读取后的核验结果 |
| evaluation.json | 模拟分类与证据评估指标 |
| mailbox.json | 操作后的独立模拟邮箱 |

## 已实现的能力

- 将邮件归为研究与协作、招聘与工作、账单与订单、账号安全、技术资讯、职位推荐、社交通知、营销订阅或其他。
- 根据发件人与邮件意图区分歧义，例如职位名称中的 Payment 不直接视为账单。
- 从原邮件提取简报依据；历史通知不用于推断当前任务是否完成。
- 按精确邮件 ID 添加分类标签并标记已读。
- 将确认摘要绑定到账号、后端、范围、操作和快照，执行前拒绝已变化的邮箱或被修改的计划。
- 记录部分完成情况，并重新读取邮箱核验标签。

邮件正文作为数据处理，不能批准计划或引入执行指令。工具不归档、不删除，也不会将操作扩展到同一线程的其他邮件。退订链接仅供查看，未自动提交。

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

prepare 和 demo 支持通过 --ai-response PATH 导入模型生成的 JSON：

    {
      "items": [
        {"id": "job", "category": "职位推荐", "evidence": "A job recommendation."}
      ]
    }

以上仅展示格式。实际响应必须完整覆盖所有输入邮件 ID，且每个 ID 恰好出现一次。每项只能包含 id、category、evidence；分类必须使用 gmail_agent/core.py 定义的中文取值，证据必须是输入原文的精确子串。校验失败会在生成计划前拒绝。模型不能提供执行动作字段。

对已有模拟运行重新生成评估：

    python mail_agent.py evaluate --fixture examples/mailbox.json --run .runs/demo

当前八封模拟邮件的规则基线结果：分类符合预期 8/8，原文证据 8/8，重要邮件误判为低价值的次数为零，两次标记已读操作通过核验。11 项测试通过，覆盖 OAuth 回调、确认摘要篡改、快照变化、重要邮件保护、混合线程、显式收件箱范围、伪造模型证据和模拟 MCP 接口。这些小规模模拟结果不能代表真实邮箱准确率或大模型带来的性能提升。

## 项目结构

    auth_helper.py          OAuth 回调辅助工具
    mail_agent.py           统一命令行入口
    gmail_agent/core.py     分类、证据、简报与计划
    gmail_agent/backend.py 模拟邮箱与 HTTP MCP 后端
    gmail_agent/pipeline.py 确认执行与评估
    examples/mailbox.json  模拟邮件及预期分类
    tests/                 认证与邮件流程回归测试

## 数据与发布

发布内容仅包含源码、文档、模拟样本和有意义的测试。真实邮件、运行结果、OAuth 客户端、凭证、令牌及账号专属退订链接不应进入仓库或发布压缩包。.runs 和常见凭证文件已加入忽略规则；发布前仍应检查额外私有文件。

## 许可证

本项目采用 [MIT License](LICENSE)，允许使用、修改和分发，须保留版权及许可声明。Copyright (c) 2026 Jialei Liu。
