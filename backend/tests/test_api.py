"""端到端 API 测试：对着真实运行的服务、用真实文件跑完整流程。

前置：
    1. python tests/make_samples.py
    2. uvicorn main:app --port 8000   （或让本脚本自动拉起：--spawn）

用法：
    python tests/test_api.py [--base http://127.0.0.1:8000] [--spawn]

覆盖用例：
    正向：PDF转Word（验证中英文标记都在结果里）
          Word转PDF（验证生成有效 PDF 且文字层完整）
          图片转PDF（多张 PNG 合成，页数正确）
    负向：扫描件 PDF 转 Word -> 明确报错并提示 OCR
          损坏的 PDF -> 明确报错
          错误扩展名 -> 400
          超大文件 -> 413
          不存在的任务 -> 404
"""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
import time
from pathlib import Path

import httpx

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
SAMPLES = TESTS_DIR / "samples"
OUT = TESTS_DIR / "test_outputs"
OUT.mkdir(exist_ok=True)

MARKER_ZH = "文档转换测试标记"
MARKER_EN = "DocConvertMarker2026"

PASS, FAIL = 0, 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}" + (f"  ({detail})" if detail else ""))
    else:
        FAIL += 1
        print(f"  [FAIL] {name}  {detail}")


def wait_job(client: httpx.Client, job_id: str, timeout: float = 180) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = client.get(f"/api/jobs/{job_id}")
        r.raise_for_status()
        job = r.json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.5)
    raise TimeoutError(f"job {job_id} 未在 {timeout}s 内完成")


def submit(client: httpx.Client, endpoint: str, files: list[Path], field: str) -> httpx.Response:
    payload = [(field, (p.name, p.read_bytes())) for p in files]
    return client.post(endpoint, files=payload)


def docx_text(path: Path) -> str:
    from docx import Document
    doc = Document(str(path))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def pdf_info(data: bytes) -> tuple[int, str]:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(data)) as doc:
        return len(doc.pages), "".join(page.extract_text() or "" for page in doc.pages)


def download(client: httpx.Client, job_id: str, dest: Path) -> Path:
    r = client.get(f"/api/jobs/{job_id}/download")
    r.raise_for_status()
    dest.write_bytes(r.content)
    return dest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--spawn", action="store_true", help="自动拉起 uvicorn 再测")
    args = ap.parse_args()

    server = None
    if args.spawn:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--port", "8000"],
            cwd=BACKEND_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    try:
        with httpx.Client(base_url=args.base, timeout=60) as client:
            # 等服务就绪
            for _ in range(40):
                try:
                    if client.get("/health").status_code == 200:
                        break
                except httpx.TransportError:
                    time.sleep(0.5)
            else:
                print("服务无法连接：", args.base)
                return 2

            print("== 正向用例 ==")

            # 1) PDF -> Word
            r = submit(client, "/api/convert/pdf-to-word", [SAMPLES / "sample.pdf"], "file")
            check("pdf2word 提交", r.status_code == 200, r.text)
            job = wait_job(client, r.json()["job_id"])
            check("pdf2word 完成", job["status"] == "done", str(job.get("error")))
            if job["status"] == "done":
                p = download(client, job["job_id"], OUT / "pdf2word_result.docx")
                text = docx_text(p)
                check("pdf2word 中文标记保留", MARKER_ZH in text)
                check("pdf2word 英文标记保留", MARKER_EN in text)
                check("pdf2word 表格文字保留", "LibreOffice" in text)

            # 2) Word -> PDF
            r = submit(client, "/api/convert/word-to-pdf", [SAMPLES / "sample.docx"], "file")
            check("word2pdf 提交", r.status_code == 200, r.text)
            job = wait_job(client, r.json()["job_id"])
            check("word2pdf 完成", job["status"] == "done", str(job.get("error")))
            if job["status"] == "done":
                p = download(client, job["job_id"], OUT / "word2pdf_result.pdf")
                pages, text = pdf_info(p.read_bytes())
                # 标记可能跨行折断，按去空白后的全文检查
                flat = "".join(text.split())
                check("word2pdf 是有效 PDF", pages >= 1, f"{pages} 页")
                check("word2pdf 中文文字层完整", MARKER_ZH in flat)
                check("word2pdf 英文文字层完整", MARKER_EN in flat)

            # 3) 图片 -> PDF
            images = sorted(SAMPLES.glob("page_*.png"))
            r = submit(client, "/api/convert/images-to-pdf", images, "files")
            check("img2pdf 提交", r.status_code == 200, r.text)
            job = wait_job(client, r.json()["job_id"])
            check("img2pdf 完成", job["status"] == "done", str(job.get("error")))
            if job["status"] == "done":
                p = download(client, job["job_id"], OUT / "img2pdf_result.pdf")
                pages, _ = pdf_info(p.read_bytes())
                check("img2pdf 页数正确", pages == len(images), f"{pages}/{len(images)}")

            print("== 负向用例 ==")

            # 4) 扫描件 -> 明确拒绝并提示 OCR
            r = submit(client, "/api/convert/pdf-to-word", [SAMPLES / "scanned.pdf"], "file")
            job = wait_job(client, r.json()["job_id"])
            check("扫描件被明确拒绝", job["status"] == "error")
            check("错误信息提到 OCR", "OCR" in (job.get("error") or ""), str(job.get("error")))

            # 5) 损坏的 PDF
            r = submit(client, "/api/convert/pdf-to-word", [SAMPLES / "broken.pdf"], "file")
            job = wait_job(client, r.json()["job_id"])
            check("损坏 PDF 报错", job["status"] == "error", str(job.get("error")))

            # 6) 错误扩展名
            r = client.post("/api/convert/pdf-to-word",
                            files=[("file", ("evil.exe", b"MZ fake"))])
            check("错误扩展名返回 400", r.status_code == 400, r.text)

            # 7) 超大文件（用流式假数据触发 413，不真的占 50MB 磁盘之外的内存）
            big = io.BytesIO(b"0" * (51 * 1024 * 1024))
            r = client.post("/api/convert/word-to-pdf",
                            files=[("file", ("big.docx", big))])
            check("超大文件返回 413", r.status_code == 413, str(r.status_code))

            # 8) 不存在的任务
            r = client.get("/api/jobs/does-not-exist")
            check("不存在任务返回 404", r.status_code == 404)

    finally:
        if server:
            server.terminate()
            server.wait(timeout=10)

    print(f"\n结果：{PASS} 通过，{FAIL} 失败")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
