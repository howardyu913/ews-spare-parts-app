#!/bin/bash
# Stop EWS Spare Parts Tracking APP

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"

if [ -f .app.pid ]; then
    PID=$(cat .app.pid)
    if kill -0 $PID 2>/dev/null; then
        echo "Stopping APP (PID: $PID)..."
        kill $PID
        sleep 1
        echo "APP stopped."
    else
        echo "APP not running."
    fi
    rm -f .app.pid
else
    # Try to find and kill by port
    PORT_PID=$(lsof -ti:5001 2>/dev/null)
    if [ -n "$PORT_PID" ]; then
        echo "Stopping APP on port 5001 (PID: $PORT_PID)..."
        kill $PORT_PID
        echo "APP stopped."
    else
        echo "APP not running."
    fi
fi





