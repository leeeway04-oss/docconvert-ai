import 'dart:io';

import 'package:google_mlkit_document_scanner/google_mlkit_document_scanner.dart';
import 'package:path_provider/path_provider.dart';

import 'history_store.dart';

class ScanException implements Exception {
  final String message;
  ScanException(this.message);

  @override
  String toString() => message;
}

/// 扫描文件：调用 Google ML Kit 文档扫描器（Android）。
/// 边缘检测、自动裁剪、增强、多页、直接产出 PDF —— 全部在设备端完成，
/// 不经过后端、不上传任何数据。
class ScanService {
  ScanService._();

  /// 返回保存到应用目录的 PDF 路径；用户取消时返回 null。
  static Future<String?> scanToPdf() async {
    if (!Platform.isAndroid) {
      throw ScanException('扫描功能当前仅支持 Android（基于 ML Kit）。'
          'iOS 版本将在后续接入 VisionKit。');
    }

    final scanner = DocumentScanner(
      options: DocumentScannerOptions(
        documentFormat: DocumentFormat.pdf, // 直接产出 PDF
        mode: ScannerMode.filter,           // 含增强滤镜
        pageLimit: 20,
        isGalleryImport: true,              // 允许从相册导入
      ),
    );

    late final DocumentScanningResult result;
    try {
      result = await scanner.scanDocument();
    } catch (e) {
      throw ScanException('扫描组件启动失败：$e\n'
          '（该功能依赖 Google Play services；没有 GMS 的设备'
          '请改用「图片转 PDF」从相册选择照片。）');
    }

    final pdfUri = result.pdf?.uri;
    if (pdfUri == null) return null; // 用户取消

    var src = pdfUri;
    if (src.startsWith('file://')) {
      src = Uri.parse(src).toFilePath();
    }

    final docs = await getApplicationDocumentsDirectory();
    final dir = Directory('${docs.path}/DocConvert');
    if (!await dir.exists()) await dir.create(recursive: true);

    final now = DateTime.now();
    String two(int v) => v.toString().padLeft(2, '0');
    final name = '扫描_${now.year}${two(now.month)}${two(now.day)}'
        '_${two(now.hour)}${two(now.minute)}${two(now.second)}.pdf';
    final dest = '${dir.path}/$name';
    await File(src).copy(dest);

    await HistoryStore.add(HistoryEntry(
      name: name,
      path: dest,
      taskLabel: '扫描文件',
      timeMs: now.millisecondsSinceEpoch,
    ));
    return dest;
  }
}
