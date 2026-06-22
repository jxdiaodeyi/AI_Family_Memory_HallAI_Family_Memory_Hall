# AI 回忆录 Demo

本项目用于验证“老照片上传、照片修复、故事生成、照片动态化、回忆卡片”的最小业务闭环。

## 环境要求

- Windows 10/11
- Python 3.12
- uv
- Git

## 初始化

```powershell
Set-Location D:\codex_projects\AI-memoirs
$env:UV_CACHE_DIR = "$PWD\.cache\uv"
uv sync
Copy-Item .env.example .env
```

`.env`只保存本地密钥，已被Git忽略，禁止提交。

## 启动

```powershell
uv run uvicorn app.main:app --reload
```

浏览器访问 <http://127.0.0.1:8000>，健康检查地址为
<http://127.0.0.1:8000/health>。

## 检查

```powershell
uv run pytest
uv run ruff check .
```

## Codex与Git

- 仓库级长期协作规范写在`AGENTS.md`
- 项目级Codex运行设置写在`.codex/config.toml`
- 个人认证、全局模型偏好和账号配置不要提交到项目仓库
- Codex默认可以修改当前工作区，但联网和破坏性操作需要单独确认
