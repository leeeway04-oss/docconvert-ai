import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

/// 一条转换/扫描记录
class HistoryEntry {
  final String name;      // 结果文件名
  final String path;      // 本地路径
  final String taskLabel; // "PDF 转 Word" / "扫描文件" ...
  final int timeMs;

  const HistoryEntry({
    required this.name,
    required this.path,
    required this.taskLabel,
    required this.timeMs,
  });

  Map<String, dynamic> toJson() =>
      {'name': name, 'path': path, 'taskLabel': taskLabel, 'timeMs': timeMs};

  factory HistoryEntry.fromJson(Map<String, dynamic> j) => HistoryEntry(
        name: (j['name'] ?? '') as String,
        path: (j['path'] ?? '') as String,
        taskLabel: (j['taskLabel'] ?? '') as String,
        timeMs: (j['timeMs'] ?? 0) as int,
      );

  DateTime get time => DateTime.fromMillisecondsSinceEpoch(timeMs);
}

/// 历史记录：存在应用文档目录的 JSON 文件里（本地、不联网）。
class HistoryStore {
  HistoryStore._();

  static Future<File> _file() async {
    final docs = await getApplicationDocumentsDirectory();
    return File('${docs.path}/docconvert_history.json');
  }

  static Future<List<HistoryEntry>> load() async {
    try {
      final f = await _file();
      if (!await f.exists()) return [];
      final list = jsonDecode(await f.readAsString()) as List;
      final entries = list
          .map((e) => HistoryEntry.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList();
      entries.sort((a, b) => b.timeMs.compareTo(a.timeMs));
      return entries;
    } catch (_) {
      return []; // 历史文件损坏时不拖垮 App
    }
  }

  static Future<void> _save(List<HistoryEntry> entries) async {
    final f = await _file();
    await f.writeAsString(jsonEncode(entries.map((e) => e.toJson()).toList()));
  }

  static Future<void> add(HistoryEntry e) async {
    final entries = await load();
    entries.insert(0, e);
    await _save(entries);
  }

  static Future<void> remove(HistoryEntry e, {bool deleteFile = false}) async {
    final entries = await load();
    entries.removeWhere((x) => x.path == e.path && x.timeMs == e.timeMs);
    if (deleteFile) {
      try {
        final file = File(e.path);
        if (await file.exists()) await file.delete();
      } catch (_) {/* 文件删不掉也不影响记录移除 */}
    }
    await _save(entries);
  }
}
