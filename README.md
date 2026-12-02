# encode

Batch-encode ripped MKV media with HandBrake CLI and organize the results
into Plex-friendly folders.

Two flavors, same logic:

- `encode-movies.py` / `encode-tv.py` — native Linux port (`encode_lib/`:
  `common.py`, `movies.py`, `tv.py`). **Use this on Linux.**
- `encode-movies.ps1` / `encode-tv.ps1` — PowerShell 7+ originals for
  Windows. Same grouping, extras, dry-run, and Plex layout logic.

Movie scripts:

- `encode-movies.py` (`encode-movies.ps1` on Windows) — movie-focused batch
  encoder with dry-run-by-default behavior, extras handling, local scratch
  encoding, background copy, source archival, logging, and x265 fallback.
- `encode-tv.py` (`encode-tv.ps1` on Windows) — TV episode encoder that
  numbers files into `Show Name - SxxExx.mp4` inside a Plex-style season
  folder.

## Prerequisites

Linux:

- Python 3.10+
- HandBrake CLI (`/usr/bin/HandBrakeCLI`, or pass `--handbrake-path`)

Windows:

- PowerShell 7+
- HandBrake CLI available as `handbrakecli`, or pass `-HandBrakePath`

Both:

- A HandBrake preset JSON file. This repo includes
  `presets-plexDVD2025-hardware.json` (VCE hardware) and
  `presets-plexDVD2025-linux.json` (x265-native software variant, recommended
  on Linux); the Python scripts default to the preset name
  `Plex 2025 Software`, the PowerShell scripts to `Plex 2025 Hardware`.

## Movie Encoding

The movie script is the main workflow. It scans MKV files, detects whether
the source is flat or nested, groups multi-disc titles, detects Plex
extras, encodes locally, then copies successful output to the final movie
library.

Movie encoding is dry-run by default. Add `--encode` (`-Encode` on
Windows) to actually run HandBrake.

```bash
# Preview what would happen
python3 encode-movies.py --source-dir ~/Videos/rips --preset-json ./presets-plexDVD2025-linux.json

# Preview with a reusable source directory variable
source_dir=~/Videos/rips
python3 encode-movies.py --source-dir "$source_dir" --preset-json ./presets-plexDVD2025-linux.json --preset-name "Plex 2025 Software"

# Run the same command without dry run
python3 encode-movies.py --source-dir "$source_dir" --preset-json ./presets-plexDVD2025-linux.json --preset-name "Plex 2025 Software" --encode

# Actually encode, copy to the movie library, and archive source MKVs
python3 encode-movies.py --source-dir ~/Videos/rips --preset-json ./presets-plexDVD2025-linux.json --encode --final-dest ~/mnt/seagate/Movies --archive-dir ~/Videos/archive

# Keep the local scratch MP4s after they are copied
python3 encode-movies.py --source-dir ~/Videos/rips --preset-json ./presets-plexDVD2025-linux.json --encode --final-dest ~/mnt/seagate/Movies --keep-local

# Leave source MKVs in place instead of archiving them
python3 encode-movies.py --source-dir ~/Videos/rips --preset-json ./presets-plexDVD2025-linux.json --encode --final-dest ~/mnt/seagate/Movies --no-archive
```

Windows (PowerShell) equivalent:

```powershell
# Preview what would happen
.\encode-movies.ps1 -SourceDir "N:\Videos" -PresetJson .\presets-plexDVD2025-hardware.json

# Actually encode, copy to X:\Movies, and archive source MKVs
.\encode-movies.ps1 -SourceDir "N:\Videos" -PresetJson .\presets-plexDVD2025-hardware.json -Encode

# Keep the local scratch MP4s after they are copied
.\encode-movies.ps1 -SourceDir "N:\Videos" -PresetJson .\presets-plexDVD2025-hardware.json -Encode -KeepLocal

# Leave source MKVs in place instead of archiving them
.\encode-movies.ps1 -SourceDir "N:\Videos" -PresetJson .\presets-plexDVD2025-hardware.json -Encode -NoArchive
```

### Movie Parameters

| Parameter | Default (Linux `.py` / Windows `.ps1`) | Description |
| --- | --- | --- |
| `--source-dir` / `-SourceDir` | Required | Folder containing source MKV files. |
| `--preset-json` / `-PresetJson` | Required | HandBrake preset JSON file. |
| `--handbrake-path` / `-HandBrakePath` | `/usr/bin/HandBrakeCLI` if present, else `HandBrakeCLI` / `handbrakecli` | HandBrake CLI executable or full path. |
| `--output-dir` / `-OutputDir` | `~/scratch/encode` / `C:\temp\encode` | Local scratch directory used for encoding. |
| `--final-dest` / `-FinalDest` | _(empty = skip)_ / `X:\Movies` | Final movie library destination. |
| `--archive-dir` / `-ArchiveDir` | _(empty = skip)_ / `N:\temp` | Destination for source MKVs after successful copy. |
| `--log-dir` / `-LogDir` | `logs` | Directory for timestamped logs. |
| `--preset-name` / `-PresetName` | `Plex 2025 Software` | Preset name inside the JSON file. |
| `--encode` / `-Encode` | Off | Overrides dry run and performs the encode. |
| `--keep-local` / `-KeepLocal` | Off | Keeps local scratch files after successful copy. |
| `--no-archive` / `-NoArchive` | Off | Skips moving source MKVs to the archive directory. |
| `--software` | Off | (Python only) Force software x265 even when a HW encoder is available. |
| `--force` | Off | (Python only) Overwrite existing outputs. |

### Movie Source Layouts

Flat mode is used when MKVs are directly inside the source dir:

```text
SourceDir/
  Movie_D01.mkv
  Movie_D02.mkv
  Movie-trailer.mkv
```

Nested mode is used when each movie has its own folder:

```text
SourceDir/
  MovieName/
    MovieName_D01.mkv
    MovieName_D02.mkv
    MovieName-trailer.mkv
```

The script strips common rip suffixes such as `_YYYYMMDD_HHMMSS` and disc/part
markers such as `_D01`, `_CD01`, `_DISC01`, and `_PART01`. Generic MakeMKV-style
names such as `A1.mkv`, `B1_t00.mkv`, `title_t00.mkv`, `c2.mkv`, `t01.mkv`, or
`123.mkv` use the parent folder name as the movie name. If a folder contains
multiple generic MKVs, they are treated as parts of the same movie. If a folder
contains specifically named movie MKVs, those names are used as separate movie
names.

### Movie Output Layouts

Single movie with no extras:

```text
~/scratch/encode/MovieName.mp4
~/mnt/seagate/Movies/MovieName.mp4
```

Movie with extras:

```text
~/mnt/seagate/Movies/MovieName/
  MovieName.mp4
  Trailers/
    Trailer Name.mp4
  Behind The Scenes/
    Feature Name.mp4
```

Multi-part movie:

```text
~/mnt/seagate/Movies/MovieName/
  MovieName - part1.mp4
  MovieName - part2.mp4
```

Supported Plex extra suffixes are:

- `-behindthescenes`
- `-deleted`
- `-featurette`
- `-interview`
- `-scene`
- `-short`
- `-trailer`
- `-documentary`
- `-other`

Inline extras can also use a readable movie/type/title pattern:

```text
SourceDir/
  Gettysburg (1993)/
    Gettysburg (1993).mkv
    Gettysburg (1993) - Featurette - The Battle of Gettysburg.mkv
```

That outputs:

```text
Gettysburg (1993)/
  Gettysburg (1993).mp4
  Featurettes/
    The Battle of Gettysburg.mp4
```

Extras can also be placed in Plex-style subfolders instead of using filename
suffixes:

```text
SourceDir/
  MovieName/
    MovieName.mkv
    Trailers/
      Trailer.mkv
    Deleted Scenes/
      Cut Scene.mkv
```

## TV Encoding

The TV script encodes MKV files from one or more season folders into
Plex-compatible output. It can auto-detect `Season 01/`, `Season 02/`, etc.
subdirectories or process a single season explicitly. Files are found
recursively (handles MakeMKV-style disc subdirectories), sorted by disc folder
then filename, and numbered sequentially.

### Auto-detect mode (recommended)

Point the source dir at the show root containing `Season NN/` folders:

```bash
# Preview only (dry-run is default)
python3 encode-tv.py --source-dir ~/Videos/rips/Scrubs --dest-base ~/mnt/seagate/TV --show-name "Scrubs (2001)" --preset-json ./presets-plexDVD2025-linux.json

# Actually encode all detected seasons
python3 encode-tv.py --source-dir ~/Videos/rips/Scrubs --dest-base ~/mnt/seagate/TV --show-name "Scrubs (2001)" --preset-json ./presets-plexDVD2025-linux.json --encode
```

Windows (PowerShell) equivalent:

```powershell
# Preview only (dry-run is default)
.\encode-tv.ps1 -SourceDir "N:\Videos\TV\Scrubs" -DestBase "Y:\TV" -ShowName "Scrubs (2001)" -PresetJson .\presets-plexDVD2025-hardware.json

# Actually encode all detected seasons
.\encode-tv.ps1 -SourceDir "N:\Videos\TV\Scrubs" -DestBase "Y:\TV" -ShowName "Scrubs (2001)" -PresetJson .\presets-plexDVD2025-hardware.json -Encode
```

### Single season mode

Point the source dir at a specific season folder and pass the season number:

```bash
python3 encode-tv.py --source-dir ~/Videos/rips/season1 --dest-base ~/mnt/seagate/TV --show-name "Andor" --season-number 1 --preset-json ./presets-plexDVD2025-linux.json --encode
```

```powershell
.\encode-tv.ps1 -SourceDir "C:\videos\season1" -DestBase "Y:\TV" -ShowName "Andor" -SeasonNumber 1 -PresetJson .\presets-plexDVD2025-hardware.json -Encode
```

### TV Output

```text
~/mnt/seagate/TV/Scrubs (2001)/Season 01/Scrubs (2001) - S01E01.mp4
~/mnt/seagate/TV/Scrubs (2001)/Season 01/Scrubs (2001) - S01E02.mp4
~/mnt/seagate/TV/Andor/Season 01/Andor - S01E01.mp4
~/mnt/seagate/TV/Andor/Season 01/Andor - S01E02.mp4
```

### TV Parameters

| Parameter | Default | Description |
| --- | --- | --- |
| `--source-dir` / `-SourceDir` | Required | Folder with MKVs. Show root (auto-detects `Season NN/` dirs) or single season folder. |
| `--dest-base` / `-DestBase` | Required | Base TV library destination (e.g. `~/mnt/seagate/TV`). |
| `--show-name` / `-ShowName` | Required | Show name used in folder and filenames (e.g. `Scrubs (2001)`). |
| `--season-number` / `-SeasonNumber` | Auto (`-1`) | Season number. Omit to auto-detect from `Season NN/` subdirectories. Use `0` for specials. |
| `--preset-json` / `-PresetJson` | Required | HandBrake preset JSON file. |
| `--preset-name` / `-PresetName` | `Plex 2025 Software` | Preset name inside the JSON file. |
| `--handbrake-path` / `-HandBrakePath` | `/usr/bin/HandBrakeCLI` if present, else `HandBrakeCLI` / `handbrakecli` | HandBrake CLI executable or full path. |
| `--starting-episode` / `-StartingEpisode` | `1` | Episode number to start from (explicit mode only). |
| `--encode` / `-Encode` | Off | Actually run HandBrake and encode files. |

## Linux / Omarchy Notes

### Which preset to use (hardware vs software)

| Preset file | `VideoEncoder` | What you get |
| --- | --- | --- |
| `presets-plexDVD2025-hardware.json` | `vce_h265` (`quality`) | AMD VCE hardware H.265 — ~10x faster, ~25–30% larger files at the same quality. |
| `presets-plexDVD2025-linux.json` | `x265` (`slow`) | Software H.265 — slower, smaller files. |

The script uses the preset's encoder whenever that encoder exists in your
HandBrake build (probed at startup via `HandBrakeCLI --help`), and falls
back to software `x265` automatically only when the preset's encoder is
missing. Pass `--software` to force software x265 even when a HW encoder
is available. There is no `--hardware` flag — hardware is selected by
choosing the `vce_h265` preset (`presets-plexDVD2025-hardware.json`).

```bash
# Software x265 (smaller files)
python3 encode-movies.py --source-dir ~/Videos/rips --preset-json ./presets-plexDVD2025-linux.json --encode

# Hardware VCE (much faster, larger files)
python3 encode-movies.py --source-dir ~/Videos/rips --preset-json ./presets-plexDVD2025-hardware.json --encode
```

- Encoder overrides: `--encoder-preset slow` + explicit `--pixel-aspect`
  (scanned per disc) are applied automatically for software x265, since the
  VCE preset values are rejected by libx265. Pass `--software` to force x265
  even when HW is present.
- Linux defaults: `--output-dir ~/scratch/encode`,
  `--handbrake-path /usr/bin/HandBrakeCLI`. Empty `--final-dest` /
  `--archive-dir` skips that step. Accepts both `--source-dir` and
  `-SourceDir` spellings.
- `presets-plexDVD2025-linux.json` is the x265-native variant of the preset;
  `presets-plexDVD2025-hardware.json` also works via the automatic fallback.
- Copy to the final library is sequential (vs the PS1 `Start-Job`
  background copy); resume/overwrite guards, archival, and log layout behave
  the same.

## Logs And Recovery

Movie logs are written to:

```text
logs/encode-movies-YYYYMMDD-HHmmss.log
```

TV logs are written to:

```text
logs/encode-tv-YYYYMMDD-HHmmss.log
```

The movie script continues after individual file failures, reports a final
success/failure count, and includes detailed failure entries in the log. If a
background copy fails, local encoded files are kept in the output dir so they
can be copied or retried manually.

If HandBrake exits with `-1073741676`, the movie script retries the encode with
software x265 automatically.
