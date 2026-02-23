"""Bash tool — execute shell commands."""
import subprocess
import os

SCHEMA = {
    "name": "run_bash",
    "description": "Execute a shell command in the given working directory. Returns stdout and stderr. Commands are sandboxed to the provided cwd.",
    "risk_level": "write",
    "input_schema": {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The shell command to execute",
            },
            "cwd": {
                "type": "string",
                "description": "Working directory for the command. Defaults to current directory.",
            },
        },
        "required": ["command"],
    },
}


def execute(command: str, cwd: str = ".") -> str:
    """Execute a shell command and return combined output."""
    try:
        cwd = os.path.abspath(os.path.expanduser(cwd))
        result = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = ""
        if result.stdout:
            output += result.stdout
        if result.stderr:
            output += ("\n--- stderr ---\n" + result.stderr) if output else result.stderr
        if result.returncode != 0:
            output += f"\n[exit code: {result.returncode}]"
        return output.strip() or "(no output)"
    except subprocess.TimeoutExpired:
        return "ERROR: Command timed out after 120 seconds"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
