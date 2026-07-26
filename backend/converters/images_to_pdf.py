"""图片（多张） -> PDF

方案：Pillow 规范化（EXIF 自动转正、统一为 RGB）+ img2pdf 无损嵌入合并。
说明：
- 手机拍照的方向信息存在 EXIF 里，不处理的话 PDF 里会横着/倒着。
- App 端的"扫描"入口在 Android 上用 ML Kit 已在设备端完成裁剪增强并直接产出 PDF；
  这个接口服务于"从相册选图合成 PDF"的场景。
"""
from __future__ import annotations

import logging
from pathlib import Path

import img2pdf
from PIL import Image, ImageOps

log = logging.getLogger("docconvert.img2pdf")

Image.MAX_IMAGE_PIXELS = 80_000_000  # 防解压炸弹，同时容纳 1 亿像素以内的拼接长图


class UserFacingError(Exception):
    pass


def _normalize(src: Path, tmp_dir: Path, index: int) -> Path:
    """EXIF 转正 + 转 RGB，输出高质量 JPEG 供 img2pdf 嵌入。"""
    try:
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                # 带透明通道的图铺白底，避免 PDF 里变黑
                background = Image.new("RGB", im.size, (255, 255, 255))
                im_rgba = im.convert("RGBA")
                background.paste(im_rgba, mask=im_rgba.split()[-1])
                im = background
            elif im.mode != "RGB":
                im = im.convert("RGB")
            out = tmp_dir / f"page_{index:03d}.jpg"
            im.save(out, "JPEG", quality=92)
            return out
    except UserFacingError:
        raise
    except Exception as e:
        raise UserFacingError(f"第 {index + 1} 张图片无法读取：{e}") from e


def convert(image_paths: list[Path], out_dir: Path, out_stem: str = "scan") -> Path:
    if not image_paths:
        raise UserFacingError("没有收到任何图片")
    tmp_dir = out_dir / f"_tmp_{out_stem}"
    tmp_dir.mkdir(exist_ok=True)
    try:
        normalized = [_normalize(p, tmp_dir, i) for i, p in enumerate(image_paths)]
        out_path = out_dir / f"{out_stem}.pdf"
        with open(out_path, "wb") as f:
            f.write(img2pdf.convert([str(p) for p in normalized]))
        if out_path.stat().st_size == 0:
            raise UserFacingError("PDF 生成失败")
        return out_path
    finally:
        for p in tmp_dir.glob("*"):
            p.unlink(missing_ok=True)
        tmp_dir.rmdir()
