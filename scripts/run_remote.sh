#!/bin/bash

# Source common configuration
source "$(dirname "$0")/common.sh"

# Ensure we have target config
ensure_pi_config
SSH_OPTS="-S $SSH_SOCKET"
if [ ! -S "$SSH_SOCKET" ]; then
    # Socket doesn't exist, try connecting normally without socket
    SSH_OPTS=""
fi

echo "Running on ${PI_USER}@${PI_HOST}..."

# Deploy first
./scripts/deploy.sh

# Execute Remote Commands within the SSH session
# We just call the script we deployed
REMOTE_CMD="
    cd ${REMOTE_DIR} && \
    chmod +x scripts/start_on_pi.sh && \
    ./scripts/start_on_pi.sh $@
"

ssh $SSH_OPTS -t "${PI_USER}@${PI_HOST}" "$REMOTE_CMD"
