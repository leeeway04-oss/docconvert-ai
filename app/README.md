# DocConvert AI —— Flutter 客户端

手机端界面：首页四大功能 + 文件历史页。

装上 App 后**无需任何服务器就能用**的功能：「扫描文件」（ML Kit 设备端完成）和
「图片转 PDF」（手机本地合成）。「PDF↔Word」需要电脑上运行后端（见下"连接后端"）。

## 方式一：云端自动打包 APK（推荐，电脑上不用装任何东西）

项目里已配好自动打包（`.github/workflows/build-apk.yml`），借 GitHub 的免费构建服务器出 APK：

1. 注册/登录 [github.com](https://github.com)，右上角 ➕ → New repository → 建一个 **Private** 仓库（名字随意，如 `docconvert-ai`）；
2. 把整个项目上传到仓库：页面提示的 "uploading an existing file" 可拖拽上传；
   **务必确认 `.github` 文件夹也传上去了**（它是隐藏文件夹，看不到就用 git 命令上传：
   `git init && git add -A && git commit -m init && git branch -M main && git remote add origin <仓库地址> && git push -u origin main`）；
3. 仓库页面顶部 → **Actions** → 首次进入点绿色按钮启用 → 左侧选 **Build Android APK** → 右侧 **Run workflow**；
4. 等 10–15 分钟变绿色对勾 → 点进该次运行 → 页面底部 **Artifacts** → 下载 `DocConvertAI-release-apk`；
5. 解压得到 `app-release.apk`，传到手机点击安装（系统会提示"允许安装未知应用"，允许即可）。

以后每次改完代码 push，都会自动出新 APK。

## 方式二：本地开发运行（改代码/调试用）

前置：安装 [Flutter SDK](https://docs.flutter.dev/get-started/install)（3.22+）和 Android Studio（含 Android SDK）。

```bash
cd app

# 1. 生成 Android 平台工程（本仓库只含 Dart 源码，平台目录由 Flutter 生成）
#    flutter create 只补齐缺失文件，不会覆盖已有的 lib/ 和 pubspec.yaml
flutter create --project-name doc_convert_ai --org com.docconvert --platforms android .

# 2. 拉取依赖（如版本解析失败：flutter pub upgrade --major-versions）
flutter pub get

# 3. 编辑 android/app/src/main/AndroidManifest.xml（见下）

# 4. 启动后端（另一个终端，见根目录 README）

# 5. 运行
flutter run                 # 模拟器：默认服务器地址 http://10.0.2.2:8000 直接可用
```

### AndroidManifest.xml 需要加两处

```xml
<manifest ...>
    <!-- 网络权限（release 构建必须显式声明） -->
    <uses-permission android:name="android.permission.INTERNET"/>

    <!-- 开发期允许 http 明文访问本机后端；上线换 HTTPS 后删掉 -->
    <application
        android:usesCleartextTraffic="true"
        ...>
</manifest>
```

### 连接后端（仅 PDF↔Word 需要）

「扫描文件」「图片转 PDF」不需要后端。要用 PDF↔Word 时，在电脑上启动后端
（见根目录 README），然后在 App 右上角设置里填服务器地址：

1. 模拟器：默认的 `http://10.0.2.2:8000` 直接可用
2. 真机 + USB：终端执行 `adb reverse tcp:8000 tcp:8000`，地址填 `http://127.0.0.1:8000`
3. 真机 + 同一 WiFi：地址填电脑局域网 IP，如 `http://192.168.1.5:8000`
   （后端需以 `--host 0.0.0.0` 启动，防火墙放行 8000）

### 打包 APK

```bash
flutter build apk --release
# 产物：build/app/outputs/flutter-apk/app-release.apk
```

## 已知限制（诚实声明）

- 「PDF↔Word」是服务器端转换（这类重型解析手机端做不动），后端没启动时这两个功能会
  提示"无法连接服务器"，其余功能不受影响。
- 「扫描文件」依赖 Google Play services（ML Kit）。**无 GMS 的设备**（部分国产手机）
  会报错——请改用「图片转 PDF」从相册选照片；后续计划加入 OpenCV 自研扫描作为替代。
- 扫描功能当前仅 Android；iOS 后续接入 VisionKit。
- 「图片转 Word（OCR）」与「扫描件 PDF 转 Word」需要服务器安装 OCR 引擎
  （Tesseract + chi_sim 中文包，见根目录 README 的 OCR 章节）。

## 代码结构

```
lib/
├── main.dart                 # 入口 + 底部导航
├── config.dart               # 默认服务器地址、轮询参数
├── models/
│   ├── convert_task.dart     # 三种转换任务的元数据（endpoint/扩展名/文案）
│   └── job.dart              # 后端任务状态模型
├── services/
│   ├── api_client.dart       # 上传/轮询/下载 + 错误转人话
│   ├── history_store.dart    # 本地历史记录（JSON）
│   ├── local_pdf_service.dart# 图片转PDF（手机本地，EXIF转正+A4排版）
│   └── scan_service.dart     # ML Kit 扫描 → PDF
└── screens/
    ├── home_screen.dart      # 首页：功能卡片 + 服务器状态 + 设置
    ├── convert_screen.dart   # 通用转换流程页（选文件→上传→轮询→结果）
    └── history_screen.dart   # 文件页：打开/分享/删除
```
