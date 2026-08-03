#!/bin/bash
# ============================================================
# 推送代码到 GitHub（用于 Render.com 部署）
# 请将 YOUR_GITHUB_USERNAME 替换为你的 GitHub 用户名
# ============================================================

GITHUB_USERNAME="YOUR_GITHUB_USERNAME"
REPO_NAME="ews-spare-parts-app"

if [ "$GITHUB_USERNAME" = "YOUR_GITHUB_USERNAME" ]; then
    echo "错误：请先编辑此脚本，将 YOUR_GITHUB_USERNAME 替换为你的 GitHub 用户名"
    echo "例如：GITHUB_USERNAME=\"john_doe\""
    exit 1
fi

echo "正在推送代码到 GitHub: $GITHUB_USERNAME/$REPO_NAME"

cd "$(dirname "$0")"

# 添加远程仓库
git remote add origin "https://github.com/$GITHUB_USERNAME/$REPO_NAME.git" 2>/dev/null || git remote set-url origin "https://github.com/$GITHUB_USERNAME/$REPO_NAME.git"

# 推送代码
git branch -M main
git push -u origin main

echo ""
if [ $? -eq 0 ]; then
    echo "✅ 推送成功！"
    echo ""
    echo "下一步：访问 https://render.com 部署你的应用"
    echo "详见 DEPLOY.md 文件"
else
    echo "❌ 推送失败，请检查："
    echo "   1. GitHub 用户名是否正确"
    echo "   2. 是否已在 GitHub 创建仓库"
    echo "   3. 是否已登录 GitHub（浏览器）"
fi
