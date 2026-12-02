# encode — AGENTS.md

> Canonical reference for humans and LLM agents working in this repo.

## Project Overview

PowerShell 7+ scripts for batch encoding ripped MKV media with HandBrake CLI (`handbrakecli`) into Plex-compatible MP4 files. No build system, no tests, no linter — scripts are invoked directly.

## Repo Layout

| File | Purpose |
|---|---|
| `encode-movies.ps1` | Movie batch encoder — extras detection, multi-part grouping, local scratch encode, background SMB copy, source archival, x265 fallback |
| `encode-tv.ps1` | TV episode encoder — `Season NN/` auto-detect, sequential `SxxExx` numbering |
| `plexDVD2025.json` | HandBrake preset (H.265 `vce_h265`, 1080p, AAC). **Bad preset silently ruins every encode** — see Preset Gotchas |
| `IMPROVEMENTS.md` | Prioritized backlog with effort/severity/acceptance criteria. Read before starting work |
| `logs/` | Timestamped log output (`logs/encode-movies-*.log`, `logs/encode-tv-*.log`) |

## Parameters (`encode-movies.ps1`)

| Param | Default | Description |
|---|---|---|
| `-SourceDir` | _(required)_ | Source folder with MKV files |
| `-PresetJson` | _(required)_ | HandBrake preset JSON file |
| `-OutputDir` | `C:\temp\encode` | Local scratch directory for encoding |
| `-FinalDest` | `X:\Movies` | Final network destination (copied after encode) |
| `-ArchiveDir` | `N:\temp` | Source MKVs moved here after successful encode + copy |
| `-HandBrakePath` | `handbrakecli` | HandBrake CLI executable |
| `-PresetName` | `Plex` | Preset name from JSON |
| `-LogDir` | `logs` | Log output directory |
| `-DryRun` | `$true` | Preview without encoding (default ON for safety) |
| `-Encode` | off | Override dry-run and actually encode |
| `-KeepLocal` | off | Keep `OutputDir` after copy (normally auto-cleaned) |
| `-NoArchive` | off | Skip moving source MKVs to `ArchiveDir` after copy |
| `-IncludeExtras` | off | Encode extras (trailers/featurettes/etc.) — skipped by default |

## Architecture

### Movie flow (`encode-movies.ps1`)
```
SourceDir (flat or nested) → Detect-DirectoryMode → classify extras vs movies → group by movie → encode to OutputDir (C:\temp\encode) → Start-Job copy to FinalDest (X:\Movies) in background → wait → cleanup OutputDir → Move source to ArchiveDir (N:\temp)
```
- **Flat mode**: MKVs directly in `SourceDir`, grouped by filename prefix after stripping `_D01`/`_CD01`/`_PART01`/`- part 2`.
- **Nested mode**: MKVs in per-movie subdirectories, grouped by parent folder name. Generic MakeMKV names (`A1.mkv`, `B1_t00.mkv`, `title_t00.mkv`, `t01.mkv`, `123.mkv`) fall back to parent folder.
- **Subdirectory output**: created when a movie has >1 total associated files (multi-part parts + extras combined).

### TV flow (`encode-tv.ps1`)
```
SourceDir (show root with Season NN/ or single season) → sort by DirectoryName, Name → SxxExx numbering → encode to DestBase/ShowName/Season NN/
```
- Auto-detect when `-SeasonNumber` omitted (default `-1`); explicit mode with `-SeasonNumber` + `-StartingEpisode`.

## Conventions — Must Follow

- **Language**: PowerShell 7+ for `*.ps1`; Python 3.10+ for `encode-*.py` + `encode_lib/`. Never guess library availability — check neighboring files / `Get-Command` (PS1) or imports + `shutil.which` (Python). Linux HW probe + x265 fallback lives in `encode_lib/common.py` (`build_args` overrides `--encoder-preset slow` + `--pixel-aspect` — VCE preset values are rejected by libx265).
- **Logging**: use `Write-Log` helper only with `ValidateSet('INFO','ERROR','SUCCESS','WARNING')` — never other levels. Movies: CWD-relative `logs/`; TV: script-relative `$PSScriptRoot/logs/` (see IMPROVEMENTS.md #12 to unify).
- **Parameters**: always `-SourceDir` (directory), `-PresetJson` (file path), `-PresetName`, `-DryRun`/`-Encode` switches. Do not invent parameter names.
- **Dry-run by default**: `$DryRun = $true`; `-Encode` sets it to `$false`. Never change this default. Preview must be safe.
- **Regex**: use `[regex]::Escape()` for literals — `\Q...\E` is not supported in .NET/PowerShell.
- **No comments**: do not add code comments unless explicitly asked.
- **No new docs**: do not create `*.md` unless asked. Update `README.md`/`AGENTS.md` instead.

## Extras & Grouping Details

- **Extras types**: `behindthescenes`, `deleted`, `featurette`, `interview`, `scene`, `short`, `trailer`, `documentary`, `other`
- **Extras detection** (in order): suffix (`Movie-featurette.mkv` / `Movie - featurette.mkv`) → inline (`Movie - Featurette - Title.mkv`) → directory (`Movie/Trailers/...` via `$ExtraDirectoryMapping`)
- **Plex mapping**: `$ExtraTypeMapping` (e.g. `trailer` → `Trailers`, `deleted` → `Deleted Scenes`, `documentary` → `Featurettes`)
- **Generic names**: `Test-GenericName` (≤3 chars, `c2`, `t01`, `123`) and `Test-MakeMkvGenericName` (`title_t00`, `B1_t00`) — uses parent folder as movie name.
- **Rip timestamps stripped**: `_YYYYMMDD_HHMMSS` or `_YYYYMMDD` via `Get-CleanMovieName`
- **Part suffixes stripped for grouping**: `\s*-\s*(?:pt|part|cd|disc)\s*\d+$` and `[_-]?part\s*\d+$`
- **Sort key**: `Get-MoviePartSortKey` — disc number + track number (`A1_t00` / `B1_t01`) for deterministic ordering.

## Output Layout

- Single movie, no extras → `OutputDir/MovieName.mp4` → `FinalDest/MovieName.mp4`
- Movie with extras or multi-part → `OutputDir/MovieName/MovieName.mp4` (or `- part1.mp4`, `- part2.mp4`) + `OutputDir/MovieName/{PlexDir}/{DescriptiveName}.mp4`
- Extras → `OutputDir/MovieName/{PlexDir}/{DescriptiveName}.mp4` (e.g. `Trailers/`, `Featurettes/`, `Interviews/`)
- TV → `DestBase/ShowName/Season NN/ShowName - SxxExx.mp4`

## Preset Gotchas (`plexDVD2025.json`)

- `VideoEncoder: vce_h265` (AMD AMF, not NVENC). Fallback is `x265` software on NVENC crash exit `-1073741676`.
- `SubtitleBurnBehavior: none` + `SubtitleLanguageList: [eng]` — soft subs only, not burned (fixed #23).
- `AudioLanguageList: []` — all languages kept (fixed #24).
- Any preset change affects every encode — test with `ffprobe` after changing.

## Performance & Safety Notes

- **Background copy**: `Start-Job` per movie, `Wait-Job -Timeout 1800` (30 min); timed-out jobs are stopped and local files kept (fixed #4). Encode is to local `OutputDir` (`C:\temp\encode`) for fast writes; copy to `FinalDest` runs in background so next encode starts immediately.
- **Archival**: after successful copy to `FinalDest`, sources move to `ArchiveDir` (`N:\temp`). Independent of `-KeepLocal`; disable with `-NoArchive`. `Test-Path` guard before `Move-Item`; skips existing dest unless `-Force` (fixed #5 / #31). Nested mode: if all files in group succeeded, entire source subdirectory moves atomically (captures `.srt`/`.jpg` companions); otherwise per-file move to `ArchiveDir/MovieName/` with warning.
- **Cleanup**: only removes `OutputDir` if empty after successful copies; otherwise warns and keeps files (mitigated #6). Use `-KeepLocal` to retain local encodes.
- **PAR scan**: cached per directory via `$ParCache` — one `--scan` per parent dir (fixed #8).
- **GPU contention**: concurrent `vce_h265`/`nvenc` encodes OOM VRAM — don't parallelize without cap.
- **Long paths**: Windows MAX_PATH 260 can still be hit — deferred (#26), add check only if observed.

## Working in This Repo

### Before starting
1. Read `IMPROVEMENTS.md` — priorities, dependency map, acceptance criteria.
2. Check `git status`, `git diff`, `git log --oneline -10` before committing.
3. Reference item number in commit: `movies: add handbrakecli guard (#1)`.

### Common Commands
```powershell
# Dry run (default — safe)
.\encode-movies.ps1 -SourceDir "N:\Videos\Movies" -PresetJson ".\plexDVD2025.json"
.\encode-tv.ps1 -SourceDir "N:\Videos\TV\Scrubs" -DestBase "Y:\TV" -ShowName "Scrubs (2001)" -PresetJson .\plexDVD2025.json

# Actual encode
.\encode-movies.ps1 -SourceDir "N:\Videos\Movies" -PresetJson ".\plexDVD2025.json" -Encode
.\encode-tv.ps1 -SourceDir "N:\Videos\TV\Scrubs" -DestBase "Y:\TV" -ShowName "Scrubs (2001)" -PresetJson .\plexDVD2025.json -Encode

# Explicit season
.\encode-tv.ps1 -SourceDir "C:\videos\season1" -DestBase "Y:\TV" -ShowName "Andor" -SeasonNumber 1 -PresetJson .\plexDVD2025.json -Encode

# Custom paths
.\encode-movies.ps1 -SourceDir "N:\Videos" -PresetJson "Z:\HandbrakeStuff\plexDVD2025.json" -PresetName Plex -Encode -KeepLocal -NoArchive
```

### Verification (no test harness — dry-run table is the spec)
```powershell
# Syntax check — Parser.ParseInput (PSParser.Tokenize is deprecated)
$errors = $null; $null = [System.Management.Automation.Language.Parser]::ParseInput((Get-Content -Raw '.\encode-movies.ps1'), [ref]$null, [ref]$errors); if ($errors) { $errors; exit 1 }
$errors = $null; $null = [System.Management.Automation.Language.Parser]::ParseInput((Get-Content -Raw '.\encode-tv.ps1'), [ref]$null, [ref]$errors); if ($errors) { $errors; exit 1 }

# Dry-run on isolated temp dir (don't use C:\temp\encode — it's the default OutputDir)
$tmp = Join-Path $env:TEMP "encode-test-$(Get-Random)"; New-Item -ItemType Directory -Path $tmp -Force | Out-Null; New-Item -ItemType File -Path (Join-Path $tmp "test.mkv") -Force | Out-Null
.\encode-movies.ps1 -SourceDir $tmp -PresetJson .\plexDVD2025.json
Remove-Item $tmp -Recurse -Force
Get-ChildItem .\logs | Sort-Object LastWriteTime -Descending | Select-Object -First 1
```
- Include before/after dry-run table capture in commit message for any table-altering change.
- Never commit secrets. Never `force-push` or `commit --amend` without asking.

## What Not To Do

- Do not use log levels outside `INFO/ERROR/SUCCESS/WARNING`.
- Do not use `\Q...\E` in regex.
- Do not add `-Parallelism` without designing timeout (#16) together.
- Do not put cleanup sidecar inside `$OutputDir`.
- Do not change `$DryRun` default or preset without documenting tradeoff in `README.md`.
