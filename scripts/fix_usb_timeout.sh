#!/bin/bash
# Fix Raspberry Pi USB timeouts for Concept2 PM3
# This adds the dwc_otg.fiq_split_enable=0 kernel parameter

set -e

echo "=== Raspberry Pi USB Timeout Fix for Concept2 PM3 ==="

# Determine cmdline.txt location (varies by Pi OS version)
if [ -f /boot/firmware/cmdline.txt ]; then
    CMDLINE_FILE="/boot/firmware/cmdline.txt"
elif [ -f /boot/cmdline.txt ]; then
    CMDLINE_FILE="/boot/cmdline.txt"
else
    echo "ERROR: Could not find cmdline.txt"
    exit 1
fi

echo "Found cmdline.txt at: $CMDLINE_FILE"

# Check if fix is already applied
if grep -q "dwc_otg.fiq_split_enable=0" "$CMDLINE_FILE"; then
    echo "Fix already applied! dwc_otg.fiq_split_enable=0 is already in $CMDLINE_FILE"
    echo "If you're still having issues, try rebooting: sudo reboot"
    exit 0
fi

# Backup the original file
echo "Creating backup at ${CMDLINE_FILE}.backup"
sudo cp "$CMDLINE_FILE" "${CMDLINE_FILE}.backup"

# Add the parameter (append to the existing line, don't create a new line)
echo "Adding dwc_otg.fiq_split_enable=0 to kernel parameters..."
sudo sed -i 's/$/ dwc_otg.fiq_split_enable=0/' "$CMDLINE_FILE"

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
