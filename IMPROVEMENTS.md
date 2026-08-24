# Future Improvements

Trimmed backlog — shipped items are ticked, deferred items have a one-line
rationale. Don't re-expand without a compelling data-loss / silent-failure case.

**Effort**: XS (<10m) S (<1h) M (1-2h) L (half day) XL (full day+)
**Severity**: `data-loss` `silent-failure` `robustness` `cosmetic`

## Shipped

- [x] **#1 TV handbrake guard** — `Get-Command $HandBrakePath` check.
- [x] **#4 Background copy timeout** — `Wait-Job -Timeout 1800`, `Stop-Job` + keep locals.
- [x] **#5 Archive clobber guard (movies)** — `Test-Path` + `-Force` to overwrite.
- [x] **#6 Cleanup: don't nuke OutputDir** — only remove if empty, warn otherwise. Full sidecar tracking deferred — not worth complexity until observed.
- [x] **#8 PAR cache** — `$ParCache` per parent dir.
- [x] **#23 Subtitle burn** — `SubtitleBurnBehavior: none` in `plexDVD2025.json`.
- [x] **#24 Audio language** — `AudioLanguageList: []` (keep all).
- [x] **#27 Preset validation** — parse JSON at startup, fail fast on typo.
- [x] **#28 TV x265 fallback** — retry with `-e x265` on crash.
- [x] **#29 TV dedupe** — `Group-Object Name` keeps first, warns on dupe.
- [x] **#31 TV overwrite guard** — `Test-Path $OutputPath` + `-Force`.
- [x] **#32 UTF-8 logs** — `Add-Content -Encoding utf8`.
- [x] **#35 Resume (movies)** — skip existing `.mp4` unless `-Force`.
- [x] **#36 Quiet DEBUG** — removed noisy `[DEBUG]` lines (dry-run table is the spec).
- [x] **#25 Partial cleanup on failure** — both crash and generic non-zero paths now remove `.mp4`.
- [x] **#38 TV anamorphic PAR** — ported `Get-SourcePixelAspectRatio` + `$ParCache` from movies; `--pixel-aspect` applied to first attempt and x265 fallback. Fixes squished/stretched anamorphic DVD TV rips.

## Open — do only if observed

- [ ] **#3 HandBrake fallback: broaden crash detection** — XS/S | silent-failure
  - Files: `encode-movies.ps1` `encode-tv.ps1`
  - Current trigger is exit `-1073741676` only. Hardware-encoder failures also surface as `1`/`-1` with stderr like `amf`/`vce`/`h265`/`nvenc`/`CUDA`.
  - Fix: split stdout/stderr (`2> $tmpErr` or `Start-Process -RedirectStandardError`) and treat as failed if `$LASTEXITCODE -ne 0` and stderr matches `(?i)(amf|vce|nvenc|nvdec|vaapi|CUDA|h265|timeout|encoder not found)`, then retry with `-e x265`.
  - Acceptance: known-bad source triggers x265 fallback; existing `-1073741676` still works.

## Deferred / Won't Do

| Item | Why deferred |
|---|---|
| #9 Parallel encodes (XL) | VRAM OOM for `vce_h265`/`nvenc`; overnight batch doesn't need it. Revisit only with job throttle + timeout (#16) together. |
| #11 Extract `_lib/` (L) | 2 scripts, ~120 lines duplication (incl. `Get-SourcePixelAspectRatio` #38) — abstraction cost still > drift risk. Revisit if a bug ships from drift. |
| #16 HandBrake timeout (L) | Rare hang; `Ctrl-C` + #4 copy timeout covers the observed hang. Needs `Start-Process WaitForExit` + tree kill — defer. |
| #6 full sidecar cleanup | Current empty-check mitigates wipe. Full path-tracking sidecar outside `OutputDir` is L + crash-safety edge cases — defer. |
| #10 Quiet `[DRY RUN]` lines | Per-file lines are useful in logs; table alone loses timing/order. Keep verbose. |
| #12 Unify log path | Movies CWD-relative vs TV script-relative is cosmetic; both work when invoked from repo root. |
| #13 Indent / #14 pin CWD / #7 ShowFolder param | Pure cosmetics — fix opportunistically. |
| #15 SilentlyContinue warnings | Destructive `Remove-Item` already logs WARNING on catch; remaining `SilentlyContinue` is for idempotent probes. |
| #17/18 Default path audit | Defaults `C:\temp\encode` `X:\Movies` `N:\temp` are personal-machine specific and intentional; `Test-Path` at startup already fails fast. |
| #19 memory.md / #20 prompt docs / #21 CHANGELOG / #22 headers | Solo repo, no external consumers — AGENTS.md + README.md are enough. |
| #26 MAX_PATH (260) | Long-path `\\?\` prefix adds complexity; Plex names rarely exceed limit. Add WARNING check only if hit. |
| #30 Scan depth / #34 over-collect | Current `Recurse` + dedupe + extras-vs-movies classification already prevents double-encode. Make explicit only if dupe observed. |
| #33 `-WhatIf`/`-Confirm` | `DryRun` already gates all destructive work; second gate is belt-and-suspenders. |
| #2 Dry-run counter / #37 exit-code comments | Dry-run already reports `Planned` via table + `DRY RUN` banner; exit 0 on dry-run is documented and correct. |

## Verification (per change)

```powershell
$errors=$null; $null=[System.Management.Automation.Language.Parser]::ParseInput((Get-Content -Raw '.\encode-movies.ps1'),[ref]$null,[ref]$errors); if($errors){$errors; exit 1}
$errors=$null; $null=[System.Management.Automation.Language.Parser]::ParseInput((Get-Content -Raw '.\encode-tv.ps1'),[ref]$null,[ref]$errors); if($errors){$errors; exit 1}
$tmp=Join-Path $env:TEMP "encode-test-$(Get-Random)"; New-Item -ItemType Directory -Path $tmp -Force | Out-Null; New-Item -ItemType File -Path (Join-Path $tmp "test.mkv") -Force | Out-Null
.\encode-movies.ps1 -SourceDir $tmp -PresetJson .\plexDVD2025.json
Remove-Item $tmp -Recurse -Force
Get-ChildItem .\logs | Sort-Object LastWriteTime -Descending | Select-Object -First 1
```
Include before/after dry-run table in commit message for table-altering changes.
