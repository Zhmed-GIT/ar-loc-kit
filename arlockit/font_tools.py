from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .ar_text import ENGINE_TOKEN_RE, shape_preserving_tags

# Base Arabic alphabet (U+0621..U+064A excluding tatweel/marks)
BASE_ARABIC_CODEPOINTS: tuple[int, ...] = (
    0x0621, 0x0622, 0x0623, 0x0624, 0x0625, 0x0626, 0x0627, 0x0628,
    0x0629, 0x062A, 0x062B, 0x062C, 0x062D, 0x062E, 0x062F, 0x0630,
    0x0631, 0x0632, 0x0633, 0x0634, 0x0635, 0x0636, 0x0637, 0x0638,
    0x0639, 0x063A, 0x0641, 0x0642, 0x0643, 0x0644, 0x0645, 0x0646,
    0x0647, 0x0648, 0x0649, 0x064A,
)

# Isolated Presentation Forms-B (emitted by arabic_reshaper) -> Base Unicode codepoint
# Many modern OpenType Arabic fonts omit isolated U+FE80..U+FEF1 entries in cmap,
# causing square boxes (□) for standalone Arabic letters in engines without HarfBuzz.
ISOLATED_PFB_TO_BASE: dict[int, int] = {
    0xFE80: 0x0621,  # HAMZA
    0xFE81: 0x0622,  # ALEF WITH MADDA ABOVE
    0xFE83: 0x0623,  # ALEF WITH HAMZA ABOVE
    0xFE85: 0x0624,  # WAW WITH HAMZA ABOVE
    0xFE87: 0x0625,  # ALEF WITH HAMZA BELOW
    0xFE89: 0x0626,  # YEH WITH HAMZA ABOVE
    0xFE8D: 0x0627,  # ALEF
    0xFE8F: 0x0628,  # BEH
    0xFE93: 0x0629,  # TEH MARBUTA
    0xFE95: 0x062A,  # TEH
    0xFE99: 0x062B,  # THEH
    0xFE9D: 0x062C,  # JEEM
    0xFEA1: 0x062D,  # HAH
    0xFEA5: 0x062E,  # KHAH
    0xFEA9: 0x062F,  # DAL
    0xFEAB: 0x0630,  # THAL
    0xFEAD: 0x0631,  # REH
    0xFEAF: 0x0632,  # ZAIN
    0xFEB1: 0x0633,  # SEEN
    0xFEB5: 0x0634,  # SHEEN
    0xFEB9: 0x0635,  # SAD
    0xFEBD: 0x0636,  # DAD
    0xFEC1: 0x0637,  # TAH
    0xFEC5: 0x0638,  # ZAH
    0xFEC9: 0x0639,  # AIN
    0xFECD: 0x063A,  # GHAIN
    0xFED1: 0x0641,  # FEH
    0xFED5: 0x0642,  # QAF
    0xFED9: 0x0643,  # KAF
    0xFEDD: 0x0644,  # LAM
    0xFEE1: 0x0645,  # MEEM
    0xFEE5: 0x0646,  # NOON
    0xFEE9: 0x0647,  # HEH
    0xFEED: 0x0648,  # WAW
    0xFEEF: 0x0649,  # ALEF MAKSURA
    0xFEF1: 0x064A,  # YEH
}

# Core Presentation Forms-B range (isolated, final, initial, medial + Lam-Alef ligatures)
CONTEXTUAL_PFB_CODEPOINTS: tuple[int, ...] = tuple(range(0xFE80, 0xFEFD))


@dataclass
class FontAudit:
    font_path: str
    base_present: int
    base_total: int
    isolated_pfb_present: int
    isolated_pfb_total: int
    contextual_pfb_present: int
    contextual_pfb_total: int
    missing_base: list[str] = field(default_factory=list)
    missing_isolated_pfb: list[str] = field(default_factory=list)

    @property
    def needs_arabic_fallback(self) -> bool:
        return self.base_present < self.base_total

    @property
    def needs_isolated_repair(self) -> bool:
        return self.base_present > 0 and self.isolated_pfb_present < self.isolated_pfb_total

    @property
    def ready_for_reshaped_arabic(self) -> bool:
        return (
            self.base_present == self.base_total
            and self.isolated_pfb_present == self.isolated_pfb_total
            and self.contextual_pfb_present >= int(self.contextual_pfb_total * 0.90)
        )


def _require_fonttools():
    try:
        from fontTools.ttLib import TTFont
    except ImportError as exc:
        raise RuntimeError("fonttools is required for font inspection/repair: pip install fonttools") from exc
    return TTFont


def inspect_arabic_font(font_path: Path | str) -> FontAudit:
    """Audit a TTF/OTF font for base Arabic letters and Presentation Forms-B coverage."""
    TTFont = _require_fonttools()
    fp = Path(font_path).resolve()
    with TTFont(str(fp)) as font:
        cmap = font.getBestCmap() or {}

    missing_base = [f"U+{cp:04X}" for cp in BASE_ARABIC_CODEPOINTS if cp not in cmap]
    missing_iso = [f"U+{cp:04X}" for cp in ISOLATED_PFB_TO_BASE if cp not in cmap]
    ctx_present = sum(1 for cp in CONTEXTUAL_PFB_CODEPOINTS if cp in cmap)

    return FontAudit(
        font_path=str(fp),
        base_present=len(BASE_ARABIC_CODEPOINTS) - len(missing_base),
        base_total=len(BASE_ARABIC_CODEPOINTS),
        isolated_pfb_present=len(ISOLATED_PFB_TO_BASE) - len(missing_iso),
        isolated_pfb_total=len(ISOLATED_PFB_TO_BASE),
        contextual_pfb_present=ctx_present,
        contextual_pfb_total=len(CONTEXTUAL_PFB_CODEPOINTS),
        missing_base=missing_base,
        missing_isolated_pfb=missing_iso,
    )


def repair_presentation_forms(font_path: Path | str, output_path: Path | str) -> int:
    """
    Fix broken standalone Arabic letters in TTF/OTF fonts by mapping missing isolated
    Presentation Forms-B codepoints (U+FE80..U+FEF1) in Unicode cmap tables to their
    corresponding base Arabic glyphs (U+0621..U+064A).
    """
    TTFont = _require_fonttools()
    src = Path(font_path).resolve()
    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)

    repaired_codepoints: set[int] = set()
    with TTFont(str(src)) as font:
        best_cmap = font.getBestCmap() or {}
        for subtable in font["cmap"].tables:
            if not subtable.isUnicode():
                continue
            for pfb_cp, base_cp in ISOLATED_PFB_TO_BASE.items():
                if pfb_cp not in subtable.cmap:
                    glyph_name = subtable.cmap.get(base_cp) or best_cmap.get(base_cp)
                    if glyph_name:
                        subtable.cmap[pfb_cp] = glyph_name
                        repaired_codepoints.add(pfb_cp)
        font.save(str(dst))

    return len(repaired_codepoints)


def verify_glyph_coverage(
    font_path: Path | str,
    texts: Iterable[str],
    shape_first: bool = True,
) -> list[str]:
    """
    Verify that every printable character in the provided strings exists in the font's cmap.
    Returns a sorted list of missing codepoints formatted as 'U+XXXX (char)'.
    """
    TTFont = _require_fonttools()
    fp = Path(font_path).resolve()
    with TTFont(str(fp)) as font:
        cmap = font.getBestCmap() or {}

    missing: dict[int, str] = {}
    for raw in texts:
        cleaned = ENGINE_TOKEN_RE.sub("", str(raw))
        processed = shape_preserving_tags(cleaned, apply_bidi=False) if shape_first else cleaned
        for ch in processed:
            cp = ord(ch)
            if cp < 0x20 or ch.isspace() or cp in {0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0xFEFF}:
                continue
            if cp not in cmap:
                missing[cp] = ch

    return [f"U+{cp:04X} ({ch})" for cp, ch in sorted(missing.items())]


def verify_batches_with_font(
    font_path: Path | str,
    batches_dir: Path | str,
    shape_first: bool = True,
) -> list[str]:
    """Check every translated string across a JSON batch folder against a target TTF/OTF font."""
    root = Path(batches_dir).resolve()
    texts: list[str] = []
    for jf in sorted(root.rglob("*.json")):
        if jf.name in {"manifest.json", "progress.json", "glossary.json"}:
            continue
        data = json.loads(jf.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict):
                    val = str(entry.get("translated", entry.get("text", ""))).strip()
                    if val:
                        texts.append(val)
        elif isinstance(data, dict):
            for val in data.values():
                s = str(val).strip()
                if s:
                    texts.append(s)
    return verify_glyph_coverage(font_path, texts, shape_first=shape_first)


def merge_arabic_fallback(
    base_font: Path | str,
    arabic_font: Path | str,
    output_path: Path | str,
) -> Path:
    """
    Merge a base game TTF font with an OFL Arabic fallback TTF font (e.g., Noto Sans Arabic / Cairo)
    using fontTools.merge so Latin/UI glyphs stay intact while Arabic glyphs are added.
    Note: Both fonts should share the same outline format (TTF+TTF or OTF+OTF).
    """
    try:
        from fontTools.merge import Merger
    except ImportError as exc:
        raise RuntimeError("fonttools is required for font merging: pip install fonttools") from exc

    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    merger = Merger()
    merged = merger.merge([str(Path(base_font).resolve()), str(Path(arabic_font).resolve())])
    merged.save(str(dst))
    return dst
