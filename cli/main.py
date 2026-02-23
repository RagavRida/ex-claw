"""Click CLI entry point for EX Claw."""
import click
from pathlib import Path
from rich.console import Console

console = Console()


class ClawdGroup(click.Group):
    """Custom group that treats unrecognized args as prompt text."""
    def parse_args(self, ctx, args):
        # If first arg looks like a prompt (not a subcommand), store it
        if args and args[0] not in self.commands and not args[0].startswith("-"):
            ctx.ensure_object(dict)
            ctx.obj["prompt"] = args.pop(0)
        return super().parse_args(ctx, args)


@click.group(cls=ClawdGroup, invoke_without_command=True)
@click.option("--job", "-j", help="Run a pre-built job (e.g., pr_review, bug_bisect)")
@click.option("--persona", "-p", default="auto", help="Persona: auto, backend, frontend, devops, data, seo")
@click.option("--auto", "auto_approve", flag_value="full", help="Auto-approve ALL tool calls (including writes)")
@click.option("--ask", "auto_approve", flag_value="none", help="Ask before every tool call")
@click.option("--env", "environment", default=None, help="Environment: dev, staging, prod")
@click.option("--repo", default=None, help="GitHub repo (org/repo)")
@click.option("--repo-path", default=None, help="Local repo path")
@click.option("--pr", "pr_number", type=int, default=None, help="PR number")
@click.option("--good", "good_commit", default=None, help="Good commit (for bug_bisect)")
@click.option("--bad", "bad_commit", default=None, help="Bad commit (for bug_bisect)")
@click.option("--symptom", default=None, help="Bug symptom (for bug_bisect)")
@click.option("--test-name", default=None, help="Test name (for test_failure)")
@click.option("--files", default=None, help="Comma-separated file list (for generate_tests)")
@click.option("--services", default=None, help="Comma-separated service list (for daily_summary)")
@click.option("--service", default=None, help="Service name (for post_deploy)")
@click.option("--slack-channel", default=None, help="Slack channel (for daily_summary)")
@click.option("--branch", default="main", help="Branch name")
@click.option("--days", type=int, default=14, help="Number of days (for flaky_tests)")
@click.option("--baseline-error-rate", type=float, default=None)
@click.option("--baseline-p99", type=float, default=None)
@click.pass_context
def cli(ctx, job, persona, auto_approve, environment, repo, repo_path,
        pr_number, good_commit, bad_commit, symptom, test_name, files, services,
        service, slack_channel, branch, days, baseline_error_rate, baseline_p99):
    """EX Claw — AI agent for software engineering workflows."""
    if ctx.invoked_subcommand is not None:
        return

    # First-run check — auto-launch setup if no config exists
    from cli.setup import check_first_run
    check_first_run()

    ctx.ensure_object(dict)
    prompt = ctx.obj.get("prompt", "")

    if not prompt and not job:
        click.echo(ctx.get_help())
        return

    auto_approve = auto_approve or "read_only"  # Natural language by default — auto-run reads, ask for writes

    # Set job kwargs from CLI args
    if job:
        from jobs import JOB_REGISTRY
        if job in JOB_REGISTRY:
            j = JOB_REGISTRY[job]
            if repo: j.repo = repo
            if repo_path: j.repo = repo_path
            if pr_number: j.pr_number = pr_number
            if good_commit: j.good_commit = good_commit
            if bad_commit: j.bad_commit = bad_commit
            if symptom: j.symptom = symptom
            if test_name: j.test_name = test_name
            if files: j.changed_files = files.split(",")
            if services: j.services = services.split(",")
            if service: j.service = service
            if environment: j.environment = environment

    from config.loader import load_config
    config = load_config()
    if environment:
        config.setdefault("defaults", {})["environment"] = environment

    from exclaw_core import exclaw
    exclaw(prompt=prompt or "", persona=persona, auto_approve=auto_approve, job=job, config=config)


@cli.group()
def jobs():
    """Manage pre-built SE workflow jobs."""
    pass


@jobs.command("list")
def jobs_list():
    """List all available jobs."""
    from jobs import JOB_REGISTRY
    from cli.display import print_jobs
    print_jobs(JOB_REGISTRY)


@jobs.command("run")
@click.argument("name")
@click.option("--arg", "-a", multiple=True, help="Job arguments as key=value")
@click.option("--persona", "-p", default="backend")
@click.option("--auto", "auto_approve", flag_value="full")
@click.option("--auto-read", "auto_approve", flag_value="read_only")
def jobs_run(name, arg, persona, auto_approve):
    """Run a specific job with arguments."""
    from jobs import JOB_REGISTRY
    if name not in JOB_REGISTRY:
        console.print(f"[red]Unknown job: {name}[/red]")
        console.print(f"Available: {', '.join(JOB_REGISTRY.keys())}")
        return

    job = JOB_REGISTRY[name]
    for a in arg:
        if "=" in a:
            k, v = a.split("=", 1)
            if hasattr(job, k):
                setattr(job, k, v)

    from exclaw_core import exclaw
    exclaw(prompt="", persona=persona, auto_approve=auto_approve or "none", job=name)


@cli.group()
def daemon():
    """Manage the EX Claw daemon."""
    pass


@daemon.command("start")
@click.option("--port", "-p", default=8000, type=int)
@click.option("--host", default="0.0.0.0")
def daemon_start(port, host):
    """Start the webhook daemon server."""
    from daemon.server import start_server
    start_server(host=host, port=port)


@cli.command()
@click.option("--last", "-n", default=10, type=int, help="Number of entries to show")
def history(last):
    """Show recent agent run history."""
    from pathlib import Path
    import json
    history_dir = Path.home() / ".clawd" / "history"
    if not history_dir.exists():
        console.print("[dim]No history yet.[/dim]")
        return
    files = sorted(history_dir.glob("*.json"), reverse=True)[:last]
    for f in files:
        with open(f) as fh:
            data = json.load(fh)
        ts = data.get("timestamp", "?")[:19]
        job = data.get("job", "-")
        prompt = data.get("prompt", "")[:60]
        tools_n = len(data.get("tools_called", []))
        console.print(f"  [cyan]{ts}[/cyan]  job={job or '-':15}  tools={tools_n:2}  {prompt}")


@cli.group()
def config():
    """Manage EX Claw configuration."""
    pass


@config.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key, value):
    """Set a configuration value (dot notation: tools.github.token)."""
    from config.loader import set_config_value
    set_config_value(key, value)
    console.print(f"[green]Set {key}[/green]")


@config.command("show")
def config_show():
    """Show current configuration (secrets masked)."""
    from config.loader import load_config
    import yaml
    cfg = load_config()

    def mask(d, depth=0):
        masked = {}
        for k, v in d.items():
            if isinstance(v, dict):
                masked[k] = mask(v, depth + 1)
            elif isinstance(v, str) and any(s in k.lower() for s in ("key", "token", "secret", "password")):
                masked[k] = v[:4] + "****" if v and len(v) > 4 else "(not set)" if not v else "****"
            else:
                masked[k] = v
        return masked
    console.print(yaml.dump(mask(cfg), default_flow_style=False, sort_keys=False))


@config.command("validate")
def config_validate():
    """Validate all credentials and report what's configured vs missing."""
    from tools import TOOL_STATUS
    console.print("\n[bold]Tool Credential Status:[/bold]\n")
    for modname, (enabled, missing) in sorted(TOOL_STATUS.items()):
        if enabled:
            console.print(f"  [green]✓[/green] {modname:15} [dim](configured)[/dim]")
        else:
            console.print(f"  [red]✗[/red] {modname:15} [dim red](missing: {', '.join(missing)})[/dim red]")
    # Check Anthropic key
    from config.loader import load_config
    import os
    cfg = load_config()
    api_key = cfg.get("anthropic_api_key", "") or os.environ.get("ANTHROPIC_API_KEY", "")
    if api_key:
        console.print(f"\n  [green]✓[/green] {'anthropic':15} [dim](API key configured)[/dim]")
    else:
        console.print(f"\n  [red]✗[/red] {'anthropic':15} [dim red](missing: ANTHROPIC_API_KEY)[/dim red]")
    console.print()


@cli.command()
def setup():
    """Interactive setup wizard — configure API keys and tools."""
    from cli.setup import run_setup
    run_setup()


@cli.command()
def telegram():
    """Start the EX Claw Telegram bot."""
    from telegram_bot import run_telegram_bot
    run_telegram_bot()


@cli.group()
def gpu():
    """Manage GPU instance and remote Ollama models."""
    pass


@gpu.command("connect")
@click.argument("url")
@click.option("--model", "-m", default=None, help="Model to use (e.g. qwen2.5:14b)")
def gpu_connect_cmd(url, model):
    """Connect to a remote Ollama GPU instance.

    URL can be: IP address, hostname, or full URL.
    Examples: exclaw gpu connect 34.56.78.90
              exclaw gpu connect gpu.example.com --model qwen2.5:72b
    """
    from cli.gpu import gpu_connect
    gpu_connect(url, model)


@gpu.command("status")
def gpu_status_cmd():
    """Show GPU connection status and available models."""
    from cli.gpu import gpu_status
    gpu_status()


@gpu.command("pull")
@click.argument("model")
@click.option("--url", default=None, help="Remote Ollama URL (uses config if not set)")
def gpu_pull_cmd(model, url):
    """Pull a model on the remote GPU.

    Examples: exclaw gpu pull qwen2.5:14b
              exclaw gpu pull qwen2.5:72b --url http://34.56.78.90:11434
    """
    from cli.gpu import gpu_pull
    gpu_pull(model, url)


@gpu.command("models")
def gpu_models_cmd():
    """Show recommended models for different GPU sizes."""
    from cli.gpu import gpu_models
    gpu_models()


@cli.group()
def skills():
    """Manage custom generated skills."""
    pass


@skills.command("list")
def skills_list_cmd():
    """List all saved custom skills."""
    from skill_generator import list_skills
    from rich.table import Table
    from rich.console import Console
    con = Console()

    items = list_skills()
    if not items:
        con.print("[dim]No custom skills yet. Run EX Claw with a new prompt and it'll auto-generate one![/dim]")
        con.print("[dim]  Example: exclaw \"convert this CSV to markdown table\"[/dim]")
        return

    table = Table(title=f"⚡ Custom Skills ({len(items)})")
    table.add_column("Name", style="cyan")
    table.add_column("Description")
    table.add_column("File", style="dim")

    for s in items:
        table.add_row(s["name"], s["description"], Path(s["file"]).name)
    con.print(table)


@skills.command("delete")
@click.argument("name")
def skills_delete_cmd(name):
    """Delete a custom skill by name."""
    from skill_generator import delete_skill
    from rich.console import Console
    if delete_skill(name):
        Console().print(f"[green]✅ Deleted skill: {name}[/green]")
    else:
        Console().print(f"[red]Skill '{name}' not found.[/red]")


@skills.command("generate")
@click.argument("description")
def skills_generate_cmd(description):
    """Manually generate a skill from a description."""
    from skill_generator import generate_skill, save_skill
    from llm_providers import get_provider
    from config.loader import load_config
    from rich.console import Console
    con = Console()

    config = load_config()
    provider = get_provider(config)

    con.print(f"[yellow]⚡ Generating skill: {description}[/yellow]")
    data = generate_skill(description, provider)
    if data:
        filepath = save_skill(data)
        con.print(f"[green]✅ Created: {data['name']}[/green]")
        con.print(f"[dim]   {data['description']}[/dim]")
        con.print(f"[dim]   Saved to: {filepath}[/dim]")
    else:
        con.print("[red]Failed to generate skill.[/red]")


if __name__ == "__main__":
    cli()
