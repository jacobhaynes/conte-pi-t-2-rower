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

# 3. Bluetooth Reset
echo "Resetting Bluetooth..."
sudo systemctl restart bluetooth
sudo rfkill unblock bluetooth

# 4. Udev Rules Config
if [ ! -f /etc/udev/rules.d/99-concept2.rules ]; then
    echo "Installing Udev Rules for Concept2 PM3..."
    echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="17a4", MODE="0666"' | sudo tee /etc/udev/rules.d/99-concept2.rules > /dev/null
    sudo udevadm control --reload-rules
    sudo udevadm trigger
fi

# 4.5. Check USB Timeout Fix (dwc_otg kernel parameter)
CMDLINE_FILE=""
if [ -f /boot/firmware/cmdline.txt ]; then
    CMDLINE_FILE="/boot/firmware/cmdline.txt"
elif [ -f /boot/cmdline.txt ]; then
    CMDLINE_FILE="/boot/cmdline.txt"
fi

if [ -n "$CMDLINE_FILE" ] && ! grep -q "dwc_otg.fiq_split_enable=0" "$CMDLINE_FILE"; then
    echo ""
    echo "!!! WARNING: USB Timeout Fix NOT Applied !!!"
    echo "Run: chmod +x scripts/fix_usb_timeout.sh && ./scripts/fix_usb_timeout.sh"
    echo "Then reboot the Pi."
    echo ""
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
echo "Installing system dependencies..."
# Use -y to assume yes, and update first
sudo apt-get update
sudo apt-get install -y python3-dev libdbus-1-dev libglib2.0-dev bluez

# 7. Install Python Deps
echo "Installing dependencies..."
sudo ./venv/bin/pip install -r requirements.txt

# 8. Run App
echo "Starting Application..."
# Run with unbuffered output (-u) to see logs instantly
# Use --quiet to suppress dashboard output (log spam) in production
sudo ./venv/bin/python3 -u src/main.py --quiet
