# Windows PowerShell 5.1 and PowerShell 7
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$nodeVersion = 'v24.24.0'
$nodeHash = '97cde0e6f2bfc44422cdb37ea507ca06f257b8bd70852ee532d44684e46561fc'
$pythonHash = '67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb'

function Test-FishHash([string]$Path, [string]$Expected) {
    return ((Test-Path -LiteralPath $Path -PathType Leaf) -and
        (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash -eq $Expected)
}

function Get-FishPackage([string]$Uri, [string]$Output, [string]$Expected) {
    if (Test-FishHash $Output $Expected) { return }
    Write-Host "正在下载 $Uri"
    $part = "$Output.$PID.part"
    try {
        for ($i=1; $i -le 3; $i++) {
            try {
                Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $part -TimeoutSec 300
                if (-not (Test-FishHash $part $Expected)) { throw "SHA-256 校验失败，已阻止安装。" }
                Move-Item -LiteralPath $part -Destination $Output -Force
                return
            } catch {
                if ($i -eq 3) { throw }
                Start-Sleep -Seconds 2
            }
        }
    } finally {
        if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part -Force }
    }
}

function Test-FishPython([string]$Exe) {
    if (!$Exe -or $Exe -match '\\WindowsApps\\python(3)?\.exe$' -or !(Test-Path -LiteralPath $Exe)) { return $false }
    try {
        & $Exe -I -c 'import sys,struct,venv,ensurepip;sys.exit(0 if sys.version_info[:2] in [(3,11),(3,12)] and struct.calcsize(chr(80))==8 else 1)' 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Find-FishPython {
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    foreach ($v in '3.12','3.11') {
        $tag = $v.Replace('.','')
        $paths = @("$env:LOCALAPPDATA\Programs\Python\Python$tag\python.exe", "$env:ProgramFiles\Python$tag\python.exe")
        foreach ($hive in 'HKCU','HKLM') {
            $key = Get-Item -LiteralPath ("${hive}:\Software\Python\PythonCore\$v\InstallPath") -ErrorAction SilentlyContinue
            if ($key -and $key.GetValue('')) { $paths += Join-Path $key.GetValue('') 'python.exe' }
        }
        foreach ($candidate in $paths) { if (Test-FishPython $candidate) { return $candidate } }
        if ($launcher) {
            try {
                $exe = & $launcher.Source "-$v" -I -c 'import sys;print(sys.executable)' 2>$null
                if (Test-FishPython $exe) { return $exe }
            } catch {}
        }
    }
    foreach ($cmd in Get-Command python.exe -All -CommandType Application -ErrorAction SilentlyContinue) {
        if (Test-FishPython $cmd.Source) { return $cmd.Source }
    }
}

function Install-FishPython([string]$Cache) {
    $file = Join-Path $Cache 'python-3.12.10-amd64.exe'
    Get-FishPackage 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' $file $pythonHash
    $sig = Get-AuthenticodeSignature -LiteralPath $file
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
        throw 'Python 安装包签名无法验证。请检查电脑时间和网络连接。'
    }
    Write-Host '正在为当前用户安装 Python 3.12，可能需要几分钟。'
    $argsList = '/quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_pip=1 Include_test=0 AssociateFiles=0 Shortcuts=0'
    $installer = Start-Process -FilePath $file -ArgumentList $argsList -PassThru -Wait
    if ($installer.ExitCode -notin 0,3010) { throw "Python 安装失败，退出码 $($installer.ExitCode)。" }
    $found = Find-FishPython
    if (!$found) { throw '未找到已安装的 64 位 Python 3.12。请重新启动 Windows 后重试。' }
    return $found
}

function Test-FishNode([string]$Exe) {
    if (!$Exe -or !(Test-Path -LiteralPath $Exe)) { return $false }
    try {
        & $Exe -e 'process.exit(process.release.lts && parseInt(process.versions.node)>=22 ? 0 : 1)' 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Get-FishNode([string]$Cache) {
    $name = "node-$nodeVersion-win-x64"
    $target = Join-Path $Cache $name
    $exe = Join-Path $target 'node.exe'
    if (Test-FishNode $exe) { return $exe }
    foreach ($cmd in Get-Command node.exe -All -CommandType Application -ErrorAction SilentlyContinue) {
        if (Test-FishNode $cmd.Source) { return $cmd.Source }
    }
    $zip = Join-Path $Cache "$name.zip"
    Get-FishPackage "https://nodejs.org/dist/$nodeVersion/$name.zip" $zip $nodeHash
    Write-Host '正在配置助手专用的 Node.js 24 LTS。'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Directory]::CreateDirectory($target) | Out-Null
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        foreach ($leaf in 'LICENSE','node.exe') {
            $entry = $archive.GetEntry("$name/$leaf")
            if (!$entry) { throw "Node.js 压缩包缺少 $leaf" }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path $target $leaf), $true)
        }
    } finally { $archive.Dispose() }
    if (!(Test-FishNode $exe)) { throw 'Node.js 解压或启动失败。' }
    return $exe
}

function Start-FishDrive {
    if ('ARM64' -in @($env:PROCESSOR_ARCHITECTURE, $env:PROCESSOR_ARCHITEW6432)) {
        throw '检测到 Windows ARM64，当前安装包仅验证 x64，请使用 Intel 或 AMD x64 电脑。'
    }
    if (![Environment]::Is64BitOperatingSystem) { throw '需要 64 位 Windows 10 或 11。' }
    Set-Location -LiteralPath $PSScriptRoot
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $cache = Join-Path $env:LOCALAPPDATA 'FishDrive\runtime'
    [IO.Directory]::CreateDirectory($cache) | Out-Null
    $node = Get-FishNode $cache
    $env:Path = (Split-Path -Parent $node) + ';' + $env:Path
    $py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    $marker = Join-Path $PSScriptRoot '.venv\fish-ready-v2'
    if (!(Test-FishPython $py)) {
        $base = Find-FishPython
        if (!$base) { $base = Install-FishPython $cache }
        if (Test-Path -LiteralPath $marker) { Remove-Item -LiteralPath $marker }
        & $base -m venv .venv
        if ($LASTEXITCODE -ne 0 -or !(Test-FishPython $py)) { throw '无法创建 Python 环境，请检查目录写入权限。' }
    }
    & $node --version
    & $py --version
    $hash = (Get-FileHash -LiteralPath 'requirements.txt' -Algorithm SHA256).Hash
    if (!(Test-Path -LiteralPath $marker) -or ([string](Get-Content -LiteralPath $marker -Raw)).Trim() -ne $hash) {
        Write-Host '正在准备 Python 依赖和 Chromium。下载中断时可重新双击 Start.cmd。'
        & $py -m pip install --disable-pip-version-check --timeout 90 -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Python 依赖安装失败。' }
        & $py -m playwright install chromium
        if ($LASTEXITCODE -ne 0) { throw 'Chromium 安装失败。' }
        Set-Content -LiteralPath $marker -Value $hash -Encoding ASCII
    }
    & $py -X utf8 windows_local.py
    if ($LASTEXITCODE -ne 0) { throw '助手启动失败。请检查 data\server.log。' }
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Start-FishDrive } catch { Write-Host $_.Exception.Message -ForegroundColor Red; exit 1 }
}
