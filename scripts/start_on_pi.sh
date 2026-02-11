#!/bin/bash
# This script runs ON THE PI

# 1. Setup Venv
python3 -m venv venv
source venv/bin/activate

# 2. Cleanup old instances
# We use pgrep to find PIDs of main.py, excluding ourselves
# But simpler: just pkill -f "src/main.py"
# Since we are running as a script "start_on_pi.sh", we won't match "src/main.py"
echo "Cleaning up old processes..."
sudo pkill -f "src/main.py" || true

# Stop Docker container if running (to prevent conflict)
if command -v docker &> /dev/null; then
    if docker ps -q -f name=rower-bridge | grep -q .; then
        echo "Stopping conflicting Docker container (rower-bridge)..."
        docker stop rower-bridge || true
    fi
fi

# 3. Bluetooth Configuration & Run App
# We leverage the Docker entrypoint script for configuration and running
# utilizing sudo to escalate privileges for Bluetooth setup.
echo "Delegating to scripts/entrypoint.sh (with sudo)..."

# Ensure entrypoint is executable
chmod +x scripts/entrypoint.sh

# Execute entrypoint with current PATH (including venv) preserved
# WE use `env PATH=$PATH` to forcefully override the secure_path logic of sudo
sudo env PATH="$PATH" ./scripts/entrypoint.sh "$@"
