from io import BytesIO

from PIL import Image, ImageEnhance, ImageOps


def create_restored_photo(content: bytes) -> bytes:
    with Image.open(BytesIO(content)) as image:
        working = ImageOps.exif_transpose(image).convert("RGB")
        working = ImageOps.autocontrast(working, cutoff=1)
        working = ImageEnhance.Color(working).enhance(1.08)
        working = ImageEnhance.Contrast(working).enhance(1.12)
        working = ImageEnhance.Sharpness(working).enhance(1.15)

        output = BytesIO()
        working.save(output, format="JPEG", quality=92)
        return output.getvalue()


# 兼容之前的调用名，避免其它引用断掉。
def create_processed_preview(content: bytes) -> bytes:
    return create_restored_photo(content)


def build_mock_result(original_name: str, story_text: str) -> dict[str, str]:
    clean_story = (story_text or "").strip()
    story_seed = clean_story or "这是一张等待被讲述的家庭老照片。"

    return {
        "title": f"{original_name} 的家庭记忆卡",
        "summary": (
            "模拟结果：系统已根据上传照片和文字线索，整理出一段可继续扩写的回忆摘要。"
            f"当前识别重点是“{story_seed[:48]}”"
        ),
        "restoration_note": (
            "当前尚未执行老照片修复。"
            "如果照片破损、模糊或发黄明显，可以单独进入修复页再处理。"
        ),
        "animation_note": (
            "模拟动态化：建议围绕人物表情、镜头缓推和场景环境声生成 8 到 12 秒短片。"
            "后续可接入图生视频模型。"
        ),
    }
