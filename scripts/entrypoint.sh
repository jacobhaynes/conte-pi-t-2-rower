#!/bin/bash
# scripts/entrypoint.sh
# Configures Bluetooth for BLE-only operation and starts the application.

echo "Starting Entrypoint..."

# --- 1. Bluetooth Configuration ---
echo "Configuring Bluetooth..."

# Ensure LE-only mode with static address in main.conf
BT_RESTART_NEEDED=false
update_conf() {
    KEY=$1; VAL=$2
    grep -q "^${KEY} = ${VAL}" /etc/bluetooth/main.conf && return
    echo "  Setting ${KEY} = ${VAL}"
    sed -i "s/#${KEY} = .*/${KEY} = ${VAL}/" /etc/bluetooth/main.conf
    sed -i "s/^${KEY} = .*/${KEY} = ${VAL}/" /etc/bluetooth/main.conf
    BT_RESTART_NEEDED=true
}
update_conf "Privacy" "off"
update_conf "ControllerMode" "le"

if [ "$BT_RESTART_NEEDED" = true ]; then
    echo "Restarting Bluetooth to apply config..."
    systemctl restart bluetooth 2>/dev/null || service bluetooth restart 2>/dev/null || true
fi

rfkill unblock bluetooth || true

# --- 2. BLE-Only Security ---
# BLE GATT advertising is handled by bless (Python). Classic BT
# "discoverable" and "pairable" modes cause iOS pairing prompts.
bluetoothctl <<EOF
power on
discoverable off
pairable off
EOF

# Remove stale paired devices (old bonds trigger re-pairing)
for dev in $(bluetoothctl devices Paired 2>/dev/null | awk '{print $2}'); do
    echo "  Removing stale bond: $dev"
    bluetoothctl remove "$dev" 2>/dev/null || true
done

# Disable bonding at management level (prevents SMP pairing entirely)
btmgmt bondable off 2>/dev/null || true
btmgmt connectable on 2>/dev/null || true

echo "Bluetooth configured."
bluetoothctl show | grep -E "Name|Powered|Discoverable|Pairable|Address"

# --- 3. Start btmon Logging (Background) ---
btmon -w /var/log/btmon.log &
BTMON_PID=$!
trap "kill $BTMON_PID 2>/dev/null" EXIT

# --- 4. Application ---
echo "Starting Application..."
exec python3 -u src/main.py "$@"
