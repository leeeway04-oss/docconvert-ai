"""Word（.docx/.doc） -> PDF

方案：LibreOffice headless。这是 Linux 服务器上保真度最高的免费方案。
注意：
- python-docx 只能生成/编辑 docx，不能转 PDF，别绕弯路。
- 服务器必须安装中文字体（如 fonts-noto-cjk），否则中文会缺字或排版错乱。
- LibreOffice 同一用户配置目录不能并发，这里用全局锁 + 独立 profile 目录。
"""
from __future__ import annotations

import logging
import subprocess
import tempfile
import threading
from pathlib import Path

import config

log = logging.getLogger("docconvert.word2pdf")

_soffice_lock = threading.Lock()
# 独立的 LibreOffice 用户目录，避免与系统或并发实例互相踩
_profile_dir = Path(tempfile.gettempdir()) / "docconvert_lo_profile"


class UserFacingError(Exception):
    pass


def convert(docx_path: Path, out_dir: Path) -> Path:
    _profile_dir.mkdir(exist_ok=True)
    cmd = [
        config.SOFFICE_BIN,
        "--headless",
        "--norestore",
        "--nolockcheck",
        f"-env:UserInstallation=file://{_profile_dir}",
        "--convert-to", "pdf",
        "--outdir", str(out_dir),
        str(docx_path),
    ]
    with _soffice_lock:
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=config.CONVERT_TIMEOUT_SEC
            )
        except subprocess.TimeoutExpired as e:
            raise UserFacingError("转换超时，文件可能过大或过于复杂") from e
    out_path = out_dir / (docx_path.stem + ".pdf")
    if proc.returncode != 0 or not out_path.exists():
        log.error("soffice failed rc=%s stderr=%s", proc.returncode, proc.stderr[-500:])
        raise UserFacingError("Word 转 PDF 失败，请确认文件是有效的 .docx/.doc 文档")
    if out_path.stat().st_size == 0:
        out_path.unlink(missing_ok=True)
        raise UserFacingError("转换结果为空，请确认文档内容有效")
    return out_path
