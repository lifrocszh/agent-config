# Native Windows counterpart of setup-links.sh. No admin rights or Developer Mode needed.
# Folders become junctions; single files are copied (rerun after `git pull` if CLAUDE.md changed).
# usage: powershell -ExecutionPolicy Bypass -File setup-links.ps1 [-Check]
param([switch]$Check)
$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$home_ = $env:USERPROFILE
$backup = Join-Path $home_ (".agent-config-backup-" + (Get-Date -Format 'yyyy-MM-dd-HHmmss'))
$bad = 0

function Backup-Target($path, $rel) {
  $dest = Join-Path $backup $rel
  New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
  Move-Item -LiteralPath $path -Destination $dest -Force
  Write-Output "Backed up: $path"
}

function Link-Dir($source, $target, $rel) {
  $item = Get-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue
  $ok = $item -and $item.LinkType -eq 'Junction' -and ((Resolve-Path -LiteralPath $source).Path -eq (@($item.Target)[0]))
  if ($ok -and (Test-Path -LiteralPath $target)) { Write-Output "OK (junction): $target"; return }
  if ($Check) { Write-Output "MISSING or wrong: $target"; $script:bad++; return }
  New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
  if ($item) { Backup-Target $target $rel }
  New-Item -ItemType Junction -Path $target -Target $source | Out-Null
  Write-Output "Linked: $target -> $source"
}

function Copy-File($source, $target, $rel) {
  $item = Get-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue
  if ($item -and -not $item.LinkType -and (Get-FileHash $source).Hash -eq (Get-FileHash $target).Hash) { Write-Output "OK (copy): $target"; return }
  if ($Check) { Write-Output "MISSING or differs: $target"; $script:bad++; return }
  New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
  if ($item) { Backup-Target $target $rel }
  Copy-Item -LiteralPath $source -Destination $target
  Write-Output "Copied: $target"
}

Copy-File "$repo\CLAUDE.md" "$home_\.claude\CLAUDE.md" ".claude\CLAUDE.md"
Copy-File "$repo\CLAUDE.md" "$home_\.codex\AGENTS.md" ".codex\AGENTS.md"
Link-Dir  "$repo\home\.claude\skills" "$home_\.claude\skills" ".claude\skills"
Link-Dir  "$repo\home\.claude\skills" "$home_\.agents\skills" ".agents\skills"
if ($Check) { if ($bad) { Write-Output "$bad link(s) need fixing: run without -Check."; exit 1 } else { Write-Output "All links fine." } }
