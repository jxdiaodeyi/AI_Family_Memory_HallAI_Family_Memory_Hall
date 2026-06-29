from __future__ import annotations

import json
import logging

import httpx

from app.demo_pipeline import build_mock_result
from app.settings import Settings


logger = logging.getLogger(__name__)


class MemoryCopywriter:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def generate(self, original_name: str, story_text: str) -> dict[str, str]:
        provider = self.settings.llm_provider.strip().lower()
        if provider == "siliconflow" and self.settings.resolved_llm_api_key:
            try:
                return await self._generate_with_siliconflow(original_name, story_text)
            except Exception as exc:
                logger.exception("SiliconFlow 文案生成失败: %s", exc)
                return self._build_fallback(original_name, story_text, "真实文案生成失败，已自动回退为模拟结果。")

        return self._build_fallback(original_name, story_text, "当前使用模拟文案服务。")

    async def _generate_with_siliconflow(self, original_name: str, story_text: str) -> dict[str, str]:
        prompt = self._build_prompt(original_name, story_text)
        headers = {
            "Authorization": f"Bearer {self.settings.resolved_llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.llm_text_model,
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是一个家庭回忆录文案助手。"
                        "请根据照片名和用户提供的往事，生成适合中文家庭回忆录页面展示的结果。"
                        "输出必须是 JSON，包含 title、summary、restoration_note、animation_note 四个字段。"
                        "不要输出 Markdown，不要输出代码块。"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }
        timeout = httpx.Timeout(
            connect=20.0,
            read=self.settings.llm_request_timeout,
            write=30.0,
            pool=30.0,
        )

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{self.settings.llm_base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()

        content = response.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        return {
            "title": str(data["title"]).strip(),
            "summary": str(data["summary"]).strip(),
            "restoration_note": str(data["restoration_note"]).strip(),
            "animation_note": str(data["animation_note"]).strip(),
        }

    def _build_prompt(self, original_name: str, story_text: str) -> str:
        return (
            f"照片文件名：{original_name}\n"
            f"用户描述：{story_text.strip() or '用户暂未填写照片故事。'}\n"
            "请生成：\n"
            "1. 一个适合页面展示的中文标题，20字以内。\n"
            "2. 一段 80-120 字的回忆摘要。\n"
            "3. 一段 40-80 字的老照片修复说明。\n"
            "4. 一段 40-80 字的照片动态化短片建议。\n"
            "请直接返回 JSON 对象。"
        )

    def _build_fallback(self, original_name: str, story_text: str, note: str) -> dict[str, str]:
        result = build_mock_result(original_name, story_text)
        result["summary"] = f"{result['summary']} {note}"
        return result
