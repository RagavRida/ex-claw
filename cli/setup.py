"""Interactive setup wizard for EX Claw — runs on first install or `exclaw setup`."""
import os
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from rich.table import Table
from rich.prompt import Prompt, Confirm

console = Console()

CONFIG_DIR = Path.home() / ".exclaw"
CONFIG_FILE = CONFIG_DIR / "config.yaml"

WELCOME_ART = """
  ███████╗██╗  ██╗     ██████╗██╗      █████╗ ██╗    ██╗
  ██╔════╝╚██╗██╔╝    ██╔════╝██║     ██╔══██╗██║    ██║
  █████╗   ╚███╔╝     ██║     ██║     ███████║██║ █╗ ██║
  ██╔══╝   ██╔██╗     ██║     ██║     ██╔══██║██║███╗██║
  ███████╗██╔╝ ██╗    ╚██████╗███████╗██║  ██║╚███╔███╔╝
  ╚══════╝╚═╝  ╚═╝     ╚═════╝╚══════╝╚═╝  ╚═╝ ╚══╝╚══╝
"""

# Ordered steps: (section title, config items)
SETUP_STEPS = [
    {
        "title": "🤖 LLM Provider",
        "description": "Which AI model do you want to use?",
        "items": [
            {"key": "llm.provider", "prompt": "LLM Provider", "choices": ["ollama", "anthropic", "openai"],
             "default": "ollama", "help": "ollama = local (free), anthropic = Claude API, openai = OpenAI API"},
            {"key": "llm.model", "prompt": "Model name", "default": "gemma2:2b",
             "help": "For Ollama: gemma2:2b, qwen2.5, llama3.1, etc. For Anthropic: claude-sonnet-4-20250514",
             "depends_on": {"llm.provider": ["ollama", "anthropic", "openai"]}},
            {"key": "llm.base_url", "prompt": "API base URL", "default": "http://localhost:11434/v1",
             "help": "Ollama default. Change for remote GPU or other providers.",
             "depends_on": {"llm.provider": ["ollama", "openai"]}},
            {"key": "anthropic_api_key", "prompt": "Anthropic API Key", "secret": True,
             "env": "ANTHROPIC_API_KEY", "help": "Get from: https://console.anthropic.com/settings/keys",
             "depends_on": {"llm.provider": ["anthropic"]}},
            {"key": "llm.api_key", "prompt": "OpenAI API Key", "secret": True,
             "depends_on": {"llm.provider": ["openai"]}},
        ]
    },
    {
        "title": "� Telegram Bot (remote access)",
        "description": "Interact with EX Claw via Telegram from anywhere",
        "optional": True,
        "items": [
            {"key": "telegram.bot_token", "prompt": "Telegram Bot Token", "secret": True,
             "env": "TELEGRAM_BOT_TOKEN", "help": "Create a bot via @BotFather on Telegram to get a token"},
        ]
    },
    {
        "title": "�🔧 GitHub (PR reviews, issues, CI)",
        "description": "Needed for: pr_review, bug_bisect, flaky_tests, dep_scan jobs",
        "optional": True,
        "items": [
            {"key": "tools.github.token", "prompt": "GitHub Token", "secret": True,
             "env": "GITHUB_TOKEN", "help": "Get from: https://github.com/settings/tokens → Fine-grained tokens"},
        ]
    },
    {
        "title": "📊 Monitoring — Datadog",
        "description": "Needed for: daily_summary, post_deploy jobs",
        "optional": True,
        "items": [
            {"key": "tools.datadog.api_key", "prompt": "Datadog API Key", "secret": True, "env": "DATADOG_API_KEY"},
            {"key": "tools.datadog.app_key", "prompt": "Datadog App Key", "secret": True, "env": "DATADOG_APP_KEY"},
        ]
    },
    {
        "title": "☁️  AWS (ECS, CloudWatch, Cost Explorer)",
        "description": "Needed for: infrastructure management",
        "optional": True,
        "items": [
            {"key": "tools.aws.access_key_id", "prompt": "AWS Access Key ID", "secret": True, "env": "AWS_ACCESS_KEY_ID"},
            {"key": "tools.aws.secret_access_key", "prompt": "AWS Secret Key", "secret": True, "env": "AWS_SECRET_ACCESS_KEY"},
            {"key": "tools.aws.region", "prompt": "AWS Region", "default": "us-east-1"},
        ]
    },
    {
        "title": "🗃️  Database (SQL queries, schema)",
        "description": "Supports PostgreSQL, MySQL, SQLite",
        "optional": True,
        "items": [
            {"key": "tools.database.connections.default", "prompt": "Database URL",
             "help": "e.g. postgresql://user:pass@localhost:5432/mydb", "env": "DATABASE_URL"},
        ]
    },
    {
        "title": "🎫 Jira (ticket management)",
        "description": "Needed for: dep_scan auto-ticketing",
        "optional": True,
        "items": [
            {"key": "tools.jira.url", "prompt": "Jira URL", "help": "e.g. https://company.atlassian.net", "env": "JIRA_URL"},
            {"key": "tools.jira.email", "prompt": "Jira Email", "env": "JIRA_EMAIL"},
            {"key": "tools.jira.token", "prompt": "Jira API Token", "secret": True, "env": "JIRA_TOKEN"},
        ]
    },
    {
        "title": "💬 Slack (notifications, alerts)",
        "description": "Needed for: daily_summary, post_deploy alerts",
        "optional": True,
        "items": [
            {"key": "tools.slack.webhook_url", "prompt": "Slack Webhook URL",
             "help": "Get from: Slack App → Incoming Webhooks", "env": "SLACK_WEBHOOK_URL"},
        ]
    },
]


def _set_nested(d: dict, key_path: str, value: str):
    """Set a nested dict value using dot notation."""
    keys = key_path.split(".")
    target = d
    for k in keys[:-1]:
        target = target.setdefault(k, {})
    target[keys[-1]] = value


def _get_nested(d: dict, key_path: str, default=""):
    """Get a nested dict value using dot notation."""
    keys = key_path.split(".")
    target = d
    for k in keys:
        if isinstance(target, dict) and k in target:
            target = target[k]
        else:
            return default
    return target


def run_setup(config: dict = None) -> dict:
    """Run the interactive setup wizard. Returns updated config dict."""
    import yaml

    console.print(Panel(Text(WELCOME_ART, style="bold cyan"), border_style="cyan", padding=(0, 2)))
    console.print("[bold]Welcome to EX Claw setup![/bold]\n")
    console.print("This wizard will help you configure your API keys and tools.")
    console.print("Press [cyan]Enter[/cyan] to accept defaults, type a value to set it,")
    console.print("or type [dim]skip[/dim] to skip optional sections.\n")

    if config is None:
        from config.loader import load_config
        config = load_config()

    collected = {}  # track what was set in this run

    for step in SETUP_STEPS:
        title = step["title"]
        is_optional = step.get("optional", False)

        console.print(f"\n{'─' * 50}")
        console.print(f"[bold]{title}[/bold]")
        if step.get("description"):
            console.print(f"[dim]{step['description']}[/dim]")

        # Ask if they want to set up optional sections
        if is_optional:
            if not Confirm.ask(f"  Configure {title.split('—')[-1].split('(')[0].strip()}?", default=False):
                console.print("  [dim]⏭  Skipped[/dim]")
                continue

        for item in step["items"]:
            key = item["key"]

            # Check dependencies
            depends = item.get("depends_on", {})
            skip = False
            for dep_key, dep_values in depends.items():
                current_val = collected.get(dep_key, _get_nested(config, dep_key, ""))
                if current_val not in dep_values:
                    skip = True
                    break
            if skip:
                continue

            # Check if already set via env var
            env_var = item.get("env", "")
            env_val = os.environ.get(env_var, "") if env_var else ""

            # Get current value
            current = _get_nested(config, key, "")
            default = item.get("default", "")
            is_secret = item.get("secret", False)

            # Build prompt
            prompt_text = f"  {item['prompt']}"
            if item.get("help"):
                console.print(f"  [dim]{item['help']}[/dim]")
            if env_val:
                masked = env_val[:4] + "****" if len(env_val) > 4 else "****"
                console.print(f"  [green]Found in env ${env_var}: {masked}[/green]")
                collected[key] = env_val
                _set_nested(config, key, env_val)
                continue
            if item.get("choices"):
                choice_text = " | ".join(item["choices"])
                prompt_text += f" [{choice_text}]"

            # Show current if exists
            display_default = default
            if current and not is_secret:
                display_default = current
            elif current and is_secret:
                display_default = current[:4] + "****" if len(current) > 4 else ""

            try:
                if is_secret:
                    value = Prompt.ask(prompt_text, default=display_default or "", password=True)
                else:
                    value = Prompt.ask(prompt_text, default=display_default or "")
            except (EOFError, KeyboardInterrupt):
                console.print("\n[yellow]Setup cancelled.[/yellow]")
                return config

            if value and value != display_default:
                _set_nested(config, key, value)
                collected[key] = value
            elif not value and default:
                _set_nested(config, key, default)
                collected[key] = default

    # Save config
    console.print(f"\n{'─' * 50}")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False)
    console.print(f"\n[green]✓ Config saved to {CONFIG_FILE}[/green]")

    # Show summary
    console.print("\n[bold]Setup Complete! Here's your tool status:[/bold]\n")
    from tools import validate_all_tools
    status = validate_all_tools(config)
    for mod, (enabled, missing) in sorted(status.items()):
        if enabled:
            console.print(f"  [green]✓[/green] {mod:15} [dim]ready[/dim]")
        else:
            console.print(f"  [red]✗[/red] {mod:15} [dim red]missing: {', '.join(missing)}[/dim red]")

    console.print(f"\n[bold cyan]You're all set! Try:[/bold cyan]")
    console.print(f'  [green]exclaw "list the files in this directory"[/green]')
    console.print(f'  [green]exclaw "audit https://example.com for SEO"[/green]')
    console.print(f'  [green]exclaw jobs list[/green]\n')

    return config


def check_first_run():
    """Check if this is the first run and prompt for setup."""
    if not CONFIG_FILE.exists():
        console.print("[yellow]First run detected — no config found.[/yellow]")
        if sys.stdin.isatty():
            run_setup()
        else:
            console.print(f"[dim]Run 'exclaw setup' to configure. Using defaults for now.[/dim]")
