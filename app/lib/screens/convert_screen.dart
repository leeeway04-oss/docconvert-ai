import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';
import 'package:share_plus/share_plus.dart';

import '../models/convert_task.dart';
import '../models/job.dart';
import '../services/api_client.dart';
import '../services/history_store.dart';
import '../services/local_pdf_service.dart';

/// 统一的转换流程页。
/// - PDF↔Word：选文件 -> 上传（进度） -> 服务器转换（轮询） -> 下载结果
/// - 图片转PDF：在手机本地合成，不经过服务器
class ConvertScreen extends StatefulWidget {
  const ConvertScreen({super.key, required this.task});

  final ConvertTask task;

  @override
  State<ConvertScreen> createState() => _ConvertScreenState();
}

enum _Stage { idle, uploading, processing, done, error }

class _ConvertScreenState extends State<ConvertScreen> {
  _Stage _stage = _Stage.idle;
  List<PlatformFile> _files = [];
  double _progress = 0;
  JobInfo? _job;
  String? _error;
  String? _resultPath;
  bool _cancelled = false;

  bool get _busy => _stage == _Stage.uploading || _stage == _Stage.processing;

  @override
  void dispose() {
    _cancelled = true; // 离开页面即停止轮询
    super.dispose();
  }

  Future<void> _pick() async {
    final isImage = widget.task == ConvertTask.img2pdf;
    final result = await FilePicker.platform.pickFiles(
      type: isImage ? FileType.image : FileType.custom,
      allowedExtensions: isImage ? null : widget.task.extensions,
      allowMultiple: widget.task.multiple,
    );
    if (result == null || result.files.isEmpty) return;
    setState(() {
      _files = result.files.where((f) => f.path != null).toList();
      _stage = _Stage.idle;
      _error = null;
      _resultPath = null;
    });
  }

  Future<void> _start() async {
    if (_files.isEmpty || _busy) return;

    // 图片转 PDF：手机本地完成，无需服务器
    if (widget.task == ConvertTask.img2pdf) {
      setState(() {
        _stage = _Stage.processing;
        _progress = 0;
        _error = null;
      });
      try {
        final path = await LocalPdfService.imagesToPdf(
          _files.map((f) => f.path!).toList(),
          onProgress: (done, total) {
            if (mounted) setState(() => _progress = done / total);
          },
        );
        if (!mounted) return;
        setState(() {
          _stage = _Stage.done;
          _resultPath = path;
        });
      } catch (e) {
        if (!mounted) return;
        setState(() {
          _stage = _Stage.error;
          _error = e.toString();
        });
      }
      return;
    }

    setState(() {
      _stage = _Stage.uploading;
      _progress = 0;
      _error = null;
    });
    try {
      final jobId = await ApiClient.submit(
        widget.task,
        _files.map((f) => f.path!).toList(),
        onProgress: (v) {
          if (mounted) setState(() => _progress = v);
        },
      );
      if (!mounted) return;
      setState(() => _stage = _Stage.processing);

      final info = await ApiClient.waitFor(
        jobId,
        onUpdate: (j) {
          if (mounted) setState(() => _job = j);
        },
        cancelled: () => _cancelled,
      );
      if (info.status == 'error') {
        throw ApiException(info.error ?? '转换失败');
      }

      final path = await ApiClient.download(info);
      await HistoryStore.add(HistoryEntry(
        name: info.resultName ?? path.split('/').last,
        path: path,
        taskLabel: widget.task.label,
        timeMs: DateTime.now().millisecondsSinceEpoch,
      ));
      if (!mounted) return;
      setState(() {
        _stage = _Stage.done;
        _resultPath = path;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _stage = _Stage.error;
        _error = e.toString();
      });
    }
  }

  void _reset() => setState(() {
        _files = [];
        _stage = _Stage.idle;
        _job = null;
        _error = null;
        _resultPath = null;
        _progress = 0;
      });

  @override
  Widget build(BuildContext context) {
    final task = widget.task;
    return Scaffold(
      appBar: AppBar(title: Text(task.label)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(task.hint, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 12),
          _buildFileCard(),
          const SizedBox(height: 16),
          _buildStatus(),
          const SizedBox(height: 24),
          _buildActions(),
        ],
      ),
    );
  }

  Widget _buildFileCard() {
    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: Theme.of(context).colorScheme.outlineVariant),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_files.isEmpty)
              Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  children: [
                    Icon(widget.task.icon,
                        size: 44, color: Theme.of(context).colorScheme.outline),
                    const SizedBox(height: 8),
                    const Text('还没有选择文件'),
                  ],
                ),
              )
            else
              ..._files.map((f) => ListTile(
                    dense: true,
                    leading: Icon(widget.task.icon),
                    title: Text(f.name, maxLines: 1, overflow: TextOverflow.ellipsis),
                    subtitle: Text(_sizeText(f.size)),
                  )),
            OutlinedButton.icon(
              onPressed: _busy ? null : _pick,
              icon: const Icon(Icons.folder_open),
              label: Text(_files.isEmpty
                  ? (widget.task.multiple ? '选择图片（可多选）' : '选择文件')
                  : '重新选择'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildStatus() {
    switch (_stage) {
      case _Stage.idle:
        return const SizedBox.shrink();
      case _Stage.uploading:
        return Column(
          children: [
            LinearProgressIndicator(value: _progress > 0 ? _progress : null),
            const SizedBox(height: 8),
            Text('上传中 ${(_progress * 100).toStringAsFixed(0)}%'),
          ],
        );
      case _Stage.processing:
        final local = widget.task == ConvertTask.img2pdf;
        return Column(
          children: [
            LinearProgressIndicator(value: local && _progress > 0 ? _progress : null),
            const SizedBox(height: 8),
            Text(local ? '本地合成中…' : (_job?.statusLabel ?? '服务器处理中…')),
          ],
        );
      case _Stage.done:
        return Card(
          elevation: 0,
          color: Theme.of(context).colorScheme.secondaryContainer,
          child: ListTile(
            leading: const Icon(Icons.check_circle),
            title: const Text('转换完成'),
            subtitle: Text(
              _resultPath?.split('/').last ?? '',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        );
      case _Stage.error:
        return Card(
          elevation: 0,
          color: Theme.of(context).colorScheme.errorContainer,
          child: ListTile(
            leading: const Icon(Icons.error_outline),
            title: const Text('转换失败'),
            subtitle: Text(_error ?? '未知错误'),
          ),
        );
    }
  }

  Widget _buildActions() {
    switch (_stage) {
      case _Stage.done:
        return Column(
          children: [
            FilledButton.icon(
              onPressed: () => OpenFilex.open(_resultPath!),
              icon: const Icon(Icons.open_in_new),
              label: const Text('打开文件'),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () => Share.shareXFiles([XFile(_resultPath!)]),
              icon: const Icon(Icons.share),
              label: const Text('分享'),
            ),
            const SizedBox(height: 8),
            TextButton(onPressed: _reset, child: const Text('继续转换其他文件')),
          ],
        );
      case _Stage.error:
        return FilledButton.icon(
          onPressed: _files.isEmpty ? null : _start,
          icon: const Icon(Icons.refresh),
          label: const Text('重试'),
        );
      default:
        return FilledButton.icon(
          onPressed: _files.isEmpty || _busy ? null : _start,
          icon: const Icon(Icons.play_arrow),
          label: Text(_busy ? '处理中…' : '开始转换'),
        );
    }
  }

  static String _sizeText(int bytes) {
    if (bytes >= 1024 * 1024) {
      return '${(bytes / 1024 / 1024).toStringAsFixed(1)} MB';
    }
    return '${(bytes / 1024).toStringAsFixed(0)} KB';
  }
}
