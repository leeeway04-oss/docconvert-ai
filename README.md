# DocConvert AI（智能文档转换助手）

手机端文档转换 App：**PDF ↔ Word、手机扫描、图片转 PDF**，第二阶段加入 OCR（图片/扫描件转 Word）。

**当前状态：第一阶段 MVP 完成**，后端已通过 19 项端到端真实文件测试（见 `TEST_REPORT.md`）。

| 功能 | 状态 | 实现方式 |
|---|---|---|
| PDF 转 Word | ✅ 已完成并实测 | 服务器端：pdfplumber 版面分析 + python-docx 重建（段落/标题/表格/图片） |
| Word 转 PDF | ✅ 已完成并实测 | 服务器端：LibreOffice headless（需中文字体） |
| 图片转 PDF | ✅ 已完成并实测 | **手机本地完成**（pdf + image 纯 Dart，无需服务器）；服务器 API 同样提供 |
| 手机扫描 → PDF | ✅ 客户端已实现（设备端） | Google ML Kit 文档扫描（边缘检测/裁剪/增强），无需服务器 |
| 图片/扫描件转 Word（OCR） | 🔜 第二阶段 | 计划 PaddleOCR；入口已留但明确标注"敬请期待" |
| AI 摘要/翻译 | 🔜 第三阶段 | — |

## 如何拿到可安装的 APK

项目已内置云端自动打包配置（`.github/workflows/build-apk.yml`）：把项目传到一个
GitHub 仓库 → Actions 页面点 Run workflow → 10–15 分钟后下载 `app-release.apk`。
**全程不需要在自己电脑上安装 Flutter / Android SDK**。逐步操作见
[`app/README.md`](app/README.md) 的"方式一"。装好 App 后，扫描和图片转PDF开箱即用；
PDF↔Word 需要电脑上跑后端并在 App 设置里填服务器地址。

## 架构

```
Flutter App（Android 优先）
   │  扫描 / 图片转PDF：设备端完成，不上传
   │  PDF↔Word：HTTP 上传 → 轮询任务 → 下载结果
   ▼
API 服务（Starlette + uvicorn，端口 8000）
   │  POST /api/convert/*   → 返回 job_id（异步任务，不阻塞）
   │  GET  /api/jobs/{id}   → queued / processing / done / error
   ▼
转换模块（backend/converters/）
   ├── pdf_to_word.py    pdfplumber + pypdfium2 + python-docx
   ├── word_to_pdf.py    LibreOffice headless
   └── images_to_pdf.py  Pillow + img2pdf
   │
存储（backend/storage/，SQLite 任务表 + 文件，24h 自动删除）
```

## 目录结构

```
DocConvertAI/
├── README.md               # 本文件
├── TEST_REPORT.md          # 端到端测试报告（真实运行结果）
├── backend/
│   ├── main.py             # API 入口（路由）
│   ├── config.py           # 限制/路径/保留时长等所有可调参数
│   ├── jobs.py             # 异步任务：SQLite + 线程池 + 过期清理
│   ├── converters/         # 三个转换模块（互相独立）
│   ├── tests/
│   │   ├── make_samples.py # 生成真实测试文件（中英文/表格/图片/扫描件）
│   │   └── test_api.py     # 端到端测试（9 正向 + 6 负向场景）
│   ├── requirements.txt
│   └── storage/            # 运行时生成：uploads/ outputs/ jobs.sqlite3
└── app/                    # Flutter 客户端（见 app/README.md）
```

## 后端快速开始

系统依赖（Ubuntu/Debian）：

```bash
sudo apt-get install -y libreoffice-writer fonts-noto-cjk   # Word转PDF + 中文字体
```

> 中文字体必须装，否则 Word 转 PDF 的中文会缺字或排版错乱。

Python 依赖与启动：

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

跑测试（生成真实样例文件 → 起服务 → 全流程验证）：

```bash
python tests/make_samples.py
python tests/test_api.py --spawn      # 应输出：19 通过，0 失败
```

## API 文档

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| POST | `/api/convert/pdf-to-word` | 表单字段 `file`（.pdf）→ `{"job_id": "..."}` |
| POST | `/api/convert/word-to-pdf` | 表单字段 `file`（.docx/.doc）→ `{"job_id": "..."}` |
| POST | `/api/convert/images-to-pdf` | 表单字段 `files`（可重复，最多 20 张图）→ `{"job_id": "..."}` |
| GET | `/api/jobs/{job_id}` | 任务状态（见下） |
| GET | `/api/jobs/{job_id}/download` | 下载结果文件 |

任务状态响应：

```json
{
  "job_id": "…", "task": "pdf2word", "task_label": "PDF转Word",
  "status": "queued | processing | done | error | expired",
  "error": "失败时的人话提示，直接可展示给用户",
  "original_name": "论文.pdf", "result_name": "论文_ab12cd34.docx",
  "created_at": 1753500000.0, "updated_at": 1753500012.3
}
```

curl 示例：

```bash
JOB=$(curl -s -F "file=@论文.pdf" http://127.0.0.1:8000/api/convert/pdf-to-word | python3 -c "import sys,json;print(json.load(sys.stdin)['job_id'])")
curl -s http://127.0.0.1:8000/api/jobs/$JOB
curl -sO -J http://127.0.0.1:8000/api/jobs/$JOB/download
```

错误响应统一为 `{"detail": "人话提示"}`：类型不对 400、超过 50MB 上限 413、
转换失败 422（任务内失败则体现在 status=error + error 字段）。

## 手机端

见 [`app/README.md`](app/README.md)：生成平台工程、连后端、打包 APK 的完整步骤。

## 设计决策说明

**为什么接口层是 Starlette 而不是 FastAPI？** FastAPI 就是构建在 Starlette 上的一层
（参数校验/文档生成），本项目接口简单，直接用 Starlette 依赖更少；路由、响应格式
（含 `{"detail": ...}` 错误风格）与 FastAPI 完全一致，客户端无感知。想换成 FastAPI，
把 `main.py` 的路由函数改成装饰器风格即可，转换模块与任务系统零改动。

**为什么 PDF 转 Word 不用 pdf2docx？** 本实现（pdfplumber 版面分析 + python-docx 重建）
不依赖二进制扩展、逻辑可控可调，已实测支持段落重组（含中文折行拼接）、字号映射标题、
表格还原、图片截取回插。pdf2docx 是可选替代方案，接口留在 `converters/pdf_to_word.py`
单一模块内，想换只改这一个文件。

**为什么转换是异步任务？** 大文件转换动辄几十秒，同步接口在手机端必然超时。
上传即返回 `job_id`，App 轮询状态，服务重启后未完成任务会被标记失败而不是悬挂。

## 隐私与安全

- 上传的文件与转换结果**默认保留 24 小时后自动删除**（`DOCCONVERT_RETENTION_HOURS` 可调），下载已删文件返回 410 并说明原因；
- 扫描在手机本地完成，不经过服务器；
- 文件名落盘前清洗（防路径穿越），单文件 50MB、图片最多 20 张、PDF 最多 200 页（均可配）；
- 生产部署请上 HTTPS（Nginx 反代 + `client_max_body_size 60m`）。

## 已知限制（诚实声明）

- **扫描件 PDF 转 Word 需要 OCR**（第二阶段）。现在上传扫描件会得到明确报错，而不是空文档；
- 多栏/杂志类复杂版式的 PDF 转 Word 会退化为按位置顺序的单栏文本；
- ML Kit 扫描依赖 Google Play services，无 GMS 设备请用「图片转 PDF」替代（第二阶段计划 OpenCV 自研扫描）；
- 数学公式识别不在近期范围：公式 OCR + 转 Word 可编辑公式（OMML）是独立的大工程，标为远期。

## 路线图

- **第二阶段（OCR）**：PaddleOCR（中英文）接入 → 图片转 Word、扫描件 PDF 转 Word；
  表格识别用 PP-Structure；服务器无 GPU 时先用小模型。
- **第三阶段（AI）**：文档摘要/翻译/格式整理。
- **商业化（以后再说）**：免费额度 + 会员。先把产品跑起来。
