import 'package:flutter/material.dart';

/// 三种走后端的转换任务（扫描在设备端完成，不经过后端）。
enum ConvertTask { pdf2word, word2pdf, img2pdf }

extension ConvertTaskX on ConvertTask {
  String get label => switch (this) {
        ConvertTask.pdf2word => 'PDF 转 Word',
        ConvertTask.word2pdf => 'Word 转 PDF',
        ConvertTask.img2pdf => '图片转 PDF',
      };

  String get endpoint => switch (this) {
        ConvertTask.pdf2word => '/api/convert/pdf-to-word',
        ConvertTask.word2pdf => '/api/convert/word-to-pdf',
        ConvertTask.img2pdf => '/api/convert/images-to-pdf',
      };

  /// 是否允许一次选多个文件
  bool get multiple => this == ConvertTask.img2pdf;

  List<String> get extensions => switch (this) {
        ConvertTask.pdf2word => ['pdf'],
        ConvertTask.word2pdf => ['docx', 'doc'],
        ConvertTask.img2pdf => ['jpg', 'jpeg', 'png', 'webp', 'bmp'],
      };

  IconData get icon => switch (this) {
        ConvertTask.pdf2word => Icons.picture_as_pdf,
        ConvertTask.word2pdf => Icons.description,
        ConvertTask.img2pdf => Icons.photo_library,
      };

  String get hint => switch (this) {
        ConvertTask.pdf2word => '支持有文字层的 PDF（普通导出的 PDF）。'
            '扫描件转 Word 需要 OCR，将在下个版本提供。',
        ConvertTask.word2pdf => '支持 .docx / .doc，保留字体、表格与排版。',
        ConvertTask.img2pdf => '可多选图片，自动转正后在手机本地合成 PDF（无需服务器）。',
      };
}
