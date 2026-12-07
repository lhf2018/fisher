<#
.SYNOPSIS
    ActiveTrace Lite 一键启动。

.DESCRIPTION
    自动寻找可用的 Python 3.9+ 64 位解释器，检查 PySide6 / psutil 依赖，
    然后在后台启动桌面端（无控制台窗口），日志写入
    %LOCALAPPDATA%\ActiveTraceLite\startup.log。

    可选环境变量：
      ACTIVETRACE_PYTHON  指定 python.exe 的完整路径

    参数：
      -Console   在当前窗口前台运行，便于查看日志
      -NoInstall 依赖缺失时不自动安装
#>
[CmdletBinding()]
param(
    [switch]$Console,
    [switch]$NoInstall
)

$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

$logDir = Join-Path $env:LOCALAPPDATA 'ActiveTraceLite'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$launchLog = Join-Path $logDir 'startup.log'
$outLog = Join-Path $logDir 'app.log'
$errLog = Join-Path $logDir 'app.err.log'

function Write-Step {
    param([string]$Message)
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Get-PythonInfo {
    param([string]$Exe)
    if ([string]::IsNullOrWhiteSpace($Exe) -or -not (Test-Path -LiteralPath $Exe)) {
        return $null
    }
    try {
        $raw = & $Exe -c "import sys,struct;print('%d.%d.%d|%d' % (sys.version_info[0], sys.version_info[1], sys.version_info[2], struct.calcsize('P')*8))" 2>$null
    } catch {
        return $null
    }
    if ($LASTEXITCODE -ne 0 -or -not $raw) { return $null }
    $line = ($raw | Select-Object -Last 1).ToString().Trim()
    $parts = $line.Split('|')
    if ($parts.Count -ne 2) { return $null }
    try {
        return [pscustomobject]@{
            Path    = (Resolve-Path -LiteralPath $Exe).Path
            Version = [version]$parts[0]
            Bits    = [int]$parts[1]
        }
    } catch {
        return $null
    }
}

function Test-Dependencies {
    param([string]$Exe)
    try {
        & $Exe -c "import PySide6, psutil" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Test-AppRunning {
    $existing = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and $_.CommandLine -like '*main.py*' }
    return [bool]$existing
}

$candidates = New-Object System.Collections.Generic.List[string]
$seen = New-Object System.Collections.Generic.HashSet[string]

function Add-Candidate {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return }
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $resolved = (Resolve-Path -LiteralPath $Path).Path
    # 跳过 Microsoft Store 的 python.exe 占位符，运行它会拉起商店而不是解释器
    if ($resolved -like '*WindowsApps*') { return }
    if ($seen.Add($resolved)) {
        $candidates.Add($resolved)
    }
}

# 1. 显式指定的解释器
if ($env:ACTIVETRACE_PYTHON) { Add-Candidate $env:ACTIVETRACE_PYTHON }

# 2. 项目内虚拟环境
foreach ($relative in @('.venv\Scripts\python.exe', 'venv\Scripts\python.exe', 'env\Scripts\python.exe')) {
    Add-Candidate (Join-Path $projectRoot $relative)
}

# 3. Windows py 启动器
$pyLauncher = Get-Command py -ErrorAction SilentlyContinue
if ($pyLauncher) {
    foreach ($tag in @('-3.13', '-3.12', '-3.11', '-3.10', '-3.9')) {
        try {
            $resolved = & py $tag -c "import sys;print(sys.executable)" 2>$null
        } catch {
            continue
        }
        if ($LASTEXITCODE -eq 0 -and $resolved) {
            Add-Candidate (($resolved | Select-Object -Last 1).ToString().Trim())
        }
    }
}

# 4. PATH 中的 python
foreach ($name in @('python', 'python3')) {
    $command = Get-Command $name -ErrorAction SilentlyContinue
    if ($command) { Add-Candidate $command.Source }
}

# 5. 常见安装位置
$patterns = @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python31*\python.exe'),
    (Join-Path $env:ProgramFiles 'Python3*\python.exe'),
    'C:\Python3*\python.exe',
    (Join-Path $env:USERPROFILE 'anaconda3\python.exe'),
    (Join-Path $env:USERPROFILE 'miniconda3\python.exe'),
    'C:\ProgramData\anaconda3\python.exe',
    'C:\ProgramData\miniconda3\python.exe'
)
foreach ($pattern in $patterns) {
    Get-ChildItem -Path $pattern -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending |
        ForEach-Object { Add-Candidate $_.FullName }
}

if ($candidates.Count -eq 0) {
    Write-Host ''
    Write-Host '未找到 Python。请安装 Python 3.9+（64 位），或设置环境变量 ACTIVETRACE_PYTHON 指向 python.exe。' -ForegroundColor Red
    exit 1
}

$valid = @()
foreach ($candidate in $candidates) {
    $info = Get-PythonInfo $candidate
    if (-not $info) { continue }
    if ($info.Bits -ne 64) { continue }
    if ($info.Version -lt [version]'3.9') { continue }
    $valid += $info
}

if ($valid.Count -eq 0) {
    Write-Host ''
    Write-Host '没有找到可用的 64 位 Python 3.9+ 解释器。' -ForegroundColor Red
    Write-Host '已检查：'
    $candidates | ForEach-Object { Write-Host "  - $_" }
    Write-Host '可安装 64 位 Python 3.10+ 后重试，或设置 ACTIVETRACE_PYTHON。'
    exit 1
}

$selected = $valid | Where-Object { Test-Dependencies $_.Path } | Select-Object -First 1

if (-not $selected) {
    $selected = $valid | Select-Object -First 1
    if ($NoInstall) {
        Write-Host ''
        Write-Host "Python $($selected.Version) 缺少依赖，且已指定 -NoInstall。" -ForegroundColor Red
        Write-Host '请先执行：'
        Write-Host ('  "' + $selected.Path + '" -m pip install -r requirements.txt')
        exit 1
    }
    Write-Step "首次运行：使用 Python $($selected.Version) 安装依赖（PySide6 / psutil）"
    & $selected.Path -m pip install -r (Join-Path $projectRoot 'requirements.txt')
    if ($LASTEXITCODE -ne 0 -or -not (Test-Dependencies $selected.Path)) {
        Write-Host ''
        Write-Host '依赖安装失败，请检查网络或手动执行：' -ForegroundColor Red
        Write-Host ('  "' + $selected.Path + '" -m pip install -r requirements.txt')
        exit 1
    }
}

if (Test-AppRunning) {
    Write-Host 'ActiveTrace Lite 已经在运行，无需重复启动。' -ForegroundColor Green
    exit 0
}

$python = $selected.Path
$windowed = Join-Path (Split-Path -Parent $python) 'pythonw.exe'

if ($Console -or -not (Test-Path -LiteralPath $windowed)) {
    Write-Step "启动 ActiveTrace Lite（Python $($selected.Version)，前台模式）"
    & $python (Join-Path $projectRoot 'main.py')
    exit $LASTEXITCODE
}

Write-Step "启动 ActiveTrace Lite（Python $($selected.Version)）"
$startArgs = @{
    FilePath               = $windowed
    ArgumentList           = @((Join-Path $projectRoot 'main.py'))
    WorkingDirectory       = $projectRoot
    WindowStyle            = 'Hidden'
    RedirectStandardOutput = $outLog
    RedirectStandardError  = $errLog
    PassThru               = $true
}
$process = Start-Process @startArgs

Start-Sleep -Milliseconds 1500
$alive = Get-Process -Id $process.Id -ErrorAction SilentlyContinue
if (-not $alive) {
    Write-Host ''
    Write-Host '启动失败，错误日志：' -ForegroundColor Red
    if (Test-Path -LiteralPath $errLog) {
        Get-Content -LiteralPath $errLog -Tail 20 | ForEach-Object { Write-Host "  $_" }
    }
    Add-Content -LiteralPath $launchLog -Value ("[{0}] 启动失败 python={1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $python)
    exit 1
}

$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Add-Content -LiteralPath $launchLog -Value ("[{0}] started pid={1} python={2}" -f $stamp, $process.Id, $python)
Write-Host "已启动（PID $($process.Id)），程序会驻留在系统托盘。" -ForegroundColor Green
Write-Host "启动记录：$launchLog"
exit 0
