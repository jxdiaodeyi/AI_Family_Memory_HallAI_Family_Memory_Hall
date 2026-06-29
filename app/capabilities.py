from dataclasses import dataclass

from app.settings import Settings


@dataclass
class CapabilityStatus:
    key: str
    title: str
    provider: str
    model: str
    ready: bool
    note: str


def build_capability_statuses(settings: Settings) -> list[CapabilityStatus]:
    return [
        CapabilityStatus(
            key="llm",
            title="回忆文案生成",
            provider=settings.llm_provider,
            model=settings.llm_text_model,
            ready=_is_ready(settings.llm_provider, settings.resolved_llm_api_key),
            note="负责生成标题、摘要、修复说明和动态化建议。",
        ),
        CapabilityStatus(
            key="vision",
            title="照片信息提取",
            provider=settings.vision_provider,
            model=settings.vision_model,
            ready=_is_ready(settings.vision_provider, settings.resolved_vision_api_key),
            note="负责场景摘要、人物线索、时间线索、地点线索和关键词提取。",
        ),
        CapabilityStatus(
            key="image_restore",
            title="照片修复",
            provider=settings.image_restore_provider,
            model=settings.image_restore_model,
            ready=_is_ready(settings.image_restore_provider, settings.resolved_image_restore_api_key),
            note="后续用于老照片增强、去噪、补色和编辑。",
        ),
        CapabilityStatus(
            key="image_to_video",
            title="图生视频",
            provider=settings.image_to_video_provider,
            model=settings.image_to_video_model,
            ready=_is_ready(settings.image_to_video_provider, settings.resolved_image_to_video_api_key),
            note="后续用于把照片动态化成短视频片段。",
        ),
        CapabilityStatus(
            key="ocr",
            title="文字 OCR",
            provider=settings.ocr_provider,
            model=settings.ocr_model,
            ready=_is_ready(settings.ocr_provider, settings.resolved_ocr_api_key),
            note="预留给严格 OCR 场景，例如照片背面文字、奖状和证书。",
        ),
        CapabilityStatus(
            key="embedding",
            title="回忆检索向量化",
            provider=settings.embedding_provider,
            model=settings.embedding_model,
            ready=_is_ready(settings.embedding_provider, settings.resolved_embedding_api_key),
            note="后续用于人物、地点、年份、事件的相似内容检索。",
        ),
        CapabilityStatus(
            key="rerank",
            title="检索结果重排",
            provider=settings.rerank_provider,
            model=settings.rerank_model,
            ready=_is_ready(settings.rerank_provider, settings.resolved_rerank_api_key),
            note="后续用于把最相关的回忆片段排在前面。",
        ),
    ]


def _is_ready(provider: str, api_key: str) -> bool:
    normalized = provider.strip().lower()
    if normalized == "mock":
        return True
    return bool(api_key.strip())
