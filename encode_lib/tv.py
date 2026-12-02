"""TV encoder: Season NN/ auto-detect + sequential SxxExx numbering."""
from __future__ import annotations

import re
from pathlib import Path

from .common import Logger, invoke_encode, relative_display

SEASON_DIR_RE = re.compile(r"^Season\s+(\d+)$", re.IGNORECASE)
SEASON_IN_PATH_RE = re.compile(r"Season\s+(\d+)$", re.IGNORECASE)


def find_mkvs(source: Path) -> tuple[list[Path], list[Path]]:
    files = [p for p in source.rglob("*.mkv") if p.is_file()]
    # PowerShell Sort-Object DirectoryName, Name
    files.sort(key=lambda p: (str(p.parent).lower(), p.name.lower()))
    # Dedupe by filename: keep first, warn on dupes (IMPROVEMENTS #29)
    seen: dict[str, Path] = {}
    dupes: list[Path] = []
    for f in files:
        key = f.name.lower()
        if key in seen:
            dupes.append(f)
        else:
            seen[key] = f
    return list(seen.values()), dupes


def encode_season(source_dir: Path, dest_base: Path, show_name: str, season: int,
                  preset_json: Path, preset_name: str, handbrake: str, logger: Logger,
                  cache: dict, starting_episode: int = 1, dry_run: bool = True,
                  force: bool = False, force_x265: bool = False) -> int:
    s_fmt = f"{season:02d}"
    show_folder = dest_base / show_name
    season_folder = show_folder / f"Season {s_fmt}"

    if not season_folder.exists():
        if dry_run:
            logger.log(f"[DRY RUN] Would create season folder: {season_folder}", "INFO")
        else:
            season_folder.mkdir(parents=True, exist_ok=True)

    logger.log(f"Scanning {source_dir} for MKV files...", "INFO")
    mkvs, dupes = find_mkvs(source_dir)
    for d in dupes:
        logger.log(f"Duplicate filename skipped (kept first): {d}", "WARNING")
    if not mkvs:
        logger.log(f"No MKV files found in {source_dir}", "WARNING")
        return 0
    logger.log(f"Found {len(mkvs)} files for season {season}", "INFO")

    print("")
    print(f"── Episode Mapping for Season {s_fmt} ──")
    print(f"{'Source File':<60} Destination")
    print(f"{'─' * 60} {'─' * 60}")

    mappings = []
    ep = starting_episode
    for f in mkvs:
        e_fmt = f"{ep:02d}"
        out_name = f"{show_name} - S{s_fmt}E{e_fmt}.mp4"
        out_path = season_folder / out_name
        rel = f"{f.parent.name}/{f.name}"
        print(f"{rel:<60} {out_path}")
        mappings.append((f, out_path, out_name, ep))
        ep += 1

    ok = 0
    fail = 0
    for src, out_path, out_name, epnum in mappings:
        if out_path.exists() and not force:
            logger.log(f"Skipping already exists: {out_path} (use --force to overwrite)", "WARNING")
            ok += 1
            continue
        if dry_run:
            logger.log(f"[DRY RUN] {src.name} → {out_path}", "INFO")
            ok += 1
            continue
        if not dry_run:
            out_path.parent.mkdir(parents=True, exist_ok=True)
        res = invoke_encode(src, out_path, preset_json, preset_name, handbrake,
                            logger, cache, dry_run=False, force_x265=force_x265,
                            description=f"{src.name} → {out_name}")
        if res["success"]:
            ok += 1
        else:
            fail += 1

    print("")
    print(f"── Season {s_fmt} Summary ──")
    print(f"Source: {source_dir}")
    print(f"Destination: {season_folder}")
    print(f"Files found: {len(mkvs)}")
    print(f"Successful: {ok}")
    if fail:
        print(f"Failed: {fail}")
    print("")
    return fail


def run_tv(source_dir: Path, dest_base: Path, show_name: str, season_number: int,
           preset_json: Path, preset_name: str, handbrake: str, logger: Logger,
           starting_episode: int = 1, dry_run: bool = True, force: bool = False,
           force_x265: bool = False) -> int:
    if not source_dir.exists():
        logger.log(f"ERROR: Source directory '{source_dir}' does not exist.", "ERROR")
        return 1
    if not dest_base.exists():
        if dry_run:
            logger.log(f"[DRY RUN] Would create destination: {dest_base}", "INFO")
        else:
            dest_base.mkdir(parents=True, exist_ok=True)
    show_folder = dest_base / show_name
    if not show_folder.exists():
        if dry_run:
            logger.log(f"[DRY RUN] Would create show folder: {show_folder}", "INFO")
        else:
            show_folder.mkdir(parents=True, exist_ok=True)

    cache: dict = {}

    if season_number == -1:
        try:
            subdirs = [d for d in source_dir.iterdir() if d.is_dir() and SEASON_DIR_RE.match(d.name)]
        except Exception:
            subdirs = []
        subdirs.sort(key=lambda d: int(SEASON_DIR_RE.match(d.name).group(1)))  # type: ignore[union-attr]
        if subdirs:
            logger.log(f"Auto-detected {len(subdirs)} season(s) in {source_dir}", "INFO")
            total_fail = 0
            for sd in subdirs:
                m2 = SEASON_DIR_RE.match(sd.name)
                cur = int(m2.group(1)) if m2 else 0
                logger.log(f"Processing {sd.name}...", "INFO")
                total_fail += encode_season(sd, dest_base, show_name, cur, preset_json,
                                            preset_name, handbrake, logger, cache,
                                            starting_episode=1, dry_run=dry_run,
                                            force=force, force_x265=force_x265)
            logger.log(f"All seasons complete. Total failures: {total_fail}", "INFO")
            return 1 if (total_fail and not dry_run) else 0
        m = SEASON_IN_PATH_RE.search(str(source_dir))
        if m:
            cur = int(m.group(1))
            logger.log(f"Source directory matches season pattern, processing season {cur}", "INFO")
            fails = encode_season(source_dir, dest_base, show_name, cur, preset_json,
                                  preset_name, handbrake, logger, cache,
                                  starting_episode=starting_episode, dry_run=dry_run,
                                  force=force, force_x265=force_x265)
            return 1 if (fails and not dry_run) else 0
        logger.log(f"Could not auto-detect season. No 'Season NN' subdirectories in '{source_dir}'.", "ERROR")
        logger.log("Use --season-number to specify explicitly, or point --source-dir to a folder containing Season NN/ subdirectories.", "ERROR")
        return 1
    else:
        fails = encode_season(source_dir, dest_base, show_name, season_number, preset_json,
                              preset_name, handbrake, logger, cache,
                              starting_episode=starting_episode, dry_run=dry_run,
                              force=force, force_x265=force_x265)
        return 1 if (fails and not dry_run) else 0
