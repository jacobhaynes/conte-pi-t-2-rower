#!/bin/bash
# scripts/entrypoint.sh
# Check if running in Docker (by checking for /.dockerenv or similar)
# Designed to be source-able or runnable

echo "Starting Container Entrypoint..."

# 1. Bluetooth Configuration
# Ensure DBus is running (if we needed to start it manually, but usually we mount it)
# We assume /var/run/dbus is mounted from host

echo "Configuring Bluetooth..."
# Note: In Docker, we operate as root, so no sudo needed.
# But if mounted from host, we are affecting host state.

# Handle Privacy Mode (Static Address)
BT_RESTART_NEEDED=false

if [ -f /etc/bluetooth/main.conf ]; then
    if grep -q "Privacy = off" /etc/bluetooth/main.conf; then
        echo "Bluetooth Privacy is already OFF (Good)."
    else
        echo "Disabling Bluetooth Privacy (Enforcing Static Address)..."
        # Backup if not exists
        [ ! -f /etc/bluetooth/main.conf.bak ] && cp /etc/bluetooth/main.conf /etc/bluetooth/main.conf.bak
        
        sed -i 's/#Privacy = off/Privacy = off/' /etc/bluetooth/main.conf
        sed -i 's/Privacy = on/Privacy = off/' /etc/bluetooth/main.conf
        BT_RESTART_NEEDED=true
    fi
fi

# Apply Config
if [ "$BT_RESTART_NEEDED" = true ]; then
    echo "Restarting Bluetooth to apply config..."
    if command -v systemctl &> /dev/null; then
        systemctl restart bluetooth || echo "systemctl failed (expected in container)"
    else
        service bluetooth restart || echo "service failed (expected in container)"
    fi
     # If we are in container sharing dbus/pid with host, this might work. 
     # If not, we rely on having mounted /var/run/dbus and hope config reload happened or isn't strictly needed for privacy if already set on host.
fi

rfkill unblock bluetooth || true

# Enable Pairable for iOS
echo "Enabling Bluetooth Pairable mode (for iOS)..."
bluetoothctl pairable on 2>/dev/null || true
bluetoothctl discoverable on 2>/dev/null || true

# Debug Address
echo "Current Bluetooth Address:"
hcitool dev | grep -v "Devices" || echo "hcitool not found"
bluetoothctl show | grep "Address" || echo "bluetoothctl address not found"

# 2. Udev Rules
# In Docker, udev rules must be installed on the HOST. We can't easily trigger them from inside.
# We skip this step, assuming host is prepped (e.g. by fix_usb_timeout or manual setup)

# 3. Application
echo "Starting Application..."
# Pass all arguments to python
exec python3 -u src/main.py "$@"
