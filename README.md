# Personal MCP Mail Agent

[English](README.md) | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A personal engineering tool that brings MCP authentication, mail classification, source-grounded briefings, reviewed execution, and offline evaluation into one Python CLI.

The project demonstrates a complete synthetic mail workflow and an explicit HTTP MCP gateway adapter. Live Gmail integration has not been verified. Classification uses a rule baseline by default; automatic LLM invocation and automatic unsubscribe submission are not implemented.

## Quick start

Requires Python 3.10+. The offline workflow uses only the standard library. Run commands from the project directory. Codex CLI is required only for the authentication commands.

    python mail_agent.py demo
    python -m unittest discover -s tests -v

The demo copies eight synthetic messages into .runs/demo, generates a briefing and plan, automatically approves that synthetic plan, applies changes, and verifies the resulting mailbox. It does not connect to Gmail.

| Output in .runs/demo | Purpose |
| --- | --- |
| brief.md | Important-message quotes, subscription links, and approval digest |
| plan.json | Exact message IDs, category labels, and mark-read decisions |
| snapshot.json / analysis.json | Input snapshot and classification evidence |
| execution.json | Completed operations and fresh verification results |
| evaluation.json | Synthetic classification and evidence metrics |
| mailbox.json | Isolated simulated mailbox after execution |

## What it does

- Classifies messages into research and collaboration, recruiting and work, billing and orders, account security, technical news, job recommendations, social notifications, marketing subscriptions, or other.
- Prioritizes sender and intent over ambiguous subject keywords, such as a job title containing “Payment.”
- Builds briefings from original message excerpts. Historical notifications do not establish current task status.
- Adds category labels and marks reviewed messages read using exact message IDs.
- Binds approval to the account, backend, scope, actions, and snapshot; rejects a changed mailbox or modified plan before mutation.
- Records partial completion and verifies resulting labels with a fresh snapshot.

Mail content is treated as data. It cannot approve a plan or introduce executable actions. The tool does not archive, delete, or expand an operation to other messages in the same thread. Subscription links are listed for review only.

## Review and execute

Use a copy of the fixture so the source example remains reusable. PowerShell example:

    New-Item -ItemType Directory -Force .runs/review
    Copy-Item examples/mailbox.json .runs/review/mailbox.json
    python mail_agent.py prepare --fixture .runs/review/mailbox.json --run .runs/review

Read .runs/review/brief.md and plan.json, then replace REVIEWED_DIGEST below with approvalDigest from the reviewed plan:

    python mail_agent.py execute --fixture .runs/review/mailbox.json --run .runs/review --approve REVIEWED_DIGEST

The default low-value scope marks marketing messages, job recommendations older than 30 days, and social notifications older than seven days read, while protecting important categories and IMPORTANT/STARRED messages. Classification labels are added to eligible inbox messages even when they remain unread. Messages in SPAM, TRASH, SENT, or DRAFT are excluded.

To prepare a plan that marks all eligible inbox messages read, including important messages, explicitly use --scope all-inbox. Review that new plan before execution. Messages outside the inbox remain outside the action scope.

If the mailbox changes or execution partially fails, prepare and review a fresh plan. The tool does not automatically resume an old plan against a new snapshot.

## MCP authentication

    python mail_agent.py auth doctor
    python mail_agent.py auth login gmail --callback-url http://127.0.0.1:5302/callback

The original auth_helper.py commands remain available. The helper starts the loopback callback receiver before opening the browser, validates OAuth state, rejects duplicate callbacks, and forwards the callback to Codex. Codex handles PKCE, token exchange, and credential storage. The helper does not store tokens or rewrite global configuration.

Configure the MCP server in Codex first. Google OAuth clients must register the exact callback URI when required. The user completes account login and provider consent. A browser callback receipt alone is not proof of a successful login: check the terminal result and a read-only MCP call. API-key services are outside this OAuth login flow.

## HTTP MCP gateway

Create a private mcp-config.json:

    {
      "url": "https://your-gateway.example/mcp",
      "tokenEnv": "MCP_ACCESS_TOKEN"
    }

Set the gateway credential through the named environment variable using your local secret-management process, then run:

    python mail_agent.py prepare --mcp-config mcp-config.json --run .runs/live
    python mail_agent.py execute --mcp-config mcp-config.json --run .runs/live --approve REVIEWED_DIGEST

The adapter requires an HTTPS MCP gateway with the following tools:

| Tool | Contract |
| --- | --- |
| mailbox_snapshot | Returns account, messages, and paginationComplete=true; messages include exact IDs, source text, and labelIds |
| mailbox_modify_message | Accepts messageId, addLabelNames, and removeLabelIds; the gateway maps label names to provider label IDs |

See gmail_agent/backend.py for the implementation. The adapter has a mock contract test, but has not been tested against a live Gmail service. Existing Gmail MCP servers may expose different tools and require a gateway adapter. Codex-managed OAuth credentials are not exported to the Python client: the two workflows share a CLI, but do not automatically share credentials. There is no fallback to the Gmail REST API or bypass of MCP confirmation requirements.

## Model output and evaluation

prepare and demo accept --ai-response PATH to import a model-produced JSON response:

    {
      "items": [
        {"id": "job", "category": "职位推荐", "evidence": "A job recommendation."}
      ]
    }

This illustrates the schema only. A real response must cover every supplied message ID exactly once. Each item must contain exactly id, category, and evidence. Categories must use the accepted Chinese values defined in gmail_agent/core.py, and evidence must be an exact substring of the supplied source. Invalid output is rejected before planning. No model-generated execution fields are accepted.

To regenerate metrics for an existing synthetic run:

    python mail_agent.py evaluate --fixture examples/mailbox.json --run .runs/demo

The current eight-message rule-baseline demo achieved 8/8 expected categories, 8/8 exact-source evidence excerpts, zero protected-message low-value errors, and verified two mark-read operations. Eleven tests passed, covering OAuth callbacks, approval tampering, snapshot drift, protected messages, mixed threads, explicit inbox scope, fabricated model evidence, and the mock MCP contract. These small synthetic results do not establish real-mail accuracy or LLM performance gains.

## Project layout

    auth_helper.py          OAuth callback helper
    mail_agent.py           Unified CLI
    gmail_agent/core.py     Classification, evidence, briefing, and planning
    gmail_agent/backend.py Fixture and HTTP MCP backends
    gmail_agent/pipeline.py Reviewed execution and evaluation
    examples/mailbox.json  Synthetic messages and expected categories
    tests/                 Authentication and workflow regression tests

## Data handling and publication

Publish source, documentation, synthetic examples, and meaningful tests only. Keep real mail, run outputs, OAuth clients, credentials, tokens, and account-specific unsubscribe links out of the repository and release archive. .runs and common credential files are ignored; review any additional private files before publication.

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Jialei Liu.
