#Requires -Version 7.2
# Download only the files pinned in releases.json. Never run downloaded code.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$records = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $PSScriptRoot '../releases.json') | ConvertFrom-Json -AsHashtable
$stable = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $PSScriptRoot '../stable.json') | ConvertFrom-Json -AsHashtable
if ($stable.channel -cne 'Stable') { throw "Invalid channel" }
$work = Join-Path ([IO.Path]::GetTempPath()) ('horizon-' + [guid]::NewGuid().ToString('N'))
$instance = Join-Path $work 'Тест Horizon'
$mods = Join-Path $instance 'horizon-native-mods'

function Read-PackageText($archive, [string]$name) {
    $entry = $archive.GetEntry($name)
    if (!$entry -or $entry.Length -gt 4194304) { throw "Invalid entry $name" }
    $reader = [IO.StreamReader]::new($entry.Open(), [Text.UTF8Encoding]::new($false, $true))
    try { return $reader.ReadToEnd() } finally { $reader.Dispose() }
}

try {
    [IO.Directory]::CreateDirectory($mods) | Out-Null
    $ids = @()
    foreach ($record in $records) {
        $repo = $record.repo
        $tag = $record.tag
        $zip = @($record.files.Keys | Where-Object { $_ -clike '*.zip' })
        $mod = @($record.files.Keys | Where-Object { $_ -clike '*.hmod' })
        if ($zip.Count -ne 1 -or $mod.Count -ne 1) { throw "Expected one ZIP and one .hmod in $repo" }
        $zip = $zip[0]
        $mod = $mod[0]
        if ($repo -cnotmatch '^[a-z0-9-]+-horizon$' -or $tag -cnotmatch '^v\d+\.\d+\.\d+$' -or
            $zip -cnotmatch '^[a-zA-Z0-9.-]+\.zip$' -or $mod -cnotmatch '^[a-z_0-9]+\.hmod$') {
            throw 'Unexpected release file name'
        }
        $download = Join-Path $work $zip
        Invoke-WebRequest -Uri "https://github.com/HorizonModLab/$repo/releases/download/$tag/$zip" -OutFile $download -MaximumRetryCount 2
        if ((Get-FileHash $download).Hash -ne $record.files[$zip]) { throw "Invalid SHA-256 for $zip" }
        $unpacked = Join-Path $work $repo
        Expand-Archive -LiteralPath $download -DestinationPath $unpacked
        $installed = Join-Path $mods $mod
        if (Test-Path -LiteralPath $installed) { throw "Collision in instance for $mod" }
        Copy-Item -LiteralPath (Join-Path $unpacked $mod) -Destination $installed
        if ((Get-FileHash $installed).Hash -ne $record.files[$mod]) { throw "Invalid SHA-256 for $mod" }
        $archive = [IO.Compression.ZipFile]::OpenRead($installed)
        try {
            $manifest = Read-PackageText $archive 'horizon-mod.toml'
            $id = [regex]::Match($manifest, '(?m)^id\s*=\s*"([^"]+)"').Groups[1].Value
            $version = [regex]::Match($manifest, '(?m)^version\s*=\s*"([^"]+)"').Groups[1].Value
            $pin = [regex]::Match($manifest, '(?m)^horizon\s*=\s*"([0-9a-f]{40})"').Groups[1].Value
            $uses = (Read-PackageText $archive 'uses.json') | ConvertFrom-Json -AsHashtable
            if ("$id.hmod" -cne $mod -or "v$version" -cne $tag -or $ids -contains $id) { throw "Wrong identity for $mod" }
            if (!$pin -or $pin -cne $stable.native.horizon -or $uses.made_for -cne $pin -or !$archive.GetEntry('src/lib.rs')) { throw "Invalid native payload $mod" }
            $ids += $id
            Write-Output "Verified $id $version in a clean Windows instance folder"
        } finally { $archive.Dispose() }
    }
    if ($ids.Count -ne $records.Count -or !$ids.Count) { throw 'Incomplete installation' }
    Write-Output "All $($ids.Count) packages coexist. The game was not started."
} finally {
    if (Test-Path -LiteralPath $work) { Remove-Item -Recurse -Force -LiteralPath $work }
}
