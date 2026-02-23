"""Rich terminal display for EX Claw."""
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.syntax import Syntax

console = Console()

RISK_COLORS = {
    "read": "green",
    "write": "yellow",
    "destructive": "red bold",
}

RISK_LABELS = {
    "read": "[READ]",
    "write": "[WRITE]",
    "destructive": "[DESTRUCTIVE]",
}


def print_markdown(text: str) -> None:
    """Render Claude's text response as Markdown."""
    if not text:
        return
    console.print()
    console.print(Markdown(text))
    console.print()


def print_tool_call(tool_name: str, tool_inputs: dict, risk_level: str) -> None:
    """Display a tool call with risk-colored label."""
    risk_color = RISK_COLORS.get(risk_level, "white")
    risk_label = RISK_LABELS.get(risk_level, "[UNKNOWN]")

    label = Text()
    label.append("🔧 ", style="bold")
    label.append(tool_name, style="bold cyan")
    label.append(" ")
    label.append(risk_label, style=risk_color)

    # Format inputs as compact key=value lines
    input_lines = []
    for key, value in tool_inputs.items():
        val_str = str(value)
        if len(val_str) > 200:
            val_str = val_str[:200] + "..."
        input_lines.append(f"  {key}: {val_str}")

    body = "\n".join(input_lines) if input_lines else "  (no inputs)"

    console.print(Panel(
        body,
        title=label,
        border_style=RISK_COLORS.get(risk_level, "white").split()[0],
        padding=(0, 1),
    ))


def print_tool_result(result: str, truncate: int = 500) -> None:
    """Display tool result in dim style, truncated for display."""
    display = result[:truncate] + "..." if len(result) > truncate else result
    console.print(Text(display, style="dim"))
    console.print()


def print_error(message: str) -> None:
    """Display an error in red bold."""
    console.print(Text(f"✗ {message}", style="red bold"))


def print_success(message: str) -> None:
    """Display a success message."""
    console.print(Text(f"✓ {message}", style="green bold"))


def print_plan_table(steps: list[dict]) -> None:
    """Display a plan as a table with Step | Risk | Tool | Inputs columns."""
    table = Table(title="Action Plan", show_lines=True)
    table.add_column("Step", style="bold", width=4, justify="center")
    table.add_column("Risk", width=14)
    table.add_column("Tool", style="cyan", width=24)
    table.add_column("Description", style="white")

    for i, step in enumerate(steps, 1):
        risk = step.get("risk", "read")
        risk_color = RISK_COLORS.get(risk, "white")
        risk_label = RISK_LABELS.get(risk, "[?]")
        table.add_row(
            str(i),
            Text(risk_label, style=risk_color),
            step.get("tool", "—"),
            step.get("description", ""),
        )

    console.print(table)


def print_welcome() -> None:
    """Display welcome banner."""
    banner = Text()
    banner.append("EX Claw", style="bold cyan")
    banner.append(" — AI-powered software engineering agent", style="dim")
    console.print(Panel(banner, border_style="cyan", padding=(0, 1)))


def print_job_list(jobs_list: list[dict]) -> None:
    """Display available jobs as a table."""
    table = Table(title="Available Jobs")
    table.add_column("Name", style="bold cyan")
    table.add_column("Description", style="white")
    table.add_column("Tools", style="dim")

    for job in jobs_list:
        table.add_row(
            job["name"],
            job["description"],
            ", ".join(job.get("required_tools", [])[:3]) + ("..." if len(job.get("required_tools", [])) > 3 else ""),
        )

    console.print(table)


def print_jobs(registry: dict) -> None:
    """Display jobs from JOB_REGISTRY dict."""
    jobs_list = [
        {"name": j.name, "description": j.description, "required_tools": j.required_tools}
        for j in registry.values()
    ]
    if not jobs_list:
        console.print("[dim]No jobs found.[/dim]")
        return
    print_job_list(jobs_list)


def print_skipped() -> None:
    """Indicate a tool call was skipped by the user."""
    console.print(Text("  ⏭  skipped by user", style="yellow italic"))
    console.print()
