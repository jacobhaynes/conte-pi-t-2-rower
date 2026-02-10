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

# 3. Bluetooth Configuration (Fix Pairing Loop)
echo "Configuring Bluetooth..."
# Ensure Privacy is OFF (Static Address) and JustWorks is enabled
BT_RESTART_NEEDED=false

if [ -f /etc/bluetooth/main.conf ]; then
    # Check if Privacy is already off
    if grep -q "Privacy = off" /etc/bluetooth/main.conf; then
        echo "Bluetooth Privacy is already OFF (Good)."
    else
        echo "Disabling Bluetooth Privacy (Enforcing Static Address)..."
        # Backup
        if [ ! -f /etc/bluetooth/main.conf.bak ]; then
             sudo cp /etc/bluetooth/main.conf.bak /etc/bluetooth/main.conf.bak || true
        fi
        # Force Privacy = off
        # Uncomment line if commented
        sudo sed -i 's/#Privacy = off/Privacy = off/' /etc/bluetooth/main.conf
        # Change on to off
        sudo sed -i 's/Privacy = on/Privacy = off/' /etc/bluetooth/main.conf
        BT_RESTART_NEEDED=true
    fi
fi

# Only restart bluetooth if we changed config, to avoid resetting connection unnecessarily
if [ "$BT_RESTART_NEEDED" = true ]; then
    echo "Restarting Bluetooth to apply config..."
    sudo systemctl restart bluetooth
else
    echo "Bluetooth config up to date. Skipping restart."
fi

sudo rfkill unblock bluetooth

# 3.1 (Removed) Address Reset skipped to avoid instability

# 3.2 (Removed) Key Wiping skipped to allow persistent pairing

# Restart bluetooth service to ensure clean state
# sudo systemctl restart bluetooth

# Disable Pairable mode - we only broadcast, never need pairing
echo "Disabling Bluetooth Pairable mode..."
sudo bluetoothctl pairable off 2>/dev/null || true
sudo bluetoothctl discoverable on 2>/dev/null || true

# Log the current Address for debugging
echo "Current Bluetooth Address:"
hcitool dev | grep -v "Devices" || echo "hcitool not found"
bluetoothctl show | grep "Address" || echo "bluetoothctl address not found"

# 4. Udev Rules Config
if [ ! -f /etc/udev/rules.d/99-concept2.rules ]; then
    echo "Installing Udev Rules for Concept2 PM3..."
    echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="17a4", MODE="0666"' | sudo tee /etc/udev/rules.d/99-concept2.rules > /dev/null
    sudo udevadm control --reload-rules
    sudo udevadm trigger
fi

# 4.5. Check/Apply USB Timeout Fix
echo "Checking USB Timeout Fix..."
chmod +x scripts/fix_usb_timeout.sh
if ! ./scripts/fix_usb_timeout.sh --check; then
    echo "USB Timeout Fix NOT detected. Applying automatically..."
    if sudo ./scripts/fix_usb_timeout.sh --apply; then
        echo ""
        echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
        echo "!!! USB TIMEOUT FIX APPLIED                                  !!!"
        echo "!!! PLEASE REBOOT YOUR PI FOR CHANGES TO TAKE EFFECT         !!!"
        echo "!!! Run: sudo reboot                                         !!!"
        echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
        echo ""
        sleep 3
    else
        echo "ERROR: Failed to apply USB timeout fix."
    fi
else
    echo "USB Timeout Fix: OK"
fi

# 5. Force Unbind USBHID (The Nuclear Option)
# 5. Force Unbind USBHID (The Nuclear Option)
# echo "Forcing unbind of USBHID driver..."
# for dev in /sys/bus/usb/drivers/usbhid/*:*; do
#     if [ -e "$dev" ]; then
#         vid=$(cat "$dev/../idVendor" 2>/dev/null)
#         if [ "$vid" = "17a4" ]; then
#             echo "Unbinding $dev from usbhid"
#             # We must output the basename (e.g. 1-1.3:1.0) to unbind
#             echo -n "$(basename "$dev")" | sudo tee /sys/bus/usb/drivers/usbhid/unbind > /dev/null
#         fi
#     fi
# done
echo "Skipping USBHID unbind (Required for hidapi/hidraw)"

# 6. Install System Dependencies (for BLE)
# echo "Installing system dependencies..."
# Use -y to assume yes, and update first
# sudo apt-get update
# sudo apt-get install -y python3-dev libdbus-1-dev libglib2.0-dev bluez

# 7. Install Python Deps
echo "Installing dependencies..."
./venv/bin/pip install -r requirements.txt

# 8. Run App
echo "Starting Application..."
# Run with unbuffered output (-u) to see logs instantly
# Use --quiet to suppress dashboard output (log spam) in production
# sudo ./venv/bin/python3 -u src/main.py --quiet
# Debugging Mode Enabled
# Add --fake to use simulated rowing data (for BLE testing without rower)
# Add --mode rsc|ftms|dual to select BLE service (default: rsc for Zwift)
sudo ./venv/bin/python3 -u src/main.py --verbose
