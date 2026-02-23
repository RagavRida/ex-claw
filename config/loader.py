"""Configuration loader for EX Claw."""
import os
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG_PATH = Path.home() / ".exclaw" / "config.yaml"

_DEFAULTS = {
    "anthropic_api_key": "",
    "llm": {"provider": "ollama", "model": "gemma2:2b", "base_url": "http://localhost:11434/v1", "api_key": "ollama"},
    "defaults": {"persona": "backend", "environment": "dev", "auto_approve": "none"},
    "security": {"allowed_paths": [], "github_webhook_secret": "", "daemon_api_key": ""},
    "tools": {
        "github": {"token": ""},
        "datadog": {"api_key": "", "app_key": "", "site": "datadoghq.com"},
        "aws": {"profile": "default", "region": "us-east-1", "access_key_id": "", "secret_access_key": ""},
        "database": {"connections": {"default": "", "readonly": ""}},
        "jira": {"url": "", "email": "", "token": ""},
        "slack": {"bot_token": "", "webhook_url": ""},
        "pagerduty": {"api_key": ""},
    },
    "history": {"enabled": True, "max_entries": 500},
}

# Env var → config key mapping for automatic override
_ENV_OVERRIDES = {
    "ANTHROPIC_API_KEY": ["anthropic_api_key"],
    "LLM_PROVIDER": ["llm", "provider"],
    "LLM_MODEL": ["llm", "model"],
    "LLM_BASE_URL": ["llm", "base_url"],
    "LLM_API_KEY": ["llm", "api_key"],
    "GITHUB_TOKEN": ["tools", "github", "token"],
    "DATADOG_API_KEY": ["tools", "datadog", "api_key"],
    "DATADOG_APP_KEY": ["tools", "datadog", "app_key"],
    "AWS_ACCESS_KEY_ID": ["tools", "aws", "access_key_id"],
    "AWS_SECRET_ACCESS_KEY": ["tools", "aws", "secret_access_key"],
    "AWS_DEFAULT_REGION": ["tools", "aws", "region"],
    "JIRA_URL": ["tools", "jira", "url"],
    "JIRA_EMAIL": ["tools", "jira", "email"],
    "JIRA_TOKEN": ["tools", "jira", "token"],
    "SLACK_WEBHOOK_URL": ["tools", "slack", "webhook_url"],
    "SLACK_BOT_TOKEN": ["tools", "slack", "bot_token"],
    "DATABASE_URL": ["tools", "database", "connections", "default"],
    "PAGERDUTY_API_KEY": ["tools", "pagerduty", "api_key"],
}


def _deep_merge(base: dict, override: dict) -> dict:
    merged = base.copy()
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _set_nested(d: dict, keys: list[str], value: str) -> None:
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    d[keys[-1]] = value


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load config from YAML file, merge with defaults and env vars."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    config = _DEFAULTS.copy()
    if config_path.exists():
        with open(config_path, "r") as f:
            file_config = yaml.safe_load(f) or {}
        config = _deep_merge(config, file_config)
    # Apply env var overrides
    for env_var, key_path in _ENV_OVERRIDES.items():
        val = os.environ.get(env_var, "")
        if val:
            _set_nested(config, key_path, val)
    return config


def save_config(config: dict[str, Any], path: str | Path | None = None) -> None:
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config_path, "w") as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False)


def set_config_value(key: str, value: str, path: str | Path | None = None) -> None:
    config = load_config(path)
    keys = key.split(".")
    target = config
    for k in keys[:-1]:
        if k not in target or not isinstance(target[k], dict):
            target[k] = {}
        target = target[k]
    if value.lower() in ("true", "yes"):
        target[keys[-1]] = True
    elif value.lower() in ("false", "no"):
        target[keys[-1]] = False
    elif value.isdigit():
        target[keys[-1]] = int(value)
    else:
        target[keys[-1]] = value
    save_config(config, path)


def get_config() -> dict[str, Any]:
    return load_config()
