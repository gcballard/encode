param(
    [string]$SourceDir,
    [string]$DestBase,
    [string]$ShowName,
    [int]$SeasonNumber = -1,
    [string]$PresetJson,
    [string]$PresetName = "Plex 2025 Hardware",
    [string]$HandBrakePath = "handbrakecli",
    [string]$LogDir = "logs",
    [int]$StartingEpisode = 1,
    [switch]$DryRun = $true,
    [switch]$Encode = $false,
    [switch]$Help = $false,
    [switch]$Force
)

if ($Encode) {
    $DryRun = $false
}

# Log file
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogFile = Join-Path $ScriptRoot "$LogDir\encode-tv-$(Get-Date -Format 'yyyyMMdd-HHmmss').log"

function Write-Log {
    param(
        [string]$Message,
        [ValidateSet("INFO", "ERROR", "SUCCESS", "WARNING")]
        [string]$Level = "INFO"
    )
    $Timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $LogEntry = "[$Timestamp] [$Level] $Message"
    $LogDirPath = Split-Path -Parent $LogFile
    if (-not (Test-Path $LogDirPath)) {
        New-Item -ItemType Directory -Path $LogDirPath -Force | Out-Null
    }
    Add-Content -Path $LogFile -Value $LogEntry -Encoding utf8
    Write-Host $LogEntry
}

function Show-Help {
    Write-Host @"
SYNOPSIS
  Batch encode TV show episodes from MKV to MP4 with automatic episode numbering

USAGE
  .\encode-tv.ps1 -SourceDir <source_path> -DestBase <dest_path> -ShowName <show_name> -PresetJson <preset_path> [options]

  Auto-detect seasons (source has Season 01/, Season 02/, ... subdirectories):
    .\encode-tv.ps1 -SourceDir 'N:\TV\Scrubs' -DestBase 'Y:\TV' -ShowName 'Scrubs (2001)' -PresetJson .\presets-plexDVD2025-hardware.json

  Single season explicitly:
    .\encode-tv.ps1 -SourceDir 'N:\TV\Scrubs\Season 01' -DestBase 'Y:\TV' -ShowName 'Scrubs (2001)' -SeasonNumber 1 -PresetJson .\presets-plexDVD2025-hardware.json

REQUIRED PARAMETERS
  -SourceDir <source_path>
      Path to folder containing MKV files. Can be a show root with
      Season NN/ subdirectories (auto-detected) or a single season folder.
  -DestBase <dest_path>
      Base output directory where show folders will be created
      (e.g., 'Y:\TV' or 'D:\Media\TV Shows').
  -ShowName <show_name>
      TV show name used in output folder and filenames
      (e.g., 'Scrubs (2001)', 'The Office (US)').
  -PresetJson <preset_path>
      Path to HandBrake preset JSON file (e.g., '.\presets-plexDVD2025-hardware.json').

OPTIONAL PARAMETERS
  -SeasonNumber <season_num>
      Season number. Default: auto-detect from Season NN/ subdirectories.
      Pass explicitly (e.g., 1, 2, 0 for specials) to skip auto-detect.
  -PresetName <preset_name>
      Preset name from JSON file (default: 'Plex').
  -HandBrakePath <path>
      Path to HandBrake CLI executable (default: handbrakecli).
  -StartingEpisode <episode_num>
      Starting episode number (default: 1). Only used in explicit mode.
  -DryRun
      Preview what would be encoded without running HandBrake (default: on).
  -Encode
      Actually encode files (overrides dry-run default).
  -Help
      Display this help message.

EXAMPLES
  1. Auto-detect all seasons from a show root, preview only:
     .\encode-tv.ps1 -SourceDir 'N:\TV\Scrubs' -DestBase 'Y:\TV' -ShowName 'Scrubs (2001)' -PresetJson .\presets-plexDVD2025-hardware.json

  2. Auto-detect all seasons and encode:
     .\encode-tv.ps1 -SourceDir 'N:\TV\Scrubs' -DestBase 'Y:\TV' -ShowName 'Scrubs (2001)' -PresetJson .\presets-plexDVD2025-hardware.json -Encode

  3. Single season from a specific folder:
     .\encode-tv.ps1 -SourceDir 'C:\videos\season1' -DestBase 'Y:\TV' -ShowName 'Andor' -SeasonNumber 1 -PresetJson .\presets-plexDVD2025-hardware.json -Encode

  4. Starting from episode 5:
     .\encode-tv.ps1 -SourceDir 'C:\videos\season2' -DestBase 'Y:\TV' -ShowName 'The Office' -SeasonNumber 2 -PresetJson .\plex.json -StartingEpisode 5 -Encode

  5. Miniseries (Season 0):
     .\encode-tv.ps1 -SourceDir 'C:\videos\roughriders' -DestBase 'Y:\TV' -ShowName 'Rough Riders (1997)' -SeasonNumber 0 -PresetJson .\presets-plexDVD2025-hardware.json -Encode

OUTPUT STRUCTURE
  <DestBase>\<ShowName>\Season <NN>\<ShowName> - S<NN>E<NN>.mp4

  Examples:
    Y:\TV\Scrubs (2001)\Season 01\Scrubs (2001) - S01E01.mp4
    Y:\TV\Scrubs (2001)\Season 01\Scrubs (2001) - S01E02.mp4
    Y:\TV\Andor\Season 01\Andor - S01E01.mp4
    Y:\TV\Andor\Season 01\Andor - S01E02.mp4
"@
}

# Show help if requested or required params missing
if ($Help -or [string]::IsNullOrWhiteSpace($SourceDir) -or [string]::IsNullOrWhiteSpace($DestBase) -or [string]::IsNullOrWhiteSpace($ShowName) -or [string]::IsNullOrWhiteSpace($PresetJson)) {
    Show-Help
    exit 0
}

try {
    $null = Get-Command $HandBrakePath -ErrorAction Stop
}
catch {
    Write-Log "ERROR: HandBrake CLI not found at '$HandBrakePath'. Verify HandBrake is installed and in PATH." "ERROR"
    Write-Error "HandBrake CLI not found at '$HandBrakePath'"
    exit 1
}

if (-not (Test-Path $PresetJson)) {
    Write-Log "ERROR: Preset JSON file '$PresetJson' does not exist." "ERROR"
    Write-Error "Preset JSON file '$PresetJson' does not exist."
    exit 1
}

try {
    $PresetData = Get-Content -Raw -Path $PresetJson -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    $AvailablePresets = @($PresetData.PresetList | ForEach-Object { $_.PresetName })
    if ($AvailablePresets -notcontains $PresetName) {
        Write-Log "ERROR: Preset '$PresetName' not found in '$PresetJson'. Available: $($AvailablePresets -join ', ')" "ERROR"
        Write-Error "Preset '$PresetName' not found in '$PresetJson'"
        exit 1
    }
}
catch {
    if ($_.Exception.Message -match "Preset.*not found") { throw }
    Write-Log "ERROR: Could not parse preset JSON '$PresetJson': $_" "ERROR"
    Write-Error "Could not parse preset JSON '$PresetJson': $_"
    exit 1
}

# Ensure source directory exists
if (-not (Test-Path $SourceDir)) {
    Write-Error "Source directory '$SourceDir' does not exist."
    exit 1
}

# Ensure destination base exists
if (-not (Test-Path $DestBase)) {
    if ($DryRun) {
        Write-Log "[DRY RUN] Would create destination: $DestBase" "INFO"
    }
    else {
        New-Item -ItemType Directory -Path $DestBase -Force | Out-Null
    }
}

# Show folder
$ShowFolder = Join-Path $DestBase $ShowName
if (-not (Test-Path $ShowFolder)) {
    if ($DryRun) {
        Write-Log "[DRY RUN] Would create show folder: $ShowFolder" "INFO"
    }
    else {
        New-Item -ItemType Directory -Path $ShowFolder -Force | Out-Null
    }
}

$script:ParCache = @{}

# Detect source pixel aspect ratio from a HandBrake scan so anamorphic DVD
# sources do not inherit an invalid PAR from the preset.
function Get-SourcePixelAspectRatio {
    param(
        [string]$InputFile,
        [string]$HandBrakePath
    )

    $cacheKey = Split-Path -Parent $InputFile
    if ($script:ParCache.ContainsKey($cacheKey)) {
        return $script:ParCache[$cacheKey]
    }

    $scanOutput = & $HandBrakePath -i $InputFile --scan --title 1 2>&1
    $scanExitCode = $LASTEXITCODE

    if ($scanExitCode -ne 0) {
        Write-Log "Warning: Could not scan source aspect ratio for $InputFile (exit code: $scanExitCode). Continuing without an override." "WARNING"
        $script:ParCache[$cacheKey] = $null
        return $null
    }

    foreach ($line in $scanOutput) {
        if ($line -match 'pixel aspect:\s*(\d+)\s*/\s*(\d+)') {
            $parWidth = [int]$matches[1]
            $parHeight = [int]$matches[2]

            if ($parWidth -gt 0 -and $parHeight -gt 0) {
                $result = "$parWidth`:$parHeight"
                $script:ParCache[$cacheKey] = $result
                return $result
            }
        }
    }

    foreach ($line in $scanOutput) {
        if ($line -match 'using bitstream PAR\s+(\d+):(\d+)') {
            $parWidth = [int]$matches[1]
            $parHeight = [int]$matches[2]

            if ($parWidth -gt 0 -and $parHeight -gt 0) {
                $result = "$parWidth`:$parHeight"
                $script:ParCache[$cacheKey] = $result
                return $result
            }
        }
    }

    Write-Log "Warning: Could not detect a valid source aspect ratio for $InputFile. Continuing without an override." "WARNING"
    $script:ParCache[$cacheKey] = $null
    return $null
}

function Invoke-SeasonEncode {
    param(
        [string]$SourceDir,
        [string]$DestBase,
        [string]$ShowName,
        [int]$SeasonNumber,
        [string]$PresetJson,
        [string]$PresetName,
        [string]$HandBrakePath,
        [int]$StartingEpisode = 1,
        [switch]$DryRun,
        [switch]$Force
    )

    $SeasonFormatted = "{0:D2}" -f $SeasonNumber
    $SeasonFolder = Join-Path $ShowFolder ("Season " + $SeasonFormatted)

    if (-not (Test-Path $SeasonFolder)) {
        if ($DryRun) {
            Write-Log "[DRY RUN] Would create season folder: $SeasonFolder" "INFO"
        }
        else {
            New-Item -ItemType Directory -Path $SeasonFolder -Force | Out-Null
        }
    }

    Write-Log "Scanning $SourceDir for MKV files..." "INFO"

    $MkvFiles = @(Get-ChildItem -Path $SourceDir -Recurse -Filter "*.mkv" -File -ErrorAction SilentlyContinue | Sort-Object DirectoryName, Name)

    if ($MkvFiles.Count -eq 0) {
        Write-Log "No MKV files found in $SourceDir" "WARNING"
        return
    }

    Write-Log "Found $($MkvFiles.Count) files for season $SeasonNumber" "INFO"

    $EpisodeNumber = $StartingEpisode
    $SuccessCount = 0
    $FailureCount = 0

    # Print mapping table
    Write-Host ""
    Write-Host "── Episode Mapping for Season $SeasonFormatted ──" -ForegroundColor Cyan
    Write-Host ("{0,-60} {1}" -f "Source File", "Destination") -ForegroundColor Cyan
    Write-Host ("{0,-60} {1}" -f ("─" * 60), ("─" * 60)) -ForegroundColor Cyan

    $FileMappings = @()
    foreach ($File in $MkvFiles) {
        $EpisodeFormatted = "{0:D2}" -f $EpisodeNumber
        $OutputFileName = "$ShowName - S$SeasonFormatted`E$EpisodeFormatted.mp4"
        $OutputPath = Join-Path $SeasonFolder $OutputFileName
        $RelativePath = $File.Directory.Name + "\" + $File.Name
        Write-Host ("{0,-60} {1}" -f $RelativePath, $OutputPath)
        $FileMappings += [PSCustomObject]@{
            File = $File
            OutputPath = $OutputPath
            OutputFileName = $OutputFileName
            EpisodeNumber = $EpisodeNumber
        }
        $EpisodeNumber++
    }

    foreach ($Mapping in $FileMappings) {
        if ((Test-Path $Mapping.OutputPath) -and -not $Force) {
            Write-Log "Skipping already exists: $($Mapping.OutputPath) (use -Force to overwrite)" "WARNING"
            $SuccessCount++
            continue
        }

        $HandbrakeArgs = @(
            '-i', $Mapping.File.FullName
            '-o', $Mapping.OutputPath
            '--preset-import-file', $PresetJson
            '--preset', $PresetName
        )

        if ($DryRun) {
            Write-Log "[DRY RUN] $($Mapping.File.Name) → $($Mapping.OutputPath)" "INFO"
            $SuccessCount++
        }
        else {
            $sourcePixelAspectRatio = Get-SourcePixelAspectRatio -InputFile $Mapping.File.FullName -HandBrakePath $HandBrakePath
            if (-not [string]::IsNullOrWhiteSpace($sourcePixelAspectRatio) -and $sourcePixelAspectRatio -ne "1:1") {
                Write-Log "Detected source pixel aspect ratio $sourcePixelAspectRatio for $($Mapping.File.Name)" "INFO"
                $HandbrakeArgs += @('--pixel-aspect', $sourcePixelAspectRatio)
            }

            Write-Log "Encoding $($Mapping.File.Name) → $($Mapping.OutputPath)" "INFO"
            & $HandBrakePath @HandbrakeArgs
            $exitCode = $LASTEXITCODE

            if ($exitCode -eq -1073741676) {
                Write-Log "HandBrake crash detected (exit code -1073741676). Retrying with software x265 encoder..." "WARNING"
                if (Test-Path $Mapping.OutputPath) {
                    try { Remove-Item $Mapping.OutputPath -Force -ErrorAction SilentlyContinue } catch { Write-Log "Warning: Could not clean up partial output file: $($Mapping.OutputPath)" "WARNING" }
                }
                $fallbackArgs = $HandbrakeArgs + @('-e', 'x265')
                Write-Log "Attempt 2/2: Encoding with x265 software encoder fallback" "INFO"
                & $HandBrakePath @fallbackArgs
                $exitCode = $LASTEXITCODE
                if ($exitCode -eq 0) {
                    Write-Log "Successfully encoded with x265 fallback: $($Mapping.OutputPath)" "SUCCESS"
                    $SuccessCount++
                }
                else {
                    Write-Log "Failed to encode with x265 fallback $($Mapping.File.Name) (exit code: $exitCode)" "ERROR"
                    if (Test-Path $Mapping.OutputPath) { try { Remove-Item $Mapping.OutputPath -Force -ErrorAction SilentlyContinue } catch {} }
                    $FailureCount++
                }
            }
            elseif ($exitCode -ne 0) {
                Write-Log "Failed to encode $($Mapping.File.Name) (exit code: $exitCode)" "ERROR"
                if (Test-Path $Mapping.OutputPath) { try { Remove-Item $Mapping.OutputPath -Force -ErrorAction SilentlyContinue } catch { Write-Log "Warning: Could not clean up partial output file: $($Mapping.OutputPath)" "WARNING" } }
                $FailureCount++
            }
            else {
                Write-Log "Successfully encoded $($Mapping.OutputPath)" "SUCCESS"
                $SuccessCount++
            }
        }
    }

    # Season summary
    Write-Host ""
    Write-Host "── Season $SeasonFormatted Summary ──" -ForegroundColor Cyan
    Write-Host "Source: $SourceDir" -ForegroundColor Cyan
    Write-Host "Destination: $SeasonFolder" -ForegroundColor Cyan
    Write-Host "Files found: $($MkvFiles.Count)" -ForegroundColor Cyan
    Write-Host "Successful: $SuccessCount" -ForegroundColor Green
    if ($FailureCount -gt 0) {
        Write-Host "Failed: $FailureCount" -ForegroundColor Red
    }
    Write-Host ""

    return $FailureCount
}

# ─── Main Dispatch ───────────────────────────────────────────────────────────

if ($SeasonNumber -eq -1) {
    # Auto-detect mode
    $SeasonDirs = Get-ChildItem -Path $SourceDir -Directory |
        Where-Object { $_.Name -match '^Season\s+(\d+)$' } |
        Sort-Object { [int]($_.Name -replace '\D+', '') }

    if ($SeasonDirs) {
        Write-Log "Auto-detected $($SeasonDirs.Count) season(s) in $SourceDir" "INFO"
        $GlobalFailureCount = 0
        foreach ($SeasonDir in $SeasonDirs) {
            $CurrentSeason = [int]($SeasonDir.Name -replace '\D+', '')
            Write-Log "Processing $($SeasonDir.Name)..." "INFO"
            $Failures = Invoke-SeasonEncode -SourceDir $SeasonDir.FullName -DestBase $DestBase `
                -ShowName $ShowName -SeasonNumber $CurrentSeason -PresetJson $PresetJson `
                -PresetName $PresetName -HandBrakePath $HandBrakePath -DryRun:$DryRun -Force:$Force
            $GlobalFailureCount += $Failures
        }

        Write-Log "All seasons complete. Total failures: $GlobalFailureCount" "INFO"
        if ($GlobalFailureCount -gt 0 -and -not $DryRun) {
            exit 1
        }
        exit 0
    }
    elseif ($SourceDir -match 'Season\s+(\d+)$') {
        $CurrentSeason = [int]$matches[1]
        Write-Log "Source directory matches season pattern, processing season $CurrentSeason" "INFO"
        $Failures = Invoke-SeasonEncode -SourceDir $SourceDir -DestBase $DestBase `
            -ShowName $ShowName -SeasonNumber $CurrentSeason -PresetJson $PresetJson `
            -PresetName $PresetName -HandBrakePath $HandBrakePath -DryRun:$DryRun -Force:$Force
        if ($Failures -gt 0 -and -not $DryRun) {
            exit 1
        }
        exit 0
    }
    else {
        Write-Log "Could not auto-detect season. No 'Season NN' subdirectories found in '$SourceDir'." "ERROR"
        Write-Log "Use -SeasonNumber to specify explicitly, or point -SourceDir to a folder containing Season NN/ subdirectories." "ERROR"
        exit 1
    }
}
else {
    # Explicit season mode
    $Failures = Invoke-SeasonEncode -SourceDir $SourceDir -DestBase $DestBase `
        -ShowName $ShowName -SeasonNumber $SeasonNumber -PresetJson $PresetJson `
        -PresetName $PresetName -HandBrakePath $HandBrakePath `
        -StartingEpisode $StartingEpisode -DryRun:$DryRun -Force:$Force
    if ($Failures -gt 0 -and -not $DryRun) {
        exit 1
    }
    exit 0
}