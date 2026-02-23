# exclaw

Open source CLI AI agent for software engineering workflows. The open source equivalent of Claude Code with production-grade SE capabilities built in.

## Install

```bash
git clone https://github.com/your-org/exclaw && cd exclaw && bash install.sh
```

Or manually:

```bash
pip install -e .
mkdir -p ~/.clawd && cp config.yaml.example ~/.clawd/config.yaml
# Edit ~/.clawd/config.yaml with your API keys
exclaw config validate
```

## Quick Start

```bash
# Check what's configured
exclaw config validate

# Simple prompt
exclaw "Find all functions in src/ with complexity > 10"

# Auto-approve read operations
exclaw --auto-read "Analyze test coverage for the auth module"

# Full auto mode (use carefully)
exclaw --auto "Run the test suite and report failures"
```

## Usage Examples

```bash
# 1. PR Review
exclaw --job pr_review --repo org/repo --pr 42

# 2. Bug Bisect
exclaw --job bug_bisect --repo-path ./myrepo --good abc123 --bad def456 --symptom "login broken"

# 3. Secret Scan
exclaw --job secret_scan --repo-path ./myrepo

# 4. Dependency Vulnerability Scan (creates Jira tickets + fix PRs)
exclaw --job dep_scan --repo-path ./myrepo --repo org/repo

# 5. Codebase Onboarding Tour
exclaw --job onboarding --repo-path ./myrepo --repo org/repo

# 6. Daily Error Summary → Slack
exclaw --job daily_summary --services auth,api,worker --env prod

# 7. Post-Deploy Health Check
exclaw --job post_deploy --service auth --env prod

# 8. Generate Missing Tests
exclaw --job generate_tests --repo-path ./myrepo --files src/auth.py,src/models.py

# 9. Detect Flaky Tests (creates GitHub issues)
exclaw --job flaky_tests --repo org/repo --branch main --days 14

# 10. DevOps persona for infra review
exclaw --persona devops "Review the Dockerfile and K8s manifests in deploy/"
```

## Architecture

```
clawd.py          ← core agent loop (~120 lines, never grows)
├── tools/        ← what the agent can do (15 tool modules, 50+ tools)
├── jobs/         ← pre-built prompt + tool combos for SE workflows
├── personas/     ← system prompt tuning per engineer type (Anthropic skill format)
├── daemon/       ← webhook server + cron scheduler
├── config/       ← YAML config + credential validation
└── cli/          ← Rich terminal UI + Click commands
```

**Philosophy:** Core loop stays under 150 lines. All complexity lives in `tools/`, `jobs/`, and `personas/`.

**No mocks.** Every tool hits real APIs. Missing credentials = clear error with setup instructions.

## Tools

| Module | Tools | Credentials |
|--------|-------|-------------|
| `bash` | `run_shell_command` | None |
| `filesystem` | `read_file`, `write_file`, `search_codebase`, `list_directory`, `find_functions` | None |
| `git` | `git_log`, `git_diff`, `git_blame`, `git_bisect_suggest`, `git_create_branch`, `git_commit` | None |
| `github` | `github_get_pr_diff`, `github_post_review`, `github_create_pr`, `github_create_issue`, `github_comment`, `github_list_open_prs`, `github_get_file_contents` | `GITHUB_TOKEN` |
| `testing` | `run_tests`, `get_coverage_report`, `find_uncovered_functions`, `detect_flaky_tests` | None |
| `analysis` | `get_complexity_score`, `find_dead_code`, `get_dependencies`, `find_circular_imports`, `find_large_functions` | None |
| `security` | `scan_for_secrets`, `sast_scan`, `check_dep_vulnerabilities` | None |
| `ci` | `get_pipeline_status`, `get_pipeline_logs`, `get_slowest_pipeline_steps`, `trigger_pipeline` | `GITHUB_TOKEN` |
| `monitoring` | `fetch_error_logs`, `get_error_rate`, `get_alerts`, `get_latency_percentiles` | `DATADOG_API_KEY` + `DATADOG_APP_KEY` |
| `database` | `db_run_query`, `db_get_schema`, `db_explain_query`, `db_list_tables` | `DATABASE_URL` |
| `aws` | `aws_get_service_status`, `aws_scale_service`, `aws_fetch_cloudwatch_logs`, `aws_get_cost_report`, `aws_list_ec2_instances` | `AWS_ACCESS_KEY_ID` |
| `jira` | `jira_create_ticket`, `jira_update_ticket`, `jira_search_tickets`, `jira_get_ticket` | `JIRA_URL` + `JIRA_EMAIL` + `JIRA_TOKEN` |
| `slack` | `slack_post_message`, `slack_post_alert`, `slack_list_channels` | `SLACK_WEBHOOK_URL` or `SLACK_BOT_TOKEN` |
| `docs` | `generate_readme`, `generate_docstrings`, `generate_changelog`, `generate_api_docs` | None |

On startup, exclaw prints which tools are active and which are disabled:

```
  ✓ git            (no credentials needed)
  ✓ github         (credentials configured)
  ✓ filesystem     (no credentials needed)
  ✗ monitoring     (missing: tools.datadog.api_key, tools.datadog.app_key)
  ✗ aws            (missing: tools.aws.access_key_id)
  ✓ database       (credentials configured)
  ✗ jira           (missing: tools.jira.url, tools.jira.email, tools.jira.token)
  ✓ slack          (credentials configured)
```

Only enabled tools are passed to Claude.

## Configuration

All config lives in `~/.clawd/config.yaml`. Every key can be set via environment variable:

| Config Key | Env Var | Description |
|-----------|---------|-------------|
| `anthropic_api_key` | `ANTHROPIC_API_KEY` | Claude API key (required) |
| `tools.github.token` | `GITHUB_TOKEN` | GitHub personal access token |
| `tools.datadog.api_key` | `DATADOG_API_KEY` | Datadog API key |
| `tools.datadog.app_key` | `DATADOG_APP_KEY` | Datadog application key |
| `tools.aws.access_key_id` | `AWS_ACCESS_KEY_ID` | AWS access key |
| `tools.aws.secret_access_key` | `AWS_SECRET_ACCESS_KEY` | AWS secret key |
| `tools.aws.region` | `AWS_DEFAULT_REGION` | AWS region (default: us-east-1) |
| `tools.database.connections.default` | `DATABASE_URL` | Database connection string |
| `tools.jira.url` | `JIRA_URL` | Jira instance URL |
| `tools.jira.email` | `JIRA_EMAIL` | Jira account email |
| `tools.jira.token` | `JIRA_TOKEN` | Jira API token |
| `tools.slack.bot_token` | `SLACK_BOT_TOKEN` | Slack Bot token (full API) |
| `tools.slack.webhook_url` | `SLACK_WEBHOOK_URL` | Slack webhook URL (posting only) |
| `tools.pagerduty.api_key` | `PAGERDUTY_API_KEY` | PagerDuty API key |

```bash
# Set via CLI
exclaw config set tools.github.token ghp_xxxxxxxxxxxx
exclaw config set anthropic_api_key sk-ant-xxxxxxxxxxxx

# Or via env vars
export GITHUB_TOKEN=ghp_xxxxxxxxxxxx
export ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxx
```

## Adding a Custom Tool

Create a new file in `tools/`:

```python
# tools/my_tool.py
REQUIRES = []  # or ["tools.my_service.api_key"]

SCHEMAS = [
    {"name": "my_tool_do_thing",
     "description": "What this tool does.",
     "risk_level": "read",  # read | write | destructive
     "input_schema": {"type": "object",
                      "properties": {"arg": {"type": "string"}},
                      "required": ["arg"]}},
]

def execute_my_tool_do_thing(arg: str) -> str:
    try:
        return f"Result for {arg}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
```

Drop it in `tools/` and it's auto-discovered on next run.

## Adding a Custom Job

```python
# jobs/my_job.py
from jobs import Job

class MyJob(Job):
    name = "my_job"
    description = "What this job does."
    required_tools = ["tool_a", "tool_b"]

    def build_prompt(self, **kwargs) -> str:
        return """Your detailed prompt here.
1. [READ] First step
2. [WRITE] Second step
3. Summary"""
```

## Webhook Setup

### GitHub Webhooks

1. Go to your repo → Settings → Webhooks → Add webhook
2. Payload URL: `https://your-server:8000/webhook/github`
3. Content type: `application/json`
4. Secret: Set the same value in `~/.clawd/config.yaml` → `security.github_webhook_secret`
5. Events: Pull requests, Pushes, Issues

### PagerDuty Webhooks

1. Go to PagerDuty → Integrations → Generic Webhooks
2. Webhook URL: `https://your-server:8000/webhook/pagerduty`

## Running as a Daemon

```bash
# Start directly
exclaw daemon start --port 8000

# Or as a systemd service
sudo cat > /etc/systemd/system/exclaw.service << 'EOF'
[Unit]
Description=exclaw daemon
After=network.target

[Service]
Type=simple
User=deploy
WorkingDirectory=/opt/exclaw
ExecStart=/opt/exclaw/.venv/bin/exclaw daemon start --port 8000
Restart=always
RestartSec=10
Environment=ANTHROPIC_API_KEY=sk-ant-xxx
Environment=GITHUB_TOKEN=ghp_xxx

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable --now exclaw
```

## CLI Reference

```
exclaw "<prompt>"                     Interactive agent session
exclaw --auto "<prompt>"              Auto-approve all tools
exclaw --auto-read "<prompt>"         Auto-approve read tools only
exclaw --persona devops "<prompt>"    Use specific persona
exclaw --job <name> [options]         Run pre-built job
exclaw jobs list                      List available jobs
exclaw jobs run <name> -a key=value   Run job with args
exclaw daemon start [--port 8000]     Start webhook daemon
clawd history [--last 10]            Show run history
exclaw config set <key> <value>       Set config value
exclaw config show                    Show config (secrets masked)
exclaw config validate                Check all credentials
```

## License

MIT
