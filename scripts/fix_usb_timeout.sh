#!/bin/bash
# Fix Raspberry Pi USB timeouts for Concept2 PM3
# This adds the dwc_otg.fiq_split_enable=0 kernel parameter

set -e

MODE="interactive"
if [ "$1" == "--check" ]; then
    MODE="check"
elif [ "$1" == "--apply" ]; then
    MODE="apply"
fi

if [ "$MODE" == "interactive" ]; then
    echo "=== Raspberry Pi USB Timeout Fix for Concept2 PM3 ==="
fi

# Determine cmdline.txt location (varies by Pi OS version)
CMDLINE_FILE=""
if [ -f /boot/firmware/cmdline.txt ]; then
    CMDLINE_FILE="/boot/firmware/cmdline.txt"
elif [ -f /boot/cmdline.txt ]; then
    CMDLINE_FILE="/boot/cmdline.txt"
fi

if [ -z "$CMDLINE_FILE" ]; then
    if [ "$MODE" == "interactive" ]; then
        echo "ERROR: Could not find cmdline.txt"
    fi
    exit 1
fi

if [ "$MODE" == "interactive" ]; then
    echo "Found cmdline.txt at: $CMDLINE_FILE"
fi

# Check if fix is already applied
if grep -q "dwc_otg.fiq_split_enable=0" "$CMDLINE_FILE"; then
    if [ "$MODE" == "interactive" ]; then
        echo "Fix already applied! dwc_otg.fiq_split_enable=0 is already in $CMDLINE_FILE"
        echo "If you're still having issues, try rebooting: sudo reboot"
    fi
    exit 0
fi

# If check mode, return 1 (not applied)
if [ "$MODE" == "check" ]; then
    exit 1
fi

# Apply the fix (interactive or --apply)
if [ "$MODE" == "interactive" ]; then
    echo "Creating backup at ${CMDLINE_FILE}.backup"
fi
sudo cp "$CMDLINE_FILE" "${CMDLINE_FILE}.backup"

if [ "$MODE" == "interactive" ]; then
    echo "Adding dwc_otg.fiq_split_enable=0 to kernel parameters..."
fi
sudo sed -i 's/$/ dwc_otg.fiq_split_enable=0/' "$CMDLINE_FILE"

if [ "$MODE" == "interactive" ]; then
    echo ""
    echo "=== Fix Applied Successfully! ==="
    echo ""
    echo "Current cmdline.txt contents:"
    cat "$CMDLINE_FILE"
    echo ""
    echo ">>> REBOOT REQUIRED <<<"
    echo "Run: sudo reboot"
    echo ""

    # Ask if user wants to reboot now
    read -p "Reboot now? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "Rebooting..."
        sudo reboot
    fi
else
    # Non-interactive apply
    echo "USB Timeout Fix Applied to $CMDLINE_FILE. Reboot required."
fi
