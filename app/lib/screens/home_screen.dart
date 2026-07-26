import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';

import '../models/convert_task.dart';
import '../services/api_client.dart';
import '../services/scan_service.dart';
import 'convert_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  Future<bool>? _health;
  bool _scanning = false;

  @override
  void initState() {
    super.initState();
    _health = ApiClient.healthy();
  }

  void _refreshHealth() => setState(() => _health = ApiClient.healthy());

  Future<void> _openTask(ConvertTask task) async {
    await Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => ConvertScreen(task: task)),
    );
  }

  Future<void> _scan() async {
    if (_scanning) return;
    setState(() => _scanning = true);
    try {
      final path = await ScanService.scanToPdf();
      if (!mounted || path == null) return;
      final open = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('扫描完成'),
          content: Text('已保存：${path.split('/').last}\n可在「文件」页找到它。'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('关闭')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('打开')),
          ],
        ),
      );
      if (open == true) await OpenFilex.open(path);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('$e'), duration: const Duration(seconds: 5)));
      }
    } finally {
      if (mounted) setState(() => _scanning = false);
    }
  }

  Future<void> _editServer() async {
    final controller = TextEditingController(text: await ApiClient.baseUrl());
    if (!mounted) return;
    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('服务器地址'),
        content: TextField(
          controller: controller,
          keyboardType: TextInputType.url,
          decoration: const InputDecoration(
            hintText: 'http://10.0.2.2:8000',
            helperText: '模拟器：10.0.2.2\n真机：电脑局域网 IP，或 adb reverse 后用 127.0.0.1',
            helperMaxLines: 3,
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('保存')),
        ],
      ),
    );
    if (saved == true) {
      await ApiClient.setBaseUrl(controller.text);
      _refreshHealth();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('DocConvert AI'),
        actions: [
          IconButton(
            onPressed: _editServer,
            icon: const Icon(Icons.settings_outlined),
            tooltip: '服务器设置',
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _ServerBanner(health: _health, onRefresh: _refreshHealth),
          const SizedBox(height: 16),
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 12,
            crossAxisSpacing: 12,
            childAspectRatio: 1.15,
            children: [
              _FeatureCard(
                icon: ConvertTask.pdf2word.icon,
                title: ConvertTask.pdf2word.label,
                subtitle: '重建段落 / 表格 / 图片',
                onTap: () => _openTask(ConvertTask.pdf2word),
              ),
              _FeatureCard(
                icon: ConvertTask.word2pdf.icon,
                title: ConvertTask.word2pdf.label,
                subtitle: '保留字体与排版',
                onTap: () => _openTask(ConvertTask.word2pdf),
              ),
              _FeatureCard(
                icon: Icons.document_scanner,
                title: '扫描文件',
                subtitle: _scanning ? '扫描中…' : '拍摄 → 裁剪 → 生成 PDF',
                onTap: _scan,
              ),
              _FeatureCard(
                icon: ConvertTask.img2pdf.icon,
                title: ConvertTask.img2pdf.label,
                subtitle: '本地合成 · 无需服务器',
                onTap: () => _openTask(ConvertTask.img2pdf),
              ),
            ],
          ),
          const SizedBox(height: 12),
          _FeatureCard(
            icon: Icons.text_snippet_outlined,
            title: '图片转 Word（OCR）',
            subtitle: '第二阶段推出，敬请期待',
            enabled: false,
            horizontal: true,
            onTap: () => ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('OCR 文字识别将在第二阶段上线')),
            ),
          ),
          const SizedBox(height: 24),
          Text(
            '隐私说明：扫描与图片转PDF在手机本地完成、不上传；'
            'PDF↔Word 上传的文件，服务器 24 小时后自动删除。',
            style: Theme.of(context).textTheme.bodySmall,
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }
}

class _ServerBanner extends StatelessWidget {
  const _ServerBanner({required this.health, required this.onRefresh});

  final Future<bool>? health;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return FutureBuilder<bool>(
      future: health,
      builder: (context, snap) {
        final waiting = snap.connectionState != ConnectionState.done;
        final ok = snap.data == true;
        final (icon, text, color) = waiting
            ? (Icons.sync, '正在检查服务器…', scheme.surfaceContainerHighest)
            : ok
                ? (Icons.check_circle, '服务器已连接', scheme.secondaryContainer)
                : (Icons.error_outline, '服务器未连接：请启动后端或检查设置', scheme.errorContainer);
        return Material(
          color: color,
          borderRadius: BorderRadius.circular(12),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
            child: Row(
              children: [
                Icon(icon, size: 18),
                const SizedBox(width: 8),
                Expanded(child: Text(text, style: Theme.of(context).textTheme.bodySmall)),
                IconButton(
                  onPressed: onRefresh,
                  icon: const Icon(Icons.refresh, size: 18),
                  tooltip: '重新检查',
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _FeatureCard extends StatelessWidget {
  const _FeatureCard({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.enabled = true,
    this.horizontal = false,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final bool enabled;
  final bool horizontal;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final fg = enabled ? scheme.primary : scheme.outline;
    final content = horizontal
        ? Row(
            children: [
              Icon(icon, size: 32, color: fg),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: Theme.of(context).textTheme.titleMedium),
                    Text(subtitle,
                        style: Theme.of(context).textTheme.bodySmall,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis),
                  ],
                ),
              ),
            ],
          )
        : Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 40, color: fg),
              const SizedBox(height: 10),
              Text(title,
                  style: Theme.of(context).textTheme.titleMedium,
                  textAlign: TextAlign.center),
              const SizedBox(height: 4),
              Text(subtitle,
                  style: Theme.of(context).textTheme.bodySmall,
                  textAlign: TextAlign.center,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis),
            ],
          );
    return Card(
      elevation: 0,
      color: enabled ? scheme.surfaceContainerLow : scheme.surfaceContainerLowest,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: scheme.outlineVariant),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(padding: const EdgeInsets.all(14), child: content),
      ),
    );
  }
}
