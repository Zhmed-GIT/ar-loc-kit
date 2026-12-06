from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

MANIFEST_FILENAME = "backup_manifest.json"


def sha256_file(path: Path | str, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file using streaming reads."""
    h = hashlib.sha256()
    with Path(path).resolve().open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def resolve_case_insensitive(path: Path | str) -> Path:
    """Resolve file paths even when filename casing differs on Linux/macOS/Android."""
    p = Path(path)
    if p.exists():
        return p.resolve()
    parent = p.parent.resolve()
    if parent.is_dir():
        target = p.name.lower()
        for child in parent.iterdir():
            if child.name.lower() == target:
                return child.resolve()
    raise FileNotFoundError(f"File not found (case-insensitive check): {p}")


def _load_manifest(backup_dir: Path) -> dict:
    mf = backup_dir / MANIFEST_FILENAME
    if mf.exists():
        return json.loads(mf.read_text(encoding="utf-8"))
    return {"version": 1, "entries": {}}


def _save_manifest(backup_dir: Path, manifest: dict) -> None:
    mf = backup_dir / MANIFEST_FILENAME
    mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def backup_file_once(target_file: Path | str, backup_dir: Path | str) -> Path:
    """Create a one-time .orig backup and record its SHA-256 digest in backup_manifest.json."""
    src = Path(target_file).resolve()
    bk_dir = Path(backup_dir).resolve()
    bk_dir.mkdir(parents=True, exist_ok=True)

    # Disambiguate backups cleanly while keeping readable filenames
    backup_path = bk_dir / f"{src.name}.orig"
    manifest = _load_manifest(bk_dir)
    key = str(src)

    if key in manifest["entries"]:
        existing = bk_dir / manifest["entries"][key]["backup_name"]
        if existing.exists():
            return existing

    # Avoid clobbering a different file that shares the same basename
    if backup_path.exists():
        suffix = hashlib.sha256(key.encode("utf-8")).hexdigest()[:8]
        backup_path = bk_dir / f"{src.stem}_{suffix}{src.suffix}.orig"

    shutil.copy2(src, backup_path)
    manifest["entries"][key] = {
        "original_path": key,
        "backup_name": backup_path.name,
        "sha256": sha256_file(backup_path),
        "size_bytes": backup_path.stat().st_size,
        "backed_up_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_manifest(bk_dir, manifest)
    return backup_path


def verify_backups(backup_dir: Path | str) -> tuple[bool, list[str]]:
    """Verify every backed-up .orig file matches its recorded SHA-256 hash."""
    bk_dir = Path(backup_dir).resolve()
    manifest = _load_manifest(bk_dir)
    issues: list[str] = []

    for orig_key, entry in manifest.get("entries", {}).items():
        bk_file = bk_dir / entry["backup_name"]
        if not bk_file.exists():
            issues.append(f"[MISSING] {bk_file.name} (for {orig_key})")
            continue
        actual = sha256_file(bk_file)
        if actual != entry["sha256"]:
            issues.append(f"[CORRUPTED] {bk_file.name}: expected {entry['sha256'][:12]}, got {actual[:12]}")

    return len(issues) == 0, issues


def restore_file(target_file: Path | str, backup_dir: Path | str) -> Path:
    """Restore an original unmodified asset from backup (verifying SHA-256 if manifested)."""
    dst = Path(target_file).resolve()
    bk_dir = Path(backup_dir).resolve()
    manifest = _load_manifest(bk_dir)
    entry = manifest.get("entries", {}).get(str(dst))

    if entry:
        backup_path = bk_dir / entry["backup_name"]
        if not backup_path.exists():
            raise FileNotFoundError(f"Manifested backup missing: {backup_path}")
        if sha256_file(backup_path) != entry["sha256"]:
            raise ValueError(f"Backup checksum mismatch for {backup_path}; refusing to restore corrupted file.")
    else:
        backup_path = bk_dir / f"{dst.name}.orig"
        if not backup_path.exists():
            raise FileNotFoundError(f"Backup not found: {backup_path}")

    shutil.copy2(backup_path, dst)
    return dst


def restore_all_backups(backup_dir: Path | str) -> list[Path]:
    """Restore every original file recorded in backup_manifest.json."""
    bk_dir = Path(backup_dir).resolve()
    manifest = _load_manifest(bk_dir)
    restored: list[Path] = []
    for orig_key in manifest.get("entries", {}):
        restored.append(restore_file(Path(orig_key), bk_dir))
    return restored


def replace_unity_texture_safe(
    asset_file: Path | str,
    target_texture_name: str,
    replacement_image: Path | str,
    backup_dir: Path | str,
    preserve_aspect: bool = True,
) -> Path:
    """Safely replace a specific Texture2D in a Unity bundle after backing up the original."""
    try:
        import UnityPy
    except ImportError as exc:
        raise RuntimeError("UnityPy is required for Unity texture patching: pip install UnityPy==1.25.4") from exc

    asset_path = Path(asset_file).resolve()
    img_path = resolve_case_insensitive(replacement_image)
    backup_file_once(asset_path, backup_dir)

    env = UnityPy.load(str(asset_path))
    replaced = False

    for obj in env.objects:
        if obj.type.name != "Texture2D":
            continue
        data = obj.read()
        if data.m_Name != target_texture_name:
            continue

        orig_w, orig_h = data.m_Width, data.m_Height
        new_img = Image.open(img_path).convert("RGBA")

        if preserve_aspect:
            canvas = Image.new("RGBA", (orig_w, orig_h), (0, 0, 0, 255))
            new_img.thumbnail((orig_w, orig_h), Image.Resampling.LANCZOS)
            offset = ((orig_w - new_img.width) // 2, (orig_h - new_img.height) // 2)
            canvas.paste(new_img, offset)
            data.image = canvas
        else:
            data.image = new_img.resize((orig_w, orig_h), Image.Resampling.LANCZOS)

        data.save()
        replaced = True
        break

    if not replaced:
        raise LookupError(f"Texture2D '{target_texture_name}' not found in {asset_path}")

    asset_path.write_bytes(env.file.save())
    return asset_path
