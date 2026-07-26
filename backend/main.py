"""DocConvert AI 后端入口（Starlette + uvicorn）。

说明：原方案写的是 FastAPI。FastAPI 本身就构建在 Starlette 之上，
本实现直接用 Starlette，接口路径、请求/响应格式与 FastAPI 版完全一致
（错误响应同样是 {"detail": "..."}），部署与客户端无感知。

启动：
    uvicorn main:app --host 0.0.0.0 --port 8000

接口一览（详见根目录 README）：
    GET  /health                          健康检查
    POST /api/convert/pdf-to-word         上传 .pdf   -> {job_id}（扫描件自动走OCR）
    POST /api/convert/word-to-pdf         上传 .docx  -> {job_id}
    POST /api/convert/images-to-pdf       上传多张图片 -> {job_id}
    POST /api/convert/images-to-word      上传多张图片 -> {job_id}（OCR识别）
    GET  /api/jobs/{job_id}               查询任务状态
    GET  /api/jobs/{job_id}/download      下载转换结果
"""
from __future__ import annotations

import contextlib
import logging
import re
import unicodedata
import uuid
from pathlib import Path

from starlette.applications import Starlette
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

import config
import jobs
from converters import image_to_word, images_to_pdf, pdf_to_word, word_to_pdf

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("docconvert.api")

VERSION = "0.2.1"

# 用户可见的任务名
TASK_LABELS = {
    "pdf2word": "PDF转Word",
    "word2pdf": "Word转PDF",
    "img2pdf": "图片转PDF",
    "img2word": "图片转Word",
}


# ---------- 工具函数 ----------

def _safe_stem(filename: str) -> str:
    """清洗文件名：去掉路径与危险字符，保留中文，限制长度。"""
    stem = Path(filename or "file").stem
    stem = unicodedata.normalize("NFKC", stem)
    stem = re.sub(r"[^\w一-鿿\- ]", "_", stem).strip() or "file"
    return stem[:60]


def _reject_oversized(request: Request) -> None:
    """有 Content-Length 时提前拒绝超大请求，避免白写磁盘。"""
    try:
        length = int(request.headers.get("content-length", "0"))
    except ValueError:
        return
    # 多文件请求的总大小限制放宽为 单文件上限 x 最大图片数
    if length > config.MAX_FILE_BYTES * config.MAX_IMAGES:
        raise HTTPException(413, f"请求体过大")


async def _save_upload(file: UploadFile, task: str) -> Path:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in config.ALLOWED_EXT[task]:
        allowed = "/".join(sorted(config.ALLOWED_EXT[task]))
        raise HTTPException(400, f"不支持的文件类型 {ext or '(无扩展名)'}，请上传 {allowed} 文件")
    dest = config.UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    size = 0
    with open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > config.MAX_FILE_BYTES:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"文件超过 {config.MAX_FILE_MB}MB 上限")
            out.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "收到空文件")
    return dest


async def _get_upload(request: Request, field: str) -> UploadFile:
    form = request.scope.setdefault("_docconvert_form", await request.form())
    file = form.get(field)
    if not isinstance(file, UploadFile):
        raise HTTPException(400, f"缺少文件字段 {field}")
    return file


def _job_response(job: dict) -> dict:
    return {
        "job_id": job["id"],
        "task": job["task"],
        "task_label": TASK_LABELS.get(job["task"], job["task"]),
        "status": job["status"],
        "error": job["error"],
        "original_name": job["original_name"],
        "result_name": job["result_name"],
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
    }


# ---------- 路由处理 ----------

async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "DocConvert AI", "version": VERSION})


async def convert_pdf_to_word(request: Request) -> JSONResponse:
    _reject_oversized(request)
    file = await _get_upload(request, "file")
    path = await _save_upload(file, "pdf2word")
    stem = _safe_stem(file.filename)
    job_id = jobs.create("pdf2word", file.filename or "file.pdf", [path])

    def run() -> Path:
        result = pdf_to_word.convert(path, config.OUTPUT_DIR)
        return result.rename(result.with_name(f"{stem}_{job_id[:8]}.docx"))

    jobs.submit(job_id, run)
    return JSONResponse({"job_id": job_id})


async def convert_word_to_pdf(request: Request) -> JSONResponse:
    _reject_oversized(request)
    file = await _get_upload(request, "file")
    path = await _save_upload(file, "word2pdf")
    stem = _safe_stem(file.filename)
    job_id = jobs.create("word2pdf", file.filename or "file.docx", [path])

    def run() -> Path:
        result = word_to_pdf.convert(path, config.OUTPUT_DIR)
        return result.rename(result.with_name(f"{stem}_{job_id[:8]}.pdf"))

    jobs.submit(job_id, run)
    return JSONResponse({"job_id": job_id})


async def convert_images_to_pdf(request: Request) -> JSONResponse:
    _reject_oversized(request)
    form = await request.form()
    files = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
    if not files:
        raise HTTPException(400, "缺少文件字段 files")
    if len(files) > config.MAX_IMAGES:
        raise HTTPException(413, f"最多一次上传 {config.MAX_IMAGES} 张图片")
    paths = [await _save_upload(f, "img2pdf") for f in files]
    first_name = files[0].filename or "scan.jpg"
    stem = _safe_stem(first_name) if len(files) == 1 else "扫描文档"
    job_id = jobs.create("img2pdf", f"{len(paths)} 张图片", paths)

    def run() -> Path:
        return images_to_pdf.convert(paths, config.OUTPUT_DIR, out_stem=f"{stem}_{job_id[:8]}")

    jobs.submit(job_id, run)
    return JSONResponse({"job_id": job_id})


async def convert_images_to_word(request: Request) -> JSONResponse:
    """图片 -> Word（OCR），第二阶段功能。"""
    _reject_oversized(request)
    form = await request.form()
    files = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
    if not files:
        raise HTTPException(400, "缺少文件字段 files")
    if len(files) > config.MAX_IMAGES:
        raise HTTPException(413, f"最多一次上传 {config.MAX_IMAGES} 张图片")
    paths = [await _save_upload(f, "img2word") for f in files]
    first_name = files[0].filename or "image.jpg"
    stem = _safe_stem(first_name) if len(files) == 1 else "识别结果"
    job_id = jobs.create("img2word", f"{len(paths)} 张图片", paths)

    def run() -> Path:
        return image_to_word.convert(paths, config.OUTPUT_DIR, out_stem=f"{stem}_{job_id[:8]}")

    jobs.submit(job_id, run)
    return JSONResponse({"job_id": job_id})


async def job_status(request: Request) -> JSONResponse:
    job = jobs.get(request.path_params["job_id"])
    if not job:
        raise HTTPException(404, "任务不存在")
    return JSONResponse(_job_response(job))


async def job_download(request: Request):
    job = jobs.get(request.path_params["job_id"])
    if not job:
        raise HTTPException(404, "任务不存在")
    if job["status"] == "expired":
        raise HTTPException(410, f"文件已按隐私策略自动删除（保留 {config.RETENTION_HOURS:g} 小时）")
    if job["status"] != "done" or not job["result_path"]:
        raise HTTPException(409, f"任务尚未完成（当前状态：{job['status']}）")
    result = Path(job["result_path"])
    if not result.exists():
        raise HTTPException(410, "结果文件已被清理，请重新转换")
    media_type = "application/pdf" if result.suffix == ".pdf" else (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(result, filename=job["result_name"] or result.name, media_type=media_type)


# ---------- 错误处理（保持 FastAPI 风格的 {"detail": ...}） ----------

async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


async def converter_error_handler(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=422)


@contextlib.asynccontextmanager
async def lifespan(_: Starlette):
    jobs.init()
    jobs.cleanup_expired()
    yield


app = Starlette(
    routes=[
        Route("/health", health),
        Route("/api/convert/pdf-to-word", convert_pdf_to_word, methods=["POST"]),
        Route("/api/convert/word-to-pdf", convert_word_to_pdf, methods=["POST"]),
        Route("/api/convert/images-to-pdf", convert_images_to_pdf, methods=["POST"]),
        Route("/api/convert/images-to-word", convert_images_to_word, methods=["POST"]),
        Route("/api/jobs/{job_id}", job_status),
        Route("/api/jobs/{job_id}/download", job_download),
    ],
    exception_handlers={
        HTTPException: http_exception_handler,
        pdf_to_word.UserFacingError: converter_error_handler,
        word_to_pdf.UserFacingError: converter_error_handler,
        images_to_pdf.UserFacingError: converter_error_handler,
        image_to_word.UserFacingError: converter_error_handler,
    },
    lifespan=lifespan,
)
