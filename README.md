# AI 回忆录 Demo

这个项目用于验证“老照片上传、照片修复、故事生成、照片动态化、回忆卡展示”的最小闭环。

当前已实现：

- FastAPI 基础服务
- 首页上传表单
- JPG、PNG、WebP 照片上传
- 图片内容和 10MB 大小校验
- SQLite 数据保存
- 模拟修复图生成
- SiliconFlow 文案生成真实调用
- 照片信息提取结果保存
- 回忆检索测试页
- 文案、修图、视频、OCR、向量检索统一配置层
- 模型配置状态页展示
- 首页最近记录列表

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

`.env` 只保存本地密钥，已被 Git 忽略，禁止提交。

## 启动

```powershell
uv run uvicorn app.main:app --reload
```

浏览器访问 <http://127.0.0.1:8000>，健康检查地址是 <http://127.0.0.1:8000/health>。

数据目录说明：

- 上传原图保存在 `data/uploads`
- 模拟修复图保存在 `data/processed`
- SQLite 数据库保存在 `data/ai_memoirs.db`

这些运行数据都不应该提交到仓库。

## 模型配置

当前 demo 已预留 6 类能力：

- 文案生成
- 照片修复
- 图生视频
- OCR 文字识别
- 向量化检索
- 检索重排

推荐最少填写方式：只填一个共享 Key，其它能力默认复用。

```env
SILICONFLOW_API_KEY=你的 SiliconFlow API Key
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1

LLM_PROVIDER=siliconflow
LLM_TEXT_MODEL=Qwen/Qwen3.6-35B-A3B

IMAGE_RESTORE_PROVIDER=siliconflow
IMAGE_RESTORE_MODEL=Qwen/Qwen-Image-Edit

IMAGE_TO_VIDEO_PROVIDER=siliconflow
IMAGE_TO_VIDEO_MODEL=Wan-AI/Wan2.2-I2V-A14B

OCR_PROVIDER=siliconflow
OCR_MODEL=PaddlePaddle/PaddleOCR-VL-1.5

EMBEDDING_PROVIDER=siliconflow
EMBEDDING_MODEL=BAAI/bge-m3

RERANK_PROVIDER=siliconflow
RERANK_MODEL=BAAI/bge-reranker-v2-m3
```

说明：

- `SILICONFLOW_API_KEY`：共享 Key，文案、修图、视频、OCR、检索都可复用。
- `LLM_API_KEY`、`IMAGE_RESTORE_API_KEY` 这类单项 Key 可以留空。
- 如果某一项后面要单独控费，再单独填写那一项自己的 API Key。
- 当前真实接入的是：文案生成、照片信息提取、向量检索、检索重排。
- 当前仍是占位配置的是：图片修复、图生视频。

## 手测流程

### 1. 测文案生成 + 照片信息提取

1. 启动服务。
2. 打开首页，上传一张老照片，并填写一句往事描述。
3. 上传完成后会跳到详情页。
4. 检查以下内容是否出现：
   - 文案标题和摘要
   - OCR 文字
   - 场景摘要
   - 人物线索
   - 时间线索
   - 地点线索
   - 关键词

### 2. 测回忆检索

1. 返回首页。
2. 在“回忆检索测试”输入一个关键词，例如：
   - `爷爷 奶奶 老家`
   - `全家福`
   - `院子 合影`
3. 进入检索结果页。
4. 检查是否能返回相关记录，以及相关度、人物线索、地点线索是否合理。

### 3. 看配置状态

- 首页有“模型配置状态”区，可以直接确认哪些能力已经就绪。
- 也可以访问：<http://127.0.0.1:8000/api/capabilities>

## 检查

```powershell
$env:UV_CACHE_DIR = "$PWD\.cache\uv"
uv run pytest
uv run ruff check .
```

## Codex 与 Git

- 仓库级协作规范写在 `AGENTS.md`
- 项目级 Codex 运行设置写在 `.codex/config.toml`
- 个人认证、全局模型偏好和账号配置不要提交到项目仓库
- 默认只改当前工作区；联网和高风险操作需要单独确认
