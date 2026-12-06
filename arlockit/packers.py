from __future__ import annotations

import shutil
import subprocess
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

UNCOMPRESSED_APK_EXTS = {".mp4", ".ogg", ".wav", ".so", ".arsc", ".obb", ".webm"}


@contextmanager
def optional_wake_lock() -> Iterator[None]:
    """Use Termux wake-lock on Android; harmless no-op on Windows/macOS/Linux."""
    has_wl = shutil.which("termux-wake-lock") is not None
    if has_wl:
        subprocess.run(["termux-wake-lock"], check=False)
    try:
        yield
    finally:
        if has_wl and shutil.which("termux-wake-unlock"):
            subprocess.run(["termux-wake-unlock"], check=False)


def _require_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(
            f"Required tool '{name}' not found in PATH. "
            "Install Android SDK build-tools (PC/macOS/Linux) or `pkg install zipalign apksigner` (Termux)."
        )
    return found


def pack_android_apk(
    base_apk: Path | str,
    overrides: dict[str, Path | str],
    output_apk: Path | str,
    keystore: Path | str,
    ks_pass: str,
    ks_alias: str | None = None,
    align_bytes: int = 4,
) -> Path:
    """Stream-repack, align (ZIP_STORED for media/.so/arsc), sign, and verify an Android APK."""
    zipalign = _require_tool("zipalign")
    apksigner = _require_tool("apksigner")

    base = Path(base_apk).resolve()
    out = Path(output_apk).resolve()
    ks = Path(keystore).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    resolved_overrides = {k.lstrip("/"): Path(v).resolve() for k, v in overrides.items()}
    raw_apk = out.with_suffix(".raw.apk")
    aligned_apk = out.with_suffix(".aligned.apk")

    try:
        with optional_wake_lock():
            with zipfile.ZipFile(base, "r") as zin, zipfile.ZipFile(raw_apk, "w", allowZip64=True) as zout:
                seen: set[str] = set()
                for info in zin.infolist():
                    name = info.filename
                    if name.startswith("META-INF/") and name.endswith((".SF", ".RSA", ".DSA", ".EC", ".MF")):
                        continue

                    ext = Path(name).suffix.lower()
                    store = (
                        name == "resources.arsc"
                        or ext in UNCOMPRESSED_APK_EXTS
                        or info.compress_type == zipfile.ZIP_STORED
                    )
                    ctype = zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED

                    if name in resolved_overrides:
                        zout.write(resolved_overrides[name], arcname=name, compress_type=ctype)
                    else:
                        new_info = zipfile.ZipInfo(name, date_time=info.date_time)
                        new_info.compress_type = ctype
                        with zin.open(info, "r") as src_stream, zout.open(new_info, "w") as dst_stream:
                            shutil.copyfileobj(src_stream, dst_stream, length=1024 * 1024)
                    seen.add(name)

                for arc_name, src_path in resolved_overrides.items():
                    if arc_name not in seen:
                        ext = Path(arc_name).suffix.lower()
                        ctype = zipfile.ZIP_STORED if ext in UNCOMPRESSED_APK_EXTS else zipfile.ZIP_DEFLATED
                        zout.write(src_path, arcname=arc_name, compress_type=ctype)

            subprocess.run(
                [zipalign, "-f", "-p", "-v", str(align_bytes), str(raw_apk), str(aligned_apk)],
                check=True,
            )

            sign_cmd = [
                apksigner, "sign",
                "--ks", str(ks),
                "--ks-pass", f"pass:{ks_pass}",
                "--out", str(out),
            ]
            if ks_alias:
                sign_cmd.extend(["--ks-key-alias", ks_alias])
            sign_cmd.append(str(aligned_apk))
            subprocess.run(sign_cmd, check=True)
            subprocess.run([apksigner, "verify", "--verbose", str(out)], check=True)
    finally:
        raw_apk.unlink(missing_ok=True)
        aligned_apk.unlink(missing_ok=True)

    return out


def _build_pc_install_bat(rel_paths: list[str]) -> str:
    lines = [
        "@echo off",
        "setlocal enabledelayedexpansion",
        'set "GAME_DIR=%~dp0"',
        'set "PATCH_DIR=%~dp0patch_files"',
        'set "BK_DIR=%~dp0_arabic_backup"',
        'if not exist "%PATCH_DIR%" (echo ERROR: patch_files folder not found. & pause & exit /b 1)',
        'echo Backing up original files to _arabic_backup and installing Arabic patch...',
    ]
    for rel in rel_paths:
        win_rel = rel.replace("/", "\\")
        lines.append(f'if exist "%GAME_DIR%{win_rel}" if not exist "%BK_DIR%\{win_rel}" (')
        lines.append(f'  for %%I in ("%BK_DIR%\{win_rel}") do if not exist "%%~dpI" mkdir "%%~dpI"')
        lines.append(f'  copy /Y "%GAME_DIR%{win_rel}" "%BK_DIR%\{win_rel}" >nul')
        lines.append(")")
        lines.append(f'for %%I in ("%GAME_DIR%{win_rel}") do if not exist "%%~dpI" mkdir "%%~dpI"')
        lines.append(f'copy /Y "%PATCH_DIR%\{win_rel}" "%GAME_DIR%{win_rel}" >nul')
    lines.extend(["echo Done! Arabic localization installed.", "pause"])
    return "\r\n".join(lines) + "\r\n"


def _build_pc_uninstall_bat(rel_paths: list[str]) -> str:
    lines = [
        "@echo off",
        'set "GAME_DIR=%~dp0"',
        'set "BK_DIR=%~dp0_arabic_backup"',
        'if not exist "%BK_DIR%" (echo No _arabic_backup folder found. & pause & exit /b 1)',
        "echo Restoring original game files...",
    ]
    for rel in rel_paths:
        win_rel = rel.replace("/", "\\")
        lines.append(f'if exist "%BK_DIR%\{win_rel}" copy /Y "%BK_DIR%\{win_rel}" "%GAME_DIR%{win_rel}" >nul')
    lines.extend(["echo Done! Original files restored.", "pause"])
    return "\r\n".join(lines) + "\r\n"


def _build_pc_install_sh(rel_paths: list[str]) -> str:
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        'GAME_DIR="$(cd "$(dirname "$0")" && pwd)"',
        'PATCH_DIR="$GAME_DIR/patch_files"',
        'BK_DIR="$GAME_DIR/_arabic_backup"',
        'echo "Backing up originals to _arabic_backup and installing Arabic patch..."',
    ]
    for rel in rel_paths:
        lines.append(f'if [ -f "$GAME_DIR/{rel}" ] && [ ! -f "$BK_DIR/{rel}" ]; then')
        lines.append(f'  mkdir -p "$(dirname "$BK_DIR/{rel}")"')
        lines.append(f'  cp -p "$GAME_DIR/{rel}" "$BK_DIR/{rel}"')
        lines.append("fi")
        lines.append(f'mkdir -p "$(dirname "$GAME_DIR/{rel}")"')
        lines.append(f'cp -p "$PATCH_DIR/{rel}" "$GAME_DIR/{rel}"')
    lines.append('echo "Done! Arabic localization installed."')
    return "\n".join(lines) + "\n"


def _build_pc_uninstall_sh(rel_paths: list[str]) -> str:
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        'GAME_DIR="$(cd "$(dirname "$0")" && pwd)"',
        'BK_DIR="$GAME_DIR/_arabic_backup"',
        '[ -d "$BK_DIR" ] || { echo "No _arabic_backup folder found."; exit 1; }',
        'echo "Restoring original game files..."',
    ]
    for rel in rel_paths:
        lines.append(f'[ -f "$BK_DIR/{rel}" ] && cp -p "$BK_DIR/{rel}" "$GAME_DIR/{rel}"')
    lines.append('echo "Done! Original files restored."')
    return "\n".join(lines) + "\n"


def pack_dropin_patch(
    overrides: dict[str, Path | str],
    output_zip: Path | str,
    prefix: str = "",
    include_pc_installer: bool = False,
) -> Path:
    """
    Build a clean, redistributable patch ZIP for PC or Console mods
    (never redistributes untouched base game files).
    Examples:
      - PC:      prefix="" (set include_pc_installer=True for reversible Install/Uninstall scripts)
      - Switch:  prefix="atmosphere/contents/<TITLE_ID>/romfs"
      - PS Vita: prefix="rePatch/<TITLE_ID>"
    """
    out = Path(output_zip).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    clean_prefix = prefix.strip("/")
    rel_paths = [k.lstrip("/") for k in sorted(overrides.keys())]

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if include_pc_installer and not clean_prefix:
            zf.writestr("Install-Arabic.bat", _build_pc_install_bat(rel_paths))
            zf.writestr("Uninstall-Arabic.bat", _build_pc_uninstall_bat(rel_paths))
            zf.writestr("install_arabic.sh", _build_pc_install_sh(rel_paths))
            zf.writestr("uninstall_arabic.sh", _build_pc_uninstall_sh(rel_paths))
            for rel_target, local_file in sorted(overrides.items()):
                src = Path(local_file).resolve()
                rel = rel_target.lstrip("/")
                zf.write(src, arcname=f"patch_files/{rel}")
        else:
            for rel_target, local_file in sorted(overrides.items()):
                src = Path(local_file).resolve()
                rel = rel_target.lstrip("/")
                arcname = f"{clean_prefix}/{rel}" if clean_prefix else rel
                zf.write(src, arcname=arcname)
    return out
