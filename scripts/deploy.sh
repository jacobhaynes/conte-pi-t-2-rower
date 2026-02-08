#!/bin/bash

# Source common configuration
source "$(dirname "$0")/common.sh"

# Start persistent SSH connection if not already running
SSH_SOCKET=~/.ssh/sockets/${PI_USER}@${PI_HOST}-22
mkdir -p ~/.ssh/sockets
ssh -M -S $SSH_SOCKET -fN "${PI_USER}@${PI_HOST}"

echo "Deploying to ${PI_USER}@${PI_HOST}:${REMOTE_DIR}..."

# Ensure the remote directory exists
ssh "${PI_USER}@${PI_HOST}" "mkdir -p ${REMOTE_DIR}"

# Sync files
# Excludes venv, __pycache__, .git, etc.
rsync -avz --delete \
    --exclude '.git/' \
    --exclude 'venv/' \
    --exclude '__pycache__/' \
    --exclude '*.pyc' \
    --exclude '.vscode/' \
    -e "ssh -S $SSH_SOCKET" \
    ./ "${PI_USER}@${PI_HOST}:${REMOTE_DIR}/"

echo "Deployment complete."
echo "To run remotely: ssh ${PI_USER}@${PI_HOST} 'cd ${REMOTE_DIR} && sudo python3 src/main.py'"
