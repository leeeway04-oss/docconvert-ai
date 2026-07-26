"""生成真实测试样例文件（不是 mock）：

    samples/sample.docx     中英文混排 + 表格 + 图片的 Word 文档
    samples/sample.pdf      由 sample.docx 经 LibreOffice 转出（有文字层）
    samples/page_1.png ...  由 sample.pdf 渲染出的页面图片（模拟手机拍照）
    samples/scanned.pdf     纯图片 PDF（模拟扫描件，OCR 管线测试）
    samples/ocr_sample.png  清晰印刷体文字图片（中英文，OCR 测试）
    samples/broken.pdf      损坏文件（负向测试）

用法：python tests/make_samples.py
"""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import img2pdf
import pypdfium2 as pdfium
from docx import Document
from docx.shared import Inches, Pt
from PIL import Image, ImageDraw, ImageFont

from converters import word_to_pdf

SAMPLES = Path(__file__).resolve().parent / "samples"
SAMPLES.mkdir(exist_ok=True)

MARKER_ZH = "文档转换测试标记"
MARKER_EN = "DocConvertMarker2026"


def make_docx() -> Path:
    """真实内容的 docx：标题、中英文段落、表格、图片。"""
    doc = Document()
    doc.add_heading("DocConvert AI 转换测试文档", level=0)
    doc.add_heading("一、中文段落", level=1)
    doc.add_paragraph(
        f"这是一段用于验证转换质量的中文文本，包含标点、数字 12345 与专有标记：{MARKER_ZH}。"
        "目标是确认 PDF 与 Word 互转过程中文字不丢失、段落结构保留。"
    )
    doc.add_heading("二、English Paragraph", level=1)
    doc.add_paragraph(
        f"This paragraph verifies English text survives conversion. Marker: {MARKER_EN}. "
        "The quick brown fox jumps over the lazy dog, 0123456789."
    )
    doc.add_heading("三、表格", level=1)
    table = doc.add_table(rows=3, cols=3)
    table.style = "Table Grid"
    data = [["功能", "状态", "备注"],
            ["PDF转Word", "已完成", "pdfplumber"],
            ["Word转PDF", "已完成", "LibreOffice"]]
    for r, row in enumerate(data):
        for c, text in enumerate(row):
            cell = table.cell(r, c)
            cell.text = text
            cell.paragraphs[0].runs[0].font.size = Pt(11)
    doc.add_heading("四、图片", level=1)
    img_path = SAMPLES / "_embed.png"
    im = Image.new("RGB", (320, 160), (30, 100, 200))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, 310, 150], outline=(255, 255, 255), width=4)
    d.ellipse([120, 40, 200, 120], fill=(255, 200, 40))
    im.save(img_path)
    doc.add_picture(str(img_path), width=Inches(2.5))
    doc.add_heading("五、多页内容", level=1)
    for i in range(1, 13):
        doc.add_paragraph(
            f"第 {i} 段填充文本：用于把文档撑到第二页，验证多页 PDF 的解析与页序。"
            "转换器应当保持段落顺序稳定，不丢段、不重复。"
        )
    out = SAMPLES / "sample.docx"
    doc.save(out)
    return out


def make_pdf(docx: Path) -> Path:
    """用生产代码里的同一个转换器生成有文字层的 PDF。"""
    result = word_to_pdf.convert(docx, SAMPLES)
    target = SAMPLES / "sample.pdf"
    if result != target:
        result.replace(target)
    return target


def make_page_images(pdf: Path) -> list[Path]:
    """把 PDF 渲染成 PNG，模拟手机拍摄的文档照片（200dpi，OCR 可识别）。"""
    out: list[Path] = []
    doc = pdfium.PdfDocument(str(pdf))
    try:
        for i in range(len(doc)):
            pil = doc[i].render(scale=200 / 72).to_pil()
            p = SAMPLES / f"page_{i + 1}.png"
            pil.save(p)
            out.append(p)
    finally:
        doc.close()
    return out


# OCR 样例中的标记（test_api.py 会检查识别结果）
OCR_MARKER_EN = "DOCCONVERT2026"
OCR_MARKER_ZH = "文档转换助手中文识别测试"

_CJK_FONTS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "C:/Windows/Fonts/msyh.ttc",
]


def make_ocr_image() -> Path:
    """清晰的印刷体文字图（中英文数字），模拟高质量文档照片。"""
    im = Image.new("RGB", (1500, 760), "white")
    d = ImageDraw.Draw(im)
    font_path = next((f for f in _CJK_FONTS if Path(f).exists()), None)
    if font_path:
        big = ImageFont.truetype(font_path, 64)
        body = ImageFont.truetype(font_path, 48)
    else:  # 没有 CJK 字体时退化为默认字体（只能测英文）
        big = body = ImageFont.load_default()
    d.text((70, 60), OCR_MARKER_EN, font=big, fill="black")
    d.text((70, 200), OCR_MARKER_ZH, font=body, fill="black")
    d.text((70, 330), "The quick brown fox jumps over the lazy dog.", font=body, fill="black")
    d.text((70, 460), "0123456789", font=body, fill="black")
    d.text((70, 590), "支持中文、英文与数字的混合识别。", font=body, fill="black")
    out = SAMPLES / "ocr_sample.png"
    im.save(out)
    return out


def make_scanned_pdf(images: list[Path]) -> Path:
    """纯图片 PDF（无文字层）——负向测试：应被 PDF转Word 明确拒绝。"""
    out = SAMPLES / "scanned.pdf"
    with open(out, "wb") as f:
        f.write(img2pdf.convert([str(p) for p in images]))
    return out


def make_broken_pdf() -> Path:
    out = SAMPLES / "broken.pdf"
    out.write_bytes(b"%PDF-1.7 this is not really a pdf @@@@")
    return out


if __name__ == "__main__":
    docx = make_docx()
    print(f"[ok] {docx.name}  {docx.stat().st_size} bytes")
    pdf = make_pdf(docx)
    print(f"[ok] {pdf.name}  {pdf.stat().st_size} bytes")
    pages = make_page_images(pdf)
    print(f"[ok] {len(pages)} page images: {', '.join(p.name for p in pages)}")
    scanned = make_scanned_pdf(pages)
    print(f"[ok] {scanned.name}  {scanned.stat().st_size} bytes")
    ocr_img = make_ocr_image()
    print(f"[ok] {ocr_img.name}  {ocr_img.stat().st_size} bytes")
    broken = make_broken_pdf()
    print(f"[ok] {broken.name}")
    print("samples ready ->", SAMPLES)
