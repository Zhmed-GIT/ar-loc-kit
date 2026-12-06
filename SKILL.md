---
name: ar-loc-kit
description: Localize PC, Console (Switch, PS Vita, PS3, PS4), and Mobile (Android APK) games into Arabic with user-chosen translation mode (auto, manual, or hybrid), strong-RTL sentinel BiDi shaping, font glyph repair, optional video inpainting, SHA-256 backups, and reversible patch packaging.
---

# Ar-loc-kit — Universal Arabic Game Localization Skill

Use this skill whenever the user wants to localize a PC, Console, or Android game into Arabic, repair broken/disconnected Arabic game fonts, inspect or repack game strings/assets, or build a clean reversible Arabic patch.

## Mandatory Pre-Flight Check (Ask User Preferences Once)
Before mutating game files, read `project.json` (or ask the user briefly if absent) to confirm:
1. **Translation Mode:** `auto` (AI translates with `glossary.json` + `progress.json`), `manual` (extract raw batches + `.zip` + `manifest.json` without translating), or `hybrid`.
2. **Intro Videos / Cutscenes:** `skip` (default), `subtitles`, or `inpaint` (harmonic/gradient inpainting on a copy).
3. **Splash / Studio Logos:** `skip` (default), `append`, or `replace-slot` (always back up originals first).
4. **Subtitle Vertical Offset:** `0%` (default) or raise by `10–15%` for mobile controls / overscan.

## Core Execution Workflow
1. **Detect Engine & Platform:** Inspect the game folder/APK/RomFS and identify engine (Unity, Unreal, Godot, RPG Maker, Ren'Py, KAG/Kirikiri, GameMaker, custom `.pak`/JSON/CSV). Initialize `project.json` with `arlockit init`.
2. **Back Up Originals First:** Call `backup_file_once()` from `arlockit/assets_patch.py` before modifying any binary, bundle, or executable (records SHA-256 in `backup_manifest.json`).
3. **Font Audit & Repair:** Run `arlockit font-check <font.ttf>`.
   - If `needs_isolated_repair=True`, run `arlockit font-repair <in.ttf> <out.ttf>` to fix missing `U+FE80..U+FEF1` Presentation Forms-B entries.
   - If `needs_arabic_fallback=True`, merge an OFL Arabic font (`arlockit font-merge`) or rebuild the engine's SDF/bitmap atlas (e.g., `TMP_FontAsset` / `msdf-atlas-gen`).
4. **Extract & Translate (Auto or Manual):**
   - Preserve all engine tags, variables (`%s`, `{0}`, SmartFormat), and duplicate-locale relationships (`ENG` -> `GBR` via `arlockit mirror`).
   - Run `arlockit qa <batches_dir>` and `arlockit font-verify <font.ttf> <batches_dir>` until zero critical errors remain.
5. **Shape & Reorder Arabic Safely:** Use `arlockit/ar_text.py` (`process_game_text` / `shape_preserving_tags`), which protects variables via strong-RTL sentinels, keeps paired `<tag>...</tag>` order valid, and wraps lines logically *before* BiDi.
6. **Package Directly in Shell:**
   - **PC:** `arlockit pack-patch --target pc --with-installer ...` (creates reversible `Install-Arabic.bat` / `Uninstall-Arabic.bat` + `.sh`).
   - **Switch / PS Vita:** `arlockit pack-patch --target switch|psvita --title-id <ID> ...`.
   - **Android APK:** `arlockit pack-apk ...` (streams large files, preserves `ZIP_STORED` on `.mp4`/`.so`/`resources.arsc`, runs `zipalign` + `apksigner verify --verbose`).

See `./AGENTS.md` for strict path, case-sensitivity, and safety guardrails, and `./prompts/` for copy-paste starter prompts.
