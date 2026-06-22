from fastapi import FastAPI

app = FastAPI(title="AI 回忆录 Demo", version="0.1.0")


@app.get("/")
def index() -> dict[str, str]:
    return {
        "name": "AI 回忆录 Demo",
        "status": "ready",
        "next": "实现照片上传与回忆故事采集",
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
