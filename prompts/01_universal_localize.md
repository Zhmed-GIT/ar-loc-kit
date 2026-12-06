# Universal Game Localization Prompt (PC / Console / Mobile)

Paste this into **Claude Code**, **Antigravity CLI**, **OpenCode**, or **Cursor** inside the `Ar-loc-kit` repository folder:

```text
Game Path: [PUT FULL PATH TO GAME FOLDER, APK, OR EXTRACTED ROMFS HERE]
Platform: [pc | android | switch | psvita | ps3 | ps4]
Translation Mode: [auto | manual | hybrid]
Intro Video: [skip | subtitles | inpaint]
Splash Logo: [skip | append | replace-slot] (Custom logo path if any: [NONE])
Subtitle Vertical Offset: [0% | 12%]
Preferred Arabic Font (optional): [NONE or path to .ttf/.otf]

Follow AGENTS.md and SKILL.md strictly:
1. Inspect the game path, identify the engine and text/font formats, and create project.json via `arlockit init`.
2. Back up any original game files with SHA-256 hashing (`backup_file_once`) before editing.
3. Audit the game's font with `arlockit font-check` (and repair Presentation Forms-B via `arlockit font-repair` or merge an Arabic fallback if needed).
4. Follow my chosen Translation Mode:
   - If `auto`: build glossary.json, translate in resumable batches tracking work/progress.json, mirror duplicate locales (`_ENG` -> `_GBR`), and run `arlockit qa` + `arlockit font-verify`.
   - If `manual`: extract raw English batches + manifest.json + ZIP into ./output/ WITHOUT translating, and stop so I can translate them myself.
5. Shape Arabic via `arlockit/ar_text.py` (strong-RTL sentinels + wrap-before-BiDi) and build the final platform package directly via `arlockit pack-patch` (with `--with-installer` for PC) or `arlockit pack-apk`.
```
