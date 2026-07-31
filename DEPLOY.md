# EWS Spare Parts APP - 固定公网URL部署指南

## 方案一：部署到 Render.com（推荐 ⭐）

**优点**：完全免费、URL永久固定、无需一直开着你的电脑、自动重启

### 部署步骤

#### 第1步：创建 GitHub 仓库

1. 访问 [github.com](https://github.com) 注册/登录账号
2. 点击右上角 **+** → **New repository**
3. 仓库名填：`ews-spare-parts-app`
4. 选择 **Public**（免费版只能部署公开仓库）
5. 点击 **Create repository**

#### 第2步：上传代码到 GitHub

在终端运行以下命令（在项目目录内）：

```bash
cd /Users/yujinghao/Documents/kimi/workspace/ews_spare_parts_app

# 初始化 git
git init

# 添加所有文件
git add .

# 提交
git commit -m "Initial commit"

# 连接远程仓库（将 YOUR_USERNAME 替换为你的 GitHub 用户名）
git remote add origin https://github.com/YOUR_USERNAME/ews-spare-parts-app.git

# 推送代码
git branch -M main
git push -u origin main
```

#### 第3步：在 Render.com 部署

1. 访问 [render.com](https://render.com) 注册/登录账号（可用 GitHub 账号直接登录）
2. 点击 **New +** → **Web Service**
3. 选择 **Build and deploy from a Git repository**
4. 连接你的 GitHub 账号，选择 `ews-spare-parts-app` 仓库
5. 配置如下：
   - **Name**: `ews-spare-parts`（这会成为你的URL前缀）
   - **Region**: 选择离你最近的（如 Singapore）
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn -w 4 -b 0.0.0.0:$PORT app:app`
6. 点击 **Create Web Service**

#### 第4步：等待部署完成

- 首次部署约需 **3-5 分钟**
- 部署成功后，你会获得固定URL：`https://ews-spare-parts.onrender.com`
- 将此URL发给EWS即可！

#### 第5步：后续更新

每次修改代码后，只需重新推送：

```bash
git add .
git commit -m "Update something"
git push origin main
```

Render 会自动重新部署！

---

## 方案二：ngrok 静态域名（$5/月）

如果你不想部署到云端，可以用 ngrok 的付费静态域名功能。

1. 访问 [ngrok.com](https://ngrok.com) 注册账号
2. 升级到 **Pro 计划**（$5/月）
3. 在 Dashboard 中创建 **Static Domain**（如 `ewsspares.ngrok.app`）
4. 运行：
   ```bash
   ngrok http --domain=ewsspares.ngrok.app 5001
   ```
5. URL 永久固定为 `https://ewsspares.ngrok.app`

---

## 方案三：Cloudflare Tunnel（免费固定URL）

1. 安装 cloudflared：
   ```bash
   brew install cloudflared
   ```
2. 登录 Cloudflare：
   ```bash
   cloudflared tunnel login
   ```
3. 创建命名隧道：
   ```bash
   cloudflared tunnel create ews-spare-parts
   ```
4. 配置路由（获得固定URL）

> 此方案较复杂，推荐直接使用方案一（Render.com）

---

## ⚠️ 注意事项

| 问题 | 解决方案 |
|------|----------|
| Render免费版15分钟无访问会休眠 | 首次访问会慢几秒，之后正常 |
| SQLite数据库在免费版是临时的 | 建议定期备份数据，或升级到付费版 |
| 上传的Excel文件会随部署重置 | 这是免费版的限制，文件存储在临时磁盘 |

---

## 账号信息（部署后）

- **EWS访问**: 直接打开固定URL即可（无需登录）
- **PHX登录**: 点击右上角 "PHX Login"
- **PHX账号**: `phx_admin` / `Shphoenix1`
