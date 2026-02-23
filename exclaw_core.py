"""EX Claw — core agent loop.

This file must never exceed 150 lines. All complexity lives in tools/, jobs/, personas/, llm_providers.py.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from cli.display import (
    print_markdown, print_tool_call, print_tool_result,
    print_error, print_welcome, print_skipped,
)
from cli.input import should_execute, get_user_input
from config.loader import load_config
from tools import TOOLS, TOOL_MAP, TOOL_RISK, print_tool_status
from llm_providers import get_provider
from auto_router import auto_route
from skill_generator import load_all_skills, check_and_generate_skill, save_skill, load_skill

BASE_SYSTEM_PROMPT = """You are EX Claw, an AI software engineering agent.

CRITICAL: You MUST use tools to answer questions. Do NOT just describe what you would do.
When asked to analyze, audit, list, or check something — call the appropriate tool immediately.

Rules:
1. Call one tool at a time. Wait for the result.
2. After getting results, summarize them clearly.
3. If a tool errors, explain what happened.
4. For write/destructive operations, flag them before executing."""

PERSONAS_DIR = Path(__file__).parent / "personas"


def _load_persona(name: str) -> str:
    persona_path = PERSONAS_DIR / f"{name}.md"
    if not persona_path.exists():
        return ""
    content = persona_path.read_text().strip()
    if content.startswith("---"):
        end = content.find("---", 3)
        if end != -1:
            content = content[end + 3:].strip()
    return "\n\n" + content


def _save_history(run_data: dict, config: dict) -> None:
    if not config.get("history", {}).get("enabled", True):
        return
    history_dir = Path.home() / ".exclaw" / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    with open(history_dir / f"{ts}.json", "w") as f:
        json.dump(run_data, f, indent=2, default=str)


def exclaw(prompt: str, persona: str = "auto", auto_approve: str = "none",
          job: str | None = None, config: dict | None = None) -> None:
    original_prompt = prompt  # preserve before routing modifies it
    """Core agent loop — auto-routes, generates skills, executes tools."""
    config = config or load_config()
    provider = get_provider(config)

    # Merge built-in tools + user skills
    all_tools = list(TOOLS)
    all_tool_map = dict(TOOL_MAP)
    all_risk = dict(TOOL_RISK)

    # Load saved skills from ~/.exclaw/skills/
    skill_schemas, skill_map, skill_risk = load_all_skills()
    all_tools.extend(skill_schemas)
    all_tool_map.update(skill_map)
    all_risk.update(skill_risk)

    # Auto-route — only use jobs from explicit --job flag, not auto-assigned
    route = auto_route(prompt, provider=provider, explicit_persona=persona, explicit_job=job)
    persona = route["persona"]
    # Don't auto-assign jobs — they replace the prompt and lose the URL
    # Only use job if explicitly passed via --job flag
    prompt = route["prompt"]

    from rich.console import Console
    con = Console()
    con.print(f"  [dim]🧭 routed → persona=[cyan]{persona}[/cyan]  intent=[yellow]{route['intent']}[/yellow]  confidence={route['confidence']}[/dim]")

    # Dynamic skill generation — if no tool fits, create one
    if not job:
        skill_data = check_and_generate_skill(prompt, all_tools, provider)
        if skill_data:
            filepath = Path.home() / ".exclaw" / "skills" / f"{skill_data['name']}.py"
            loaded = load_skill(filepath)
            if loaded:
                name = loaded["schema"]["name"]
                all_tools.append(loaded["schema"])
                all_tool_map[name] = loaded["fn"]
                all_risk[name] = loaded["risk"]
                con.print(f"  [dim]⚡ skill loaded: [cyan]{name}[/cyan]  ({len(all_tools)} tools total)[/dim]")

    system_prompt = BASE_SYSTEM_PROMPT + _load_persona(persona)

    if job:
        from jobs import JOB_REGISTRY
        if job not in JOB_REGISTRY:
            print_error(f"Unknown job: {job}. Run 'exclaw jobs list' to see available jobs.")
            sys.exit(1)
        # Extract URL from original prompt to pass to job
        url_match = re.search(r'https?://\S+', original_prompt)
        url = url_match.group(0) if url_match else ""
        prompt = JOB_REGISTRY[job].build_prompt(url=url, repo=url)

    print_welcome()
    print_tool_status()
    if skill_schemas:
        con.print(f"  [magenta]⚡ {len(skill_schemas)} custom skill(s) loaded[/magenta]\n")

    messages = [{"role": "user", "content": prompt}]
    tools_called = []

    while True:
        response = provider.chat(system_prompt, messages, all_tools)
        for text in response.text_blocks:
            print_markdown(text)
        messages.append(provider.build_assistant_message(response))

        if response.stop_reason == "end_turn":
            user_input = get_user_input()
            if not user_input:
                break
            messages.append({"role": "user", "content": user_input})
            continue

        if response.stop_reason == "tool_use":
            tool_results = []
            for tc in response.tool_calls:
                name, inp, tc_id = tc["name"], tc["input"], tc["id"]
                risk = all_risk.get(name, "read")
                print_tool_call(name, inp, risk)
                if should_execute(name, risk, auto_approve):
                    try:
                        result = all_tool_map[name](**inp)
                    except Exception as e:
                        result = f"ERROR: {type(e).__name__}: {e}"
                    print_tool_result(str(result))
                else:
                    result = "Tool execution skipped by user."
                    print_skipped()
                tools_called.append({"tool": name, "risk": risk})
                tool_results.append(provider.format_tool_result(tc_id, str(result)))
            messages.append(provider.build_tool_results(tool_results))
            continue
        break

    _save_history({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "prompt": prompt, "job": job, "persona": persona,
        "provider": type(provider).__name__,
        "routed_intent": route.get("intent", ""),
        "environment": config.get("defaults", {}).get("environment", "dev"),
        "tools_called": tools_called, "message_count": len(messages),
        "skills_loaded": len(skill_schemas),
    }, config)
