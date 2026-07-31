#!/bin/bash

# ============================================================
# EWS Spare Parts APP - 停止公网暴露服务
# ============================================================

APP_DIR="$(cd "$(dirname "$0")" && pwd)"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo ""
echo "正在停止 EWS Spare Parts APP 公网服务..."
echo ""

stopped=0

# 通过 PID 文件停止
for pidfile in "$APP_DIR/.flask.pid" "$APP_DIR/.ngrok.pid" "$APP_DIR/.lt.pid" "$APP_DIR/.cf.pid"; do
    if [ -f "$pidfile" ]; then
        PID=$(cat "$pidfile" 2>/dev/null)
        if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
            kill "$PID" 2>/dev/null
            echo -e "${GREEN}✓ 已停止进程 (PID: $PID)${NC}"
            stopped=1
        fi
        rm -f "$pidfile"
    fi
done

# 通过端口停止 Flask
FLASK_PIDS=$(lsof -ti:5001 2>/dev/null || true)
if [ -n "$FLASK_PIDS" ]; then
    echo "$FLASK_PIDS" | xargs kill -9 2>/dev/null
    echo -e "${GREEN}✓ 已停止占用 5001 端口的进程${NC}"
    stopped=1
fi

# 清理其他可能残留的进程
pkill -f "python.*app.py" 2>/dev/null && echo -e "${GREEN}✓ 清理了 Flask 进程${NC}" && stopped=1
pkill -f "python.*launcher.py" 2>/dev/null && echo -e "${GREEN}✓ 清理了 launcher 进程${NC}" && stopped=1
pkill -f "ngrok http 5001" 2>/dev/null && echo -e "${GREEN}✓ 清理了 ngrok 进程${NC}" && stopped=1
pkill -f "localtunnel.*5001" 2>/dev/null && echo -e "${GREEN}✓ 清理了 localtunnel 进程${NC}" && stopped=1
pkill -f "cloudflared tunnel" 2>/dev/null && echo -e "${GREEN}✓ 清理了 cloudflared 进程${NC}" && stopped=1

if [ $stopped -eq 0 ]; then
    echo -e "${YELLOW}⚠ 没有找到运行中的服务${NC}"
else
    echo ""
    echo -e "${GREEN}所有服务已停止。${NC}"
fi
echo ""
