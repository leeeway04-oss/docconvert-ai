/// 全局配置。
///
/// 服务器地址说明：
/// - Android 模拟器访问宿主机后端：http://10.0.2.2:8000（默认值）
/// - 真机（USB 调试）：先执行 `adb reverse tcp:8000 tcp:8000`，
///   然后在设置里填 http://127.0.0.1:8000
/// - 真机（同一 WiFi）：在设置里填电脑的局域网 IP，如 http://192.168.1.5:8000
const String kDefaultBaseUrl = 'http://10.0.2.2:8000';

/// 任务状态轮询间隔（毫秒）
const int kPollIntervalMs = 1000;

/// 等待单个转换任务完成的超时（秒）
const int kJobTimeoutSec = 300;
