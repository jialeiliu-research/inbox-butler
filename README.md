# InboxButler

[English](README.md) | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Tests](https://github.com/jialeiliu-research/inbox-butler/actions/workflows/tests.yml/badge.svg)](https://github.com/jialeiliu-research/inbox-butler/actions/workflows/tests.yml)

Your Gmail inbox organizer: classification, source-grounded briefings, and reviewed execution in one Python CLI.

**Foundation version:** a runnable offline workflow, optional model client, and MCP inspection. Live Gmail integration and model-quality improvements are follow-up work.

[Read the bilingual engineering case study](docs/case-study.md) — the original problem, my contribution, design decisions, and evidence.

![Workflow: snapshot, analysis and source evidence, approval, exact-message execution, and fresh verification](docs/images/workflow.svg)

**Gmail only.** Gmail is the only email provider in scope for this release; other providers are not supported. The offline demo is verified; live Gmail integration still requires gateway setup and has not been verified.

## Run in a minute

Python 3.10+. The offline demo uses only the standard library. From the project directory:

    python mail_agent.py demo

Open .runs/demo/brief.md for the briefing, plan.json for the plan, and execution.json for verification. The demo modifies an isolated synthetic mailbox and automatically approves only that synthetic plan.

## From mail to verifiable actions

| Stage | Output |
| --- | --- |
| Analyze | Nine categories, original excerpts, and an important-mail briefing |
| Review | Approval digest bound to account, message IDs, scope, and snapshot |
| Execute | Category labels and mark-read operations, verified with a fresh read |

Important messages are protected by default. Explicit all-inbox scope can mark eligible inbox messages read. Mailbox changes require a new review; actions never expand to other thread messages, archive, or delete. Subscription links are listed for review only.

## Reproducible synthetic results

![Synthetic results: eight expected classifications, eight source excerpts, two verified mark-read actions, and zero protected-mail low-value errors](docs/images/synthetic-results.svg)

    python -m unittest discover -s tests -v

Twenty-nine regression tests cover OAuth, approval digests, snapshot drift, protected messages, mixed threads, MCP inspection and transport, source-validated model requests, complete evaluation coverage, and Windows CLI output.

For a broader synthetic challenge set:

    python mail_agent.py demo --fixture examples/evaluation.json --run .runs/challenge

The unmodified rule baseline classifies 14/18 messages correctly (77.8%). Errors include password resets, application receipts, order confirmations, and paper newsletters. All 18 mark-read decisions match fixture expectations. evaluation.json lists category errors, per-category counts, and mark-read errors. This is a separately authored synthetic challenge set, not a held-out or real-mail benchmark.

## Implementation status

| Capability | Status |
| --- | --- |
| Complete fixture workflow | Verified |
| OAuth callback helper | Delegates login and credential management to Codex |
| HTTP MCP gateway adapter | Mock contract tested; live Gmail connection unverified |
| Model classification | Optional OpenAI-compatible API calls and validated JSON import; rules by default; live model results unverified |
| Automatic unsubscribe | Not implemented |

Authentication and mail operations share a CLI, not automatically shared credentials. Results shown above come from eight synthetic messages, not a real-mail benchmark or evidence of LLM gains.

<details>
<summary><strong>Expand: authentication, execution commands, MCP contract, and model schema</strong></summary>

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

Inspect a configured server before reading mail:

    python mail_agent.py inspect-mcp --mcp-config mcp-config.json

This performs initialization and paginated tools/list only. It reports tool schemas and missing gateway names; it does not call mail tools or prove mailbox compatibility. Credentials must still be provided through the configured environment variable. HTTP redirects are rejected, responses are bounded, and request IDs are checked.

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

To invoke a model, create a private model-config.json with an explicit endpoint:

    {
      "url": "https://your-model.example/v1/chat/completions",
      "model": "your-model-name",
      "apiKeyEnv": "MAIL_MODEL_API_KEY",
      "batchSize": 10
    }

Set the named API-key environment variable using your local secret-management process, then run:

    python mail_agent.py demo --model-config model-config.json --run .runs/model-demo

This sends synthetic source text to the configured model provider. For real mailbox preparation, explicitly select --model-config together with --mcp-config; source mail text will be sent to that provider. Model calls are optional, use HTTPS without redirects, and are bounded by batch size and source length. No silent truncation or fallback is performed. Invalid or incomplete responses abort preparation. The provider must support Chat Completions JSON output.

classification.json records classification mode, model, request count, elapsed time, and any reported token usage. It does not infer monetary cost. Model categories cannot remove protections already established by the rule baseline or IMPORTANT/STARRED labels. The model request path has been tested with a fake provider, not a live LLM; no model accuracy improvement is claimed.

prepare and demo accept --ai-response PATH to import a model-produced JSON response:

    {
      "items": [
        {"id": "job", "category": "职位推荐", "evidence": "A job recommendation."}
      ]
    }

This illustrates the schema only. A real response must cover every supplied message ID exactly once. Each item must contain exactly id, category, and evidence. Categories must use the accepted Chinese values defined in gmail_agent/core.py, and evidence must be an exact substring of the supplied source. Invalid output is rejected before planning. No model-generated execution fields are accepted.

To regenerate metrics for an existing synthetic run:

    python mail_agent.py evaluate --fixture examples/mailbox.json --run .runs/demo

The current eight-message rule-baseline demo achieved 8/8 expected categories, 8/8 exact-source evidence excerpts, zero protected-message low-value errors, and verified two mark-read operations. These small synthetic results do not establish real-mail accuracy or LLM performance gains. Model runs are identified separately in evaluation.json; protected-mail errors are checked against fixture expectations.

## Project layout

    auth_helper.py          OAuth callback helper
    mail_agent.py           Unified CLI
    gmail_agent/core.py     Classification, evidence, briefing, and planning
    gmail_agent/backend.py Fixture and HTTP MCP backends
    gmail_agent/model.py   Optional source-validated model client
    gmail_agent/pipeline.py Reviewed execution and evaluation
    examples/mailbox.json  Synthetic messages and expected categories
    tests/                 Authentication and workflow regression tests

</details>

## License and data

[MIT License](LICENSE) · Copyright (c) 2026 Jialei Liu. Publish source, docs, synthetic fixtures, and tests; keep real mail, credentials, and runtime records out of the repository.
