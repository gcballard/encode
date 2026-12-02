"""Shared helpers: logging, HandBrake probe, preset validation, PAR scan, encode with x265 fallback."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

VALID_LEVELS = ("INFO", "ERROR", "SUCCESS", "WARNING")

HW_FALLBACK_RE = re.compile(
    r"(?i)(amf|vce|vcn|vaapi|nvenc|nvdec|qsv|CUDA|h265|timeout|encoder not found|not available|no hw)"
)


class Logger:
    def __init__(self, log_file: Path):
        self.log_file = log_file
        log_file.parent.mkdir(parents=True, exist_ok=True)

    def log(self, message: str, level: str = "INFO") -> None:
        if level not in VALID_LEVELS:
            level = "INFO"
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] [{level}] {message}"
        print(line, flush=True)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def default_handbrake() -> str:
    for candidate in ("/usr/bin/HandBrakeCLI", "/usr/bin/handbrakecli"):
        if Path(candidate).exists():
            return candidate
    found = shutil.which("HandBrakeCLI") or shutil.which("handbrakecli")
    return found or "HandBrakeCLI"


def check_handbrake(path: str, logger: Logger) -> None:
    resolved = shutil.which(path) or (path if Path(path).exists() else None)
    if not resolved:
        logger.log(f"ERROR: HandBrake CLI not found at '{path}'. Verify HandBrake is installed and in PATH.", "ERROR")
        raise SystemExit(1)
    logger.log(f"Found HandBrake at: {resolved}", "INFO")


def get_available_encoders(handbrake_path: str) -> set[str]:
    """Parse `HandBrakeCLI --help` encoder list. Returns lowercase encoder tokens."""
    try:
        proc = subprocess.run(
            [handbrake_path, "--help"], capture_output=True, text=True, timeout=30
        )
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    except Exception:
        return set()
    # Encoder block follows "-e, --encoder"; collect known tokens anywhere in help.
    tokens = set()
    for m in re.finditer(r"(?i)\b(vce_h265|vce_h264|nvenc_h265|nvenc_h264|qsv_h265|qsv_h264|qsv_av1|svt_av1\w*|x264\w*|x265\w*|vp9\w*|mpeg[24]|theora|ffv1|av1)\b", text):
        tokens.add(m.group(1).lower())
    # Help output on this box lists: svt_av1, x264, x265, mpeg4, mpeg2, VP9, theora
    return tokens


def load_preset(preset_json: Path, preset_name: str, logger: Logger) -> dict:
    if not preset_json.exists():
        logger.log(f"ERROR: Preset JSON file '{preset_json}' does not exist.", "ERROR")
        raise SystemExit(1)
    try:
        data = json.loads(preset_json.read_text(encoding="utf-8"))
        presets = data.get("PresetList", [])
        names = [p.get("PresetName") for p in presets]
        if preset_name not in names:
            logger.log(f"ERROR: Preset '{preset_name}' not found in '{preset_json}'. Available: {', '.join(names)}", "ERROR")
            raise SystemExit(1)
        for p in presets:
            if p.get("PresetName") == preset_name:
                return p
    except SystemExit:
        raise
    except Exception as e:
        logger.log(f"ERROR: Could not parse preset JSON '{preset_json}': {e}", "ERROR")
        raise SystemExit(1)
    raise SystemExit(1)


def needs_software_fallback(preset_encoder: str, available: set[str]) -> bool:
    """True when the preset's encoder is not in this HandBrake build."""
    if not preset_encoder:
        return False
    return preset_encoder.lower() not in available


def get_source_par(input_file: Path, handbrake_path: str, cache: dict, logger: Logger) -> str | None:
    key = str(input_file.parent)
    if key in cache:
        return cache[key]
    try:
        proc = subprocess.run(
            [handbrake_path, "-i", str(input_file), "--scan", "--title", "1"],
            capture_output=True, text=True, timeout=120,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode != 0:
            logger.log(f"Warning: Could not scan source aspect ratio for {input_file} (exit code: {proc.returncode}). Continuing without an override.", "WARNING")
            cache[key] = None
            return None
        m = re.search(r"pixel aspect:\s*(\d+)\s*/\s*(\d+)", out)
        if not m:
            m = re.search(r"using bitstream PAR\s+(\d+):(\d+)", out)
        if m and int(m.group(1)) > 0 and int(m.group(2)) > 0:
            result = f"{int(m.group(1))}:{int(m.group(2))}"
            cache[key] = result
            return result
    except Exception as e:
        logger.log(f"Warning: PAR scan failed for {input_file}: {e}", "WARNING")
        cache[key] = None
        return None
    logger.log(f"Warning: Could not detect a valid source aspect ratio for {input_file}. Continuing without an override.", "WARNING")
    cache[key] = None
    return None


def build_args(input_file: Path, output: Path, preset_json: Path, preset_name: str,
               par: str | None = None, use_x265: bool = False) -> list[str]:
    args = ["-i", str(input_file), "-o", str(output),
            "--preset-import-file", str(preset_json), "--preset", preset_name]
    # Always pass an explicit PAR. The preset's auto-PAR resolves to 1:0,
    # which crashes the Linux AMF encoder (SIGFPE, exit -8); 1:1 is the
    # safe default for progressive HD sources.
    args += ["--pixel-aspect", par or "1:1"]
    if use_x265:
        # Preset files targeting HW encoders (e.g. vce_h265) carry an
        # encoder preset name like "quality" that libx265 rejects.
        args += ["--encoder-preset", "slow"]
    if use_x265:
        args += ["-e", "x265"]
    return args


def preview_cmd(handbrake_path: str, args: list[str]) -> str:
    parts = []
    for a in args:
        parts.append(f'"{a}"' if re.search(r"\s", a) else a)
    return f"{handbrake_path} {' '.join(parts)}"


def invoke_encode(input_file: Path, output: Path, preset_json: Path, preset_name: str,
                  handbrake_path: str, logger: Logger, cache: dict,
                  dry_run: bool = False, force_x265: bool = False,
                  description: str = "") -> dict:
    """Encode once. Falls back to software x265 when HW encoder is missing/fails."""
    par = None
    if not dry_run:
        par = get_source_par(input_file, handbrake_path, cache, logger)
        if par and par != "1:1":
            logger.log(f"Detected source pixel aspect ratio {par} for {input_file.name}", "INFO")

    if force_x265:
        use_sw = True
        if not dry_run:
            logger.log(f"Preset encoder unavailable in this HandBrake build — using software x265 for {description or input_file.name}", "WARNING")
    else:
        use_sw = False

    args = build_args(input_file, output, preset_json, preset_name, par, use_sw)

    if dry_run:
        logger.log(f"[DRY RUN] Would execute: {preview_cmd(handbrake_path, args)}", "INFO")
        return {"success": True, "fallback": False, "exit_code": 0, "error": ""}

    logger.log(f"Attempt 1/2: Encoding {'with x265 software fallback ' if use_sw else f'with preset {preset_name} '}{description or input_file.name}".strip(), "INFO")
    proc = subprocess.run([handbrake_path] + args, capture_output=True, text=True)
    for line in ((proc.stdout or "") + "\n" + (proc.stderr or "")).splitlines():
        if line.strip():
            logger.log(line, "INFO")

    if proc.returncode == 0:
        logger.log(f"Successfully encoded: {description or output}", "SUCCESS")
        return {"success": True, "fallback": use_sw, "exit_code": 0, "error": ""}

    if use_sw:
        # Already on software and still failing — no second retry.
        logger.log(f"Failed to encode - Exit code: {proc.returncode}", "ERROR")
        _cleanup_partial(output)
        return {"success": False, "fallback": True, "exit_code": proc.returncode,
                "error": f"HandBrake returned exit code {proc.returncode}"}

    # HW attempt failed: retry with x265 when the failure looks HW-related,
    # or when the preset encoder was never in this build (covers Arch stock CLI).
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    hw_like = bool(HW_FALLBACK_RE.search(combined)) or proc.returncode in (-1073741676, 139, 134)
    if not hw_like:
        # Unknown failure still gets one software retry — cheap and matches
        # the PS1 intent (preset silently ruins every encode otherwise).
        logger.log(f"Encode failed (exit {proc.returncode}), retrying once with software x265...", "WARNING")
    else:
        logger.log(f"HandBrake HW encode failed (exit code {proc.returncode}). Retrying with software x265 encoder...", "WARNING")
    _cleanup_partial(output)

    fb_args = build_args(input_file, output, preset_json, preset_name, par, True)
    logger.log("Attempt 2/2: Encoding with x265 software encoder fallback", "INFO")
    proc2 = subprocess.run([handbrake_path] + fb_args, capture_output=True, text=True)
    for line in ((proc2.stdout or "") + "\n" + (proc2.stderr or "")).splitlines():
        if line.strip():
            logger.log(line, "INFO")
    if proc2.returncode == 0:
        logger.log(f"Successfully encoded with x265 fallback: {description or output}", "SUCCESS")
        return {"success": True, "fallback": True, "exit_code": 0, "error": ""}
    logger.log(f"Failed to encode with x265 fallback - Exit code: {proc2.returncode}", "ERROR")
    _cleanup_partial(output)
    return {"success": False, "fallback": True, "exit_code": proc2.returncode,
            "error": f"Failed with x265 fallback (exit code {proc2.returncode})"}


def _cleanup_partial(output: Path) -> None:
    try:
        if output.exists():
            output.unlink()
    except Exception:
        pass


def relative_display(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except Exception:
        return str(path)
