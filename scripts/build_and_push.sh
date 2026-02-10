#!/bin/bash
# Build and push the Docker image to GHCR

# Source common configuration
source "$(dirname "$0")/common.sh"

IMAGE_NAME="ghcr.io/${PI_USER}/conte-pi-t-2-rower:latest"
# If PI_USER is not set or defaulted correctly (it defaults to 'jacob' in common.sh usually, but let's be safe)
# Actually common.sh sets PI_USER based on env vars or defaults.
# Let's hardcode the repo name or derive it? The user's error showed "ghcr.io/jacobhaynes/conte-pi-t-2-rower:latest"
# so the namespace is `jacobhaynes`.
IMAGE_NAME="ghcr.io/jacobhaynes/conte-pi-t-2-rower:latest"

echo "Building and Pushing $IMAGE_NAME..."

# Ensure buildx builder exists
if ! docker buildx ls | grep -q "conte-builder"; then
    echo "Creating new buildx builder..."
    docker buildx create --name conte-builder --use
    docker buildx inspect --bootstrap
else
    docker buildx use conte-builder
fi

# Build for ARM64 (Pi Zero 2 W / Pi 3 / Pi 4) and AMD64 (local testing)
# --push requires the user to be logged in to GHCR (docker login ghcr.io)
docker buildx build \
  --platform linux/arm64,linux/amd64 \
  -t $IMAGE_NAME \
  --push \
  .

echo "Build complete!"
