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

ensure_pi_config() {
    # If variables are already set (exported), we are good
    # If using defaults and non-interactive, just warn
    if [ -z "$PI_USER" ] || [ -z "$PI_HOST" ] || ([ "$PI_HOST" = "raspberrypi.local" ] && [ -t 0 ]); then
        echo "Pi Configuration needed."
        echo "Current: User=${PI_USER}, Host=${PI_HOST}"
        
        read -p "Enter Pi Username (e.g. pi) [${PI_USER}]: " INPUT_USER
        PI_USER=${INPUT_USER:-$PI_USER}
        
        read -p "Enter Pi Hostname/IP [${PI_HOST}]: " INPUT_HOST
        PI_HOST=${INPUT_HOST:-$PI_HOST}
        
        if [ -z "$PI_USER" ] || [ -z "$PI_HOST" ]; then
            echo "Error: Both Username and Hostname are required."
            exit 1
        fi
        
        export PI_USER
        export PI_HOST
        
        read -p "Save these to .env for next time? (y/n): " SAVE_ENV
        if [[ $SAVE_ENV =~ ^[Yy]$ ]]; then
            local ENV_FILE="$PROJECT_ROOT/.env"
            if [ ! -f "$ENV_FILE" ]; then
                cp "$PROJECT_ROOT/.env.example" "$ENV_FILE" 2>/dev/null || touch "$ENV_FILE"
            fi
            
            # Helper to replace or append
            if grep -q "^PI_USER=" "$ENV_FILE"; then
                sed -i '' "s/^PI_USER=.*/PI_USER=${PI_USER}/" "$ENV_FILE"
            else
                echo "PI_USER=${PI_USER}" >> "$ENV_FILE"
            fi
            
            if grep -q "^PI_HOST=" "$ENV_FILE"; then
                sed -i '' "s/^PI_HOST=.*/PI_HOST=${PI_HOST}/" "$ENV_FILE"
            else
                echo "PI_HOST=${PI_HOST}" >> "$ENV_FILE"
            fi
            
            echo "Saved to $ENV_FILE"
        fi
    fi
}
