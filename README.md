# EX Claw

Open source CLI AI agent for software engineering workflows. Talk to it in natural language — it figures out what to do.

## Setup (any Mac)

```bash
git clone https://github.com/RagavRida/ex-claw.git && cd ex-claw && bash install.sh
```

The installer will:
1. Check Python 3.10+
2. Install EX Claw globally (`exclaw` command)
3. Launch the **interactive setup wizard** — configure your LLM, Telegram bot, and API keys

That's it. Start using it:

```bash
exclaw "audit https://mysite.com for SEO"
```

## LLM Options

During setup, you'll choose one:

| Provider | Model | Cost | Speed |
|----------|-------|------|-------|
| **Ollama** (local) | `gemma2:2b`, `llama3.1`, `qwen2.5` | Free | Depends on hardware |
| **Ollama** (remote GPU) | `qwen2.5:72b` | GPU cost only | Fast (A100/H100) |
| **Anthropic** | `claude-sonnet-4-20250514` | API pricing | Fast |
| **OpenAI** | `gpt-4o` | API pricing | Fast |

For local Ollama, install it first: [ollama.com](https://ollama.com)

## Usage

Just type what you want in natural language. No flags needed:

```bash
# SEO
exclaw "audit https://google.com for SEO"
exclaw "check page speed of https://mysite.com"

# Code analysis
exclaw "find all functions with complexity > 10"
exclaw "scan this repo for security issues"
exclaw "list all Python files in this project"

# Development
exclaw "write unit tests for src/auth.py"
exclaw "generate a README for this project"
exclaw "find dead code in this codebase"
```

Read-only tools run automatically. Write/destructive tools ask for confirmation.

Override with flags:
- `--auto` — auto-approve everything (including writes)
- `--ask` — ask before every tool call

## Telegram Bot

Chat with EX Claw from your phone:

1. Create a bot via [@BotFather](https://t.me/botfather) on Telegram
2. Run `exclaw setup` and paste your bot token
3. Start the bot:

```bash
exclaw telegram
```

Now send messages to your bot from anywhere!

## Pre-built Jobs

For complex workflows, use jobs:

```bash
exclaw jobs list                                        # See all available jobs

exclaw --job pr_review --repo org/repo --pr 42          # PR Review
exclaw --job seo_audit                                  # Full SEO Audit
exclaw --job secret_scan --repo-path ./myrepo           # Secret Scan
exclaw --job generate_tests --files src/auth.py         # Generate Tests
exclaw --job bug_bisect --good abc123 --bad def456      # Bug Bisect
exclaw --job dep_scan --repo-path ./myrepo              # Dependency Scan
exclaw --job daily_summary --services auth,api          # Daily Summary
exclaw --job post_deploy --service auth --env prod      # Post-Deploy Check
```

## Custom Skills

EX Claw can auto-generate new tools on the fly. If no existing tool fits your request, it creates one:

```bash
exclaw skills list          # See generated skills
exclaw skills generate "convert CSV to markdown table"
exclaw skills delete csv_to_markdown
```

## Architecture

```
exclaw_core.py     ← core agent loop (~120 lines)
├── tools/         ← 15 modules, 50+ tools (SEO, git, bash, security, etc.)
├── jobs/          ← pre-built workflows (PR review, SEO audit, etc.)
├── personas/      ← system prompts per engineer type
├── cli/           ← terminal UI + setup wizard
├── config/        ← YAML config + credential validation
└── daemon/        ← webhook server + cron scheduler
```

## Tools

| Module | What it does | Credentials |
|--------|-------------|-------------|
| `seo` | Page audit, keywords, sitemap, speed, meta tags | None |
| `bash` | Shell commands | None |
| `filesystem` | Read/write files, search code | None |
| `git` | Log, diff, blame, bisect, branch, commit | None |
| `analysis` | Complexity, dead code, dependencies, imports | None |
| `security` | Secret scan, SAST, vulnerability check | None |
| `testing` | Run tests, coverage, find uncovered functions | None |
| `docs` | Generate README, docstrings, changelog, API docs | None |
| `github` | PR diff, reviews, issues, comments | `GITHUB_TOKEN` |
| `ci` | Pipeline status, logs, triggers | `GITHUB_TOKEN` |
| `monitoring` | Error logs, rates, alerts, latency | `DATADOG_*` |
| `database` | SQL queries, schema, explain plans | `DATABASE_URL` |
| `aws` | ECS, CloudWatch, EC2, costs | `AWS_*` |
| `jira` | Create/update/search tickets | `JIRA_*` |
| `slack` | Post messages, alerts | `SLACK_*` |

## Adding Custom Tools

Drop a Python file in `tools/` and it's auto-discovered on next run:

```python
# tools/my_tool.py
REQUIRES = []  # or ["tools.my_service.api_key"]

SCHEMAS = [
    {"name": "my_tool_do_thing",
     "description": "What this tool does.",
     "risk_level": "read",
     "input_schema": {"type": "object",
                      "properties": {"arg": {"type": "string"}},
                      "required": ["arg"]}},
]

def execute_my_tool_do_thing(arg: str) -> str:
    return f"Result for {arg}"
```

## Reconfigure

Run `exclaw setup` anytime to change your LLM provider, API keys, or Telegram token.

## License

MIT
