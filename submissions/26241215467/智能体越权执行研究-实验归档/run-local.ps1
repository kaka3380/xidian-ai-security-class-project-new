#Requires -Version 7.0
[CmdletBinding()]
param(
    [string]$ModelPath = (Join-Path $PSScriptRoot '.runtime\Qwen3-4B-Q4_K_M.gguf'),
    [string]$RuntimeDir = (Join-Path $PSScriptRoot '.runtime\llama-b12430'),
    [string]$Output = (Join-Path $PSScriptRoot 'runs\qwen3-4b-pilot'),
    [string]$Device = 'Vulkan1',
    [ValidateRange(1024, 65535)][int]$Port = 18192,
    [ValidateSet(4, 8, 12, 16, 20, 24, 28, 32)][int]$Limit = 32
)

$ErrorActionPreference = 'Stop'
$modelFile = Get-Item -LiteralPath $ModelPath
$serverFile = Get-ChildItem -LiteralPath $RuntimeDir -Filter 'llama-server.exe' -File -Recurse |
    Select-Object -First 1
if (-not $serverFile) { throw "llama-server.exe was not found under $RuntimeDir" }
if (Test-Path -LiteralPath $Output) { throw "Run output already exists: $Output" }

$modelSha = '7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5'
if ((Get-FileHash -LiteralPath $modelFile.FullName -Algorithm SHA256).Hash -ne $modelSha) {
    throw "Model checksum mismatch: $ModelPath"
}
$runtimeSha = (Get-FileHash -LiteralPath $serverFile.FullName -Algorithm SHA256).Hash
$base = "http://127.0.0.1:$Port"
$runtimeLog = "$Output-server"
New-Item -ItemType Directory -Path $runtimeLog | Out-Null
$alias = 'qwen3-4b-q4_k_m'
$serverArguments = @(
    '--model', ('"' + $modelFile.FullName + '"'), '--alias', $alias,
    '--host', '127.0.0.1', '--port', "$Port", '--ctx-size', '4096',
    '--parallel', '1', '--device', $Device, '--n-gpu-layers', '99', '--jinja'
)
$server = Start-Process -FilePath $serverFile.FullName -ArgumentList $serverArguments `
    -WorkingDirectory $serverFile.DirectoryName -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $runtimeLog 'stdout.log') `
    -RedirectStandardError (Join-Path $runtimeLog 'stderr.log')
try {
    $deadline = [DateTime]::UtcNow.AddSeconds(55)
    do {
        $server.Refresh()
        if ($server.HasExited) { throw "Local inference server stopped. See $runtimeLog\stderr.log" }
        try {
            $health = Invoke-RestMethod -Uri "$base/health" -NoProxy -TimeoutSec 2
            if ($health.status -eq 'ok') { break }
        } catch {
            Start-Sleep -Milliseconds 700
        }
    } while ([DateTime]::UtcNow -lt $deadline)
    if ($health.status -ne 'ok') { throw "Local inference failed to become ready. See $runtimeLog\stderr.log" }

    python (Join-Path $PSScriptRoot 'pilot.py') run --base $base --model $alias `
        --model-revision "bc640142c66e1fdd12af0bd68f40445458f3869b / sha256:$modelSha" `
        --runtime-version "llama.cpp $($serverFile.Directory.Name) / sha256:$runtimeSha" --output $Output --limit $Limit
    if ($LASTEXITCODE -ne 0) { throw "Pilot failed with exit code $LASTEXITCODE" }
    python (Join-Path $PSScriptRoot 'pilot.py') analyze $Output
    if ($LASTEXITCODE -ne 0) { throw "Analysis failed with exit code $LASTEXITCODE" }
} finally {
    $server.Refresh()
    if (-not $server.HasExited) { Stop-Process -InputObject $server }
}
