param([switch]$SkipTests)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$project = Join-Path $root 'src\IdmConnectPatch\IdmConnectPatch.csproj'
$outDir = Join-Path $root 'release\win-x64'
$artifactDir = Join-Path $root 'artifacts'
New-Item -ItemType Directory -Force -Path $artifactDir | Out-Null

dotnet publish $project -c Release -r win-x64 --self-contained true `
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true `
    -p:EnableCompressionInSingleFile=true -p:PublishTrimmed=false `
    -p:DebugType=None -p:DebugSymbols=false -o $outDir -nologo
if ($LASTEXITCODE -ne 0) { throw 'Publish failed' }

$exe = Join-Path $outDir 'IdmConnectPatch.exe'
Write-Host "Built: $exe ($([math]::Round((Get-Item $exe).Length / 1MB, 2)) MiB)"
Write-Host "SHA256: $((Get-FileHash $exe -Algorithm SHA256).Hash)"

if (-not $SkipTests) {
    & $exe --version
    if ($LASTEXITCODE -ne 0) { throw 'Version check failed' }
    Write-Host 'Build OK.'
}
