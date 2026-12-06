from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

# Control/script-flow tokens that must NEVER cross sentence boundaries during BiDi:
# - KAG / Kirikiri conditionals & waits: [if exp="..."], [else], [endif], [w], [l], [r], [p]
# - Literal newlines: \n
CONTROL_TOKEN_RE = re.compile(
    r"("
    r"\[(?:if\b[^\]]*|elsif\b[^\]]*|else|endif|w|l|r|p|cm|er|wait\b[^\]]*|eval\b[^\]]*)\]"
    r"|\\n"
    r")"
)

# Inline style tags & value placeholders protected by strong-RTL sentinels during BiDi:
# - Rich text / HTML / Unity TMP: <color=#fff>, </color>, <b>, </b>, <size=24>, <br>
# - BBCode / Ren'Py: [color=#fff], [/color], [b], [/b]
# - RPG Maker: \C[1], \V[2], \N[3], \., \|, \!
# - Printf / C# / Python / SmartFormat (1-level nested braces supported): %s, %.2f, {0}, {count:plural:1|{}}
INLINE_TOKEN_RE = re.compile(
    r"("
    r"</?[A-Za-z][^>]*>"
    r"|\[/[A-Za-z][^\]]*\]"
    r"|\[[A-Za-z][^\]]*\]"
    r"|\\[A-Za-z]+\[\d+\]"
    r"|\\[.|$!><^tr]"
    r"|%(?:\(\w+\))?[-+#0]*\d*(?:\.\d+)?[diouxXeEfFgGcrs%]"
    r"|\{(?:[^{}]|\{[^{}]*\})+\}"
    r")"
)

# Unified pattern used by QA & width measurement to detect all engine tokens:
ENGINE_TOKEN_RE = re.compile(
    r"("
    r"\[[^\]]+\]"
    r"|<[^>]+>"
    r"|\\[A-Za-z]+\[\d+\]"
    r"|\\[.|$!><^ntr]"
    r"|%(?:\(\w+\))?[-+#0]*\d*(?:\.\d+)?[diouxXeEfFgGcrs%]"
    r"|\{(?:[^{}]|\{[^{}]*\})+\}"
    r")"
)

ATTR_TEXT_RE = re.compile(r'(\[(?:center_pos|ruby|text)\b[^\]]*\btext=")([^"]*)("[^\]]*\])')
ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
OPEN_TAG_RE = re.compile(r"^<([A-Za-z][A-Za-z0-9_-]*)(?:[=\s][^>]*)?>$|^\[([A-Za-z][A-Za-z0-9_-]*)(?:[=\s][^\]]*)?\]$")
CLOSE_TAG_RE = re.compile(r"^</([A-Za-z][A-Za-z0-9_-]*)>$|^\[/([A-Za-z][A-Za-z0-9_-]*)\]$")

# Pool of strong-RTL Unicode letters (Hebrew + Syriac + Thaana + Samaritan) unused in Arabic/Latin/CJK.
# Because their Unicode Bidi class is Strong R, python-bidi keeps placeholders in exact RTL reading order.
_RTL_SENTINEL_POOL: tuple[str, ...] = tuple(
    [chr(c) for c in range(0x05D0, 0x05EB)]  # 27 Hebrew letters
    + [chr(c) for c in range(0x0710, 0x072D)]  # 29 Syriac letters
    + [chr(c) for c in range(0x0780, 0x07A6)]  # 38 Thaana letters
    + [chr(c) for c in range(0x0800, 0x0816)]  # 22 Samaritan letters
)


def _get_reshaper():
    try:
        import arabic_reshaper
    except ImportError as exc:
        raise RuntimeError(
            "arabic-reshaper is required for Arabic shaping: pip install arabic-reshaper"
        ) from exc
    return arabic_reshaper


def _get_bidi_display():
    try:
        from bidi.algorithm import get_display
        return get_display
    except ImportError:
        try:
            from bidi import get_display
            return get_display
        except ImportError as exc:
            raise RuntimeError(
                "python-bidi is required for BiDi reordering. "
                "Install with `pip install python-bidi` (Windows/macOS/Linux) "
                "or `pip install python-bidi-android==0.6.11` (Termux ARM64)."
            ) from exc


def contains_arabic(text: str) -> bool:
    return bool(ARABIC_CHAR_RE.search(text))


def _apply_bidi(text: str, base_dir: str = "R") -> str:
    get_display = _get_bidi_display()
    try:
        return get_display(text, base_dir=base_dir)
    except TypeError:
        return get_display(text)


def shape_plain_line(line: str, apply_bidi: bool = True, base_dir: str = "R") -> str:
    """Shape a plain text segment without markup; safely removes CR."""
    cleaned = line.replace("\r", "")
    if not cleaned or not contains_arabic(cleaned):
        return cleaned
    reshaped = _get_reshaper().reshape(cleaned)
    return _apply_bidi(reshaped, base_dir=base_dir) if apply_bidi else reshaped


def _alloc_sentinels(text: str, count: int) -> list[str]:
    available = [ch for ch in _RTL_SENTINEL_POOL if ch not in text]
    if len(available) < count:
        raise ValueError(f"Segment has too many inline tokens ({count}) for sentinel pool.")
    return available[:count]


def _shape_segment_with_sentinels(segment: str, apply_bidi: bool = True, base_dir: str = "R") -> str:
    """
    Shape an inline text segment containing variables/rich tags using strong-RTL sentinels:
    1. Replace inline tokens (%s, {name}, <color=...>, </color>) with strong-RTL sentinels.
    2. Reshape Arabic letters (sentinels do not interfere with letter joining).
    3. Run Unicode BiDi with base_dir="R" so placeholders stay in exact visual RTL order.
    4. Keep paired open/close style tags (<tag>...</tag> and [tag]...[/tag]) in valid parser order
       if BiDi flipped the span's endpoints.
    """
    if not segment or not contains_arabic(segment):
        return segment

    matches = list(INLINE_TOKEN_RE.finditer(segment))
    if not matches:
        return shape_plain_line(segment, apply_bidi=apply_bidi, base_dir=base_dir)

    sentinels = _alloc_sentinels(segment, len(matches))
    sentinel_to_token: dict[str, str] = {}
    rebuilt: list[str] = []
    last_idx = 0

    # Track paired open/close style tags so parsers never receive </tag> before <tag>
    open_stacks: dict[str, list[str]] = {}
    tag_pairs: list[tuple[str, str]] = []

    for m, sent in zip(matches, sentinels):
        rebuilt.append(segment[last_idx : m.start()])
        token = m.group(0)
        rebuilt.append(sent)
        sentinel_to_token[sent] = token
        last_idx = m.end()

        om = OPEN_TAG_RE.match(token)
        cm = CLOSE_TAG_RE.match(token)
        if om:
            tag_name = (om.group(1) or om.group(2)).lower()
            open_stacks.setdefault(tag_name, []).append(sent)
        elif cm:
            tag_name = (cm.group(1) or cm.group(2)).lower()
            stack = open_stacks.get(tag_name)
            if stack:
                open_sent = stack.pop()
                tag_pairs.append((open_sent, sent))

    rebuilt.append(segment[last_idx:])
    masked = "".join(rebuilt)

    reshaped = _get_reshaper().reshape(masked)
    ordered = _apply_bidi(reshaped, base_dir=base_dir) if apply_bidi else reshaped

    # If BiDi flipped a paired tag's endpoints (closing sentinel now precedes opening sentinel),
    # swap the restored open/close strings so the game's markup parser still sees <open>...</close>.
    restore_map = dict(sentinel_to_token)
    for open_sent, close_sent in tag_pairs:
        pos_open = ordered.find(open_sent)
        pos_close = ordered.find(close_sent)
        if pos_open != -1 and pos_close != -1 and pos_close < pos_open:
            restore_map[open_sent], restore_map[close_sent] = (
                restore_map[close_sent],
                restore_map[open_sent],
            )

    return "".join(restore_map.get(ch, ch) for ch in ordered)


def _shape_attr_tag(match: re.Match[str], apply_bidi: bool = True, base_dir: str = "R") -> str:
    prefix, inner, suffix = match.groups()
    return f"{prefix}{shape_plain_line(inner, apply_bidi=apply_bidi, base_dir=base_dir)}{suffix}"


def shape_preserving_tags(text: str, apply_bidi: bool = True, base_dir: str = "R") -> str:
    """
    Shape Arabic while preserving control flow ([if ...], [w], \n), inline rich-text tags,
    and variables (%s, {name}, SmartFormat) in accurate visual RTL order.
    """
    text = text.replace("\r", "")
    text = ATTR_TEXT_RE.sub(lambda m: _shape_attr_tag(m, apply_bidi, base_dir), text)

    parts = CONTROL_TOKEN_RE.split(text)
    out: list[str] = []
    for part in parts:
        if not part:
            continue
        if CONTROL_TOKEN_RE.fullmatch(part):
            out.append(part)
        else:
            out.append(_shape_segment_with_sentinels(part, apply_bidi=apply_bidi, base_dir=base_dir))
    return "".join(out)


def wrap_arabic_by_pixel_width(
    text: str,
    font_path: Path | str,
    font_size: int,
    max_width_px: int,
    align_tag: str | None = None,
    apply_bidi: bool = True,
    base_dir: str = "R",
) -> str:
    """
    Wrap logical Arabic lines against real TTF/OTF glyph widths FIRST,
    then shape and BiDi-reorder each visual line so reading order stays top-to-bottom.
    """
    from PIL import ImageFont

    reshaper = _get_reshaper()
    font = ImageFont.truetype(str(Path(font_path).resolve()), font_size)

    def measure(segment: str) -> float:
        visible = ENGINE_TOKEN_RE.sub("", segment)
        if not visible:
            return 0.0
        shaped = reshaper.reshape(visible) if contains_arabic(visible) else visible
        bbox = font.getbbox(shaped)
        return float(bbox[2] - bbox[0])

    wrapped_lines: list[str] = []
    for para in text.replace("\r", "").split("\n"):
        if not para.strip():
            wrapped_lines.append("")
            continue
        words = para.split(" ")
        current: list[str] = []
        for word in words:
            candidate = " ".join(current + [word])
            if current and measure(candidate) > max_width_px:
                wrapped_lines.append(
                    shape_preserving_tags(" ".join(current), apply_bidi=apply_bidi, base_dir=base_dir)
                )
                current = [word]
            else:
                current.append(word)
        if current:
            wrapped_lines.append(
                shape_preserving_tags(" ".join(current), apply_bidi=apply_bidi, base_dir=base_dir)
            )

    result = "\n".join(wrapped_lines)
    if align_tag:
        tag_name = align_tag.split("=")[0]
        return f"<{align_tag}>{result}</{tag_name}>"
    return result


def process_game_text(
    text: str,
    *,
    font_path: Path | str | None = None,
    font_size: int = 32,
    max_width_px: int = 0,
    rtl_align_prefix: str = "",
    apply_bidi: bool = True,
    base_dir: str = "R",
    custom_hook: Callable[[str], str] | None = None,
) -> str:
    """Run the full Arabic text pipeline for any target game engine."""
    if custom_hook:
        text = custom_hook(text)
    if font_path and max_width_px > 0:
        shaped = wrap_arabic_by_pixel_width(
            text, font_path, font_size, max_width_px, apply_bidi=apply_bidi, base_dir=base_dir
        )
    else:
        shaped = "\n".join(
            shape_preserving_tags(line, apply_bidi=apply_bidi, base_dir=base_dir)
            for line in text.replace("\r", "").split("\n")
        )
    return f"{rtl_align_prefix}{shaped}" if rtl_align_prefix else shaped
