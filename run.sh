#!/usr/bin/env bash

# Exit immediately if a command fails
set -e

# Color definitions for clean terminal output
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}[1/4] Checking Docker daemon status...${NC}"
if ! docker info > /dev/null 2>&1; then
    echo -e "${RED}Error: Docker is not running. Please start Docker and try again.${NC}"
    exit 1
fi

echo -e "${BLUE}[2/4] Executing hard system prune (wiping caches and volumes)...${NC}"
docker system prune -a --volumes -f

echo -e "${BLUE}[3/4] Rebuilding images from scratch (bypassing legacy caches)...${NC}"
docker compose build --no-cache

echo -e "${BLUE}[4/4] Starting services in detached background mode...${NC}"
docker compose up -d

echo -e "${GREEN}✓ Successfully force-reset and started your containers clean!${NC}"

