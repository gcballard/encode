#!/usr/bin/env python3
"""TV batch encoder (Linux port of encode-tv.ps1).

Dry-run by default. Add --encode to actually run HandBrake.
Hardware (preset encoder) is used when available, else software x265.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from encode_lib.common import (
    Logger, check_handbrake, default_handbrake, get_available_encoders,
    load_preset, needs_software_fallback,
)
from encode_lib.tv import run_tv


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Batch encode TV MKVs to SxxExx MP4 (dry-run by default)")
    p.add_argument("--source-dir", "--SourceDir", dest="source_dir", required=True)
    p.add_argument("--dest-base", "--DestBase", dest="dest_base", required=True)
    p.add_argument("--show-name", "--ShowName", dest="show_name", required=True)
    p.add_argument("--season-number", "--SeasonNumber", dest="season_number", type=int, default=-1)
    p.add_argument("--preset-json", "--PresetJson", dest="preset_json", required=True)
    p.add_argument("--preset-name", "--PresetName", dest="preset_name", default="Plex 2025 Software")
    p.add_argument("--handbrake-path", "--HandBrakePath", dest="handbrake", default=default_handbrake())
    p.add_argument("--log-dir", "--LogDir", dest="log_dir", default="logs")
    p.add_argument("--starting-episode", "--StartingEpisode", dest="starting_episode", type=int, default=1)
    p.add_argument("--encode", "--Encode", dest="encode", action="store_true")
    p.add_argument("--force", "--Force", dest="force", action="store_true")
    p.add_argument("--software", dest="software", action="store_true",
                   help="Force software x265 even if HW encoder is available")
    return p.parse_args()


def main() -> int:
    a = parse_args()
    dry_run = not a.encode

    log_dir = Path(a.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = Logger(log_dir / f"encode-tv-{datetime.now():%Y%m%d-%H%M%S}.log")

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

    return run_tv(
        source_dir=Path(a.source_dir), dest_base=Path(a.dest_base),
        show_name=a.show_name, season_number=a.season_number,
        preset_json=preset_json, preset_name=a.preset_name, handbrake=a.handbrake,
        logger=logger, starting_episode=a.starting_episode,
        dry_run=dry_run, force=a.force, force_x265=force_x265,
    )


if __name__ == "__main__":
    raise SystemExit(main())
