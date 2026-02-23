"""Approval prompt logic for EX Claw."""
from rich.prompt import Prompt
from cli.display import console, RISK_COLORS, RISK_LABELS
from rich.text import Text


def should_execute(tool_name: str, risk_level: str, auto_approve: str) -> bool:
    """Determine whether a tool call should be executed based on approval policy.

    auto_approve modes:
      - "full"       → execute everything without asking
      - "read_write" → execute read + write, ask for destructive
      - "read_only"  → execute read, ask for write + destructive
      - "none"       → ask for everything
    """
    if auto_approve == "full":
        return True

    if auto_approve == "read_write":
        if risk_level in ("read", "write"):
            return True
        return _ask_approval(tool_name, risk_level)

    if auto_approve == "read_only":
        if risk_level == "read":
            return True
        return _ask_approval(tool_name, risk_level)

    # "none" — ask for everything
    return _ask_approval(tool_name, risk_level)


def _ask_approval(tool_name: str, risk_level: str) -> bool:
    """Prompt user for approval to run a tool."""
    risk_color = RISK_COLORS.get(risk_level, "white")
    risk_label = RISK_LABELS.get(risk_level, "[?]")

    prompt_text = Text()
    prompt_text.append(f"  Run ")
    prompt_text.append(tool_name, style="bold cyan")
    prompt_text.append(" ")
    prompt_text.append(risk_label, style=risk_color)
    prompt_text.append("? [Y/n] ")

    console.print(prompt_text, end="")
    try:
        response = input().strip().lower()
    except (EOFError, KeyboardInterrupt):
        console.print()
        return False

    return response in ("", "y", "yes")


def get_user_input(prompt_str: str = "> ") -> str | None:
    """Get free-form user input. Returns None on empty/EOF."""
    try:
        console.print(Text(prompt_str, style="bold green"), end="")
        user_input = input().strip()
        return user_input if user_input else None
    except (EOFError, KeyboardInterrupt):
        return None
