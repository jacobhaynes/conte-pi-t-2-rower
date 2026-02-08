FROM python:3.11-slim-bookworm

# Install system dependencies for USB and Bluetooth
RUN apt-get update && apt-get install -y \
    libusb-1.0-0 \
    libusb-1.0-0-dev \
    bluetooth \
    bluez \
    libglib2.0-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ ./src/

# Run the application
# We use python -u for unbuffered output to see logs in Docker
CMD ["python", "-u", "src/main.py"]
