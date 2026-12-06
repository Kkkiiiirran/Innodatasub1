# Zip task2/piping_flow for Kaggle upload, even while an eval is still appending to results/*.jsonl.
# Compress-Archive opens files with exclusive access, so it fails on a file being written.
# This copies every file with shared read/write access into a snapshot folder first, then zips the snapshot.
param(
    [string]$Source = (Join-Path $PSScriptRoot "..\piping_flow"),
    [string]$Destination = (Join-Path $PSScriptRoot "..\piping_flow_kaggle.zip")
)
$ErrorActionPreference = "Stop"

$src = (Resolve-Path $Source).Path
$snap = Join-Path $env:TEMP ("piping_flow_snapshot_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $snap | Out-Null

Get-ChildItem -Path $src -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($src.Length).TrimStart('\')
    $dest = Join-Path $snap $rel
    New-Item -ItemType Directory -Path (Split-Path $dest) -Force | Out-Null
    # Open with FileShare.ReadWrite so a file another process is still writing can be read.
    $in = [System.IO.File]::Open($_.FullName, 'Open', 'Read', 'ReadWrite')
    try {
        $out = [System.IO.File]::Create($dest)
        try { $in.CopyTo($out) } finally { $out.Close() }
    } finally { $in.Close() }
}

if (Test-Path $Destination) { Remove-Item $Destination -Force }
Compress-Archive -Path (Join-Path $snap "*") -DestinationPath $Destination -Force

Remove-Item $snap -Recurse -Force
