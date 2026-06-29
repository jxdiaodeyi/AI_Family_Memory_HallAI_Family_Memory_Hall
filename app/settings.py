from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI 回忆录 Demo"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'ai_memoirs.db').as_posix()}"
    upload_dir: str = str(BASE_DIR / "data" / "uploads")
    processed_dir: str = str(BASE_DIR / "data" / "processed")
    video_dir: str = str(BASE_DIR / "data" / "videos")

    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"

    llm_provider: str = "mock"
    llm_api_key: str = ""
    llm_text_model: str = "Qwen/Qwen3.6-35B-A3B"
    llm_request_timeout: float = 90.0

    vision_provider: str = "mock"
    vision_api_key: str = ""
    vision_model: str = "Qwen/Qwen3-VL-8B-Instruct"

    image_restore_provider: str = "mock"
    image_restore_api_key: str = ""
    image_restore_model: str = "Qwen/Qwen-Image-Edit"

    image_to_video_provider: str = "mock"
    image_to_video_api_key: str = ""
    image_to_video_model: str = "Wan-AI/Wan2.2-I2V-A14B"

    ocr_provider: str = "mock"
    ocr_api_key: str = ""
    ocr_model: str = "PaddlePaddle/PaddleOCR-VL-1.5"

    embedding_provider: str = "mock"
    embedding_api_key: str = ""
    embedding_model: str = "BAAI/bge-m3"

    rerank_provider: str = "mock"
    rerank_api_key: str = ""
    rerank_model: str = "BAAI/bge-reranker-v2-m3"

    siliconflow_site_url: str = Field(default="http://127.0.0.1:8000")
    siliconflow_app_name: str = "AI Memoirs Demo"

    def _resolve_api_key(self, explicit_key: str) -> str:
        return explicit_key.strip() or self.siliconflow_api_key.strip() or self.llm_api_key.strip()

    @property
    def llm_base_url(self) -> str:
        return self.siliconflow_base_url

    @property
    def resolved_llm_api_key(self) -> str:
        return self._resolve_api_key(self.llm_api_key)

    @property
    def resolved_vision_api_key(self) -> str:
        return self._resolve_api_key(self.vision_api_key)

    @property
    def resolved_image_restore_api_key(self) -> str:
        return self._resolve_api_key(self.image_restore_api_key)

    @property
    def resolved_image_to_video_api_key(self) -> str:
        return self._resolve_api_key(self.image_to_video_api_key)

    @property
    def resolved_ocr_api_key(self) -> str:
        return self._resolve_api_key(self.ocr_api_key)

    @property
    def resolved_embedding_api_key(self) -> str:
        return self._resolve_api_key(self.embedding_api_key)

    @property
    def resolved_rerank_api_key(self) -> str:
        return self._resolve_api_key(self.rerank_api_key)


settings = Settings()
