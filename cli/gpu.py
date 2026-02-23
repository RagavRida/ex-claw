"""GPU instance management for EX Claw — connect to remote Ollama on NVIDIA GPUs.

Supports:
  - Connecting to a remote Ollama instance
  - Checking GPU status + available models
  - Pulling models on the remote instance
  - SSH tunnel setup for secure connections
"""
import json
import os
import subprocess
import sys

import httpx
from rich.console import Console
from rich.table import Table

from config.loader import load_config, save_config

console = Console()


def gpu_connect(url: str, model: str = None):
    """Connect EX Claw to a remote Ollama GPU instance."""
    # Normalize URL
    if not url.startswith("http"):
        url = f"http://{url}"
    if not url.endswith("/v1") and ":11434" in url:
        url = url.rstrip("/") + "/v1"
    elif not url.endswith("/v1") and ":" not in url.split("//")[-1]:
        url = url.rstrip("/") + ":11434/v1"

    console.print(f"\n[bold]Connecting to GPU at {url}...[/bold]")

    # Test connection
    try:
        r = httpx.get(url.replace("/v1", "/api/tags"), timeout=10)
        r.raise_for_status()
        data = r.json()
        models = [m["name"] for m in data.get("models", [])]
    except httpx.ConnectError:
        # Try without /v1
        base = url.replace("/v1", "")
        try:
            r = httpx.get(f"{base}/api/tags", timeout=10)
            r.raise_for_status()
            data = r.json()
            models = [m["name"] for m in data.get("models", [])]
        except Exception as e:
            console.print(f"[red]❌ Cannot connect to {url}[/red]")
            console.print(f"[dim]Error: {e}[/dim]")
            console.print("\n[yellow]Make sure:[/yellow]")
            console.print("  1. Ollama is running on the GPU: `ollama serve`")
            console.print("  2. Port 11434 is open / SSH tunnel is active")
            console.print("  3. Firewall allows connections\n")
            console.print("[bold]SSH tunnel example:[/bold]")
            console.print(f"  ssh -L 11434:localhost:11434 user@gpu-ip")
            return
    except Exception as e:
        console.print(f"[red]❌ Connection error: {e}[/red]")
        return

    console.print(f"[green]✅ Connected! Found {len(models)} model(s):[/green]")
    for m in models:
        size = next((mod.get("size", 0) for mod in data.get("models", []) if mod["name"] == m), 0)
        size_gb = size / (1024**3) if size else 0
        console.print(f"  • {m}" + (f" ({size_gb:.1f}GB)" if size_gb else ""))

    # Select model
    if model and model in models:
        selected = model
    elif model and model not in models:
        console.print(f"\n[yellow]Model '{model}' not found. Pulling it...[/yellow]")
        _pull_model(url, model)
        selected = model
    elif models:
        # Pick the largest model available
        selected = models[0]
        for m in models:
            if "72b" in m or "70b" in m:
                selected = m
                break
            elif "34b" in m or "32b" in m:
                selected = m
            elif "14b" in m or "13b" in m and "34b" not in selected:
                selected = m
        console.print(f"\n[cyan]Auto-selected: {selected}[/cyan]")
    else:
        console.print("[yellow]No models found. Pull one:[/yellow]")
        console.print(f"  exclaw gpu pull qwen2.5:14b --url {url}")
        return

    # Save config
    config = load_config()
    config.setdefault("llm", {})
    config["llm"]["provider"] = "ollama"
    config["llm"]["base_url"] = url
    config["llm"]["model"] = selected
    save_config(config)

    console.print(f"\n[green]✅ Config saved![/green]")
    console.print(f"  Provider: ollama (GPU)")
    console.print(f"  Base URL: {url}")
    console.print(f"  Model:    {selected}")
    console.print(f"\n[bold cyan]Ready! Try: exclaw \"audit https://example.com for SEO\"[/bold cyan]")


def gpu_status():
    """Show current GPU connection status and available models."""
    config = load_config()
    llm = config.get("llm", {})
    base_url = llm.get("base_url", "http://localhost:11434/v1")
    model = llm.get("model", "gemma2:2b")
    provider = llm.get("provider", "ollama")

    console.print(f"\n[bold]EX Claw GPU Status[/bold]")
    console.print(f"  Provider: {provider}")
    console.print(f"  Base URL: {base_url}")
    console.print(f"  Model:    {model}")

    # Check connection
    api_base = base_url.replace("/v1", "")
    try:
        r = httpx.get(f"{api_base}/api/tags", timeout=5)
        r.raise_for_status()
        data = r.json()
        models = data.get("models", [])
        console.print(f"\n[green]✅ Ollama is running[/green]")

        if models:
            table = Table(title="Available Models")
            table.add_column("Model", style="cyan")
            table.add_column("Size", justify="right")
            table.add_column("Modified")
            table.add_column("Active", justify="center")

            for m in models:
                name = m["name"]
                size = m.get("size", 0)
                size_str = f"{size / (1024**3):.1f}GB" if size else "?"
                modified = m.get("modified_at", "?")[:10]
                active = "✅" if name == model else ""
                table.add_row(name, size_str, modified, active)
            console.print(table)

        # Try to get GPU info via Ollama's /api/show
        try:
            show_r = httpx.post(f"{api_base}/api/show", json={"name": model}, timeout=5)
            if show_r.status_code == 200:
                show_data = show_r.json()
                details = show_data.get("details", {})
                if details:
                    console.print(f"\n  Model details:")
                    console.print(f"    Family: {details.get('family', '?')}")
                    console.print(f"    Parameters: {details.get('parameter_size', '?')}")
                    console.print(f"    Quantization: {details.get('quantization_level', '?')}")
        except Exception:
            pass

    except httpx.ConnectError:
        console.print(f"\n[red]❌ Cannot connect to {api_base}[/red]")
        is_remote = "localhost" not in base_url and "127.0.0.1" not in base_url
        if is_remote:
            console.print("[yellow]Remote GPU may be offline. Options:[/yellow]")
            console.print("  1. Start the GPU instance")
            console.print("  2. Set up SSH tunnel: ssh -L 11434:localhost:11434 user@gpu-ip")
            console.print("  3. Fall back to local: exclaw config set llm.base_url http://localhost:11434/v1")
        else:
            console.print("[yellow]Start Ollama locally: ollama serve[/yellow]")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
    console.print()


def gpu_pull(model: str, url: str = None):
    """Pull a model on the remote Ollama instance."""
    config = load_config()
    base_url = url or config.get("llm", {}).get("base_url", "http://localhost:11434/v1")
    _pull_model(base_url, model)


def _pull_model(base_url: str, model: str):
    """Pull a model from the Ollama API."""
    api_base = base_url.replace("/v1", "")
    console.print(f"[bold]Pulling {model} on {api_base}...[/bold]")
    console.print("[dim]This may take a while for large models.[/dim]\n")

    try:
        with httpx.stream("POST", f"{api_base}/api/pull",
                          json={"name": model}, timeout=600) as r:
            for line in r.iter_lines():
                if line:
                    try:
                        data = json.loads(line)
                        status = data.get("status", "")
                        if "pulling" in status:
                            total = data.get("total", 0)
                            completed = data.get("completed", 0)
                            if total:
                                pct = int(completed / total * 100)
                                bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
                                console.print(f"\r  {bar} {pct}% — {status}", end="")
                        elif status == "success":
                            console.print(f"\n[green]✅ {model} pulled successfully![/green]")
                    except json.JSONDecodeError:
                        pass
    except Exception as e:
        console.print(f"[red]❌ Pull failed: {e}[/red]")


def gpu_models():
    """List recommended models for different GPU sizes."""
    console.print("\n[bold]Recommended Models by GPU:[/bold]\n")

    table = Table()
    table.add_column("GPU", style="cyan")
    table.add_column("VRAM", justify="right")
    table.add_column("Model", style="green")
    table.add_column("Notes")

    table.add_row("RTX 4090", "24GB", "qwen2.5:32b", "Best quality for single GPU")
    table.add_row("A100 40GB", "40GB", "qwen2.5:72b-q4", "Quantized 72B, good balance")
    table.add_row("A100 80GB", "80GB", "qwen2.5:72b", "Full 72B, best quality")
    table.add_row("2x A100", "160GB", "qwen2.5:72b", "Fastest inference")
    table.add_row("T4", "16GB", "qwen2.5:14b", "Good for most tasks")
    table.add_row("A10G", "24GB", "qwen2.5:32b", "AWS default GPU")
    table.add_row("Any (low)", "8GB", "qwen2.5:7b", "Minimum viable")
    table.add_row("Any (min)", "4GB", "gemma2:2b", "Very basic, fast")

    console.print(table)
    console.print("\n[bold]Pull a model:[/bold]")
    console.print("  exclaw gpu pull qwen2.5:14b")
    console.print("  exclaw gpu pull qwen2.5:72b\n")
