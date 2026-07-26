import 'dart:io';

import 'package:dio/dio.dart';
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../config.dart';
import '../models/convert_task.dart';
import '../models/job.dart';

/// 展示给用户看的错误（message 就是人话）。
class ApiException implements Exception {
  final String message;
  ApiException(this.message);

  @override
  String toString() => message;
}

class ApiClient {
  ApiClient._();

  static Future<String> baseUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final v = prefs.getString('base_url')?.trim();
    return (v == null || v.isEmpty) ? kDefaultBaseUrl : v;
  }

  static Future<void> setBaseUrl(String url) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('base_url', url.trim());
  }

  static Future<Dio> _dio() async => Dio(BaseOptions(
        baseUrl: await baseUrl(),
        connectTimeout: const Duration(seconds: 10),
        receiveTimeout: const Duration(minutes: 5),
      ));

  static String _errorText(Object e) {
    if (e is DioException) {
      final data = e.response?.data;
      if (data is Map && data['detail'] != null) {
        return data['detail'].toString();
      }
      if (e.type == DioExceptionType.connectionError ||
          e.type == DioExceptionType.connectionTimeout) {
        return '无法连接服务器，请检查右上角设置中的服务器地址';
      }
      return '网络错误：${e.message}';
    }
    return e.toString();
  }

  static String _basename(String path) => path.split('/').last;

  /// 服务器是否可用
  static Future<bool> healthy() async {
    try {
      final d = await _dio();
      final r = await d.get('/health');
      return r.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  /// 提交转换任务，返回 job_id
  static Future<String> submit(
    ConvertTask task,
    List<String> paths, {
    void Function(double progress)? onProgress,
  }) async {
    final form = FormData();
    final field = task.multiple ? 'files' : 'file';
    for (final p in task.multiple ? paths : [paths.first]) {
      form.files.add(MapEntry(
        field,
        await MultipartFile.fromFile(p, filename: _basename(p)),
      ));
    }
    try {
      final d = await _dio();
      final r = await d.post(
        task.endpoint,
        data: form,
        onSendProgress: (sent, total) {
          if (total > 0) onProgress?.call(sent / total);
        },
      );
      return r.data['job_id'] as String;
    } catch (e) {
      throw ApiException(_errorText(e));
    }
  }

  /// 查询任务状态
  static Future<JobInfo> job(String id) async {
    try {
      final d = await _dio();
      final r = await d.get('/api/jobs/$id');
      return JobInfo.fromJson(Map<String, dynamic>.from(r.data as Map));
    } catch (e) {
      throw ApiException(_errorText(e));
    }
  }

  /// 轮询直到任务结束（done / error）
  static Future<JobInfo> waitFor(
    String id, {
    void Function(JobInfo job)? onUpdate,
    bool Function()? cancelled,
  }) async {
    final deadline = DateTime.now().add(const Duration(seconds: kJobTimeoutSec));
    while (DateTime.now().isBefore(deadline)) {
      if (cancelled?.call() == true) throw ApiException('已取消');
      final info = await job(id);
      onUpdate?.call(info);
      if (info.finished) return info;
      await Future<void>.delayed(const Duration(milliseconds: kPollIntervalMs));
    }
    throw ApiException('等待超时：任务可能仍在服务器处理，可稍后重试');
  }

  /// 下载转换结果到应用文档目录，返回本地路径
  static Future<String> download(JobInfo info) async {
    final docs = await getApplicationDocumentsDirectory();
    final dir = Directory('${docs.path}/DocConvert');
    if (!await dir.exists()) await dir.create(recursive: true);
    final name = info.resultName ?? 'result_${info.jobId.substring(0, 8)}';
    var dest = '${dir.path}/$name';
    if (await File(dest).exists()) {
      dest = '${dir.path}/${DateTime.now().millisecondsSinceEpoch}_$name';
    }
    try {
      final d = await _dio();
      await d.download('/api/jobs/${info.jobId}/download', dest);
      return dest;
    } catch (e) {
      throw ApiException(_errorText(e));
    }
  }
}
