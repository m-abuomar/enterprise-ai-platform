#!/usr/bin/env bash
set -euo pipefail

echo "Setting up local virtual environment (non-Docker path)..."

python3.12 -m venv .venv
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
python -m spacy download en_core_web_sm

echo ""
echo "✅ Virtual environment ready."
echo ""
echo "Next steps:"
echo "  1. Activate it in future sessions: source .venv/bin/activate"
echo "  2. In VS Code: Ctrl+Shift+P -> Python: Select Interpreter -> choose .venv"
echo "  3. Run tests: pytest"