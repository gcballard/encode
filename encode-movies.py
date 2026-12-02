#!/usr/bin/env python3
"""Movie batch encoder (Linux port of encode-movies.ps1).

Dry-run by default. Add --encode to actually run HandBrake.
Hardware (preset encoder, e.g. vce_h265) is used when this HandBrake
build supports it, otherwise software x265 is used automatically.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from encode_lib.common import (
    Logger, check_handbrake, default_handbrake, get_available_encoders,
    load_preset, needs_software_fallback,
)
from encode_lib.movies import run_movies


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Batch encode movie MKVs to Plex MP4 (dry-run by default)")
    p.add_argument("--source-dir", "--SourceDir", dest="source_dir", required=True)
    p.add_argument("--preset-json", "--PresetJson", dest="preset_json", required=True)
    p.add_argument("--preset-name", "--PresetName", dest="preset_name", default="Plex 2025 Software")
    p.add_argument("--handbrake-path", "--HandBrakePath", dest="handbrake", default=default_handbrake())
    p.add_argument("--output-dir", "--OutputDir", dest="output_dir",
                   default=str(Path.home() / "scratch" / "encode"))
    p.add_argument("--final-dest", "--FinalDest", dest="final_dest", default="",
                   help="Final movie library (empty = skip copy)")
    p.add_argument("--archive-dir", "--ArchiveDir", dest="archive_dir", default="",
                   help="Where source MKVs go after copy (empty = skip archive)")
    p.add_argument("--log-dir", "--LogDir", dest="log_dir", default="logs")
    p.add_argument("--encode", "--Encode", dest="encode", action="store_true",
                   help="Actually run HandBrake (default is dry-run)")
    p.add_argument("--dry-run", "--DryRun", dest="dry_run", action="store_true", default=True)
    p.add_argument("--no-dry-run", dest="no_dry_run", action="store_true")
    p.add_argument("--keep-local", "--KeepLocal", dest="keep_local", action="store_true")
    p.add_argument("--no-archive", "--NoArchive", dest="no_archive", action="store_true")
    p.add_argument("--force", "--Force", dest="force", action="store_true")
    p.add_argument("--include-extras", "--IncludeExtras", dest="include_extras", action="store_true")
    p.add_argument("--software", dest="software", action="store_true",
                   help="Force software x265 even if HW encoder is available")
    return p.parse_args()


def main() -> int:
    a = parse_args()
    dry_run = (not a.encode) if not a.no_dry_run else False
    if a.dry_run and a.encode:
        dry_run = False
    if a.no_dry_run:
        dry_run = False

    log_dir = Path(a.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = Logger(log_dir / f"encode-movies-{datetime.now():%Y%m%d-%H%M%S}.log")

    check_handbrake(a.handbrake, logger)
    preset_json = Path(a.preset_json)
    preset = load_preset(preset_json, a.preset_name, logger)
    available = get_available_encoders(a.handbrake)
    preset_enc = str(preset.get("VideoEncoder", ""))
    force_x265 = a.software or needs_software_fallback(preset_enc, available)
    if force_x265:
        logger.log(f"Preset encoder '{preset_enc}' not in this HandBrake build ({sorted(available)}) — will use software x265", "WARNING")
    else:
        logger.log(f"Using encoder '{preset_enc}' from preset '{a.preset_name}'", "INFO")
    if dry_run:
        print("========== DRY RUN MODE ==========")
        logger.log("DRY RUN MODE - No files will be encoded", "WARNING")

    return run_movies(
        source_dir=Path(a.source_dir),
        output_dir=Path(a.output_dir),
        final_dest=Path(a.final_dest) if a.final_dest else None,
        archive_dir=Path(a.archive_dir) if a.archive_dir else None,
        preset_json=preset_json, preset_name=a.preset_name, handbrake=a.handbrake,
        logger=logger, dry_run=dry_run, keep_local=a.keep_local,
        no_archive=a.no_archive, force=a.force,
        include_extras=a.include_extras, force_x265=force_x265,
    )


if __name__ == "__main__":
    raise SystemExit(main())
