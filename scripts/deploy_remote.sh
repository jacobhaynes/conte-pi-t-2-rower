#!/bin/bash
# Usage: ./scripts/deploy_remote.sh [user@pi-hostname]

# Source common configuration
# This loads .env and provides ensure_pi_config
source "$(dirname "$0")/common.sh"

TARGET=$1

# If target provided, override env
if [ -n "$TARGET" ]; then
    # Helper to parse user@host
    if [[ "$TARGET" == *@* ]]; then
        PI_USER=$(echo "$TARGET" | cut -d@ -f1)
        PI_HOST=$(echo "$TARGET" | cut -d@ -f2)
    else
        PI_HOST=$TARGET
    fi
fi

# Interactive Setup if needed
ensure_pi_config

TARGET="${PI_USER}@${PI_HOST}"

echo "Deploying to $TARGET..."

# Copy the update script to the home directory
# Using -O for scp compatibility if needed, but standard should be fine
# Using strict host key checking=no to avoid interruptions if IP changed? Maybe not for now.
echo "Copying update scripts..."
scp scripts/update_container.sh scripts/fix_usb_timeout.sh $TARGET:~/

# Make it executable and run it
# We use -t to force pseudo-terminal allocation so sudo prompts work if needed
echo "Executing remote update..."
ssh -t $TARGET "chmod +x ~/update_container.sh && ~/update_container.sh"

echo "Remote deployment finished!"
