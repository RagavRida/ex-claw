"""Credential validation for EX Claw tools.

Each tool declares REQUIRES = ["tools.github.token", ...].
validate() checks config + env vars and raises ConfigError if missing.
"""
import os
from config.loader import load_config


class ConfigError(Exception):
    """Raised when required configuration is missing."""
    pass


# Env var → config key mapping
ENV_VAR_MAP = {
    "ANTHROPIC_API_KEY": "anthropic_api_key",
    "GITHUB_TOKEN": "tools.github.token",
    "DATADOG_API_KEY": "tools.datadog.api_key",
    "DATADOG_APP_KEY": "tools.datadog.app_key",
    "AWS_ACCESS_KEY_ID": "tools.aws.access_key_id",
    "AWS_SECRET_ACCESS_KEY": "tools.aws.secret_access_key",
    "AWS_DEFAULT_REGION": "tools.aws.region",
    "JIRA_URL": "tools.jira.url",
    "JIRA_EMAIL": "tools.jira.email",
    "JIRA_TOKEN": "tools.jira.token",
    "SLACK_WEBHOOK_URL": "tools.slack.webhook_url",
    "SLACK_BOT_TOKEN": "tools.slack.bot_token",
    "DATABASE_URL": "tools.database.connections.default",
    "PAGERDUTY_API_KEY": "tools.pagerduty.api_key",
}

# Reverse: config key → env var name(s) for instructions
CONFIG_TO_ENV = {}
for env_var, config_key in ENV_VAR_MAP.items():
    CONFIG_TO_ENV.setdefault(config_key, []).append(env_var)


def _get_nested(config: dict, dotted_key: str):
    """Get a value from a nested dict using dot notation."""
    keys = dotted_key.split(".")
    current = config
    for k in keys:
        if not isinstance(current, dict) or k not in current:
            return None
        current = current[k]
    return current if current else None


def _resolve_value(config: dict, config_key: str) -> str | None:
    """Resolve a config key, checking env vars first, then config file."""
    # Check env vars first
    for env_var, mapped_key in ENV_VAR_MAP.items():
        if mapped_key == config_key:
            val = os.environ.get(env_var, "")
            if val:
                return val
    # Fall back to config file
    val = _get_nested(config, config_key)
    return val if val else None


def validate(requires: list[str], tool_name: str = "") -> dict[str, str]:
    """Validate that all required config keys are present.

    Returns a dict of {config_key: resolved_value} for all required keys.
    Raises ConfigError with helpful message if any are missing.
    """
    config = load_config()
    resolved = {}
    missing = []

    for key in requires:
        value = _resolve_value(config, key)
        if value:
            resolved[key] = value
        else:
            env_vars = CONFIG_TO_ENV.get(key, [])
            env_hint = " or ".join(env_vars) if env_vars else ""
            missing.append((key, env_hint))

    if missing:
        lines = [f"Missing credentials for {tool_name or 'tool'}:\n"]
        for key, env_hint in missing:
            lines.append(f"  • {key}")
            if env_hint:
                lines.append(f"    Set in ~/.exclaw/config.yaml or via {env_hint} env var")
            else:
                lines.append(f"    Set in ~/.exclaw/config.yaml")
        lines.append(f"\nRun 'exclaw config show' to see current configuration.")
        raise ConfigError("\n".join(lines))

    return resolved


def check_tool_availability(requires: list[str], config: dict = None) -> tuple[bool, list[str]]:
    """Check if a tool's credentials are available without raising.

    Returns (available: bool, missing_keys: list[str]).
    """
    if config is None:
        config = load_config()
    missing = []
    for key in requires:
        value = _resolve_value(config, key)
        if not value:
            missing.append(key)
    return len(missing) == 0, missing
