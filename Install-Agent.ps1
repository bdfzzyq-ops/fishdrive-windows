# Windows PowerShell 5.1
param([int]$TimeoutSeconds = 1800)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Test-FishService {
    try {
        $request = [Net.WebRequest]::Create('http://127.0.0.1:17880/health')
        $request.Proxy = $null
        $request.Timeout = 2000
        $response = $request.GetResponse()
        try {
            $reader = New-Object IO.StreamReader($response.GetResponseStream())
            return (($reader.ReadToEnd() | ConvertFrom-Json).status -eq 'healthy')
        } finally { $response.Close() }
    } catch { return $false }
}
if (Test-FishService) {
    Write-Host '17880 已有健康服务，未重复启动。请确认控制台属于此目录。'
    exit 0
}
if (!(Test-Path -LiteralPath '.\static\index.html')) { throw '缺少管理页面，请完整下载仓库。' }
# 保留交互窗口，供用户查看初始密码、切换模式和退出。
$process = Start-Process -FilePath $env:ComSpec -ArgumentList '/d /c Start.cmd' -WorkingDirectory $PSScriptRoot -PassThru
$until = (Get-Date).AddSeconds($TimeoutSeconds)
while ((Get-Date) -lt $until) {
    if ($process.HasExited) { throw '启动窗口已退出，请检查安装错误。' }
    if (Test-FishService) {
        Write-Host '后台就绪 http://127.0.0.1:17880 。在控制台按 6 查看初始密码，登录后扫码添加闲鱼账号。'
        exit 0
    }
    Start-Sleep -Seconds 3
}
throw '等待超时，安装窗口仍保留。请查看安装进度，避免重复启动。'
