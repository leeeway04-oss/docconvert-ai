"""OCR 引擎抽象层。

默认引擎：Tesseract（各平台都容易安装，中文需装 chi_sim 语言包）。
可选引擎：PaddleOCR（中文效果更好，安装重；设 DOCCONVERT_OCR_ENGINE=paddle 启用，实验性）。

环境变量：
    DOCCONVERT_OCR_ENGINE   auto | tesseract | paddle | off   （默认 auto：有 tesseract 用 tesseract，否则试 paddle）
    DOCCONVERT_OCR_LANGS    tesseract 语言串，默认 "chi_sim+eng"（本机没装的会自动剔除）
    DOCCONVERT_TESSERACT    tesseract 可执行文件路径（不在 PATH 时用，Windows 常用）
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

log = logging.getLogger("docconvert.ocr")

_ENGINE_SETTING = os.environ.get("DOCCONVERT_OCR_ENGINE", "auto").lower()
_WANT_LANGS = os.environ.get("DOCCONVERT_OCR_LANGS", "chi_sim+eng")

_paddle = None  # PaddleOCR 惰性单例


class OcrUnavailable(Exception):
    """服务器没有可用的 OCR 引擎。"""


def _tesseract_bin() -> str | None:
    return os.environ.get("DOCCONVERT_TESSERACT") or shutil.which("tesseract")


def _paddle_installed() -> bool:
    import importlib.util
    return importlib.util.find_spec("paddleocr") is not None


def active_engine() -> str | None:
    """当前可用的引擎名，没有则 None。"""
    if _ENGINE_SETTING == "off":
        return None
    if _ENGINE_SETTING == "tesseract":
        return "tesseract" if _tesseract_bin() else None
    if _ENGINE_SETTING == "paddle":
        return "paddle" if _paddle_installed() else None
    # auto：tesseract 优先（行为可预期），其次 paddle
    if _tesseract_bin():
        return "tesseract"
    if _paddle_installed():
        return "paddle"
    return None


def available_langs() -> set[str]:
    """本机 tesseract 已安装的语言包。"""
    binpath = _tesseract_bin()
    if not binpath:
        return set()
    try:
        out = subprocess.run([binpath, "--list-langs"], capture_output=True,
                             text=True, timeout=20).stdout
        return {l.strip() for l in out.splitlines()[1:] if l.strip()}
    except Exception:  # noqa: BLE001
        return set()


def _effective_langs() -> str:
    have = available_langs()
    wanted = [l for l in _WANT_LANGS.split("+") if l in have]
    if not wanted:
        fallback = "eng" if "eng" in have else (sorted(have)[0] if have else "eng")
        log.warning("请求的 OCR 语言 %s 均未安装，回退到 %s（中文识别请安装 chi_sim 语言包）",
                    _WANT_LANGS, fallback)
        return fallback
    return "+".join(wanted)


def ocr_image(img: Image.Image, timeout: int = 180) -> str:
    """识别一张 PIL 图片，返回带换行的纯文本。"""
    engine = active_engine()
    if engine is None:
        raise OcrUnavailable(
            "服务器未安装 OCR 引擎。请安装 Tesseract（含 chi_sim 中文包）后重启服务；"
            "详见 README 的 OCR 章节。"
        )
    if engine == "paddle":
        return _ocr_paddle(img)
    return _ocr_tesseract(img, timeout)


def _ocr_tesseract(img: Image.Image, timeout: int) -> str:
    binpath = _tesseract_bin()
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.png"
        img.save(src, "PNG")
        cmd = [binpath, str(src), "stdout", "-l", _effective_langs(), "--psm", "3"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError(f"tesseract 运行失败：{(r.stderr or '')[-300:]}")
        return r.stdout


def _ocr_paddle(img: Image.Image) -> str:
    """PaddleOCR 路径（实验性；不同版本 API 有差异，解析尽量宽容）。"""
    global _paddle
    import numpy as np
    from paddleocr import PaddleOCR

    if _paddle is None:
        _paddle = PaddleOCR(lang="ch")
    arr = np.array(img.convert("RGB"))
    result = _paddle.ocr(arr)

    lines: list[str] = []

    def _collect(node) -> None:
        # 兼容 2.x：[[box, (text, conf)], ...]；3.x：dict 含 rec_texts
        if isinstance(node, dict):
            for t in node.get("rec_texts") or []:
                lines.append(str(t))
            return
        if isinstance(node, (list, tuple)):
            if (len(node) == 2 and isinstance(node[1], (list, tuple))
                    and node[1] and isinstance(node[1][0], str)):
                lines.append(node[1][0])
                return
            for child in node:
                _collect(child)

    _collect(result)
    return "\n".join(lines)
