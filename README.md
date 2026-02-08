# Concept 2 Rower Pi Bridge

This project connects a Concept 2 PM3/PM4/PM5 rower to a Raspberry Pi Zero 2 W (or similar) via USB and bridges the data to:
1.  **MQTT**: Publishes rowing metrics (watts, strokes, distance, etc.) to an MQTT broker.
2.  **BLE FTMS**: Broadcasts the rower as a Bluetooth Fitness Machine Service (FTMS) device, making it compatible with apps like Zwift.

## Architecture

-   **Hardware**: Raspberry Pi Zero 2 W, Concept 2 PM3 Rower, USB Cable.
-   **Software**: Python 3.11, `pyrow` (USB), `bleak` (BLE), `paho-mqtt`.
-   **Containerization**: Docker (multi-arch support via buildx).

## Getting Started

### Prerequisites

-   Docker installed on your Raspberry Pi.
-   A running MQTT broker (optional).

### Running with Docker

```bash
docker run -d \
  --name rower-bridge \
  --privileged \
  --net=host \
  -v /var/run/dbus:/var/run/dbus \
  ghcr.io/jacobhaynes/conte-pi-t-2-rower:latest
```

*Note: `--privileged` and volume mappings are required for USB and Bluetooth access.*

## Development

### Option 1: VS Code Remote - SSH (Recommended)

1.  Install the **Remote - SSH** extension in VS Code.
2.  Connect to your Raspberry Pi: `ssh pi@raspberrypi.local`.
3.  Open the project folder on the Pi.
4.  VS Code runs directly on the Pi, allowing you to edit, run, and debug natively.
    -   You may need to run VS Code as root or configure udev rules for USB/BLE access if not running as root.

### Option 2: Local Development with Deploy Script

1.  Edit code locally on your machine.
2.  Run the **Deploy to Pi** task in VS Code (Cmd+Shift+P -> `Tasks: Run Task` -> `Deploy to Pi`).
    -   This uses `rsync` to sync files to `~/rower-bridge` on the Pi.
    -   Requires SSH keys to be set up for passwordless login.
3.  Alternatively, run the script manually:
    ```bash
    export PI_HOST=raspberrypi.local
    ./scripts/deploy.sh
    ```

### Local Setup

1.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
2.  Run locally (requires root/sudo for BLE/USB on Linux):
    ```bash
    sudo python3 src/main.py
    ```
