# 部署到 PythonAnywhere 指南

PythonAnywhere 是免费的 Python 托管平台，数据持久保存，不会休眠。

## 1. 注册账号

打开 https://www.pythonanywhere.com/ 注册免费账号。

## 2. 打开 Bash Console

登录后，点击右上角 **Consoles** → **Bash** 打开终端。

## 3. 克隆项目

```bash
cd ~
git clone https://github.com/howardyu913/ews-spare-parts-dashboard.git
```

## 4. 创建虚拟环境

```bash
cd ~/ews-spare-parts-dashboard
python3.10 -m venv venv
source venv/bin/activate
```

## 5. 安装依赖

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

## 6. 修改 WSGI 文件

```bash
nano ~/ews-spare-parts-dashboard/wsgi.py
```

把 `YOUR_USERNAME` 替换为你的 PythonAnywhere 用户名，例如 `howardyu`：

```python
USERNAME = 'howardyu'  # <-- 改成你的用户名
```

按 `Ctrl+X`，然后 `Y`，然后 `Enter` 保存。

## 7. 配置 Web 应用

1. 点击顶部 **Web** 菜单
2. 点击 **Add a new web app**
3. 选择 **Manual configuration**
4. 选择 **Python 3.10**
5. 点击 **Next**

### 7.1 配置 Source code
- **Source code**: `/home/YOUR_USERNAME/ews-spare-parts-dashboard`

### 7.2 配置 Working directory
- **Working directory**: `/home/YOUR_USERNAME/ews-spare-parts-dashboard`

### 7.3 配置 WSGI
- 点击 **WSGI configuration file** 链接
- 删除文件中的所有内容
- 粘贴以下内容（替换 YOUR_USERNAME）：

```python
import sys
import os

USERNAME = 'YOUR_USERNAME'
PROJECT_PATH = f'/home/{USERNAME}/ews-spare-parts-dashboard'

if PROJECT_PATH not in sys.path:
    sys.path.insert(0, PROJECT_PATH)

UPLOAD_PATH = os.path.join(PROJECT_PATH, 'uploads')
os.makedirs(UPLOAD_PATH, exist_ok=True)

from app import app as application
```

### 7.4 配置 Virtualenv
- **Virtualenv**: `/home/YOUR_USERNAME/ews-spare-parts-dashboard/venv`

### 7.5 配置静态文件（重要）
滚动到 **Static files** 部分，添加：
- **URL**: `/static/`
- **Directory**: `/home/YOUR_USERNAME/ews-spare-parts-dashboard/static`

再添加：
- **URL**: `/uploads/`
- **Directory**: `/home/YOUR_USERNAME/ews-spare-parts-dashboard/uploads`

## 8. 初始化数据库

在 Bash Console 中执行：

```bash
cd ~/ews-spare-parts-dashboard
source venv/bin/activate
python -c "from app import init_db; init_db()"
```

## 9. 重启 Web 应用

回到 **Web** 页面，点击绿色的 **Reload** 按钮。

## 10. 访问应用

浏览器打开：
```
https://YOUR_USERNAME.pythonanywhere.com
```

## 默认登录

- **PHX 登录页面**: `https://YOUR_USERNAME.pythonanywhere.com/phx-login`
- **用户名**: `phx_admin`
- **密码**: `Shphoenix1`

## 注意事项

1. **免费套餐限制**:
   - 每天 100 CPU 秒（对修补件跟踪应用完全够用）
   - 512 MB 磁盘空间
   - 出站 HTTP 请求有限制（不影响正常使用）

2. **数据库**: SQLite 文件保存在服务器上，数据不会丢失。

3. **文件上传**: Excel 文件保存在 `uploads/` 文件夹中。

4. **更新代码**: 以后更新时，在 Bash Console 中执行：
   ```bash
   cd ~/ews-spare-parts-dashboard
   git pull origin main
   ```
   然后回到 Web 页面点击 **Reload**。
