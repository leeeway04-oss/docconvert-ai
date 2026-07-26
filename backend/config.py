"""全局配置。所有可调参数集中在这里，支持环境变量覆盖。"""
import os
import shutil
from pathlib import Path

# ---------- 路径 ----------
BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = Path(os.environ.get("DOCCONVERT_STORAGE", BASE_DIR / "storage"))
UPLOAD_DIR = STORAGE_DIR / "uploads"    # 用户上传的原始文件
OUTPUT_DIR = STORAGE_DIR / "outputs"    # 转换结果
DB_PATH = STORAGE_DIR / "jobs.sqlite3"  # 任务状态数据库

for d in (UPLOAD_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

# ---------- 限制 ----------
MAX_FILE_MB = int(os.environ.get("DOCCONVERT_MAX_FILE_MB", "50"))     # 单文件上限
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024
MAX_IMAGES = int(os.environ.get("DOCCONVERT_MAX_IMAGES", "20"))       # 图片转PDF最多张数
MAX_PDF_PAGES = int(os.environ.get("DOCCONVERT_MAX_PDF_PAGES", "200"))
MAX_OCR_PAGES = int(os.environ.get("DOCCONVERT_MAX_OCR_PAGES", "100"))  # 扫描件OCR页数上限

# 隐私承诺：文件保留时长，超时自动删除（小时）
RETENTION_HOURS = float(os.environ.get("DOCCONVERT_RETENTION_HOURS", "24"))

# 转换并发数（LibreOffice/pdf2docx 都吃 CPU，2 个足够小服务器用）
MAX_WORKERS = int(os.environ.get("DOCCONVERT_MAX_WORKERS", "2"))

# 单个转换任务的超时（秒）
CONVERT_TIMEOUT_SEC = int(os.environ.get("DOCCONVERT_TIMEOUT_SEC", "300"))

# ---------- 各任务允许的扩展名 ----------
ALLOWED_EXT = {
    "pdf2word": {".pdf"},
    "word2pdf": {".docx", ".doc"},
    "img2pdf": {".jpg", ".jpeg", ".png", ".webp", ".bmp"},
    "img2word": {".jpg", ".jpeg", ".png", ".webp", ".bmp"},
}

# ---------- LibreOffice ----------
SOFFICE_BIN = os.environ.get("DOCCONVERT_SOFFICE", shutil.which("soffice") or "soffice")
