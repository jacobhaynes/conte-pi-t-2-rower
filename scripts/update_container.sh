#!/bin/bash
# Simple script to update the container on the Pi
# Usage: ./update_container.sh

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo "Docker not found. Installing via get-docker.sh..."
    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh
    rm get-docker.sh
    
    echo "Adding current user ($USER) to docker group..."
    sudo usermod -aG docker $USER
    
    echo "Docker installed! You may need to log out and log back in for group changes to apply."
    echo "Attempting to continue..."
fi


IMAGE_NAME="ghcr.io/jacobhaynes/conte-pi-t-2-rower:latest"

# Check/Apply USB Timeout Fix
echo "Checking USB Timeout Fix..."
if [ -f ~/fix_usb_timeout.sh ]; then
    chmod +x ~/fix_usb_timeout.sh
    if ! ~/fix_usb_timeout.sh --check; then
        echo "USB Timeout Fix NOT detected. Applying automatically..."
        if sudo ~/fix_usb_timeout.sh --apply; then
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
else
    echo "WARNING: fix_usb_timeout.sh not found. Skipping check."
fi

docker pull $IMAGE_NAME

echo "Stopping existing container..."
docker stop rower-bridge || true
docker rm rower-bridge || true

echo "Starting new container..."
# Run with --privileged for USB/Bluetooth access
# Mount /var/run/dbus for Bluez
docker run -d \
  --name rower-bridge \
  --restart unless-stopped \
  --network host \
  --privileged \
  -v /var/run/dbus:/var/run/dbus \
  -v /var/lib/bluetooth:/var/lib/bluetooth \
  -v /dev/bus/usb:/dev/bus/usb \
  -e MQTT_BROKER="localhost" \
  $IMAGE_NAME

echo "Container updated and started!"
