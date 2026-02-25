#!/usr/bin/env bash
set -euo pipefail

# EX Claw — one-command installer
# Usage: git clone https://github.com/RagavRida/ex-claw.git && cd ex-claw && bash install.sh

echo ""
echo "  ███████╗██╗  ██╗     ██████╗██╗      █████╗ ██╗    ██╗"
echo "  ██╔════╝╚██╗██╔╝    ██╔════╝██║     ██╔══██╗██║    ██║"
echo "  █████╗   ╚███╔╝     ██║     ██║     ███████║██║ █╗ ██║"
echo "  ██╔══╝   ██╔██╗     ██║     ██║     ██╔══██║██║███╗██║"
echo "  ███████╗██╔╝ ██╗    ╚██████╗███████╗██║  ██║╚███╔███╔╝"
echo "  ╚══════╝╚═╝  ╚═╝     ╚═════╝╚══════╝╚═╝  ╚═╝ ╚══╝╚══╝"
echo ""

# ── Check Python ──
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3.10+ is required. Install it from https://python.org"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)

if [ "$PYTHON_MAJOR" -lt 3 ] || { [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 10 ]; }; then
    echo "❌ Python 3.10+ is required. Found: $PYTHON_VERSION"
    exit 1
fi
echo "  ✓ Python $PYTHON_VERSION"

# ── Create config directory ──
EXCLAW_DIR="$HOME/.exclaw"
mkdir -p "$EXCLAW_DIR"
mkdir -p "$EXCLAW_DIR/history"
mkdir -p "$EXCLAW_DIR/skills"
echo "  ✓ Config directory: $EXCLAW_DIR"

# ── Install the package ──
echo ""
echo "  Installing EX Claw..."
pip install -e "$(dirname "${BASH_SOURCE[0]}" 2>/dev/null || echo ".")" --quiet 2>/dev/null || \
pip install -e "$(dirname "${BASH_SOURCE[0]}" 2>/dev/null || echo ".")"
echo "  ✓ EX Claw installed"

# ── Run interactive setup ──
echo ""
echo "═══════════════════════════════════════════════"
echo "  ✓ Installation complete!"
echo "═══════════════════════════════════════════════"
echo ""

# Auto-launch setup wizard if no config exists
if [ ! -f "$EXCLAW_DIR/config.yaml" ]; then
    echo "  Let's configure your LLM and API keys..."
    echo ""
    exclaw setup
else
    echo "  Config already exists at $EXCLAW_DIR/config.yaml"
    echo ""
    echo "  Try it out:"
    echo '    exclaw "What files are in the current directory?"'
    echo '    exclaw "audit https://example.com for SEO"'
    echo ""
    echo "  Run 'exclaw setup' anytime to reconfigure."
fi
