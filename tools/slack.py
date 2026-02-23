"""Slack tools — real slack-sdk. Post messages, alerts, list channels."""
import os
import httpx
from config.validator import validate

# Either bot_token or webhook_url required
REQUIRES = ["tools.slack.webhook_url"]

def _get_bot_token():
    from config.loader import load_config
    cfg = load_config()
    return os.environ.get("SLACK_BOT_TOKEN", "") or cfg.get("tools", {}).get("slack", {}).get("bot_token", "")

def _get_webhook_url():
    from config.loader import load_config
    cfg = load_config()
    return os.environ.get("SLACK_WEBHOOK_URL", "") or cfg.get("tools", {}).get("slack", {}).get("webhook_url", "")

SCHEMAS = [
    {"name": "slack_post_message", "description": "Post a message to a Slack channel. Uses Bot API if bot_token configured, otherwise webhook.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {
         "channel": {"type": "string", "description": "Channel name or ID (required for Bot API, ignored for webhook)"},
         "text": {"type": "string", "description": "Message text"},
         "blocks": {"type": "array", "description": "Optional Slack Block Kit blocks for rich formatting"}
     }, "required": ["text"]}},
    {"name": "slack_post_alert", "description": "Post a color-coded alert to Slack with title, severity, description, and link.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {
         "channel": {"type": "string"}, "title": {"type": "string"},
         "severity": {"type": "string", "description": "critical, warning, or info"},
         "description": {"type": "string"}, "link": {"type": "string"}
     }, "required": ["title", "severity", "description"]}},
    {"name": "slack_list_channels", "description": "List Slack channels (requires bot_token).", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
]

def execute_slack_post_message(text: str, channel: str = "", blocks: list = None) -> str:
    try:
        bot_token = _get_bot_token()
        if bot_token:
            from slack_sdk import WebClient
            client = WebClient(token=bot_token)
            kwargs = {"channel": channel or "#general", "text": text}
            if blocks:
                kwargs["blocks"] = blocks
            resp = client.chat_postMessage(**kwargs)
            return f"Message posted to {channel or '#general'} (ts: {resp.get('ts', '?')})"
        else:
            webhook = _get_webhook_url()
            if not webhook:
                return "ERROR: No Slack bot_token or webhook_url configured."
            payload = {"text": text}
            if blocks:
                payload["blocks"] = blocks
            resp = httpx.post(webhook, json=payload, timeout=10)
            if resp.status_code == 200:
                return "Message posted via webhook."
            return f"ERROR: Slack webhook returned {resp.status_code}: {resp.text}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_slack_post_alert(title: str, severity: str, description: str,
                              channel: str = "", link: str = "") -> str:
    try:
        color_map = {"critical": "#E01E5A", "warning": "#ECB22E", "info": "#36C5F0"}
        color = color_map.get(severity.lower(), "#808080")
        emoji_map = {"critical": "🔴", "warning": "🟡", "info": "🔵"}
        emoji = emoji_map.get(severity.lower(), "⚪")

        blocks = [
            {"type": "header", "text": {"type": "plain_text", "text": f"{emoji} {title}"}},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*Severity:* {severity.upper()}\n\n{description}"}},
        ]
        if link:
            blocks.append({
                "type": "actions",
                "elements": [{"type": "button", "text": {"type": "plain_text", "text": "View Details"}, "url": link}]
            })

        fallback_text = f"[{severity.upper()}] {title}: {description}"

        bot_token = _get_bot_token()
        if bot_token:
            from slack_sdk import WebClient
            client = WebClient(token=bot_token)
            resp = client.chat_postMessage(
                channel=channel or "#general",
                text=fallback_text,
                blocks=blocks,
                attachments=[{"color": color, "text": ""}],
            )
            return f"Alert posted to {channel or '#general'} (ts: {resp.get('ts', '?')})"
        else:
            webhook = _get_webhook_url()
            if not webhook:
                return "ERROR: No Slack bot_token or webhook_url configured."
            payload = {"text": fallback_text, "blocks": blocks}
            resp = httpx.post(webhook, json=payload, timeout=10)
            if resp.status_code == 200:
                return "Alert posted via webhook."
            return f"ERROR: Slack webhook returned {resp.status_code}: {resp.text}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_slack_list_channels() -> str:
    try:
        bot_token = _get_bot_token()
        if not bot_token:
            return "ERROR: slack_list_channels requires bot_token (not available with webhook_url only)."
        from slack_sdk import WebClient
        client = WebClient(token=bot_token)
        resp = client.conversations_list(types="public_channel", limit=100)
        channels = resp.get("channels", [])
        if not channels:
            return "No channels found."
        lines = ["Slack Channels:\n"]
        for ch in channels:
            members = ch.get("num_members", 0)
            lines.append(f"  #{ch['name']:30} ({members} members)  id: {ch['id']}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
