#!/bin/bash
set -e

# ============================================================
# EWS Spare Parts APP - 一键公网暴露脚本 (macOS / Linux)
# 运行后自动生成公网URL，EWS在任何设备点击即可访问
# 支持: ngrok (推荐) / localtunnel (无需账号,自动回退)
# ============================================================

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
FLASK_PID_FILE="$APP_DIR/.flask.pid"
NGROK_PID_FILE="$APP_DIR/.ngrok.pid"
LT_PID_FILE="$APP_DIR/.lt.pid"

# 颜色输出
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

print_banner() {
    echo ""
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║         EWS Spare Parts APP - 公网访问启动器                  ║"
    echo "║         One-click public access for EWS                      ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo ""
}

print_success() { echo -e "${GREEN}✓ $1${NC}"; }
print_warn()    { echo -e "${YELLOW}⚠ $1${NC}"; }
print_error()   { echo -e "${RED}✗ $1${NC}"; }
print_info()    { echo -e "${CYAN}ℹ $1${NC}"; }
print_bold()    { echo -e "${BOLD}$1${NC}"; }

# -------- 停止所有旧进程 --------
cleanup_all() {
    print_info "正在清理旧进程..."

    # 通过PID文件停止
    for pidfile in "$FLASK_PID_FILE" "$NGROK_PID_FILE" "$LT_PID_FILE"; do
        if [ -f "$pidfile" ]; then
            PID=$(cat "$pidfile" 2>/dev/null)
            if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
                kill "$PID" 2>/dev/null || true
            fi
            rm -f "$pidfile"
        fi
    done

    # 通过端口查找停止
    FLASK_PIDS=$(lsof -ti:5001 2>/dev/null || true)
    if [ -n "$FLASK_PIDS" ]; then
        print_warn "发现占用 5001 端口的进程，正在终止..."
        echo "$FLASK_PIDS" | xargs kill -9 2>/dev/null || true
        sleep 1
    fi

    pkill -f "ngrok http 5001" 2>/dev/null || true
    pkill -f "localtunnel.*5001" 2>/dev/null || true
    sleep 1
}

# -------- 检查 Python --------
check_python() {
    if command -v python3 &>/dev/null; then
        PYTHON_CMD="python3"
    elif command -v python &>/dev/null; then
        PYTHON_CMD="python"
    else
        print_error "未找到 Python。请先安装 Python 3.x"
        exit 1
    fi
}

# -------- 检查 Flask --------
check_flask() {
    if ! $PYTHON_CMD -c "import flask" 2>/dev/null; then
        print_warn "Flask 未安装，正在安装..."
        pip3 install flask pandas openpyxl werkzeug 2>/dev/null || \
        pip install flask pandas openpyxl werkzeug 2>/dev/null || {
            print_error "Flask 安装失败，请手动运行: pip3 install flask pandas openpyxl werkzeug"
            exit 1
        }
    fi
}

# -------- 启动 Flask --------
start_flask() {
    # 先检查 Flask 是否已在运行
    if curl -s http://127.0.0.1:5001/ > /dev/null 2>&1; then
        print_success "Flask 服务器已在运行 (http://127.0.0.1:5001)"
        return
    fi

    print_info "正在启动 Flask 服务器 (端口 5001)..."
    cd "$APP_DIR"

    if [ -f "$APP_DIR/launcher.py" ]; then
        nohup "$PYTHON_CMD" "$APP_DIR/launcher.py" > "$APP_DIR/flask.log" 2>&1 &
    else
        nohup "$PYTHON_CMD" "$APP_DIR/app.py" > "$APP_DIR/flask.log" 2>&1 &
    fi

    FLASK_PID=$!
    echo $FLASK_PID > "$FLASK_PID_FILE"

    # 等待 Flask 启动
    for i in {1..15}; do
        if curl -s http://127.0.0.1:5001/ > /dev/null 2>&1; then
            print_success "Flask 服务器已启动"
            return
        fi
        sleep 1
    done

    print_error "Flask 启动超时"
    cat "$APP_DIR/flask.log" | tail -20
    exit 1
}

# -------- 方案A: ngrok (最稳定，推荐) --------
try_ngrok() {
    # 检查 ngrok
    if command -v ngrok &>/dev/null; then
        NGROK_CMD="ngrok"
    elif [ -x "$APP_DIR/bin/ngrok" ]; then
        NGROK_CMD="$APP_DIR/bin/ngrok"
    else
        return 1  # ngrok 未安装
    fi

    # 检查 authtoken 是否已配置
    if ! $NGROK_CMD config check 2>/dev/null | grep -q "valid"; then
        # 尝试通过检查 ngrok API 判断（未认证时 ngrok 会报错）
        : # 继续尝试启动，让它自己报错
    fi

    print_info "正在尝试 ngrok 隧道..."
    nohup "$NGROK_CMD" http 5001 --log stdout > "$APP_DIR/ngrok.log" 2>&1 &
    NGROK_PID=$!
    echo $NGROK_PID > "$NGROK_PID_FILE"

    # 等待 ngrok 启动
    for i in {1..15}; do
        sleep 1

        # 检查 ngrok 日志中是否有错误
        if grep -q "authentication failed" "$APP_DIR/ngrok.log" 2>/dev/null; then
            kill "$NGROK_PID" 2>/dev/null || true
            rm -f "$NGROK_PID_FILE"
            return 2  # 需要认证
        fi

        # 检查 ngrok API
        TUNNELS=$(curl -s http://127.0.0.1:4040/api/tunnels 2>/dev/null || echo "")
        if [ -n "$TUNNELS" ]; then
            PUBLIC_URL=$(echo "$TUNNELS" | grep -o '"public_url":"https://[^"]*"' | head -1 | sed 's/"public_url":"//;s/"$//')
            if [ -n "$PUBLIC_URL" ]; then
                TUNNEL_TYPE="ngrok"
                return 0
            fi
        fi

        if ! kill -0 "$NGROK_PID" 2>/dev/null; then
            return 1  # 启动失败
        fi
    done

    kill "$NGROK_PID" 2>/dev/null || true
    rm -f "$NGROK_PID_FILE"
    return 1
}

# -------- 方案B: localtunnel (无需账号，自动回退) --------
try_localtunnel() {
    if ! command -v npx &>/dev/null; then
        return 1  # npx 不可用
    fi

    print_info "正在尝试 localtunnel 隧道 (无需账号)..."

    # localtunnel 输出到文件，我们需要解析URL
    nohup sh -c "npx localtunnel --port 5001 2>&1" > "$APP_DIR/lt.log" 2>&1 &
    LT_PID=$!
    echo $LT_PID > "$LT_PID_FILE"

    # 等待并解析URL
    for i in {1..20}; do
        sleep 1

        # localtunnel 输出格式: "your url is: https://xxx.loca.lt"
        PUBLIC_URL=$(grep -o "https://[a-zA-Z0-9_-]*\.loca\.lt" "$APP_DIR/lt.log" 2>/dev/null | head -1)

        if [ -n "$PUBLIC_URL" ]; then
            TUNNEL_TYPE="localtunnel"
            return 0
        fi

        # 检查是否报错
        if grep -q "error\|ERR_" "$APP_DIR/lt.log" 2>/dev/null; then
            break
        fi

        if ! kill -0 "$LT_PID" 2>/dev/null; then
            break
        fi
    done

    kill "$LT_PID" 2>/dev/null || true
    rm -f "$LT_PID_FILE"
    return 1
}

# -------- 方案C: cloudflared (备选) --------
try_cloudflared() {
    if ! command -v cloudflared &>/dev/null; then
        return 1
    fi

    print_info "正在尝试 Cloudflare Tunnel..."
    nohup cloudflared tunnel --url http://localhost:5001 > "$APP_DIR/cf.log" 2>&1 &
    CF_PID=$!
    echo $CF_PID > "$APP_DIR/.cf.pid"

    for i in {1..20}; do
        sleep 1
        PUBLIC_URL=$(grep -o "https://[a-zA-Z0-9_-]*\.trycloudflare\.com" "$APP_DIR/cf.log" 2>/dev/null | head -1)
        if [ -n "$PUBLIC_URL" ]; then
            TUNNEL_TYPE="cloudflared"
            return 0
        fi
        if ! kill -0 "$CF_PID" 2>/dev/null; then
            break
        fi
    done

    kill "$CF_PID" 2>/dev/null || true
    rm -f "$APP_DIR/.cf.pid"
    return 1
}

# -------- 显示结果 --------
show_result() {
    echo ""
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo -e "║  ${BOLD}🎉 EWS Spare Parts APP 公网访问已就绪！${NC}                  ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo ""
    echo -e "  ${BOLD}🔗 公网访问地址:${NC}"
    echo -e "     ${GREEN}${BOLD}$PUBLIC_URL${NC}"
    echo ""
    echo -e "  ${BOLD}📋 请将此链接发送给 EWS 同事，任何设备点击即可访问${NC}"
    echo ""
    echo "───────────────────────────────────────────────────────────────"
    echo -e "  ${CYAN}💡 使用提示:${NC}"
    echo "     • 按 Ctrl+C 停止服务"
    echo "     • 每次重启此脚本，公网地址会变化，需重新发送新链接"
    echo "     • 本地访问: http://127.0.0.1:5001"
    echo "     • PHX 登录密码: Shphoenix1"
    echo ""
    if [ "$TUNNEL_TYPE" = "localtunnel" ]; then
        echo -e "  ${YELLOW}⚠ localtunnel 提示:${NC}"
        echo "     首次访问时可能会显示一个按钮页面，点击继续即可"
        echo ""
    fi
    echo -e "  ${CYAN}📁 日志文件:${NC}"
    echo "     • Flask:  $APP_DIR/flask.log"
    echo "     • Tunnel: $APP_DIR/${TUNNEL_TYPE}.log"
    echo ""
}

# -------- 显示 ngrok 认证帮助 --------
show_ngrok_help() {
    echo ""
    echo "───────────────────────────────────────────────────────────────"
    echo -e "  ${YELLOW}⚠ ngrok 需要认证才能使用${NC}"
    echo ""
    echo -e "  ${BOLD}推荐方案（最稳定）:${NC}"
    echo "     1. 访问 https://dashboard.ngrok.com/signup 注册免费账号"
    echo "     2. 获取 Authtoken: https://dashboard.ngrok.com/get-started/your-authtoken"
    echo "     3. 在本终端运行: ngrok authtoken <你的token>"
    echo "     4. 重新运行此脚本"
    echo ""
    echo -e "  ${BOLD}当前使用备选方案:${NC}"
}

# -------- 停止处理 --------
stop_services() {
    echo ""
    print_warn "正在停止服务..."

    for pidfile in "$FLASK_PID_FILE" "$NGROK_PID_FILE" "$LT_PID_FILE" "$APP_DIR/.cf.pid"; do
        if [ -f "$pidfile" ]; then
            PID=$(cat "$pidfile" 2>/dev/null)
            [ -n "$PID" ] && kill "$PID" 2>/dev/null || true
            rm -f "$pidfile"
        fi
    done

    FLASK_PIDS=$(lsof -ti:5001 2>/dev/null || true)
    [ -n "$FLASK_PIDS" ] && echo "$FLASK_PIDS" | xargs kill -9 2>/dev/null || true

    pkill -f "ngrok http 5001" 2>/dev/null || true
    pkill -f "localtunnel.*5001" 2>/dev/null || true
    pkill -f "cloudflared tunnel" 2>/dev/null || true

    print_success "所有服务已停止"
    echo ""
    exit 0
}

# 捕获 Ctrl+C
trap stop_services INT TERM

# ============================================================
# MAIN
# ============================================================

print_banner
cleanup_all
check_python
check_flask
start_flask

# 尝试隧道方案 (按优先级)
TUNNEL_TYPE=""
PUBLIC_URL=""

if try_ngrok; then
    : # ngrok 成功
elif [ $? -eq 2 ]; then
    # ngrok 需要认证，尝试备选
    show_ngrok_help
    if try_localtunnel; then
        : # localtunnel 成功
    elif try_cloudflared; then
        : # cloudflared 成功
    else
        print_error "所有隧道方案均失败"
        echo ""
        echo -e "  ${BOLD}请尝试以下方案:${NC}"
        echo "     1. 配置 ngrok authtoken (推荐，最稳定)"
        echo "     2. 安装 cloudflared: brew install cloudflared"
        echo "     3. 手动启动本地访问: python3 launcher.py"
        echo ""
        exit 1
    fi
else
    # ngrok 未安装或其他错误，尝试备选
    if try_localtunnel; then
        : # localtunnel 成功
    elif try_cloudflared; then
        : # cloudflared 成功
    else
        print_error "未找到可用的隧道工具"
        echo ""
        echo -e "  ${BOLD}请安装以下任一工具:${NC}"
        echo "     • ngrok:    https://ngrok.com/download (推荐)"
        echo "     • cloudflared: brew install cloudflared"
        echo ""
        exit 1
    fi
fi

show_result

# 保持运行
echo -e "${CYAN}服务运行中，按 Ctrl+C 停止...${NC}"
while true; do
    sleep 5

    # 检查 Flask
    if ! curl -s http://127.0.0.1:5001/ > /dev/null 2>&1; then
        print_warn "Flask 无响应，正在重启..."
        start_flask
    fi

    # 检查隧道
    if [ "$TUNNEL_TYPE" = "ngrok" ] && [ -f "$NGROK_PID_FILE" ]; then
        if ! kill -0 "$(cat "$NGROK_PID_FILE" 2>/dev/null)" 2>/dev/null; then
            print_warn "ngrok 断开，正在重连..."
            if try_ngrok; then
                show_result
            fi
        fi
    fi

done
