"""PDF -> Word（.docx）—— 自研版面重建

方案：pdfplumber（文字/表格/图片位置提取）+ pypdfium2（页面渲染，截取图片区域）
      + python-docx（重建文档）。

重建策略（按阅读顺序逐页装配）：
- 文字行按纵向间距与字号聚合成段落；折行的中文直接拼接、英文补空格；
- 字号明显大于正文的行识别为标题（按字号排名映射 Word 标题级别）；
- pdfplumber 检出的表格还原为真正的 Word 表格（表格区域内的文字不再重复输出）；
- 图片区域从页面渲染位图中裁出，按原尺寸插回文档。

重要限制（诚实声明）：
- 只支持有文字层的 PDF。扫描件（纯图片 PDF）没有文字层，必须走 OCR 管线
  （第二阶段功能），这里会明确报错而不是输出空文档；
- 多栏/杂志类复杂版式会退化为按位置顺序的单栏文本；
- 加密 PDF 明确报错。
"""
from __future__ import annotations

import io
import logging
import os
import statistics
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from pypdf import PdfReader
from pypdf.errors import PdfReadError

import config
from . import ocr_engine

log = logging.getLogger("docconvert.pdf2word")

_MIN_TEXT_CHARS = 30      # 全文少于这个字符数视为无文字层
_MIN_IMAGE_PT = 12        # 小于该尺寸(pt)的"图片"多为装饰线，忽略
_RENDER_SCALE = 2.0       # 图片裁剪的渲染倍率（144dpi）


class UserFacingError(Exception):
    """错误信息会原样展示给用户，请写人话。"""


# ---------------- 预检 ----------------

def _precheck(pdf_path: Path) -> None:
    try:
        reader = PdfReader(str(pdf_path))
    except (PdfReadError, Exception) as e:  # pypdf 对损坏文件抛的异常类型不一
        raise UserFacingError(f"无法打开 PDF 文件，文件可能已损坏（{type(e).__name__}）") from e
    if reader.is_encrypted:
        raise UserFacingError("该 PDF 已加密，请先解除密码后再上传")
    n_pages = len(reader.pages)
    if n_pages == 0:
        raise UserFacingError("该 PDF 没有任何页面")
    if n_pages > config.MAX_PDF_PAGES:
        raise UserFacingError(f"页数超过上限（{config.MAX_PDF_PAGES} 页）")


def _has_text(pdf: "pdfplumber.PDF") -> bool:
    total = 0
    for page in pdf.pages:
        total += len(page.chars)
        if total >= _MIN_TEXT_CHARS:
            return True
    return False


# ---------------- 工具 ----------------

def _is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿" or "　" <= ch <= "〿" or "＀" <= ch <= "￯"


def _join_lines(a: str, b: str) -> str:
    """折行拼接：中日韩文字直接连，拉丁文补空格。"""
    if not a:
        return b
    if not b:
        return a
    if _is_cjk(a[-1]) or _is_cjk(b[0]):
        return a + b
    return a + " " + b


def _line_stats(line: dict) -> tuple[float, bool]:
    """返回 (中位字号, 是否加粗)。"""
    chars = line.get("chars") or []
    if not chars:
        return 11.0, False
    sizes = [c.get("size", 11.0) for c in chars]
    bold = sum(1 for c in chars if "bold" in (c.get("fontname") or "").lower())
    return statistics.median(sizes), bold >= len(chars) * 0.6


def _inside(bbox: tuple, x: float, y: float) -> bool:
    x0, top, x1, bottom = bbox
    return x0 - 1 <= x <= x1 + 1 and top - 1 <= y <= bottom + 1


# ---------------- 页面元素提取 ----------------

def _page_elements(page: "pdfplumber.page.Page") -> list[dict]:
    """把一页拆成按 top 排序的元素列表：paragraph / table / image。"""
    elements: list[dict] = []

    # 1) 表格
    tables = page.find_tables()
    table_bboxes = [t.bbox for t in tables]
    for t in tables:
        data = [[(cell or "").strip() for cell in row] for row in t.extract()]
        if any(any(row) for row in data):
            elements.append({"kind": "table", "top": t.bbox[1], "data": data})

    # 2) 文字行（排除表格区域内的）
    try:
        lines = page.extract_text_lines(strip=True, return_chars=True)
    except TypeError:  # 兼容旧版 pdfplumber 参数差异
        lines = page.extract_text_lines()
    kept = []
    for ln in lines:
        if not (ln.get("text") or "").strip():
            continue
        cx = (ln["x0"] + ln["x1"]) / 2
        cy = (ln["top"] + ln["bottom"]) / 2
        if any(_inside(bb, cx, cy) for bb in table_bboxes):
            continue
        kept.append(ln)
    kept.sort(key=lambda l: (l["top"], l["x0"]))
    elements.extend(_group_paragraphs(kept, page))

    # 3) 图片（排除明显过小的装饰元素与表格内的）
    for im in page.images:
        x0 = max(float(im["x0"]), 0.0)
        x1 = min(float(im["x1"]), float(page.width))
        top = max(float(im["top"]), 0.0)
        bottom = min(float(im["bottom"]), float(page.height))
        if x1 - x0 < _MIN_IMAGE_PT or bottom - top < _MIN_IMAGE_PT:
            continue
        cx, cy = (x0 + x1) / 2, (top + bottom) / 2
        if any(_inside(bb, cx, cy) for bb in table_bboxes):
            continue
        elements.append({"kind": "image", "top": top, "bbox": (x0, top, x1, bottom)})

    elements.sort(key=lambda e: e["top"])
    return elements


def _group_paragraphs(lines: list[dict], page) -> list[dict]:
    """按纵向间距 + 字号变化把行聚合成段落。"""
    if not lines:
        return []
    heights = [l["bottom"] - l["top"] for l in lines]
    typical_h = statistics.median(heights)
    gap_limit = max(typical_h * 0.75, 3.0)

    paras: list[dict] = []
    cur: dict | None = None
    prev = None
    for ln in lines:
        size, bold = _line_stats(ln)
        if cur is not None and prev is not None:
            gap = ln["top"] - prev["bottom"]
            same = gap <= gap_limit and abs(size - cur["size"]) <= 1.0
            if not same:
                paras.append(cur)
                cur = None
        if cur is None:
            cur = {
                "kind": "paragraph", "top": ln["top"], "text": ln["text"],
                "size": size, "bold": bold,
                "x0": ln["x0"], "x1": ln["x1"],
            }
        else:
            cur["text"] = _join_lines(cur["text"], ln["text"])
            cur["x1"] = max(cur["x1"], ln["x1"])
        prev = ln
    if cur is not None:
        paras.append(cur)

    # 居中判断（常见于标题/封面行）
    for p in paras:
        left = p["x0"]
        right = float(page.width) - p["x1"]
        p["centered"] = left > page.width * 0.15 and abs(left - right) < page.width * 0.06
    return paras


# ---------------- 文档装配 ----------------

def _heading_levels(all_paras: list[dict]) -> dict[float, int]:
    """根据字号分布决定哪些字号算标题、映射到 Word 标题级别。"""
    if not all_paras:
        return {}
    weighted = [(round(p["size"], 1), len(p["text"])) for p in all_paras]
    # 正文字号 = 出现字符数最多的字号
    freq: dict[float, int] = {}
    for size, n in weighted:
        freq[size] = freq.get(size, 0) + n
    body_size = max(freq, key=freq.get)
    heading_sizes = sorted({s for s, _ in weighted if s >= body_size + 1.5}, reverse=True)
    levels: dict[float, int] = {}
    for rank, s in enumerate(heading_sizes[:4]):
        if rank == 0 and s >= body_size * 1.8:
            levels[s] = 0  # 文档大标题
        else:
            levels[s] = min(rank + 1, 4)
    return levels


def _emit_paragraph(doc: Document, p: dict, levels: dict[float, int]) -> None:
    level = levels.get(round(p["size"], 1))
    if level is not None:
        h = doc.add_heading(p["text"], level=level)
        if p.get("centered"):
            h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return
    par = doc.add_paragraph()
    if p.get("centered"):
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = par.add_run(p["text"])
    run.font.size = Pt(max(8, min(p["size"], 36)))
    if p["bold"]:
        run.bold = True


def _emit_table(doc: Document, data: list[list[str]]) -> None:
    rows = len(data)
    cols = max(len(r) for r in data)
    table = doc.add_table(rows=rows, cols=cols)
    table.style = "Table Grid"
    for r, row in enumerate(data):
        for c in range(cols):
            table.cell(r, c).text = row[c] if c < len(row) else ""


def _emit_image(doc: Document, page_pil, page_width_pt: float, bbox: tuple) -> None:
    x0, top, x1, bottom = bbox
    s = page_pil.width / page_width_pt  # 渲染像素/pt 比例
    crop = page_pil.crop((int(x0 * s), int(top * s), int(x1 * s), int(bottom * s)))
    buf = io.BytesIO()
    crop.save(buf, "PNG")
    buf.seek(0)
    width_in = min((x1 - x0) / 72.0, 6.0)
    doc.add_picture(buf, width=Inches(width_in))


# ---------------- 扫描件 OCR 管线 ----------------

_OCR_DPI = int(os.environ.get("DOCCONVERT_OCR_DPI", "250"))


def _convert_scanned(pdf_path: Path, out_path: Path) -> Path:
    """扫描件 PDF：逐页渲染 -> OCR -> 重组为 Word。"""
    from .image_to_word import add_ocr_text  # 局部导入避免循环依赖

    src = pdfium.PdfDocument(str(pdf_path))
    try:
        n_pages = len(src)
        if n_pages > config.MAX_OCR_PAGES:
            raise UserFacingError(
                f"扫描件 OCR 暂支持 {config.MAX_OCR_PAGES} 页以内（该文件 {n_pages} 页）"
            )
        doc = Document()
        total = 0
        for i in range(n_pages):
            pil = src[i].render(scale=_OCR_DPI / 72).to_pil()
            try:
                text = ocr_engine.ocr_image(pil)
            except ocr_engine.OcrUnavailable as e:
                raise UserFacingError(str(e)) from e
            except Exception as e:
                raise UserFacingError(f"第 {i + 1} 页识别失败：{e}") from e
            if i > 0:
                doc.add_page_break()
            total += add_ocr_text(doc, text)
            log.info("OCR page %d/%d done (%s)", i + 1, n_pages, pdf_path.name)
        if total == 0:
            raise UserFacingError(
                "扫描件中未能识别出文字。请确保扫描清晰；"
                "中文内容需服务器安装 chi_sim 语言包。"
            )
        doc.save(out_path)
        return out_path
    finally:
        src.close()


# ---------------- 主入口 ----------------

def convert(pdf_path: Path, out_dir: Path) -> Path:
    _precheck(pdf_path)
    out_path = out_dir / (pdf_path.stem + ".docx")
    doc = Document()
    emitted = 0

    try:
        pdf = pdfplumber.open(pdf_path)
    except Exception as e:
        raise UserFacingError(f"PDF 解析失败：{type(e).__name__}") from e

    pdfium_doc = None
    try:
        if not _has_text(pdf):
            # 扫描件：有 OCR 引擎则走 OCR 管线，否则明确报错（pdf 句柄由 finally 统一关闭）
            if ocr_engine.active_engine() is not None:
                log.info("scanned PDF detected, using OCR pipeline: %s", pdf_path.name)
                return _convert_scanned(pdf_path, out_path)
            raise UserFacingError(
                "该 PDF 没有可提取的文字层（可能是扫描件），且服务器未安装 OCR 引擎。"
                "请安装 Tesseract（含 chi_sim 中文包）后重试。"
            )
        # 先收集全部段落定字号级别，再逐页装配
        page_elements = [_page_elements(pg) for pg in pdf.pages]
        all_paras = [e for els in page_elements for e in els if e["kind"] == "paragraph"]
        levels = _heading_levels(all_paras)

        for idx, els in enumerate(page_elements):
            rendered = None
            for el in els:
                if el["kind"] == "paragraph":
                    _emit_paragraph(doc, el, levels)
                elif el["kind"] == "table":
                    _emit_table(doc, el["data"])
                elif el["kind"] == "image":
                    if rendered is None:
                        if pdfium_doc is None:
                            pdfium_doc = pdfium.PdfDocument(str(pdf_path))
                        rendered = pdfium_doc[idx].render(scale=_RENDER_SCALE).to_pil()
                    try:
                        _emit_image(doc, rendered, float(pdf.pages[idx].width), el["bbox"])
                    except Exception:  # 单张图失败不拖垮整个文档
                        log.warning("page %d image emit failed", idx + 1, exc_info=True)
                        continue
                emitted += 1
    finally:
        pdf.close()
        if pdfium_doc is not None:
            pdfium_doc.close()

    if emitted == 0:
        raise UserFacingError("未能从该 PDF 中提取到内容，排版可能过于复杂")
    doc.save(out_path)
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise UserFacingError("转换结果为空，该 PDF 的排版可能过于复杂")
    return out_path
