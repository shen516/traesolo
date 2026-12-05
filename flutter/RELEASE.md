# TraeSolo App 发版规则（强制）

> 仅供学习、研究与数据分析，不构成任何投注建议。任何发版产物与文案均须遵守该产品边界。

以下 7 条为每次发版的**强制规则**，打包脚本 `build_app.ps1` 已按此实现：

1. **版本号规范**：语义化 `MAJOR.MINOR.PATCH+BUILD`，单一来源为 `flutter/pubspec.yaml` 的 `version:` 行。递增规则：
   - `build`（默认）：`+BUILD+1`
   - `patch`：`PATCH+1`，`BUILD=0`
   - `minor`：`MINOR+1`，`PATCH=0`、`BUILD=0`
   - `major`：`MAJOR+1`，其余归 0
   - 递增由脚本自动写回 `pubspec.yaml`，**禁止手工绕过脚本改版本号发版**。
2. **APK 命名规则**：`traesolo-{version}_{yyyyMMdd-HHmm}.apk`，例：`traesolo-1.0.0+2_20261129-1430.apk`。
   - `traesolo`：应用名（版本名称）
   - `1.0.0+2`：完整版本号（语义版本 + 构建号）
   - `20261129-1430`：打包时间戳
3. **归档强制**：每次发版 APK 必须从 `build/app/outputs/flutter-apk/app-release.apk` 复制归档到 `flutter/releases/`（脚本自动创建目录）。`releases/` 目录内只保留按命名规则标识的产物。
4. **版本单一来源**：App 内展示版本由 `--dart-define=APP_VERSION={version}` 注入（见 `lib/core/config.dart`），与 `pubspec.yaml` 保持一致；未注入时回退默认值（仅限开发环境）。
5. **变更说明必填**：每次发版必须提供 changelog（优先取 `flutter/CHANGELOG.md` 最新段落，未维护该文件时由脚本提示输入），随版本记录入库。
6. **记录上报**：打包成功后脚本调用 `POST /api/v1/app-releases` 登记版本（version / version_name / build_number / apk_filename / changelog / platform），供 App「历史版本」页展示。需持有 `release:manage` 权限的账号 Token。
7. **签名警示**：仓库内不含 `android/key.properties` 时使用 debug 签名兜底，脚本会输出醒目警告——该产物**禁止对外发布**，正式发版必须先配置正式签名。

## 快速使用

```powershell
# 默认 build 号 +1 并打包归档上报
cd flutter
.\build_app.ps1 -Token <bearer_token>

# 指定递增类型与变更说明
.\build_app.ps1 -Bump minor -Changelog "新增历史版本页" -Token <bearer_token>

# 仅演练流程（改版本号、不打包、不上报）
.\build_app.ps1 -DryRun
```
