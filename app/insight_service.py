from __future__ import annotations

import base64
import json
import logging
from pathlib import Path

import httpx

from app.settings import Settings


logger = logging.getLogger(__name__)


class PhotoInsightService:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def analyze(self, image_path: Path, story_text: str, title: str, summary: str) -> dict[str, str]:
        provider = self.settings.vision_provider.strip().lower()
        if provider == "siliconflow" and self.settings.resolved_vision_api_key:
            try:
                result = await self._analyze_with_siliconflow(image_path, story_text, title, summary)
                result["source_provider"] = "siliconflow"
                result["search_text"] = self._build_search_text(result, story_text, title, summary)
                return result
            except Exception as exc:
                logger.exception("SiliconFlow 照片信息提取失败: %s", exc)

        result = self._build_mock_insight(story_text, title, summary)
        result["source_provider"] = "mock"
        result["search_text"] = self._build_search_text(result, story_text, title, summary)
        return result

    async def _analyze_with_siliconflow(
        self,
        image_path: Path,
        story_text: str,
        title: str,
        summary: str,
    ) -> dict[str, str]:
        suffix = image_path.suffix.lower().replace('.', '') or 'jpeg'
        mime_type = 'jpeg' if suffix == 'jpg' else suffix
        encoded = base64.b64encode(image_path.read_bytes()).decode('utf-8')
        prompt = (
            f"照片标题：{title}\n"
            f"用户描述：{story_text.strip() or '用户暂未填写照片故事。'}\n"
            f"现有摘要：{summary}\n"
            "请识别和整理这张照片的信息，并以 JSON 输出："
            "ocr_text、scene_summary、people_hint、time_hint、location_hint、keywords_text。"
            "如果无法确定，请尽量给出保守描述，不要编造具体事实。"
            "请直接输出 JSON，不要输出 Markdown 和代码块。"
        )
        payload = {
            'model': self.settings.vision_model,
            'temperature': 0.2,
            'response_format': {'type': 'json_object'},
            'messages': [
                {
                    'role': 'user',
                    'content': [
                        {'type': 'text', 'text': prompt},
                        {'type': 'image_url', 'image_url': {'url': f'data:image/{mime_type};base64,{encoded}'}},
                    ],
                }
            ],
        }
        timeout = httpx.Timeout(connect=20.0, read=120.0, write=30.0, pool=30.0)
        headers = {
            'Authorization': f'Bearer {self.settings.resolved_vision_api_key}',
            'Content-Type': 'application/json',
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{self.settings.siliconflow_base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()

        content = response.json()['choices'][0]['message']['content']
        data = json.loads(content)
        return {
            'ocr_text': str(data.get('ocr_text', '')).strip(),
            'scene_summary': str(data.get('scene_summary', '')).strip(),
            'people_hint': str(data.get('people_hint', '')).strip(),
            'time_hint': str(data.get('time_hint', '')).strip(),
            'location_hint': str(data.get('location_hint', '')).strip(),
            'keywords_text': str(data.get('keywords_text', '')).strip(),
        }

    def _build_mock_insight(self, story_text: str, title: str, summary: str) -> dict[str, str]:
        seed = story_text.strip() or summary or title
        clipped = seed[:36]
        return {
            'ocr_text': '模拟识别：当前未接入真实图片理解，暂以用户描述作为线索来源。',
            'scene_summary': f'模拟场景：这张照片可能记录了“{clipped}”相关的家庭时刻。',
            'people_hint': '家庭成员待确认',
            'time_hint': '时间线索待补充',
            'location_hint': '地点线索待补充',
            'keywords_text': f'家庭回忆, 老照片, {clipped}',
        }

    def _build_search_text(self, insight: dict[str, str], story_text: str, title: str, summary: str) -> str:
        return '\n'.join(
            part
            for part in [
                title,
                summary,
                story_text,
                insight.get('ocr_text', ''),
                insight.get('scene_summary', ''),
                insight.get('people_hint', ''),
                insight.get('time_hint', ''),
                insight.get('location_hint', ''),
                insight.get('keywords_text', ''),
            ]
            if part
        )
