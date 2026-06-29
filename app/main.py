from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, Form, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.capabilities import build_capability_statuses
from app.copywriter import MemoryCopywriter
from app.db import Base, create_session_factory, ensure_schema_compatibility
from app.demo_pipeline import create_restored_photo
from app.insight_service import PhotoInsightService
from app.models import MemoirOwner, MemoryInsight, MemoryRecord
from app.retrieval_service import MemoryRetriever
from app.settings import settings
from app.view_models import SearchDocument, serialize_record

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "app" / "templates"
STATIC_DIR = BASE_DIR / "app" / "static"
UPLOAD_DIR = BASE_DIR / Path(settings.upload_dir)
PROCESSED_DIR = BASE_DIR / Path(settings.processed_dir)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
FORMAT_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
LOW_CONFIDENCE_MARKERS = ("待确认", "待补充", "待识别", "模拟识别", "可能", "无法确定")
RESTORE_SHOWCASE = [
    {
        "title": "发黄照片提亮",
        "summary": "针对老照片整体偏黄、对比度低的情况，先做基础亮度和色彩修正。",
        "image": "/static/images/restore-before-after.png",
    },
    {
        "title": "模糊合影增强",
        "summary": "当人物边缘糊成一片时，先做清晰度和锐度拉升，再辅助后续识别。",
        "image": "/static/images/restore-archive.png",
    },
    {
        "title": "破损边角修复预览",
        "summary": "当前 demo 先展示修复入口和流程，后续可替换成真实补边、去噪和上色模型。",
        "image": "/static/images/restore-workspace.png",
    },
]

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title=settings.app_name, version="0.8.0")
app.state.upload_dir = UPLOAD_DIR
app.state.processed_dir = PROCESSED_DIR
app.state.session_factory = create_session_factory(settings.database_url)
ensure_schema_compatibility(app.state.session_factory)
app.state.copywriter = MemoryCopywriter(settings)
app.state.insight_service = PhotoInsightService(settings)
app.state.retriever = MemoryRetriever(settings)
Base.metadata.create_all(bind=app.state.session_factory.kw["bind"])
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/processed", StaticFiles(directory=PROCESSED_DIR), name="processed")

templates = Jinja2Templates(directory=TEMPLATES_DIR)


@contextmanager
def get_session(request: Request):
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def build_common_context() -> dict[str, object]:
    capabilities = build_capability_statuses(settings)
    return {
        "llm_provider": settings.llm_provider,
        "llm_text_model": settings.llm_text_model,
        "capabilities": capabilities,
    }


def build_owner_payload(owner: MemoirOwner, record_count: int) -> dict[str, object]:
    return {
        "id": owner.id,
        "name": owner.name,
        "title": f"{owner.name}的记忆馆",
        "record_count": record_count,
        "created_at": owner.created_at.strftime("%Y-%m-%d %H:%M"),
    }


def load_owner_cards(session: Session, query: str = "", limit: int | None = None) -> list[dict[str, object]]:
    statement = select(MemoirOwner)
    if query.strip():
        statement = statement.where(MemoirOwner.name.contains(query.strip()))
    statement = statement.order_by(MemoirOwner.id.desc())
    if limit is not None:
        statement = statement.limit(limit)

    owners = session.scalars(statement).all()
    if not owners:
        return []

    counts = {
        owner_id: count
        for owner_id, count in session.execute(
            select(MemoryRecord.owner_id, func.count(MemoryRecord.id)).group_by(MemoryRecord.owner_id)
        ).all()
    }
    return [build_owner_payload(owner, counts.get(owner.id, 0)) for owner in owners]


def load_owner_or_none(session: Session, owner_id: int) -> MemoirOwner | None:
    return session.get(MemoirOwner, owner_id)


def load_recent_records(session: Session, owner_id: int, limit: int = 6) -> list[dict[str, object]]:
    records = session.scalars(
        select(MemoryRecord)
        .where(MemoryRecord.owner_id == owner_id)
        .order_by(MemoryRecord.id.desc())
        .limit(limit)
    ).all()
    if not records:
        return []
    insights = {
        insight.record_id: insight
        for insight in session.scalars(
            select(MemoryInsight).where(MemoryInsight.record_id.in_([record.id for record in records]))
        ).all()
    }
    return [serialize_record(record, insights.get(record.id)) for record in records]


def load_search_documents(session: Session, owner_id: int) -> list[SearchDocument]:
    records = session.scalars(
        select(MemoryRecord).where(MemoryRecord.owner_id == owner_id).order_by(MemoryRecord.id.desc())
    ).all()
    if not records:
        return []
    insights = {
        insight.record_id: insight
        for insight in session.scalars(
            select(MemoryInsight).where(MemoryInsight.record_id.in_([record.id for record in records]))
        ).all()
    }
    return [SearchDocument(record=record, insight=insights.get(record.id)) for record in records]


def load_owner_context(session: Session, owner_id: int) -> dict[str, object] | None:
    owner = load_owner_or_none(session, owner_id)
    if owner is None:
        return None
    record_count = session.scalar(
        select(func.count(MemoryRecord.id)).where(MemoryRecord.owner_id == owner_id)
    ) or 0
    return build_owner_payload(owner, record_count)


def load_admin_summary(session: Session) -> dict[str, int]:
    return {
        "owner_count": session.scalar(select(func.count(MemoirOwner.id))) or 0,
        "record_count": session.scalar(select(func.count(MemoryRecord.id))) or 0,
        "insight_count": session.scalar(select(func.count(MemoryInsight.id))) or 0,
    }


def management_error(request: Request, message: str, query: str = "") -> HTMLResponse:
    with get_session(request) as session:
        owners = load_owner_cards(session, query=query)

    context = {
        "error": message,
        "owners": owners,
        "query": query,
    }
    return templates.TemplateResponse(
        request=request,
        name="memoir_management.html",
        context=context,
        status_code=status.HTTP_400_BAD_REQUEST,
    )


def memoir_not_found(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="not_found.html",
        context={"message": "未找到对应的回忆录，请返回管理页重新选择。"},
        status_code=status.HTTP_404_NOT_FOUND,
    )


def upload_error(request: Request, owner_id: int, message: str) -> HTMLResponse:
    with get_session(request) as session:
        owner = load_owner_context(session, owner_id)
        if owner is None:
            return memoir_not_found(request)
        records = load_recent_records(session, owner_id)

    context = {
        "error": message,
        "max_upload_mb": MAX_UPLOAD_BYTES // 1024 // 1024,
        "records": records,
        "owner": owner,
    }
    return templates.TemplateResponse(
        request=request,
        name="memoir_workspace.html",
        context=context,
        status_code=status.HTTP_400_BAD_REQUEST,
    )


def restore_page_error(request: Request, message: str) -> HTMLResponse:
    context = {
        "error": message,
        "max_upload_mb": MAX_UPLOAD_BYTES // 1024 // 1024,
    }
    return templates.TemplateResponse(
        request=request,
        name="photo_restore.html",
        context=context,
        status_code=status.HTTP_400_BAD_REQUEST,
    )


def is_unclear_text(value: str) -> bool:
    clean = value.strip()
    if not clean:
        return True
    return any(marker in clean for marker in LOW_CONFIDENCE_MARKERS)


def should_suggest_restore(record_payload: dict[str, object]) -> bool:
    if bool(record_payload.get("has_restored_photo")):
        return False

    fields = [
        str(record_payload.get("ocr_text") or ""),
        str(record_payload.get("scene_summary") or ""),
        str(record_payload.get("people_hint") or ""),
        str(record_payload.get("time_hint") or ""),
        str(record_payload.get("location_hint") or ""),
        str(record_payload.get("keywords_text") or ""),
    ]
    unclear_count = sum(1 for item in fields if is_unclear_text(item))
    return unclear_count >= 4


async def read_valid_photo(photo: UploadFile) -> tuple[bytes | None, str | None, str | None]:
    content_type = photo.content_type
    if content_type not in ALLOWED_CONTENT_TYPES:
        await photo.close()
        return None, None, "仅支持 JPG、PNG 或 WebP 格式的照片。"

    try:
        content = await photo.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await photo.close()

    if not content:
        return None, None, "照片内容为空，请重新选择。"
    if len(content) > MAX_UPLOAD_BYTES:
        return None, None, "照片不能超过 10MB。"

    try:
        with Image.open(BytesIO(content)) as image:
            image.verify()
            image_format = image.format
    except (UnidentifiedImageError, OSError):
        return None, None, "文件不是有效图片，请重新选择。"

    extension = FORMAT_EXTENSIONS.get(image_format or "")
    if extension is None:
        return None, None, "图片编码不受支持，请转换为 JPG、PNG 或 WebP。"
    return content, extension, None


def save_original_photo(content: bytes, extension: str, upload_dir: Path) -> tuple[str, Path]:
    stored_name = f"{uuid4().hex}{extension}"
    image_path = upload_dir / stored_name
    image_path.write_bytes(content)
    return stored_name, image_path


def create_restored_asset(content: bytes, processed_dir: Path) -> str:
    processed_name = f"{uuid4().hex}.jpg"
    (processed_dir / processed_name).write_bytes(create_restored_photo(content))
    return processed_name


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    with get_session(request) as session:
        featured_owners = load_owner_cards(session, limit=3)
        summary = load_admin_summary(session)

    context = {
        "featured_owners": featured_owners,
        "owner_total": summary["owner_count"],
        "restore_showcase": RESTORE_SHOWCASE,
    }
    return templates.TemplateResponse(request=request, name="home.html", context=context)


@app.get("/memoirs/manage", response_class=HTMLResponse)
def memoir_management(request: Request, q: str = Query(default="")) -> HTMLResponse:
    with get_session(request) as session:
        owners = load_owner_cards(session, query=q)

    context = {
        "owners": owners,
        "query": q,
    }
    return templates.TemplateResponse(request=request, name="memoir_management.html", context=context)


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request) -> HTMLResponse:
    with get_session(request) as session:
        summary = load_admin_summary(session)

    context = {
        "summary": summary,
        **build_common_context(),
    }
    return templates.TemplateResponse(request=request, name="admin_dashboard.html", context=context)


@app.get("/photo-restore", response_class=HTMLResponse)
def photo_restore_page(request: Request) -> HTMLResponse:
    context = {
        "max_upload_mb": MAX_UPLOAD_BYTES // 1024 // 1024,
    }
    return templates.TemplateResponse(request=request, name="photo_restore.html", context=context)


@app.post("/photo-restore", response_class=HTMLResponse)
async def photo_restore_submit(request: Request, photo: UploadFile = File(...)) -> HTMLResponse:
    content, extension, error = await read_valid_photo(photo)
    if error is not None or content is None or extension is None:
        return restore_page_error(request, error or "上传失败。")

    upload_dir: Path = request.app.state.upload_dir
    processed_dir: Path = request.app.state.processed_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    stored_name, _ = save_original_photo(content, extension, upload_dir)
    processed_name = create_restored_asset(content, processed_dir)

    context = {
        "max_upload_mb": MAX_UPLOAD_BYTES // 1024 // 1024,
        "result": {
            "original_photo_url": f"/uploads/{stored_name}",
            "processed_photo_url": f"/processed/{processed_name}",
            "restoration_note": "已执行当前 demo 的老照片修复流程，完成基础增强、对比度拉升和清晰度提升。",
        },
    }
    return templates.TemplateResponse(request=request, name="photo_restore.html", context=context)


@app.post("/memoirs", response_class=HTMLResponse)
def create_memoir_owner(request: Request, owner_name: str = Form(...)) -> HTMLResponse:
    clean_name = owner_name.strip()
    if not clean_name:
        return management_error(request, "回忆录名称不能为空，请填写用户姓名或称呼。")

    with get_session(request) as session:
        existed = session.scalar(select(MemoirOwner).where(MemoirOwner.name == clean_name))
        if existed is not None:
            return management_error(request, "该用户回忆录已存在，请直接进入或换一个名称。")

        owner = MemoirOwner(name=clean_name)
        session.add(owner)
        session.commit()
        session.refresh(owner)

    return RedirectResponse(url=f"/memoirs/{owner.id}", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/memoirs/delete-all")
def delete_all_memoirs(request: Request) -> RedirectResponse:
    with get_session(request) as session:
        session.query(MemoryInsight).delete()
        session.query(MemoryRecord).delete()
        session.query(MemoirOwner).delete()
        session.commit()

    return RedirectResponse(url="/memoirs/manage", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/memoirs/{owner_id}/delete")
def delete_owner_memoir(request: Request, owner_id: int) -> RedirectResponse:
    with get_session(request) as session:
        owner = load_owner_or_none(session, owner_id)
        if owner is not None:
            record_ids = session.scalars(select(MemoryRecord.id).where(MemoryRecord.owner_id == owner_id)).all()
            if record_ids:
                session.query(MemoryInsight).filter(MemoryInsight.record_id.in_(record_ids)).delete(
                    synchronize_session=False
                )
            session.query(MemoryRecord).filter(MemoryRecord.owner_id == owner_id).delete(synchronize_session=False)
            session.delete(owner)
            session.commit()

    return RedirectResponse(url="/memoirs/manage", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/memoirs/{owner_id}", response_class=HTMLResponse)
def memoir_home(request: Request, owner_id: int) -> HTMLResponse:
    with get_session(request) as session:
        owner = load_owner_context(session, owner_id)
        if owner is None:
            return memoir_not_found(request)
        records = load_recent_records(session, owner_id)

    context = {
        "max_upload_mb": MAX_UPLOAD_BYTES // 1024 // 1024,
        "records": records,
        "owner": owner,
    }
    return templates.TemplateResponse(request=request, name="memoir_workspace.html", context=context)


@app.post("/memoirs/{owner_id}/upload", response_class=HTMLResponse)
async def upload_photo(
    request: Request,
    owner_id: int,
    story_text: str = Form(""),
    photo: UploadFile = File(...),
) -> HTMLResponse:
    with get_session(request) as session:
        owner = load_owner_or_none(session, owner_id)
    if owner is None:
        await photo.close()
        return memoir_not_found(request)

    content, extension, error = await read_valid_photo(photo)
    if error is not None or content is None or extension is None:
        return upload_error(request, owner_id, error or "上传失败。")

    upload_dir: Path = request.app.state.upload_dir
    processed_dir: Path = request.app.state.processed_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    stored_name, image_path = save_original_photo(content, extension, upload_dir)

    copywriter: MemoryCopywriter = request.app.state.copywriter
    generated_result = await copywriter.generate(photo.filename or "未命名照片", story_text)

    with get_session(request) as session:
        record = MemoryRecord(
            owner_id=owner_id,
            original_name=photo.filename or "未命名照片",
            original_photo=stored_name,
            processed_photo="",
            content_type=photo.content_type or "application/octet-stream",
            file_size=len(content),
            story_input=story_text.strip() or "用户暂未填写照片故事。",
            simulated_title=generated_result["title"],
            simulated_summary=generated_result["summary"],
            restoration_note=generated_result["restoration_note"],
            animation_note=generated_result["animation_note"],
        )
        session.add(record)
        session.commit()
        session.refresh(record)

        insight_service: PhotoInsightService = request.app.state.insight_service
        insight_payload = await insight_service.analyze(
            image_path=image_path,
            story_text=record.story_input,
            title=record.simulated_title,
            summary=record.simulated_summary,
        )
        insight = MemoryInsight(
            record_id=record.id,
            ocr_text=insight_payload["ocr_text"],
            scene_summary=insight_payload["scene_summary"],
            people_hint=insight_payload["people_hint"],
            time_hint=insight_payload["time_hint"],
            location_hint=insight_payload["location_hint"],
            keywords_text=insight_payload["keywords_text"],
            search_text=insight_payload["search_text"],
            source_provider=insight_payload["source_provider"],
        )
        session.add(insight)
        session.commit()

    return RedirectResponse(url=f"/memories/{record.id}", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/memories/{record_id}/restore")
def restore_memory_photo(request: Request, record_id: int) -> RedirectResponse:
    upload_dir: Path = request.app.state.upload_dir
    processed_dir: Path = request.app.state.processed_dir
    processed_dir.mkdir(parents=True, exist_ok=True)

    with get_session(request) as session:
        record = session.get(MemoryRecord, record_id)
        if record is None:
            return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

        original_path = upload_dir / record.original_photo
        if not original_path.exists():
            return RedirectResponse(url=f"/memories/{record.id}", status_code=status.HTTP_303_SEE_OTHER)

        processed_name = create_restored_asset(original_path.read_bytes(), processed_dir)
        record.processed_photo = processed_name
        record.restoration_note = (
            "已执行老照片修复流程：完成基础增强、对比度拉升和清晰度提升。"
            "当前结果用于 demo 验证，后续可替换成真实修复模型。"
        )
        session.add(record)
        session.commit()

    return RedirectResponse(url=f"/memories/{record_id}", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/memories/{record_id}", response_class=HTMLResponse)
def memory_detail(request: Request, record_id: int) -> HTMLResponse:
    with get_session(request) as session:
        record = session.get(MemoryRecord, record_id)
        insight = session.scalar(select(MemoryInsight).where(MemoryInsight.record_id == record_id))
        owner = load_owner_context(session, record.owner_id) if record is not None else None

    if record is None or owner is None:
        return memoir_not_found(request)

    record_payload = serialize_record(record, insight)
    context = {
        "record": record_payload,
        "owner": owner,
        "should_suggest_restore": should_suggest_restore(record_payload),
    }
    return templates.TemplateResponse(request=request, name="memory_detail.html", context=context)


@app.get("/memoirs/{owner_id}/search", response_class=HTMLResponse)
async def search_memories(request: Request, owner_id: int, q: str = Query(default="")) -> HTMLResponse:
    with get_session(request) as session:
        owner = load_owner_context(session, owner_id)
        if owner is None:
            return memoir_not_found(request)
        documents = load_search_documents(session, owner_id)

    retriever: MemoryRetriever = request.app.state.retriever
    hits = await retriever.search(q, documents) if q.strip() else []
    return templates.TemplateResponse(
        request=request,
        name="search_results.html",
        context={"query": q, "results": hits, "owner": owner},
    )


@app.get("/api/capabilities")
def capability_status() -> dict[str, object]:
    capabilities = build_capability_statuses(settings)
    return {
        "items": [
            {
                "key": item.key,
                "title": item.title,
                "provider": item.provider,
                "model": item.model,
                "ready": item.ready,
                "note": item.note,
            }
            for item in capabilities
        ]
    }


@app.get("/health")
def health() -> dict[str, object]:
    capabilities = build_capability_statuses(settings)
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "configured_capability_count": sum(1 for item in capabilities if item.ready),
    }


