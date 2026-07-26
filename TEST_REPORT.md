# 测试报告

## v0.2（第二阶段 OCR）—— 2026-07-26

- 新增用例：图片转 Word（OCR）、扫描件 PDF 自动走 OCR 管线，共 **22 项全部通过**；
- 本环境用 Tesseract 英文包实测了完整 OCR 链路（英文标记逐字识别正确）；
- 中文识别（chi_sim）在本开发环境无法安装语言包，已写入 CI（`backend-test` 任务，
  GitHub 运行器安装 tesseract-ocr-chi-sim 后跑同一套端到端测试）；
- 无 OCR 引擎的服务器上，相关功能返回明确的人话报错（有专门用例覆盖）。

## v0.1（第一阶段 MVP）—— 2026-07-26

- 日期：2026-07-26
- 环境：Ubuntu（Python 3.11.15，LibreOffice 24.2.7.2，Noto CJK 字体）
- 方式：**真实文件、真实运行的服务、完整 API 流程**（非 mock）
- 复现：`cd backend && python tests/make_samples.py && python tests/test_api.py --spawn`

## 测试数据（由 make_samples.py 生成）

| 文件 | 说明 |
|---|---|
| sample.docx | 中英文混排 + 三级标题 + 3×3 表格 + 嵌入图片，2 页 |
| sample.pdf | 由 sample.docx 经 LibreOffice 转出（有文字层，2 页） |
| page_1.png, page_2.png | sample.pdf 渲染的页面图（150dpi，模拟手机拍照） |
| scanned.pdf | 纯图片 PDF（无文字层，模拟扫描件） |
| broken.pdf | 损坏文件 |

## 结果：19 通过，0 失败

```
== 正向用例 ==
  [PASS] pdf2word 提交
  [PASS] pdf2word 完成
  [PASS] pdf2word 中文标记保留          # "文档转换测试标记"跨行折断后正确拼回
  [PASS] pdf2word 英文标记保留          # DocConvertMarker2026
  [PASS] pdf2word 表格文字保留          # 3×3 表格数据完整还原为 Word 表格
  [PASS] word2pdf 提交
  [PASS] word2pdf 完成
  [PASS] word2pdf 是有效 PDF  (2 页)
  [PASS] word2pdf 中文文字层完整
  [PASS] word2pdf 英文文字层完整
  [PASS] img2pdf 提交
  [PASS] img2pdf 完成
  [PASS] img2pdf 页数正确  (2/2)
== 负向用例 ==
  [PASS] 扫描件被明确拒绝
  [PASS] 错误信息提到 OCR               # 提示"扫描件转 Word 需要 OCR 功能，将在下个版本提供"
  [PASS] 损坏 PDF 报错
  [PASS] 错误扩展名返回 400             # .exe 被拒
  [PASS] 超大文件返回 413               # 51MB > 50MB 上限
  [PASS] 不存在任务返回 404
```

## PDF 转 Word 结构质量抽查（直测转换器）

sample.pdf（2 页）转出的 docx：

- 21 个段落、1 个表格、1 张嵌入图片；
- 样式映射正确：`Title`（26pt 大标题）、`Heading 2`（14pt 小节标题）、`Normal`（正文）；
- 跨行折断的中文段落正确拼接（无多余空格）、英文单词间空格保留；
- 表格数据逐格核对一致；多页内容（第 1–12 段）顺序完整、不丢不重。

## 未覆盖（后续补）

- Flutter 客户端为代码交付，需在本机 `flutter run` 真机验证（本开发环境无 Android SDK/模拟器）；
- 复杂真实世界 PDF（多栏论文、大量矢量图）建议拿真实样本再压测；
- 并发压力测试（当前线程池 2 个 worker，够个人使用）。
