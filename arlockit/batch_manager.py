from __future__ import annotations

import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .ar_text import ENGINE_TOKEN_RE

CJK_RE = re.compile(r"[\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF]")
STRAY_LATIN_RE = re.compile(r"\b[A-Za-z]{3,}\b")


@dataclass
class QAReport:
    total_items: int = 0
    empty_count: int = 0
    tag_mismatch_count: int = 0
    cjk_leak_count: int = 0
    latin_warnings: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return (
            self.empty_count == 0
            and self.tag_mismatch_count == 0
            and self.cjk_leak_count == 0
        )


def export_batches(
    batches: dict[str, list[dict[str, Any]]],
    export_dir: Path | str,
    zip_out: Path | str | None = None,
    metadata: dict[str, Any] | None = None,
) -> tuple[Path, Path | None]:
    """
    Export raw or translated batches into a structured folder with manifest.json
    and an optional .zip archive (ideal for manual translation or backup).
    """
    out_dir = Path(export_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = {"version": 1, "meta": metadata or {}, "files": []}
    for rel_path, records in sorted(batches.items()):
        target = out_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["files"].append({"path": rel_path, "count": len(records)})

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    out_zip: Path | None = None
    if zip_out:
        out_zip = backup_directory_zip(out_dir, zip_out)

    return out_dir, out_zip


def backup_directory_zip(source_dir: Path | str, output_zip: Path | str) -> Path:
    src = Path(source_dir).resolve()
    dst = Path(output_zip).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(src.rglob("*")):
            if f.is_file():
                zf.write(f, arcname=f.relative_to(src).as_posix())
    return dst


def mirror_locale_folders(
    base_dir: Path | str,
    source_suffix: str = "_ENG",
    target_suffix: str = "_GBR",
) -> int:
    """Mirror translated strings from primary regional folders (e.g., *_ENG) to duplicates (*_GBR)."""
    root = Path(base_dir).resolve()
    mirrored = 0

    for src_folder in sorted(root.iterdir()):
        if not src_folder.is_dir() or not src_folder.name.endswith(source_suffix):
            continue
        dst_folder = root / (src_folder.name[: -len(source_suffix)] + target_suffix)
        if not dst_folder.is_dir():
            continue

        for src_file in sorted(src_folder.glob("*.json")):
            dst_file = dst_folder / src_file.name
            if not dst_file.exists():
                continue

            src_items = json.loads(src_file.read_text(encoding="utf-8"))
            dst_items = json.loads(dst_file.read_text(encoding="utf-8"))

            if isinstance(src_items, dict) and isinstance(dst_items, dict):
                for item_id, val in src_items.items():
                    if item_id in dst_items and str(val).strip():
                        dst_items[item_id] = val
                        mirrored += 1
            elif isinstance(src_items, list) and isinstance(dst_items, list):
                by_id = {
                    item["id"]: item.get("translated", item.get("text", ""))
                    for item in src_items
                    if isinstance(item, dict) and "id" in item
                }
                for item in dst_items:
                    if not isinstance(item, dict):
                        continue
                    item_id = item.get("id")
                    if item_id in by_id and by_id[item_id]:
                        key = "translated" if "translated" in item else "text"
                        item[key] = by_id[item_id]
                        mirrored += 1

            dst_file.write_text(json.dumps(dst_items, ensure_ascii=False, indent=2), encoding="utf-8")

    return mirrored


def compute_progress(batches_dir: Path | str, output_file: Path | str | None = None) -> dict[str, Any]:
    """Track translation progress across all batches for resumable AI or human workflows."""
    root = Path(batches_dir).resolve()
    summary: dict[str, Any] = {"total_batches": 0, "completed_batches": 0, "total_strings": 0, "translated_strings": 0, "batches": {}}

    for jf in sorted(root.rglob("*.json")):
        if jf.name in {"manifest.json", "progress.json", "glossary.json"}:
            continue
        data = json.loads(jf.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue
        rel = jf.relative_to(root).as_posix()
        done = sum(1 for x in data if str(x.get("translated", "")).strip())
        total = len(data)
        summary["total_batches"] += 1
        summary["total_strings"] += total
        summary["translated_strings"] += done
        if done == total and total > 0:
            summary["completed_batches"] += 1
        summary["batches"][rel] = {"done": done, "total": total}

    if output_file:
        out = Path(output_file).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def run_qa(
    batches_dir: Path | str,
    allowed_latin_terms: set[str] | None = None,
) -> QAReport:
    """Audit translation batches for empty entries, tag/placeholder mismatches, and CJK leaks."""
    root = Path(batches_dir).resolve()
    allowed = {t.lower() for t in (allowed_latin_terms or set())}
    report = QAReport()

    for json_file in sorted(root.rglob("*.json")):
        if json_file.name in {"manifest.json", "progress.json", "glossary.json"}:
            continue
        data = json.loads(json_file.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue

        for entry in data:
            report.total_items += 1
            item_id = entry.get("id", "<unknown>")
            src = str(entry.get("source", ""))
            dst = str(entry.get("translated", "")).strip()

            if not dst:
                report.empty_count += 1
                report.errors.append(f"[EMPTY] {json_file.name}:{item_id}")
                continue

            src_tags = ENGINE_TOKEN_RE.findall(src)
            dst_tags = ENGINE_TOKEN_RE.findall(dst)
            if sorted(src_tags) != sorted(dst_tags):
                report.tag_mismatch_count += 1
                report.errors.append(
                    f"[TAG_MISMATCH] {json_file.name}:{item_id} expected={src_tags} got={dst_tags}"
                )

            cleaned = ENGINE_TOKEN_RE.sub("", dst)
            if CJK_RE.search(cleaned):
                report.cjk_leak_count += 1
                report.errors.append(f"[CJK_LEAK] {json_file.name}:{item_id}")

            for word in STRAY_LATIN_RE.findall(cleaned):
                if word.lower() not in allowed:
                    report.latin_warnings += 1
                    break

    return report
