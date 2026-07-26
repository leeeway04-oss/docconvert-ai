import 'dart:io';

import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';
import 'package:share_plus/share_plus.dart';

import '../services/history_store.dart';

/// 文件页：本地历史记录（转换结果 + 扫描件）。
class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key});

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  late Future<List<HistoryEntry>> _entries;

  @override
  void initState() {
    super.initState();
    _entries = HistoryStore.load();
  }

  void _reload() => setState(() => _entries = HistoryStore.load());

  IconData _iconFor(String name) {
    if (name.endsWith('.pdf')) return Icons.picture_as_pdf;
    if (name.endsWith('.docx') || name.endsWith('.doc')) return Icons.description;
    return Icons.insert_drive_file;
  }

  String _fmt(DateTime t) {
    String two(int v) => v.toString().padLeft(2, '0');
    return '${t.year}-${two(t.month)}-${two(t.day)} ${two(t.hour)}:${two(t.minute)}';
  }

  Future<void> _open(HistoryEntry e) async {
    if (!await File(e.path).exists()) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('文件已不存在（可能被删除）')),
        );
      }
      return;
    }
    await OpenFilex.open(e.path);
  }

  Future<void> _delete(HistoryEntry e) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('删除记录'),
        content: Text('删除「${e.name}」的记录和本地文件？'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('删除')),
        ],
      ),
    );
    if (confirmed == true) {
      await HistoryStore.remove(e, deleteFile: true);
      _reload();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('文件'),
        actions: [
          IconButton(onPressed: _reload, icon: const Icon(Icons.refresh), tooltip: '刷新'),
        ],
      ),
      body: FutureBuilder<List<HistoryEntry>>(
        future: _entries,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          final entries = snap.data ?? [];
          if (entries.isEmpty) {
            return Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(Icons.folder_open,
                      size: 56, color: Theme.of(context).colorScheme.outline),
                  const SizedBox(height: 12),
                  const Text('还没有转换记录'),
                  const SizedBox(height: 4),
                  Text('在首页完成一次转换或扫描后，结果会出现在这里',
                      style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            );
          }
          return ListView.separated(
            itemCount: entries.length,
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, i) {
              final e = entries[i];
              return ListTile(
                leading: Icon(_iconFor(e.name)),
                title: Text(e.name, maxLines: 1, overflow: TextOverflow.ellipsis),
                subtitle: Text('${e.taskLabel} · ${_fmt(e.time)}'),
                onTap: () => _open(e),
                trailing: PopupMenuButton<String>(
                  onSelected: (v) async {
                    switch (v) {
                      case 'open':
                        await _open(e);
                      case 'share':
                        if (await File(e.path).exists()) {
                          await Share.shareXFiles([XFile(e.path)]);
                        }
                      case 'delete':
                        await _delete(e);
                    }
                  },
                  itemBuilder: (_) => const [
                    PopupMenuItem(value: 'open', child: Text('打开')),
                    PopupMenuItem(value: 'share', child: Text('分享')),
                    PopupMenuItem(value: 'delete', child: Text('删除')),
                  ],
                ),
              );
            },
          );
        },
      ),
    );
  }
}
