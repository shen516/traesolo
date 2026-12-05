# TraeSolo App 打包发版脚本（PowerShell 5+）
# 规则见 flutter/RELEASE.md（强制 7 条）。
# 用法：
#   .\build_app.ps1 -Token <bearer>                    # build+1 打包归档上报
#   .\build_app.ps1 -Bump minor -Changelog "xxx" -Token <bearer>
#   .\build_app.ps1 -DryRun                            # 只演示流程，不打包不上报
#   .\build_app.ps1 -SkipBuild                         # 跳过 flutter build（已打过包时）
param(
    [ValidateSet('build', 'patch', 'minor', 'major')]
    [string]$Bump = 'build',
    [string]$Changelog = '',
    [string]$Token = '',
    [string]$ApiBase = 'http://localhost:8000/api/v1',
    [switch]$SkipBuild,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$pubspec = Join-Path $root 'pubspec.yaml'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

# ---- 1. 读取当前版本（pubspec.yaml 单一来源） ----
$pubText = [System.IO.File]::ReadAllText($pubspec, [System.Text.Encoding]::UTF8)
if ($pubText -notmatch '(?m)^version:\s*(\d+)\.(\d+)\.(\d+)\+(\d+)\s*$') {
    throw "pubspec.yaml 未找到 version: MAJOR.MINOR.PATCH+BUILD 行"
}
$major = [int]$Matches[1]; $minor = [int]$Matches[2]
$patch = [int]$Matches[3]; $build = [int]$Matches[4]
$oldVersion = "$major.$minor.$patch+$build"

switch ($Bump) {
    'build' { $build++ }
    'patch' { $patch++; $build = 0 }
    'minor' { $minor++; $patch = 0; $build = 0 }
    'major' { $major++; $minor = 0; $patch = 0; $build = 0 }
}
$newVersion = "$major.$minor.$patch+$build"
$semVer = "$major.$minor.$patch"
Write-Host "版本号递增：$oldVersion -> $newVersion (bump=$Bump)" -ForegroundColor Cyan

# ---- 2. 写回 pubspec.yaml ----
$updated = $pubText -replace "(?m)^version:\s*\S+\s*$", "version: $newVersion"
[System.IO.File]::WriteAllText($pubspec, $updated, $utf8NoBom)
Write-Host "已写回 pubspec.yaml" -ForegroundColor Green

# ---- 3. 变更说明 ----
if (-not $Changelog) {
    $changelogFile = Join-Path $root 'CHANGELOG.md'
    if (Test-Path $changelogFile) {
        $cl = [System.IO.File]::ReadAllText($changelogFile, [System.Text.Encoding]::UTF8)
        # 取第一个 "## 版本" 段落正文
        if ($cl -match '(?s)##\s*[\d][^\r\n]*\r?\n(.*?)(\r?\n##\s|\z)') {
            $Changelog = $Matches[1].Trim()
        }
    }
    if (-not $Changelog) {
        $Changelog = Read-Host '未从 CHANGELOG.md 取到变更说明，请输入本次版本 changelog'
    }
}

if ($DryRun) {
    Write-Host "[DryRun] 停止：版本号已更新为 $newVersion，未打包、未归档、未上报。" -ForegroundColor Yellow
    exit 0
}

# ---- 4. 依赖 + 打包 ----
if (-not $SkipBuild) {
    Push-Location $root
    try {
        flutter pub get
        if ($LASTEXITCODE -ne 0) { throw 'flutter pub get 失败' }
        flutter build apk --release "--dart-define=APP_VERSION=$newVersion"
        if ($LASTEXITCODE -ne 0) { throw 'flutter build apk 失败' }
    } finally {
        Pop-Location
    }
}

# ---- 5. 签名警示 ----
$keyProps = Join-Path $root 'android\key.properties'
if (-not (Test-Path $keyProps)) {
    Write-Host '==============================================' -ForegroundColor Red
    Write-Host '警告：未检测到 android/key.properties，本次产物为 debug 签名兜底，禁止对外发布！' -ForegroundColor Red
    Write-Host '==============================================' -ForegroundColor Red
}

# ---- 6. 归档到 releases/ ----
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$apkName = "traesolo-$newVersion`_$stamp.apk"
$releasesDir = Join-Path $root 'releases'
New-Item -ItemType Directory -Force -Path $releasesDir | Out-Null
$srcApk = Join-Path $root 'build\app\outputs\flutter-apk\app-release.apk'
if (-not (Test-Path $srcApk)) { throw "未找到打包产物：$srcApk" }
$dstApk = Join-Path $releasesDir $apkName
Copy-Item $srcApk $dstApk -Force
Write-Host "已归档：$dstApk" -ForegroundColor Green

# ---- 7. 上报后端 /app-releases ----
if ($Token) {
    $body = @{
        version      = $newVersion
        version_name = $semVer
        build_number = $build
        platform     = 'android'
        apk_filename = $apkName
        changelog    = $Changelog
    } | ConvertTo-Json
    try {
        $resp = Invoke-RestMethod -Uri "$ApiBase/app-releases" -Method Post `
            -Headers @{ Authorization = "Bearer $Token" } `
            -ContentType 'application/json; charset=utf-8' -Body $body
        Write-Host "已上报后端：release id=$($resp.item.id)" -ForegroundColor Green
    } catch {
        Write-Host "上报失败：$($_.Exception.Message)" -ForegroundColor Yellow
        Write-Host "可稍后手工补登：POST $ApiBase/app-releases body=$body"
    }
} else {
    Write-Host '未提供 -Token，跳过后端上报（App 历史版本页将看不到该版本）。' -ForegroundColor Yellow
}

Write-Host ''
Write-Host '=== 发版完成 ===' -ForegroundColor Cyan
Write-Host "版本：$newVersion"
Write-Host "APK：$dstApk"
Write-Host "变更：$Changelog"
