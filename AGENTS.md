# Agent Operating Rules (`ar-game-loc-kit`)

Follow these rules whenever localizing any PC, Console, or Mobile game using this repository (via Claude Code, Antigravity, OpenCode, Cursor, Codex, or other coding agents).

## 1. Confirm User Preferences First (Never Assume)
Before modifying files, check `project.json` or ask the user for their preferred mode on these four points:
- **Translation Mode:**
  - `auto`: AI translates batches using `glossary.json` and tracks completion in `work/progress.json`.
  - `manual`: Extract raw source strings into an editable folder + `.zip` archive with `manifest.json` so the user translates them externally, then import and QA them later. Do NOT auto-translate in `manual` mode.
  - `hybrid`: AI translates selected batches/UI while the user edits specific files manually.
- **Intro Videos & Cutscenes:**
  - `skip` (default unless asked): Leave all video files completely untouched.
  - `subtitles`: Replace/inject subtitle tracks only.
  - `inpaint`: Cleanly inpaint original text/credits and render Arabic text/logo over a copy—never overwrite the original source video.
- **Splash & Studio Logos:**
  - `skip` (default): Keep original splash screens untouched.
  - `append` / `replace-slot`: Back up original assets first. Never paint a custom logo on top of the original Studio logo unless the user explicitly asks to replace that specific texture.
- **UI & Subtitle Positioning:**
  - Apply vertical subtitle offsets (e.g., raising bottom subtitles by 10–15% for mobile controls or overscan) only if configured or requested.

## 2. Cross-Platform & Path Safety
- **Use Resolved Absolute Paths:** Always pass fully resolved absolute paths (`Path.resolve()`) to file read/write tools so strict agent sandboxes never reject relative paths.
- **Case-Sensitive File Lookup:** On Linux, macOS, and Android/Termux, verify exact filename casing (`Logo1.jpg` vs `logo1.jpg`) before failing with file-not-found.
- **No Hardcoded OS Paths:** Never hardcode `/storage/emulated/0`, `/data/data/com.termux`, or `C:\Users\...` inside scripts. Always read paths from `project.json` or CLI arguments.

## 3. Translation & Text Integrity
- **Protect Engine Syntax:** Always run Arabic shaping/BiDi through `arlockit/ar_text.py` so engine tags (`[if exp="..."]`, `[center_pos text="..."]`, `<color=...>`, `\c[n]`, `%s`, `{0}`, `\n`) are never reordered or corrupted, and `\r` is stripped safely.
- **Wrap Before BiDi:** Offline line-wrapping against font metrics must happen on logical Arabic text *before* BiDi reordering so lines read top-to-bottom.
- **Avoid Duplicate Regional Work:** When a game contains duplicate locale sets (e.g., `ENG` + `GBR`), translate one primary set and mirror it to secondary sets by string ID via `arlockit mirror`.
- **Target Slot Isolation:** Modify only the target localization language slot; leave untouched reference languages (e.g., Japanese/English) intact when the game supports multiple languages.
- **Mandatory QA Gate:** Run `arlockit qa` before repacking and fix all `empty`, `tag_mismatch`, and unintended `cjk` leaks.

## 4. Performance & Packaging Hygiene
- **Run Heavy Tasks Directly in Shell:** Execute multi-gigabyte APK/ISO/archive repacking and FFmpeg video encoding directly via `arlockit` CLI commands—never stall inside slow LLM reasoning loops for file I/O.
- **Backup Before Mutating:** Save original `.orig` copies of any binary, executable, Unity bundle, or RomFS asset before patching, and export a backup `.zip` of finished translations.
- **Platform-Specific Packaging:**
  - **Android (APK):** Keep `.mp4`, `.ogg`, `.wav`, `.so`, and `resources.arsc` uncompressed (`ZIP_STORED`), run `zipalign -p 4`, sign with `apksigner`, and confirm `apksigner verify --verbose` passes.
  - **PC (Windows/Linux/macOS):** Output non-destructive patch folders/ZIPs preserving the exact relative directory tree so users can drop them into the game directory or mod manager.
  - **Consoles (Switch/PS Vita/PS3/PS4/Retro):** Output clean override trees (e.g., Atmosphere LayeredFS `atmosphere/contents/<TITLE_ID>/romfs/`, Vita rePatch `rePatch/<TITLE_ID>/`, or xdelta/IPS patch files) without redistributing copyrighted base ROMs.
