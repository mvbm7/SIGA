param(
    [string]$EnvFile = ".env.production",
    [string]$OutputDirectory = "backups"
)
$ErrorActionPreference = "Stop"

function Invoke-Compose {
    & docker compose --env-file $EnvFile @args
    if ($LASTEXITCODE -ne 0) { throw "Falha no Docker Compose (código $LASTEXITCODE)." }
}

Push-Location (Join-Path $PSScriptRoot "..")
$temporary = $null
$archive = $null
$complete = $false
try {
    $directory = New-Item -ItemType Directory -Force -Path $OutputDirectory
    $name = "siga-$(Get-Date -Format yyyyMMdd-HHmmss)-$([guid]::NewGuid().ToString('N')).dump"
    $archive = Join-Path $directory.FullName $name
    $temporary = (Invoke-Compose exec -T db mktemp /tmp/siga-backup.XXXXXX).Trim()
    $dump = 'export PGPASSWORD="$SIGA_DB_PASSWORD"; pg_dump -h 127.0.0.1 -U siga_app -d siga_producao -Fc --no-owner --no-privileges -f "$1"; pg_restore --list "$1" >/dev/null'
    # Base64 evita que o PowerShell 5.1 reinterprete as aspas do comando Linux.
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($dump))
    Invoke-Compose exec -T db bash -ec 'printf %s $1 | base64 -d | bash -se -- $2' bash $encoded $temporary
    Invoke-Compose cp "db:${temporary}" $archive
    $hash = (Get-FileHash -Algorithm SHA256 $archive).Hash.ToLowerInvariant()
    "$hash  $name" | Set-Content -Encoding Ascii "${archive}.sha256"
    $complete = $true
    Write-Output "Backup e checksum gravados em $archive"
} finally {
    if ($temporary) {
        try { Invoke-Compose exec -T db rm -f -- $temporary } catch { Write-Warning "Arquivo temporário mantido no contêiner." }
    }
    if ($archive -and !$complete -and (Test-Path $archive)) { Remove-Item -LiteralPath $archive }
    Pop-Location
}
