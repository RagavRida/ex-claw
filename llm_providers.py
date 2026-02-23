"""LLM provider abstraction — supports Anthropic, Ollama, and OpenAI-compatible APIs.

Keeps provider-specific logic out of clawd.py (which stays under 150 lines).
"""
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class LLMResponse:
    """Unified response from any LLM provider."""
    text_blocks: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)  # [{id, name, input}]
    stop_reason: str = "end_turn"  # "end_turn" or "tool_use"
    raw: Any = None


def _convert_tools_to_openai(tools: list[dict]) -> list[dict]:
    """Convert Anthropic tool schema to OpenAI function-calling format."""
    return [{"type": "function", "function": {
        "name": t["name"], "description": t.get("description", ""),
        "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
    }} for t in tools]


def _build_tool_prompt(tools: list[dict]) -> str:
    """Build a text description of tools for models without native function calling."""
    if not tools:
        return ""
    lines = [
        "\n\n## TOOLS",
        "You MUST use tools to complete tasks. Do NOT describe what you would do — actually call the tool.",
        "To call a tool, output EXACTLY this format (nothing else on those lines):",
        "",
        "```tool_call",
        '{"tool": "TOOL_NAME", "arguments": {"param": "value"}}',
        "```",
        "",
        "IMPORTANT RULES:",
        "- You MUST output a tool_call block to use a tool. Just mentioning the tool name does nothing.",
        "- Call ONE tool at a time, then wait for the result.",
        "- After getting results, you may call another tool or summarize.",
        "",
        "Example — to list files, output exactly:",
        "```tool_call",
        '{"tool": "list_directory", "arguments": {"path": "."}}',
        "```",
        "",
        "Available tools:",
    ]
    for t in tools:
        params = t.get("input_schema", {}).get("properties", {})
        required = t.get("input_schema", {}).get("required", [])
        param_parts = []
        for pname, pinfo in params.items():
            req = "*" if pname in required else ""
            param_parts.append(f"{pname}{req}:{pinfo.get('type', '?')}")
        params_str = ", ".join(param_parts) if param_parts else "none"
        lines.append(f"  - {t['name']}({params_str}) — {t.get('description', '')}")
    return "\n".join(lines)


def _parse_tool_calls_from_text(text: str, available_tools: set) -> tuple[str, list[dict]]:
    """Parse tool calls from text output when model doesn't support native function calling."""
    tool_calls = []
    clean_text = text

    # Pattern 1: ```tool_call\n{...}\n```
    pattern1 = r'```tool_call\s*\n(.*?)\n```'
    for match in re.finditer(pattern1, text, re.DOTALL):
        try:
            data = json.loads(match.group(1).strip())
            name = data.get("tool", data.get("name", ""))
            args = data.get("arguments", data.get("input", data.get("params", {})))
            if name and name in available_tools:
                tool_calls.append({"id": f"call_{len(tool_calls)}", "name": name, "input": args})
                clean_text = clean_text.replace(match.group(0), "")
        except json.JSONDecodeError:
            pass

    # Pattern 2: ```json\n{"tool": "...", ...}\n```
    pattern2 = r'```(?:json)?\s*\n(\{[^`]*?"tool"[^`]*?\})\n```'
    for match in re.finditer(pattern2, text, re.DOTALL):
        try:
            data = json.loads(match.group(1).strip())
            name = data.get("tool", data.get("name", ""))
            args = data.get("arguments", data.get("input", data.get("params", {})))
            if name and name in available_tools and not any(tc["name"] == name and tc["input"] == args for tc in tool_calls):
                tool_calls.append({"id": f"call_{len(tool_calls)}", "name": name, "input": args})
                clean_text = clean_text.replace(match.group(0), "")
        except json.JSONDecodeError:
            pass

    # Pattern 3: inline JSON {"tool": "...", "arguments": {...}}
    pattern3 = r'\{[^{}]*?"tool"\s*:\s*"(\w+)"[^{}]*?"arguments"\s*:\s*(\{[^{}]*\})[^{}]*\}'
    for match in re.finditer(pattern3, text):
        try:
            name = match.group(1)
            args = json.loads(match.group(2))
            if name in available_tools and not any(tc["name"] == name and tc["input"] == args for tc in tool_calls):
                tool_calls.append({"id": f"call_{len(tool_calls)}", "name": name, "input": args})
                clean_text = clean_text.replace(match.group(0), "")
        except json.JSONDecodeError:
            pass

    return clean_text.strip(), tool_calls


class AnthropicProvider:
    """Claude API via anthropic SDK."""

    def __init__(self, config: dict):
        import anthropic
        api_key = config.get("anthropic_api_key", "") or os.environ.get("ANTHROPIC_API_KEY", "")
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = config.get("llm", {}).get("model", "claude-sonnet-4-20250514")

    def chat(self, system: str, messages: list, tools: list) -> LLMResponse:
        response = self.client.messages.create(
            model=self.model, max_tokens=8192,
            system=system, tools=tools, messages=messages,
        )
        resp = LLMResponse(raw=response)
        for block in response.content:
            if hasattr(block, "text"):
                resp.text_blocks.append(block.text)
            elif block.type == "tool_use":
                resp.tool_calls.append({"id": block.id, "name": block.name, "input": block.input})
        resp.stop_reason = "tool_use" if response.stop_reason == "tool_use" else "end_turn"
        return resp

    def build_assistant_message(self, response: LLMResponse) -> dict:
        return {"role": "assistant", "content": response.raw.content}

    def build_tool_results(self, results: list[dict]) -> dict:
        return {"role": "user", "content": results}

    def format_tool_result(self, tool_call_id: str, content: str) -> dict:
        return {"type": "tool_result", "tool_use_id": tool_call_id, "content": content}


class OllamaProvider:
    """Ollama / OpenAI-compatible API with prompt-based fallback for tool calling."""

    def __init__(self, config: dict):
        llm_cfg = config.get("llm", {})
        self.base_url = llm_cfg.get("base_url", "http://localhost:11434/v1")
        self.model = llm_cfg.get("model", "gemma2:2b")
        self.api_key = llm_cfg.get("api_key", "ollama")
        self._supports_tools = None  # auto-detect on first call
        self._tool_names: set[str] = set()

    def _call_api(self, messages: list, tools: list = None) -> dict:
        """Make the actual API call."""
        payload = {"model": self.model, "messages": messages, "temperature": 0.1}
        if tools:
            payload["tools"] = tools
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            timeout=600.0,
        )
        resp.raise_for_status()
        return resp.json()

    def chat(self, system: str, messages: list, tools: list) -> LLMResponse:
        self._tool_names = {t["name"] for t in tools} if tools else set()

        # Build the system message — inject tool descriptions for prompt-based fallback
        system_with_tools = system
        use_native_tools = False

        if tools and self._supports_tools is not False:
            # Try native function calling first
            try:
                openai_tools = _convert_tools_to_openai(tools)
                openai_messages = self._build_messages(system, messages)
                data = self._call_api(openai_messages, openai_tools)
                self._supports_tools = True
                use_native_tools = True
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 400:
                    self._supports_tools = False
                    # Fall through to prompt-based mode
                else:
                    raise

        if not use_native_tools:
            # Prompt-based tool calling
            system_with_tools = system + _build_tool_prompt(tools)
            openai_messages = self._build_messages(system_with_tools, messages)
            data = self._call_api(openai_messages)

        # Parse the response
        response = LLMResponse(raw=data)
        choice = data.get("choices", [{}])[0]
        message = choice.get("message", {})
        text_content = message.get("content", "") or ""

        if use_native_tools:
            # Parse native tool calls
            native_calls = message.get("tool_calls", [])
            if native_calls:
                response.stop_reason = "tool_use"
                for tc in native_calls:
                    func = tc.get("function", {})
                    try:
                        args = json.loads(func.get("arguments", "{}"))
                    except json.JSONDecodeError:
                        args = {}
                    response.tool_calls.append({
                        "id": tc.get("id", f"call_{len(response.tool_calls)}"),
                        "name": func.get("name", ""), "input": args,
                    })
            if text_content:
                response.text_blocks.append(text_content)
        else:
            # Parse tool calls from text
            clean_text, parsed_calls = _parse_tool_calls_from_text(text_content, self._tool_names)
            if clean_text:
                response.text_blocks.append(clean_text)
            if parsed_calls:
                response.tool_calls = parsed_calls
                response.stop_reason = "tool_use"

        if response.stop_reason != "tool_use":
            response.stop_reason = "end_turn"

        return response

    def _build_messages(self, system: str, messages: list) -> list:
        """Convert internal messages to OpenAI format."""
        openai_messages = [{"role": "system", "content": system}]

        for msg in messages:
            role = msg["role"]
            content = msg.get("content", "")

            if role == "assistant":
                if isinstance(content, str):
                    openai_messages.append({"role": "assistant", "content": content})
                elif isinstance(content, dict):
                    # Our own stored format
                    openai_messages.append({"role": "assistant", "content": content.get("content", "")})
                elif isinstance(content, list):
                    text_parts = []
                    for block in content:
                        if hasattr(block, "text"):
                            text_parts.append(block.text)
                    openai_messages.append({"role": "assistant", "content": "\n".join(text_parts) or ""})
                else:
                    openai_messages.append({"role": "assistant", "content": str(content)})

            elif role == "user":
                if isinstance(content, str):
                    openai_messages.append({"role": "user", "content": content})
                elif isinstance(content, list):
                    # Tool results — include as user message with context
                    result_text = []
                    for item in content:
                        if isinstance(item, dict):
                            tc_content = item.get("content", "")
                            result_text.append(f"Tool result: {tc_content}")
                    if result_text:
                        openai_messages.append({"role": "user", "content": "\n".join(result_text)})
                else:
                    openai_messages.append({"role": "user", "content": str(content)})

        return openai_messages

    def build_assistant_message(self, response: LLMResponse) -> dict:
        text = "\n".join(response.text_blocks) or ""
        return {"role": "assistant", "content": text}

    def build_tool_results(self, results: list[dict]) -> dict:
        return {"role": "user", "content": results}

    def format_tool_result(self, tool_call_id: str, content: str) -> dict:
        return {"type": "tool_result", "tool_use_id": tool_call_id, "content": content}


def get_provider(config: dict):
    """Factory: return the right LLM provider based on config."""
    provider = config.get("llm", {}).get("provider", "").lower()

    if not provider:
        api_key = config.get("anthropic_api_key", "") or os.environ.get("ANTHROPIC_API_KEY", "")
        provider = "anthropic" if api_key else "ollama"

    if provider == "anthropic":
        return AnthropicProvider(config)
    else:
        return OllamaProvider(config)
