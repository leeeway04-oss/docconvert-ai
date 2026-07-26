/// 后端任务状态（对应 GET /api/jobs/{id} 的响应）。
class JobInfo {
  final String jobId;
  final String task;
  final String taskLabel;
  final String status; // queued | processing | done | error | expired
  final String? error;
  final String? originalName;
  final String? resultName;

  const JobInfo({
    required this.jobId,
    required this.task,
    required this.taskLabel,
    required this.status,
    this.error,
    this.originalName,
    this.resultName,
  });

  factory JobInfo.fromJson(Map<String, dynamic> json) => JobInfo(
        jobId: json['job_id'] as String,
        task: (json['task'] ?? '') as String,
        taskLabel: (json['task_label'] ?? '') as String,
        status: (json['status'] ?? '') as String,
        error: json['error'] as String?,
        originalName: json['original_name'] as String?,
        resultName: json['result_name'] as String?,
      );

  bool get finished => status == 'done' || status == 'error';

  String get statusLabel => switch (status) {
        'queued' => '排队中…',
        'processing' => '转换中…',
        'done' => '已完成',
        'error' => '失败',
        'expired' => '已过期',
        _ => status,
      };
}
