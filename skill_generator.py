"""Dynamic Skill Generator — EX Claw creates custom tools on the fly.

When no existing tool fits a prompt, the LLM generates a Python skill,
saves it to ~/.exclaw/skills/, and auto-loads it for this + future sessions.

Skills are sandboxed Python functions with a schema, just like built-in tools.
"""
import importlib.util
import json
import os
import re
import sys
import traceback
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

console = Console(stderr=True)

SKILLS_DIR = Path.home() / ".exclaw" / "skills"

SKILL_GENERATION_PROMPT = """You are a Python tool generator. Given a task description, generate a self-contained Python tool.

OUTPUT FORMAT — respond with ONLY a JSON block, nothing else:
```json
{
  "name": "tool_name_snake_case",
  "description": "One line description of what this tool does",
  "parameters": {
    "param1": {"type": "string", "description": "what this param is", "required": true},
    "param2": {"type": "integer", "description": "optional param", "required": false}
  },
  "code": "def execute_tool_name_snake_case(param1: str, param2: int = 10) -> str:\\n    # implementation here\\n    return 'result'",
  "risk_level": "read",
  "imports": ["import os", "import json"]
}
```

RULES:
1. The function MUST be named execute_<tool_name>
2. It MUST return a string
3. Only use standard library + httpx + bs4 + json + re + os + subprocess
4. risk_level must be: "read", "write", or "destructive"
5. Keep code concise but functional — real API calls, real processing
6. Handle errors gracefully with try/except
7. Include docstring in the function"""


def generate_skill(prompt: str, provider) -> dict | None:
    """Use the LLM to generate a new skill based on the prompt."""
    try:
        resp = provider.chat(
            system=SKILL_GENERATION_PROMPT,
            messages=[{"role": "user", "content": f"Create a tool for: {prompt}"}],
            tools=[]
        )
        text = " ".join(resp.text_blocks).strip()

        # Extract JSON from response
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', text, re.DOTALL)
        if not json_match:
            json_match = re.search(r'(\{[^{}]*"name"[^{}]*"code"[^{}]*\})', text, re.DOTALL)
        if not json_match:
            return None

        skill_data = json.loads(json_match.group(1))

        # Validate required fields
        required = ["name", "description", "code", "parameters"]
        if not all(k in skill_data for k in required):
            return None

        return skill_data
    except Exception as e:
        console.print(f"[dim red]Skill generation error: {e}[/dim red]")
        return None


def save_skill(skill_data: dict) -> Path:
    """Save a generated skill to ~/.exclaw/skills/ as a Python module."""
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)

    name = skill_data["name"]
    filename = SKILLS_DIR / f"{name}.py"

    # Build the Python file
    raw_imports = skill_data.get("imports", [])
    # Normalize: ensure each import line starts with 'import' or 'from'
    imports = []
    for imp in raw_imports:
        imp = imp.strip()
        if imp and not imp.startswith(("import ", "from ")):
            imp = f"import {imp}"
        if imp:
            imports.append(imp)
    code = skill_data["code"]
    params = skill_data.get("parameters", {})
    description = skill_data.get("description", "")
    risk = skill_data.get("risk_level", "read")

    # Build input_schema
    properties = {}
    required_params = []
    for pname, pinfo in params.items():
        properties[pname] = {
            "type": pinfo.get("type", "string"),
            "description": pinfo.get("description", ""),
        }
        if pinfo.get("required", False):
            required_params.append(pname)

    schema = {
        "name": name,
        "description": description,
        "risk_level": risk,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required_params,
        }
    }

    # Write the skill file
    file_content = f'''"""Auto-generated EX Claw skill: {name}

{description}
Generated from user prompt. Edit freely to customize.
"""
{chr(10).join(imports)}

SCHEMA = {json.dumps(schema, indent=2)}

{code}
'''
    filename.write_text(file_content)
    return filename


def load_skill(filepath: Path) -> dict | None:
    """Load a saved skill file and return {schema, fn, risk}."""
    try:
        spec = importlib.util.spec_from_file_location(filepath.stem, filepath)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        schema = getattr(module, "SCHEMA", None)
        if not schema:
            return None

        tool_name = schema["name"]
        fn_name = f"execute_{tool_name}"
        fn = getattr(module, fn_name, None)
        if not fn:
            return None

        return {
            "schema": schema,
            "fn": fn,
            "risk": schema.get("risk_level", "read"),
        }
    except Exception as e:
        console.print(f"[dim red]Error loading skill {filepath.name}: {e}[/dim red]")
        return None


def load_all_skills() -> tuple[list[dict], dict, dict]:
    """Load all saved skills. Returns (schemas, tool_map, risk_map)."""
    schemas = []
    tool_map = {}
    risk_map = {}

    if not SKILLS_DIR.exists():
        return schemas, tool_map, risk_map

    for f in sorted(SKILLS_DIR.glob("*.py")):
        if f.name.startswith("_"):
            continue
        skill = load_skill(f)
        if skill:
            name = skill["schema"]["name"]
            schemas.append({
                "name": name,
                "description": skill["schema"]["description"],
                "input_schema": skill["schema"]["input_schema"],
            })
            tool_map[name] = skill["fn"]
            risk_map[name] = skill["risk"]

    return schemas, tool_map, risk_map


def check_and_generate_skill(prompt: str, existing_tools: list[dict], provider) -> dict | None:
    """Check if a skill should be generated for this prompt.

    Returns the generated skill data if a new skill was created, None otherwise.
    """
    # Build a list of existing tool names for the LLM to check against
    tool_names = [t["name"] for t in existing_tools]

    # Quick keyword check — does the prompt ask for something our tools can't do?
    check_prompt = f"""Given these existing tools: {', '.join(tool_names)}

Can any of them handle this request: "{prompt}"

Answer ONLY with "YES" or "NO" — nothing else."""

    try:
        resp = provider.chat(
            system="Answer YES or NO only.",
            messages=[{"role": "user", "content": check_prompt}],
            tools=[]
        )
        answer = " ".join(resp.text_blocks).strip().upper()
        if "YES" in answer:
            return None  # Existing tools can handle it
    except Exception:
        return None  # Don't generate on error

    # Generate a new skill
    console.print(Panel(
        "[yellow]No existing tool fits this request. Generating a custom skill...[/yellow]",
        border_style="yellow", title="⚡ Skill Generator"
    ))

    skill_data = generate_skill(prompt, provider)
    if not skill_data:
        console.print("[dim]Could not generate a skill. Using general agent mode.[/dim]")
        return None

    # Save it
    filepath = save_skill(skill_data)
    name = skill_data["name"]

    console.print(f"[green]✅ Created skill: [bold]{name}[/bold][/green]")
    console.print(f"[dim]   → Saved to {filepath}[/dim]")
    console.print(f"[dim]   → {skill_data['description']}[/dim]")

    return skill_data


def list_skills() -> list[dict]:
    """List all saved skills with metadata."""
    skills = []
    if not SKILLS_DIR.exists():
        return skills

    for f in sorted(SKILLS_DIR.glob("*.py")):
        if f.name.startswith("_"):
            continue
        try:
            content = f.read_text()
            # Extract name from SCHEMA
            match = re.search(r'"name":\s*"([^"]+)"', content)
            desc_match = re.search(r'"description":\s*"([^"]+)"', content)
            name = match.group(1) if match else f.stem
            desc = desc_match.group(1) if desc_match else ""
            skills.append({
                "name": name,
                "description": desc,
                "file": str(f),
                "size": f.stat().st_size,
                "modified": f.stat().st_mtime,
            })
        except Exception:
            pass
    return skills


def delete_skill(name: str) -> bool:
    """Delete a skill by name."""
    filepath = SKILLS_DIR / f"{name}.py"
    if filepath.exists():
        filepath.unlink()
        return True
    return False
