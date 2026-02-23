"""Auto-discovery of all tool modules with credential validation.

Exports:
  TOOLS     — list of tool schemas for the Claude API (only enabled tools)
  TOOL_MAP  — dict mapping tool_name → execute function
  TOOL_RISK — dict mapping tool_name → risk level
  TOOL_STATUS — dict mapping module_name → (enabled, missing_keys)
"""
import importlib
import pkgutil
from pathlib import Path

from rich.console import Console
from rich.text import Text

from config.validator import check_tool_availability

TOOLS: list[dict] = []
TOOL_MAP: dict[str, callable] = {}
TOOL_RISK: dict[str, str] = {}
TOOL_STATUS: dict[str, tuple[bool, list[str]]] = {}

_console = Console(stderr=True)
_package_dir = Path(__file__).parent

for _importer, _modname, _ispkg in pkgutil.iter_modules([str(_package_dir)]):
    if _modname.startswith("_"):
        continue

    try:
        _module = importlib.import_module(f"tools.{_modname}")
    except Exception as _e:
        TOOL_STATUS[_modname] = (False, [f"import error: {_e}"])
        continue

    # Check credentials
    _requires = getattr(_module, "REQUIRES", [])
    if _requires:
        _available, _missing = check_tool_availability(_requires)
    else:
        _available, _missing = True, []

    TOOL_STATUS[_modname] = (_available, _missing)

    if not _available:
        continue  # Skip tools with missing credentials

    # Register schemas
    if hasattr(_module, "SCHEMAS"):
        for schema in _module.SCHEMAS:
            tool_name = schema["name"]
            TOOLS.append({
                "name": tool_name,
                "description": schema["description"],
                "input_schema": schema["input_schema"],
            })
            TOOL_RISK[tool_name] = schema.get("risk_level", "read")
            fn_name = f"execute_{tool_name}"
            if hasattr(_module, fn_name):
                TOOL_MAP[tool_name] = getattr(_module, fn_name)
            elif hasattr(_module, "execute"):
                TOOL_MAP[tool_name] = _module.execute
    elif hasattr(_module, "SCHEMA"):
        schema = _module.SCHEMA
        tool_name = schema["name"]
        TOOLS.append({
            "name": tool_name,
            "description": schema["description"],
            "input_schema": schema["input_schema"],
        })
        TOOL_RISK[tool_name] = schema.get("risk_level", "read")
        TOOL_MAP[tool_name] = _module.execute


def print_tool_status() -> None:
    """Print a startup status table showing which tools are active."""
    _console.print()
    for modname, (enabled, missing) in sorted(TOOL_STATUS.items()):
        if enabled:
            line = Text()
            line.append("  ✓ ", style="green bold")
            line.append(f"{modname:15}", style="green")
            requires = []
            try:
                mod = importlib.import_module(f"tools.{modname}")
                requires = getattr(mod, "REQUIRES", [])
            except Exception:
                pass
            if requires:
                line.append("(credentials configured)", style="dim")
            else:
                line.append("(no credentials needed)", style="dim")
        else:
            line = Text()
            line.append("  ✗ ", style="red bold")
            line.append(f"{modname:15}", style="red")
            line.append(f"(missing: {', '.join(missing)})", style="dim red")
        _console.print(line)
    _console.print()


def validate_all_tools(config: dict = None) -> dict[str, tuple[bool, list[str]]]:
    """Re-validate all tools against a (possibly new) config. Used by setup wizard."""
    if config is None:
        return dict(TOOL_STATUS)
    from config.validator import check_tool_availability
    status = {}
    for modname in list(TOOL_STATUS.keys()):
        try:
            mod = importlib.import_module(f"tools.{modname}")
            requires = getattr(mod, "REQUIRES", [])
            if requires:
                avail, missing = check_tool_availability(requires, config)
            else:
                avail, missing = True, []
            status[modname] = (avail, missing)
        except Exception as e:
            status[modname] = (False, [str(e)])
    return status
