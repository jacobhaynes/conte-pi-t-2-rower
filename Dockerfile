FROM python:3.11-slim-bookworm

# Install system dependencies for USB and Bluetooth
# bluez and libusb are critical for pyrow and bless
RUN apt-get update && apt-get install -y \
    libusb-1.0-0 \
    libusb-1.0-0-dev \
    bluetooth \
    bluez \
    libglib2.0-dev \
    git \
    udev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ ./src/

# Copy scripts for easy access
COPY scripts/ ./scripts/

# Run the application
# Run the application via the entrypoint script
RUN chmod +x scripts/entrypoint.sh
ENTRYPOINT ["./scripts/entrypoint.sh"]
