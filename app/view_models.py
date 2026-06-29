from dataclasses import dataclass
from pathlib import Path

from app.models import MemoryInsight, MemoryRecord


@dataclass
class SearchHit:
    record_id: int
    owner_id: int
    title: str
    summary: str
    score: float
    people_hint: str
    time_hint: str
    location_hint: str
    keywords_text: str


@dataclass
class SearchDocument:
    record: MemoryRecord
    insight: MemoryInsight | None

    @property
    def search_text(self) -> str:
        parts = [
            self.record.simulated_title,
            self.record.simulated_summary,
            self.record.story_input,
            self.record.restoration_note,
            self.record.animation_note,
        ]
        if self.insight is not None:
            parts.extend(
                [
                    self.insight.ocr_text,
                    self.insight.scene_summary,
                    self.insight.people_hint,
                    self.insight.time_hint,
                    self.insight.location_hint,
                    self.insight.keywords_text,
                ]
            )
        return "\n".join(part for part in parts if part)


def serialize_record(record: MemoryRecord, insight: MemoryInsight | None = None) -> dict[str, str | int | bool | None]:
    has_restored_photo = bool(record.processed_photo)
    payload: dict[str, str | int | bool | None] = {
        "id": record.id,
        "owner_id": record.owner_id,
        "original_name": record.original_name,
        "story_input": record.story_input,
        "simulated_title": record.simulated_title,
        "simulated_summary": record.simulated_summary,
        "restoration_note": record.restoration_note,
        "animation_note": record.animation_note,
        "original_photo_url": f"/uploads/{record.original_photo}",
        "processed_photo_url": f"/processed/{record.processed_photo}" if has_restored_photo else None,
        "has_restored_photo": has_restored_photo,
        "created_at": record.created_at.strftime("%Y-%m-%d %H:%M"),
        "ocr_text": "",
        "scene_summary": "",
        "people_hint": "",
        "time_hint": "",
        "location_hint": "",
        "keywords_text": "",
        "source_provider": None,
    }
    if insight is not None:
        payload.update(
            {
                "ocr_text": insight.ocr_text,
                "scene_summary": insight.scene_summary,
                "people_hint": insight.people_hint,
                "time_hint": insight.time_hint,
                "location_hint": insight.location_hint,
                "keywords_text": insight.keywords_text,
                "source_provider": insight.source_provider,
            }
        )
    return payload


def image_path_from_record(base_dir: Path, record: MemoryRecord) -> Path:
    return base_dir / "data" / "uploads" / record.original_photo
