import 'package:flutter/material.dart';

/// 转换任务（img2pdf 在设备端完成，其余走后端；扫描入口单独在首页）。
enum ConvertTask { pdf2word, word2pdf, img2pdf, img2word }

extension ConvertTaskX on ConvertTask {
  String get label => switch (this) {
        ConvertTask.pdf2word => 'PDF 转 Word',
        ConvertTask.word2pdf => 'Word 转 PDF',
        ConvertTask.img2pdf => '图片转 PDF',
        ConvertTask.img2word => '图片转 Word（OCR）',
      };

  String get endpoint => switch (this) {
        ConvertTask.pdf2word => '/api/convert/pdf-to-word',
        ConvertTask.word2pdf => '/api/convert/word-to-pdf',
        ConvertTask.img2pdf => '/api/convert/images-to-pdf',
        ConvertTask.img2word => '/api/convert/images-to-word',
      };

  /// 是否允许一次选多个文件
  bool get multiple => this == ConvertTask.img2pdf || this == ConvertTask.img2word;

  /// 是否选择图片类文件
  bool get picksImages => this == ConvertTask.img2pdf || this == ConvertTask.img2word;

  List<String> get extensions => switch (this) {
        ConvertTask.pdf2word => ['pdf'],
        ConvertTask.word2pdf => ['docx', 'doc'],
        ConvertTask.img2pdf || ConvertTask.img2word => ['jpg', 'jpeg', 'png', 'webp', 'bmp'],
      };

  IconData get icon => switch (this) {
        ConvertTask.pdf2word => Icons.picture_as_pdf,
        ConvertTask.word2pdf => Icons.description,
        ConvertTask.img2pdf => Icons.photo_library,
        ConvertTask.img2word => Icons.text_snippet,
      };

  String get hint => switch (this) {
        ConvertTask.pdf2word => '支持普通 PDF 与扫描件：有文字层直接重建排版；'
            '扫描件自动走 OCR 识别（服务器需安装 OCR 引擎）。',
        ConvertTask.word2pdf => '支持 .docx / .doc，保留字体、表格与排版。',
        ConvertTask.img2pdf => '可多选图片，自动转正后在手机本地合成 PDF（无需服务器）。',
        ConvertTask.img2word => 'OCR 识别图片中的文字并生成可编辑的 Word，支持中英文；'
            '需连接服务器。拍照建议光线充足、文字摆正。',
      };
}
