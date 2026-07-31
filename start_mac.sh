#!/bin/bash
# EWS Spare Parts Tracking APP - macOS Launcher

cd "$(dirname "$0")"

# Use launcher.py (more reliable than direct Flask run)
python3 launcher.py

# Keep terminal open if app exits
if [ $? -ne 0 ]; then
    echo ""
    echo "App exited with error. Check above for details."
    read -p "Press Enter to close..."
fi
