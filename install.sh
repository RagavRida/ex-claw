#!/usr/bin/env bash
set -euo pipefail

# exclaw installer
# Usage: curl -sSL https://raw.githubusercontent.com/exclaw/exclaw/main/install.sh | bash

CLAWD_DIR="$HOME/.exclaw"
CONFIG_FILE="$CLAWD_DIR/config.yaml"
HISTORY_DIR="$CLAWD_DIR/history"

echo "═══════════════════════════════════════════════"
echo "  exclaw installer"
echo "═══════════════════════════════════════════════"
echo ""

# Check Python version
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3.10+ is required but not found."
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)

if [ "$PYTHON_MAJOR" -lt 3 ] || { [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 10 ]; }; then
    echo "❌ Python 3.10+ is required. Found: $PYTHON_VERSION"
    exit 1
fi

echo "✓ Python $PYTHON_VERSION detected"

# Create config directory
mkdir -p "$CLAWD_DIR"
mkdir -p "$HISTORY_DIR"

# Copy example config if no config exists
if [ ! -f "$CONFIG_FILE" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    if [ -f "$SCRIPT_DIR/config.yaml.example" ]; then
        cp "$SCRIPT_DIR/config.yaml.example" "$CONFIG_FILE"
        echo "✓ Created config at $CONFIG_FILE"
    else
        cat > "$CONFIG_FILE" <<'EOF'
anthropic_api_key: ""
defaults:
  persona: backend
  environment: dev
  auto_approve: none
tools:
  github:
    token: ""
  slack:
    webhook_url: ""
  pagerduty:
    api_key: ""
mock_mode: true
history:
  enabled: true
  max_entries: 500
sandbox:
  allowed_paths: []
EOF
        echo "✓ Created default config at $CONFIG_FILE"
    fi
else
    echo "✓ Config already exists at $CONFIG_FILE"
fi

# Install the package
echo ""
echo "Installing exclaw..."
pip install -e "$(dirname "${BASH_SOURCE[0]}" 2>/dev/null || echo ".")" --quiet

echo ""
echo "═══════════════════════════════════════════════"
echo "  ✓ exclaw installed successfully!"
echo "═══════════════════════════════════════════════"
echo ""
echo "Next steps:"
echo "  1. Add your Anthropic API key:"
echo "     clawd config set anthropic_api_key sk-ant-..."
echo ""
echo "  2. Try it out:"
echo "     clawd \"What files are in the current directory?\""
echo ""
echo "  3. Run a job:"
echo "     clawd jobs list"
echo ""
