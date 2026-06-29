from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MemoirOwner(Base):
    __tablename__ = "memoir_owners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class MemoryRecord(Base):
    __tablename__ = "memory_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("memoir_owners.id"), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    original_photo: Mapped[str] = mapped_column(String(255))
    processed_photo: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(64))
    file_size: Mapped[int] = mapped_column(Integer)
    story_input: Mapped[str] = mapped_column(Text)
    simulated_title: Mapped[str] = mapped_column(String(255))
    simulated_summary: Mapped[str] = mapped_column(Text)
    restoration_note: Mapped[str] = mapped_column(Text)
    animation_note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class MemoryInsight(Base):
    __tablename__ = "memory_insights"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    record_id: Mapped[int] = mapped_column(ForeignKey("memory_records.id"), unique=True, index=True)
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    scene_summary: Mapped[str] = mapped_column(Text, default="")
    people_hint: Mapped[str] = mapped_column(String(255), default="")
    time_hint: Mapped[str] = mapped_column(String(255), default="")
    location_hint: Mapped[str] = mapped_column(String(255), default="")
    keywords_text: Mapped[str] = mapped_column(Text, default="")
    search_text: Mapped[str] = mapped_column(Text, default="")
    source_provider: Mapped[str] = mapped_column(String(64), default="mock")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

