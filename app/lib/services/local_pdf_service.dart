import 'dart:io';
import 'dart:typed_data';

import 'package:image/image.dart' as img;
import 'package:path_provider/path_provider.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

import 'history_store.dart';

class LocalPdfException implements Exception {
  final String message;
  LocalPdfException(this.message);

  @override
  String toString() => message;
}

/// 图片转 PDF —— 在手机本地完成，不依赖服务器、不上传任何数据。
/// 流程：解码 → 按 EXIF 转正（手机照片方向信息）→ A4 页面居中排版 → 生成 PDF。
class LocalPdfService {
  LocalPdfService._();

  static Future<String> imagesToPdf(
    List<String> paths, {
    void Function(int done, int total)? onProgress,
  }) async {
    if (paths.isEmpty) {
      throw LocalPdfException('没有选择图片');
    }
    final doc = pw.Document();
    var done = 0;
    for (final p in paths) {
      Uint8List jpg;
      try {
        final bytes = await File(p).readAsBytes();
        var decoded = img.decodeImage(bytes);
        if (decoded == null) {
          throw LocalPdfException('第 ${done + 1} 张图片无法读取（格式不支持）');
        }
        decoded = img.bakeOrientation(decoded); // EXIF 转正，避免 PDF 里横躺
        jpg = Uint8List.fromList(img.encodeJpg(decoded, quality: 90));
      } on LocalPdfException {
        rethrow;
      } catch (e) {
        throw LocalPdfException('第 ${done + 1} 张图片处理失败：$e');
      }
      final image = pw.MemoryImage(jpg);
      doc.addPage(pw.Page(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(16),
        build: (_) => pw.Center(child: pw.Image(image, fit: pw.BoxFit.contain)),
      ));
      done++;
      onProgress?.call(done, paths.length);
    }

    final bytes = await doc.save();
    final docs = await getApplicationDocumentsDirectory();
    final dir = Directory('${docs.path}/DocConvert');
    if (!await dir.exists()) await dir.create(recursive: true);
    final now = DateTime.now();
    String two(int v) => v.toString().padLeft(2, '0');
    final name = '图片转PDF_${now.year}${two(now.month)}${two(now.day)}'
        '_${two(now.hour)}${two(now.minute)}${two(now.second)}.pdf';
    final dest = '${dir.path}/$name';
    await File(dest).writeAsBytes(bytes);

    await HistoryStore.add(HistoryEntry(
      name: name,
      path: dest,
      taskLabel: '图片转 PDF',
      timeMs: now.millisecondsSinceEpoch,
    ));
    return dest;
  }
}
