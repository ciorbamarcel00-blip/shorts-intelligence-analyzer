#!/bin/bash
# ◈ Shorts Intelligence Analyzer — Launcher
# Double-click this file to start the app.
# It will open automatically in your browser.

cd "$(dirname "$0")"

echo ""
echo "  ◈  Shorts Intelligence Analyzer"
echo "  →  Starting up..."
echo ""

# Use the project's virtual environment
if [ -d ".venv" ]; then
    source .venv/bin/activate
    .venv/bin/python run.py
else
    echo "  ERROR: Virtual environment not found."
    echo "  Run this first: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
    echo ""
    read -p "  Press Enter to close..."
fi
