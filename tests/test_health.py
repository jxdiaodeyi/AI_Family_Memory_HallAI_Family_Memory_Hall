from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.db import Base, create_session_factory
from app.main import app
from app.models import MemoirOwner, MemoryRecord
from app.view_models import SearchHit


client = TestClient(app)


class FakeCopywriter:
    async def generate(self, original_name: str, story_text: str) -> dict[str, str]:
        return {
            "title": f"{original_name} 的真实文案标题",
            "summary": f"基于这段描述生成的真实文案：{story_text}",
            "restoration_note": "当前尚未执行老照片修复。如果照片模糊，可后续单独修复。",
            "animation_note": "这是来自真实模型调用链路的动态化建议。",
        }


class FakeInsightService:
    async def analyze(self, image_path: Path, story_text: str, title: str, summary: str) -> dict[str, str]:
        return {
            "ocr_text": "全家福 1998",
            "scene_summary": "一家人在院子里拍摄的合影。",
            "people_hint": "爷爷, 奶奶, 孙子",
            "time_hint": "1998 年夏天",
            "location_hint": "老家院子",
            "keywords_text": "全家福, 老家, 合影",
            "search_text": "全家福 1998 一家人在院子里拍摄的合影 爷爷 奶奶 孙子 老家院子",
            "source_provider": "siliconflow",
        }


class FakeLowConfidenceInsightService:
    async def analyze(self, image_path: Path, story_text: str, title: str, summary: str) -> dict[str, str]:
        return {
            "ocr_text": "模拟识别：当前未能稳定识别文字。",
            "scene_summary": "模拟场景：这张照片可能记录了家庭时刻。",
            "people_hint": "家庭成员待确认",
            "time_hint": "时间线索待补充",
            "location_hint": "地点线索待补充",
            "keywords_text": "家庭回忆, 老照片",
            "search_text": "家庭回忆 老照片 模拟识别 待确认 待补充",
            "source_provider": "mock",
        }


class FakeRetriever:
    async def search(self, query: str, documents: list) -> list[SearchHit]:
        if not query.strip():
            return []
        return [
            SearchHit(
                record_id=documents[0].record.id,
                owner_id=documents[0].record.owner_id,
                title=documents[0].record.simulated_title,
                summary=documents[0].record.simulated_summary,
                score=0.98,
                people_hint="爷爷, 奶奶, 孙子",
                time_hint="1998 年夏天",
                location_hint="老家院子",
                keywords_text="全家福, 老家, 合影",
            )
        ]


def make_png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (8, 8), color=(178, 145, 92)).save(buffer, format="PNG")
    return buffer.getvalue()


def build_temp_state(tmp_path, insight_service=None):
    session_factory = create_session_factory(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(bind=session_factory.kw["bind"])
    return {
        "upload_dir": tmp_path,
        "processed_dir": tmp_path / "processed",
        "session_factory": session_factory,
        "copywriter": FakeCopywriter(),
        "insight_service": insight_service or FakeInsightService(),
        "retriever": FakeRetriever(),
    }


def swap_app_state(temp_state: dict):
    original_state = {
        "upload_dir": app.state.upload_dir,
        "processed_dir": app.state.processed_dir,
        "session_factory": app.state.session_factory,
        "copywriter": app.state.copywriter,
        "insight_service": app.state.insight_service,
        "retriever": app.state.retriever,
    }
    app.state.upload_dir = temp_state["upload_dir"]
    app.state.processed_dir = temp_state["processed_dir"]
    app.state.session_factory = temp_state["session_factory"]
    app.state.copywriter = temp_state["copywriter"]
    app.state.insight_service = temp_state["insight_service"]
    app.state.retriever = temp_state["retriever"]
    return original_state


def restore_app_state(original_state: dict):
    app.state.upload_dir = original_state["upload_dir"]
    app.state.processed_dir = original_state["processed_dir"]
    app.state.session_factory = original_state["session_factory"]
    app.state.copywriter = original_state["copywriter"]
    app.state.insight_service = original_state["insight_service"]
    app.state.retriever = original_state["retriever"]


def create_owner(session_factory, name: str = "王秀兰") -> MemoirOwner:
    session = session_factory()
    try:
        owner = MemoirOwner(name=name)
        session.add(owner)
        session.commit()
        session.refresh(owner)
        return owner
    finally:
        session.close()


def test_home_page() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "AI 家庭回忆录" in response.text
    assert "查看更多" in response.text
    assert "老照片修复" in response.text
    assert "后台管理" in response.text


def test_memoir_management_page() -> None:
    response = client.get("/memoirs/manage")

    assert response.status_code == 200
    assert "用户记忆馆管理" in response.text
    assert "查找" in response.text
    assert "新建" in response.text


def test_admin_dashboard() -> None:
    response = client.get("/admin")

    assert response.status_code == 200
    assert "后台管理" in response.text
    assert "模型配置状态" in response.text


def test_photo_restore_page() -> None:
    response = client.get("/photo-restore")

    assert response.status_code == 200
    assert "独立修复页" in response.text
    assert "执行老照片修复" in response.text


def test_create_owner_and_open_memoir(tmp_path) -> None:
    temp_state = build_temp_state(tmp_path)
    original_state = swap_app_state(temp_state)
    try:
        response = client.post("/memoirs", data={"owner_name": "王秀兰"})
        session = app.state.session_factory()
        try:
            owner = session.scalar(select(MemoirOwner).where(MemoirOwner.name == "王秀兰"))
        finally:
            session.close()
    finally:
        restore_app_state(original_state)

    assert response.status_code == 200
    assert owner is not None
    assert "王秀兰的记忆馆" in response.text
    assert f'action="/memoirs/{owner.id}/upload"' in response.text
    assert "模型配置状态" not in response.text


def test_standalone_photo_restore(tmp_path) -> None:
    temp_state = build_temp_state(tmp_path)
    original_state = swap_app_state(temp_state)
    try:
        response = client.post(
            "/photo-restore",
            files={"photo": ("repair.png", make_png(), "image/png")},
        )
    finally:
        restore_app_state(original_state)

    assert response.status_code == 200
    assert "修复结果" in response.text
    assert "修复后照片" in response.text
    assert len(list(tmp_path.glob("*.png"))) == 1
    assert len(list((tmp_path / "processed").glob("*.jpg"))) == 1


def test_upload_valid_photo_and_insight(tmp_path) -> None:
    temp_state = build_temp_state(tmp_path)
    original_state = swap_app_state(temp_state)
    owner = create_owner(app.state.session_factory)
    try:
        response = client.post(
            f"/memoirs/{owner.id}/upload",
            data={"story_text": "这是一次家庭团聚的合影。"},
            files={"photo": ("family.png", make_png(), "image/png")},
        )
    finally:
        restore_app_state(original_state)

    assert response.status_code == 200
    assert "真实文案标题" in response.text
    assert "爷爷, 奶奶, 孙子" in response.text
    assert "尚未执行老照片修复" in response.text
    assert "信息提取结果比较模糊" not in response.text
    assert "模型配置状态" not in response.text
    assert len(list(tmp_path.glob("*.png"))) == 1
    assert list((tmp_path / "processed").glob("*.jpg")) == [] if (tmp_path / "processed").exists() else True
    assert Path(tmp_path / "test.db").exists()


def test_low_confidence_upload_suggests_restore_and_can_restore(tmp_path) -> None:
    temp_state = build_temp_state(tmp_path, insight_service=FakeLowConfidenceInsightService())
    original_state = swap_app_state(temp_state)
    owner = create_owner(app.state.session_factory)
    try:
        upload_response = client.post(
            f"/memoirs/{owner.id}/upload",
            data={"story_text": "这是一次老照片测试。"},
            files={"photo": ("blur.png", make_png(), "image/png")},
        )
        session = app.state.session_factory()
        try:
            memory_id = session.scalar(select(MemoryRecord.id))
        finally:
            session.close()
        restore_response = client.post(f"/memories/{memory_id}/restore")
        session = app.state.session_factory()
        try:
            restored_record = session.scalar(select(MemoryRecord).where(MemoryRecord.id == memory_id))
        finally:
            session.close()
    finally:
        restore_app_state(original_state)

    assert upload_response.status_code == 200
    assert "信息提取结果比较模糊" in upload_response.text
    assert restore_response.status_code == 200
    assert "修复结果" in restore_response.text
    assert restored_record is not None
    assert restored_record.processed_photo.endswith(".jpg")
    assert "已执行老照片修复流程" in restored_record.restoration_note
    assert len(list((tmp_path / "processed").glob("*.jpg"))) == 1


def test_search_results(tmp_path) -> None:
    temp_state = build_temp_state(tmp_path)
    original_state = swap_app_state(temp_state)
    owner = create_owner(app.state.session_factory)
    try:
        client.post(
            f"/memoirs/{owner.id}/upload",
            data={"story_text": "这是一次家庭团聚的合影。"},
            files={"photo": ("family.png", make_png(), "image/png")},
        )
        response = client.get(f"/memoirs/{owner.id}/search", params={"q": "爷爷 奶奶 老家"})
    finally:
        restore_app_state(original_state)

    assert response.status_code == 200
    assert "回忆检索结果" in response.text
    assert "相关度 0.98" in response.text
    assert "老家院子" in response.text
    assert "王秀兰的记忆馆" in response.text
    assert "返回记忆馆管理页" in response.text


def test_delete_all_memoirs(tmp_path) -> None:
    temp_state = build_temp_state(tmp_path)
    original_state = swap_app_state(temp_state)
    try:
        client.post("/memoirs", data={"owner_name": "王秀兰"})
        response = client.post("/memoirs/delete-all")
        session = app.state.session_factory()
        try:
            owners = session.scalars(select(MemoirOwner)).all()
        finally:
            session.close()
    finally:
        restore_app_state(original_state)

    assert response.status_code == 200
    assert owners == []
    assert "还没有任何用户回忆录" in response.text


def test_reject_invalid_photo(tmp_path) -> None:
    temp_state = build_temp_state(tmp_path)
    original_state = swap_app_state(temp_state)
    owner = create_owner(app.state.session_factory)
    try:
        response = client.post(
            f"/memoirs/{owner.id}/upload",
            files={"photo": ("fake.jpg", b"not an image", "image/jpeg")},
        )
    finally:
        restore_app_state(original_state)

    assert response.status_code == 400
    assert "文件不是有效图片" in response.text
    assert list(tmp_path.glob("*.png")) == []
    assert list((tmp_path / "processed").glob("*.jpg")) == [] if (tmp_path / "processed").exists() else True


