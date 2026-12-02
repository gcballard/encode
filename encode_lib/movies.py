"""Movie encoder: flat/nested grouping, Plex extras, local encode, copy, archive."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from .common import Logger, invoke_encode, relative_display

VALID_EXTRA_TYPES = [
    "behindthescenes", "deleted", "featurette", "interview",
    "scene", "short", "trailer", "documentary", "other",
]

EXTRA_TYPE_MAPPING = {
    "behindthescenes": "Behind The Scenes",
    "deleted": "Deleted Scenes",
    "featurette": "Featurettes",
    "interview": "Interviews",
    "scene": "Scenes",
    "short": "Shorts",
    "trailer": "Trailers",
    "documentary": "Featurettes",
    "other": "Other",
}

EXTRA_DIR_MAPPING = {
    "behindthescenes": "behindthescenes", "behindthescene": "behindthescenes",
    "deletedscenes": "deleted", "deletedscene": "deleted", "deleted": "deleted",
    "featurettes": "featurette", "featurette": "featurette",
    "interviews": "interview", "interview": "interview",
    "scenes": "scene", "scene": "scene",
    "shorts": "short", "short": "short",
    "trailers": "trailer", "trailer": "trailer",
    "documentaries": "documentary", "documentary": "documentary",
    "other": "other",
}


def _stem(p: Path | str) -> str:
    name = p.name if isinstance(p, Path) else str(p)
    return Path(name).stem


def get_filename_prefix(filename: str) -> str:
    base = _stem(filename)
    return re.sub(r"(_[A-Za-z]+\d+)$", "", base).strip()


def get_disc_number(filename: str) -> int | None:
    base = _stem(filename)
    m = re.search(r"_([A-Za-z]+)(\d+)$", base)
    return int(m.group(2)) if m else None


def get_track_number(filename: str) -> int | None:
    base = _stem(filename)
    m = re.search(r"[_-]?([AB]\d)_t(\d+)$", base) or re.search(r"^([AB]\d)_t(\d+)$", base)
    if m:
        return int(m.group(2))
    return None


def get_movie_part_sort_key(filename: str) -> str:
    base = _stem(filename)
    m = re.match(r"^[A-Za-z](\d+)(?:[_-]t(\d+))?$", base)
    if m:
        disc = int(m.group(1))
        track = int(m.group(2)) if m.group(2) else -1
        return f"{disc:04d}-{track:04d}-{base}"
    m = re.match(r"^([A-Za-z]\d+)[_-]t(\d+)$", base)
    if m:
        disc = int(re.sub(r"^[A-Za-z]", "", m.group(1)))
        return f"{disc:04d}-{int(m.group(2)):04d}-{base}"
    track = get_track_number(filename)
    if track is not None:
        return f"9998-{track:04d}-{base}"
    disc = get_disc_number(filename)
    if disc is not None:
        return f"{disc:04d}-9999-{base}"
    return f"9999-9999-{base}"


def detect_directory_mode(source: Path) -> str:
    direct = list(source.glob("*.mkv"))
    # also accept .MKV uppercase on Linux
    direct += [p for p in source.glob("*.MKV") if p not in direct]
    subdirs_with_mkv = []
    try:
        for d in source.iterdir():
            if d.is_dir():
                if list(d.glob("*.mkv")) or list(d.glob("*.MKV")):
                    subdirs_with_mkv.append(d)
    except Exception:
        pass
    if subdirs_with_mkv and not direct:
        return "Nested"
    if direct:
        return "Flat"
    return "None"


def normalize_extra(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", name).lower()


def extra_type_from_name(name: str) -> str | None:
    return EXTRA_DIR_MAPPING.get(normalize_extra(name))


def get_extra_type(filename: str) -> str | None:
    base = _stem(filename)
    for et in VALID_EXTRA_TYPES:
        if base.lower().endswith("-" + et) or re.search("-" + re.escape(et) + "$", base, re.IGNORECASE):
            return et
    return None


def get_extra_type_from_path(path: Path) -> str | None:
    base = _stem(path)
    suffix = get_extra_type(path.name)
    if suffix:
        return suffix
    m = re.match(r"^(?P<movie>.+?)\s+-\s+(?P<etype>[^-]+?)\s+-\s+(?P<title>.+)$", base)
    if m and extra_type_from_name(m.group("etype")):
        return extra_type_from_name(m.group("etype"))
    parent = path.parent.name
    dt = extra_type_from_name(parent)
    if dt:
        return dt
    return None


def is_extra(path: Path) -> bool:
    return get_extra_type_from_path(path) is not None


def test_generic_name(name: str) -> bool:
    n = name.strip()
    if not n:
        return True
    if len(n) <= 3:
        return True
    if re.match(r"^[a-z]+\d+$", n, re.IGNORECASE) or re.match(r"^\d+[a-z]+$", n, re.IGNORECASE):
        return True
    if re.match(r"^\d+$", n):
        return True
    return False


def test_makemkv_generic(name: str) -> bool:
    base = _stem(name).strip()
    if test_generic_name(base):
        return True
    if re.match(r"^(title_)?t\d+$", base, re.IGNORECASE):
        return True
    if re.match(r"^[a-z]\d+[_-]t\d+$", base, re.IGNORECASE):
        return True
    if re.match(r"^[a-z]+[_-]t\d+$", base, re.IGNORECASE):
        return True
    return False


def clean_movie_name(name: str) -> str:
    return re.sub(r"_\d{8}(_\d{6})?$", "", name).strip("_")


def get_movie_group_name(path: Path, mode: str) -> str:
    if mode == "Nested":
        parent = path.parent.name
        try:
            for sib in path.parent.glob("*.mkv"):
                m = re.match(r"^(?P<movie>.+?\(\d{4}\))\s*-", sib.stem)
                if m:
                    return clean_movie_name(m.group("movie").strip())
        except Exception:
            pass
        return clean_movie_name(parent)
    if test_makemkv_generic(path.name):
        return clean_movie_name(path.parent.name)
    base = _stem(path)
    stripped = re.sub(r"\s*-\s*(?:pt|part|cd|disc)\s*\d+$", "", base, flags=re.IGNORECASE)
    stripped = re.sub(r"\s*[_-]?part\s*\d+$", "", stripped, flags=re.IGNORECASE)
    return clean_movie_name(get_filename_prefix(stripped))


def get_movie_name_from_extra(path: Path) -> str:
    base = _stem(path)
    m = re.match(r"^(?P<movie>.+?)\s+-\s+(?P<etype>[^-]+?)\s+-\s+(?P<title>.+)$", base)
    if m and extra_type_from_name(m.group("etype")):
        return clean_movie_name(m.group("movie"))
    if get_extra_type(path.name):
        suffix = get_extra_type(path.name) or ""
        movie = re.sub(r"-" + re.escape(suffix) + r"$", "", base, flags=re.IGNORECASE)
        return clean_movie_name(movie)
    parent = path.parent.name
    if extra_type_from_name(parent):
        grandparent = path.parent.parent.name
        return clean_movie_name(grandparent)
    return clean_movie_name(parent)


def get_extra_descriptive_name(filename: str, movie_name: str = "") -> str:
    base = _stem(filename)
    m = re.match(r"^(?P<movie>.+?)\s+-\s+(?P<etype>[^-]+?)\s+-\s+(?P<title>.+)$", base)
    if m and extra_type_from_name(m.group("etype")):
        title = m.group("title").strip()
        if not test_generic_name(title):
            return title
        if movie_name:
            return movie_name
    pattern = "-(" + "|".join(VALID_EXTRA_TYPES) + ")$"
    desc = re.sub(pattern, "", base, flags=re.IGNORECASE)
    if test_generic_name(desc):
        return movie_name or clean_movie_name(str(Path.cwd().name))
    return desc.strip()


def _copy_file(src: str | Path, tgt: str | Path) -> None:
    """Copy file data; fall back to metadata-less copy on mounts (e.g. CIFS
    guest) that deny utime/chmod on the destination. A failed copy2 may
    leave the full data behind, so accept a size-matched target instead
    of failing on overwrite."""
    try:
        shutil.copy2(src, tgt)
    except PermissionError:
        s, t = Path(src), Path(tgt)
        if t.exists():
            try:
                if t.stat().st_size == s.stat().st_size:
                    return
                t.unlink()
            except OSError:
                pass
        shutil.copyfile(src, tgt)


def copy_to_final(src: Path, dest: Path, logger: Logger) -> bool:
    try:
        if src.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            for item in src.iterdir():
                tgt = dest / item.name
                if item.is_dir():
                    shutil.copytree(item, tgt, dirs_exist_ok=True,
                                    copy_function=_copy_file)
                else:
                    _copy_file(item, tgt)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            _copy_file(src, dest)
        logger.log(f"Copy completed: {src} -> {dest}", "SUCCESS")
        return True
    except Exception as e:
        logger.log(f"Copy failed for {src}: {e}", "ERROR")
        return False


def run_movies(source_dir: Path, output_dir: Path, final_dest: Path | None,
               archive_dir: Path | None, preset_json: Path, preset_name: str,
               handbrake: str, logger: Logger, dry_run: bool = True,
               keep_local: bool = False, no_archive: bool = False,
               force: bool = False, include_extras: bool = False,
               force_x265: bool = False) -> int:
    if not source_dir.exists():
        logger.log(f"ERROR: Source directory '{source_dir}' does not exist.", "ERROR")
        return 1

    cache: dict = {}
    mkvs = sorted(source_dir.rglob("*.mkv"), key=lambda p: p.name.lower())
    mkvs += sorted([p for p in source_dir.rglob("*.MKV") if p not in mkvs], key=lambda p: p.name.lower())
    if not mkvs:
        logger.log(f"No MKV files found in {source_dir}", "WARNING")
        return 0
    logger.log(f"Found {len(mkvs)} MKV files in {source_dir}", "INFO")

    mode = detect_directory_mode(source_dir)
    logger.log(f"Directory mode: {mode}", "INFO")

    movie_files: list[Path] = []
    extra_files: list[Path] = []
    skipped: list[Path] = []
    for f in mkvs:
        if is_extra(f):
            if not include_extras:
                skipped.append(f)
                logger.log(f"Skipping extra (use --include-extras to encode): {f.name} -> type: {get_extra_type_from_path(f)}", "INFO")
                continue
            extra_files.append(f)
            logger.log(f"Extra detected: {f.name} -> type: {get_extra_type_from_path(f)}", "INFO")
        else:
            movie_files.append(f)

    if extra_files:
        logger.log(f"Found {len(extra_files)} extra file(s) — encoding enabled via --include-extras", "INFO")
    if skipped:
        logger.log(f"Skipped {len(skipped)} extra file(s) — pass --include-extras to encode", "WARNING")

    grouped: dict[str, list[Path]] = {}
    for f in movie_files:
        key = get_movie_group_name(f, mode)
        grouped.setdefault(key, []).append(f)
    logger.log(f"Grouped files into {len(grouped)} movie(s)", "INFO")

    ok = 0
    fail = 0
    failures: list[dict] = []
    movies_with_extras: set[str] = set()
    extras_per_movie: dict[str, int] = {}
    movie_sources: dict[str, list[Path]] = {}
    group_totals: dict[str, int] = {}

    def record_source(movie: str, src: Path) -> None:
        movie_sources.setdefault(movie, []).append(src)

    # Extras first
    for extra in extra_files:
        movie = get_movie_name_from_extra(extra)
        movies_with_extras.add(movie)
        extras_per_movie[movie] = extras_per_movie.get(movie, 0) + 1
        etype = get_extra_type_from_path(extra) or "other"
        plex_dir = EXTRA_TYPE_MAPPING.get(etype, "Other")
        desc = get_extra_descriptive_name(extra.name, movie)
        movie_dir = output_dir / movie
        extra_dir = movie_dir / plex_dir
        if not extra_dir.exists():
            if dry_run:
                logger.log(f"[DRY RUN] Would create directory: {extra_dir}", "INFO")
            else:
                extra_dir.mkdir(parents=True, exist_ok=True)
        out_path = extra_dir / f"{desc}.mp4"
        logger.log(f"Encoding extra [{etype}]: {extra.name} -> {plex_dir}/{desc}.mp4", "INFO")
        if out_path.exists() and not force:
            logger.log(f"Skipping already exists: {out_path} (use --force to overwrite)", "WARNING")
            ok += 1
            record_source(movie, extra)
            continue
        if dry_run:
            ok += 1
            record_source(movie, extra)
            continue
        res = invoke_encode(extra, out_path, preset_json, preset_name, handbrake,
                            logger, cache, dry_run=False, force_x265=force_x265,
                            description=f"extra {etype} of {movie}")
        if res["success"]:
            ok += 1
            record_source(movie, extra)
        else:
            fail += 1
            failures.append({"file": str(extra), "type": "Extra", "exit": res["exit_code"], "error": res["error"]})

    # Movies
    for group_key in sorted(grouped):
        files = grouped[group_key]
        movie = group_key
        total = len(files) + extras_per_movie.get(movie, 0)
        group_totals[movie] = total
        use_sub = len(files) > 1 or movie in movies_with_extras or total > 1
        group_ok = False

        if len(files) == 1:
            src = files[0]
            if use_sub:
                mdir = output_dir / movie
                if not mdir.exists() and not dry_run:
                    mdir.mkdir(parents=True, exist_ok=True)
                out_path = mdir / f"{movie}.mp4"
            else:
                out_path = output_dir / f"{movie}.mp4"
            logger.log(f"Encoding movie: {src.name} -> {out_path.name}", "INFO")
            if out_path.exists() and not force:
                logger.log(f"Skipping already exists: {out_path} (use --force to overwrite)", "WARNING")
                ok += 1
                group_ok = True
                record_source(movie, src)
            elif dry_run:
                ok += 1
                group_ok = True
                record_source(movie, src)
            else:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                res = invoke_encode(src, out_path, preset_json, preset_name, handbrake,
                                    logger, cache, dry_run=False, force_x265=force_x265,
                                    description=src.name)
                if res["success"]:
                    ok += 1
                    group_ok = True
                    record_source(movie, src)
                else:
                    fail += 1
                    failures.append({"file": str(src), "type": "Movie", "exit": res["exit_code"], "error": res["error"]})
        else:
            mdir = output_dir / movie
            if not mdir.exists():
                if dry_run:
                    logger.log(f"[DRY RUN] Would create directory: {mdir}", "INFO")
                else:
                    mdir.mkdir(parents=True, exist_ok=True)
            logger.log(f"Processing multi-part movie: {movie} ({len(files)} parts)", "INFO")
            ordered = sorted(files, key=lambda p: get_movie_part_sort_key(p.name))
            part = 1
            for src in ordered:
                out_path = mdir / f"{movie} - part{part}.mp4"
                logger.log(f"Encoding part {part} of {movie}: {src.name} -> {out_path.name}", "INFO")
                if out_path.exists() and not force:
                    logger.log(f"Skipping already exists: {out_path} (use --force to overwrite)", "WARNING")
                    ok += 1
                    group_ok = True
                    record_source(movie, src)
                elif dry_run:
                    ok += 1
                    group_ok = True
                    record_source(movie, src)
                else:
                    res = invoke_encode(src, out_path, preset_json, preset_name, handbrake,
                                        logger, cache, dry_run=False, force_x265=force_x265,
                                        description=f"part {part} of {movie}")
                    if res["success"]:
                        ok += 1
                        group_ok = True
                        record_source(movie, src)
                    else:
                        fail += 1
                        failures.append({"file": str(src), "type": f"Movie (Part {part})",
                                         "exit": res["exit_code"], "error": res["error"]})
                part += 1

        # Copy to FinalDest (sequential on Linux; PS1 used background Start-Job)
        if group_ok and final_dest:
            local = (output_dir / movie) if use_sub else (output_dir / f"{movie}.mp4")
            dest = (final_dest / movie) if use_sub else (final_dest / f"{movie}.mp4")
            if dry_run:
                logger.log(f"[DRY RUN] Would copy '{local}' -> '{dest}'", "INFO")
            else:
                if copy_to_final(local, dest, logger):
                    if not keep_local:
                        try:
                            if local.is_file():
                                local.unlink()
                            elif local.is_dir():
                                shutil.rmtree(local)
                        except Exception as e:
                            logger.log(f"Warning: cleanup of {local} failed: {e}", "WARNING")
                    # Archive sources
                    if not no_archive and archive_dir and movie in movie_sources:
                        _archive(movie, movie_sources[movie], group_totals.get(movie, len(movie_sources[movie])),
                                mode, archive_dir, force, logger)
                else:
                    logger.log(f"Copy failed for {movie} — local files kept at {output_dir} for retry.", "WARNING")

    logger.log("========== ENCODING COMPLETE ==========", "INFO")
    if dry_run:
        logger.log("DRY RUN - No files were actually encoded", "WARNING")
    logger.log(f"Successful: {ok}", "SUCCESS")
    if skipped:
        logger.log(f"Skipped {len(skipped)} extra(s) — pass --include-extras to encode", "WARNING")
    logger.log(f"Failed: {fail}", "ERROR" if fail else "INFO")
    for fl in failures:
        logger.log(f"File: {fl['file']} | Type: {fl['type']} | Exit: {fl['exit']} | Error: {fl['error']}", "ERROR")
    if not dry_run and not keep_local and not failures:
        try:
            if output_dir.exists() and not any(output_dir.iterdir()):
                output_dir.rmdir()
                logger.log(f"Cleaned up local temp directory: {output_dir}", "INFO")
        except Exception as e:
            logger.log(f"Warning: could not clean {output_dir}: {e}", "WARNING")
    return 1 if (fail and not dry_run) else 0


def _archive(movie: str, sources: list[Path], total: int, mode: str,
             archive_dir: Path, force: bool, logger: Logger) -> None:
    archive_dir.mkdir(parents=True, exist_ok=True)
    all_ok = len(sources) == total
    if mode == "Nested" and all_ok and sources:
        src_dir = sources[0].parent
        dest_dir = archive_dir / src_dir.name
        if dest_dir.exists() and not force:
            logger.log(f"Archive destination already exists, skipping: {dest_dir} (use --force to overwrite)", "WARNING")
            return
        try:
            shutil.move(str(src_dir), str(dest_dir))
            logger.log(f"Archived source directory: {src_dir} -> {dest_dir}", "INFO")
        except Exception as e:
            logger.log(f"Failed to archive directory {src_dir} -> {dest_dir}: {e}", "WARNING")
        return
    if not all_ok:
        logger.log(f"Partial encode for '{movie}' ({len(sources)}/{total} files) — archiving individual files", "WARNING")
    sub = archive_dir / movie
    sub.mkdir(parents=True, exist_ok=True)
    for src in sources:
        if not src.exists():
            continue
        dest = sub / src.name
        if dest.exists() and not force:
            logger.log(f"Archive destination already exists, skipping: {dest} (use --force to overwrite)", "WARNING")
            continue
        try:
            shutil.move(str(src), str(dest))
            logger.log(f"Archived source: {src} -> {dest}", "INFO")
        except Exception as e:
            logger.log(f"Failed to archive {src} -> {dest}: {e}", "WARNING")
