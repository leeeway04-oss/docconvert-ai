"""图片 -> Word（OCR）—— 第二阶段核心功能。

流程：图片规范化（EXIF 转正、放大小图）→ OCR 识别 → 按段落重组 → 生成 docx。
多张图片按顺序识别，图片之间用分页符分隔。
"""
from __future__ import annotations

import logging
from pathlib import Path

from docx import Document
from PIL import Image, ImageOps

from . import ocr_engine
from .pdf_to_word import _join_lines  # 复用中英文折行拼接规则

log = logging.getLogger("docconvert.img2word")

Image.MAX_IMAGE_PIXELS = 80_000_000


class UserFacingError(Exception):
    pass


def _prep(img: Image.Image) -> Image.Image:
    """EXIF 转正 + RGB + 小图放大（提升 OCR 识别率）。"""
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    if max(w, h) < 1600:
        scale = 1600 / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    return img


def add_ocr_text(doc: Document, text: str) -> int:
    """把 OCR 文本按空行分段写入 docx，返回写入的段落数。"""
    added = 0
    for block in text.replace("\r", "").split("\n\n"):
        lines = [l.strip() for l in block.split("\n") if l.strip()]
        if not lines:
            continue
        merged = ""
        for line in lines:
            merged = _join_lines(merged, line)
        doc.add_paragraph(merged)
        added += 1
    return added


def convert(image_paths: list[Path], out_dir: Path, out_stem: str = "ocr") -> Path:
    if not image_paths:
        raise UserFacingError("没有收到任何图片")
    if ocr_engine.active_engine() is None:
        raise UserFacingError(
            "服务器未安装 OCR 引擎。请在服务器上安装 Tesseract（含 chi_sim 中文包）后重启服务。"
        )

    doc = Document()
    total = 0
    for i, p in enumerate(image_paths):
        try:
            with Image.open(p) as im:
                prepared = _prep(im)
        except Exception as e:
            raise UserFacingError(f"第 {i + 1} 张图片无法读取：{e}") from e
        try:
            text = ocr_engine.ocr_image(prepared)
        except ocr_engine.OcrUnavailable as e:
            raise UserFacingError(str(e)) from e
        except Exception as e:
            raise UserFacingError(f"第 {i + 1} 张图片识别失败：{e}") from e
        if i > 0:
            doc.add_page_break()
        total += add_ocr_text(doc, text)

    if total == 0:
        raise UserFacingError(
            "未能识别出文字。请确保图片清晰、文字为印刷体且方向正确；"
            "若为中文内容，请确认服务器已安装中文语言包（chi_sim）。"
        )
    out_path = out_dir / f"{out_stem}.docx"
    doc.save(out_path)
    return out_path
