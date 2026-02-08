#!/bin/bash

# Load .env file configurations if present
# We look for .env in the parent directory relative to this script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

if [ -f "$PROJECT_ROOT/.env" ]; then
    export $(grep -v '^#' "$PROJECT_ROOT/.env" | xargs)
fi

# Default Configuration
export PI_HOST="${PI_HOST:-raspberrypi.local}"
export PI_USER="${PI_USER:-pi}"
export REMOTE_DIR="${REMOTE_DIR:-~/rower-bridge}"

# SSH Socket Configuration
export SSH_SOCKET=~/.ssh/sockets/${PI_USER}@${PI_HOST}-22

# Function to clear socket if stale
check_socket() {
    if [ ! -S "$SSH_SOCKET" ]; then
        echo "SSH socket not found at $SSH_SOCKET"
        return 1
    fi
    return 0
}
