#!/bin/bash
# Run locally with venv and sudo (required for USB access)
# Ensure you run this from the project root

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [ ! -d "venv" ]; then
    echo "Virtual environment not found. Setting up..."
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
else
    source venv/bin/activate
fi

echo "Starting Application Locally (requires sudo for USB)..."
sudo ./venv/bin/python3 src/main.py "$@"
