#!/usr/bin/env bash
# MetaHarvester One-Click Updater
# Developed by Rahat Sahriar Rafi (@rahatsahriarrafi) / Team NullX

set -e

GREEN='\033[0;32m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}[*] Checking for MetaHarvester updates...${NC}"

# Navigate to script's directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Pull latest commits from GitHub
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git fetch origin main
    LOCAL_HASH=$(git rev-parse HEAD)
    REMOTE_HASH=$(git rev-parse origin/main)

    if [ "$LOCAL_HASH" = "$REMOTE_HASH" ]; then
        echo -e "${GREEN}[+] MetaHarvester is already at the latest version!${NC}"
    else
        echo -e "${BLUE}[*] New updates found. Updating...${NC}"
        git pull origin main
        chmod +x metaharvester.py
        
        # Ensure dependencies are updated
        if [ -f "requirements.txt" ]; then
            echo -e "${BLUE}[*] Updating Python dependencies...${NC}"
            pip3 install -r requirements.txt --quiet --break-system-packages 2>/dev/null || pip3 install -r requirements.txt --quiet || true
        fi
        
        # Re-link binary to user PATH if needed
        mkdir -p "$HOME/.local/bin"
        ln -sf "$SCRIPT_DIR/metaharvester.py" "$HOME/.local/bin/metaharvester"
        
        echo -e "${GREEN}[+] MetaHarvester successfully updated to the latest version!${NC}"
    fi
else
    echo -e "${RED}[-] Not a git repository. Please clone from https://github.com/rahatsahriarrafi/MetaHarvester.git${NC}"
fi
