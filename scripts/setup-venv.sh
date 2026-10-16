#!/usr/bin/env bash
set -euo pipefail

echo "Setting up local virtual environment (non-Docker path)..."

python3.12 -m venv .venv
source .venv/bin/activate

pip install --upgrade pip
# CPU-only torch first (the default PyPI wheel pulls several GB of CUDA libraries),
# then runtime + dev + notebook requirements (requirements-notebooks.txt includes the others).
pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-notebooks.txt
python -m spacy download en_core_web_sm

echo ""
echo "✅ Virtual environment ready."
echo ""
echo "Next steps:"
echo "  1. Activate it in future sessions: source .venv/bin/activate"
echo "  2. In VS Code: Ctrl+Shift+P -> Python: Select Interpreter -> choose .venv"
echo "  3. Run tests: pytest"
