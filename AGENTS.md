# Agent Operating Rules (`Ar-loc-kit`)

Follow these rules whenever localizing any PC, Console, or Mobile game using this repository (via Claude Code, Antigravity CLI, OpenCode, Cursor, Codex CLI, or other coding agents).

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

## 3. Font Engineering, BiDi & Text Integrity
- **Audit Fonts Before Building:** Run `arlockit font-check` on the game's font. If isolated Presentation Forms-B (`U+FE80..U+FEF1`) are missing, run `arlockit font-repair` to prevent broken squares (`□`). Run `arlockit font-verify` against the translated batches before packing.
- **Strong-RTL Sentinel BiDi:** Always shape Arabic through `arlockit/ar_text.py` so variables (`%s`, `{name}`, SmartFormat) stay in exact RTL visual order via strong-RTL sentinels, paired style tags (`<color=...>...</color>`) keep valid open/close order, control tags (`[if ...]`) stay intact, and `` is stripped.
- **Wrap Before BiDi:** Offline pixel-width line-wrapping must run on logical Arabic text *before* BiDi reordering so multi-line dialogue reads top-to-bottom.
- **Avoid Duplicate Regional Work:** When a game contains duplicate locale folders (e.g., `ENG` + `GBR`), translate one primary set and mirror it to secondary sets by ID via `arlockit mirror`.
- **Target Slot Isolation & Mandatory QA:** Modify only the target language slot and run `arlockit qa` until `empty=0`, `tag_mismatch=0`, and unintended `cjk=0`.

## 4. Performance, Backups & Packaging Hygiene
- **Run Heavy Tasks Directly in Shell:** Execute multi-gigabyte APK/ISO/archive repacking and FFmpeg video encoding directly via `arlockit` CLI commands—never stall inside slow LLM reasoning loops for file I/O.
- **SHA-256 Backups Before Mutating:** Always record original assets via `backup_file_once()` (`backup_manifest.json`) and verify integrity with `arlockit verify-backups`.
- **Platform-Specific Packaging:**
  - **Android (APK):** Stream-repack keeping `.mp4`, `.ogg`, `.wav`, `.so`, and `resources.arsc` uncompressed (`ZIP_STORED`), run `zipalign -p 4`, sign with `apksigner`, and confirm `apksigner verify --verbose` passes.
  - **PC (Windows/Linux/macOS):** Build non-destructive patch ZIPs with `--with-installer` so end users get one-click reversible `Install-Arabic.bat` / `Uninstall-Arabic.bat` and `.sh` scripts.
  - **Consoles (Switch/PS Vita/PS3/PS4/Retro):** Output clean override trees (`atmosphere/contents/<TITLE_ID>/romfs/`, `rePatch/<TITLE_ID>/`) without redistributing copyrighted base ROMs.
