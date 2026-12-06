Ar-loc-kit

An open-source, cross-platform Python toolkit and AI-agent framework for localizing PC, Console, and Mobile video games into Arabic.


Runs natively on Windows, macOS, Linux, and Android (Termux)—standalone from your terminal or paired with Claude Code, Antigravity CLI, OpenCode, Cursor, or Codex CLI.


Key Features


Strong-RTL Sentinel BiDi Shaping (ar_text.py): Protects %s, {player_name}, SmartFormat plurals, KAG tags ([if exp="..."], [center_pos text="..."]), RPG Maker codes (\C[1]), and paired rich-text tags (<color=...>...</color>) so variables stay in exact visual RTL order and markup parsers never break. Wraps lines logically before BiDi.

Arabic Font Engineering (font_tools.py): Audits TTF/OTF Arabic coverage, repairs missing isolated Presentation Forms-B (U+FE80..U+FEF1) to eliminate broken squares (□), verifies 100% of translated glyphs before building, and merges OFL Arabic fallback fonts.

User-Driven Workflows (batch_manager.py, config.py): Choose auto (AI + glossary + resumable progress), manual (export raw batches + ZIP + manifest.json), or hybrid mode; mirror duplicate regional locales (_ENG → _GBR); enforce automated QA (empty=0, tag_mismatch=0, cjk=0).

SHA-256 Backups & Safe Asset Patching (assets_patch.py): Automatic .orig backups with backup_manifest.json checksums, case-insensitive path lookup, and safe Unity texture patching.

Optional Cutscene Inpainting (video_inpaint.py): Harmonic Laplacian diffusion + vertical gradient inpainting and multi-threaded FFmpeg muxing (libx264, h264_qsv, hevc_qsv, h264_nvenc, h264_videotoolbox).

Multi-Platform Packers (packers.py):
PC: Reversible patch ZIPs with one-click Install-Arabic.bat / Uninstall-Arabic.bat (Windows) and .sh (Linux/macOS).
Consoles: Clean override trees for Nintendo Switch (Atmosphere LayeredFS), PS Vita (rePatch), PS3/PS4/Retro.
Mobile: Streaming Android APK repacker preserving ZIP_STORED alignment for .mp4/.so/resources.arsc + zipalign + apksigner verify --verbose.



Installation on Laptop / PC

Windows (PowerShell / VS Code)

git clone https://github.com/Zhmed-GIT/ar-loc-kit.git
cd ar-loc-kit
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[all]"
arlockit --help

(Optional: install FFmpeg for video inpainting, and Android SDK build-tools if repacking APKs on Windows.)


macOS / Linux

git clone https://github.com/Zhmed-GIT/ar-loc-kit.git
cd ar-loc-kit
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[all]"
arlockit --help

Android (Termux)

pkg update && pkg install python ffmpeg zipalign apksigner git
git clone https://github.com/Zhmed-GIT/ar-loc-kit.git
cd ar-loc-kit
pip install -e .
pip install python-bidi-android==0.6.11 UnityPy==1.25.4


Using with AI Coding Agents on Your Laptop


Open the cloned Ar-loc-kit folder in Claude Code, Antigravity CLI, OpenCode, or Cursor.

The agent automatically reads CLAUDE.md, AGENTS.md, and SKILL.md.

Copy one of the ready-to-use templates from prompts/, fill in your game path and preferences (auto vs manual, intro video, splash logo, subtitle offset), and send it.



CLI Quickstart

# 1. Initialize a project config
arlockit init "MyGame" --platform pc --engine unity --translation-mode auto --intro-mode skip

# 2. Inspect & repair an Arabic font before building
arlockit font-check ./fonts/game.ttf
arlockit font-repair ./fonts/game.ttf ./work/game_repaired.ttf
arlockit font-verify ./work/game_repaired.ttf ./work/batches

# 3. Track progress, mirror ENG->GBR, and run QA
arlockit progress ./work/batches
arlockit mirror ./work/batches --src _ENG --dst _GBR
arlockit qa ./work/batches

# 4. Verify SHA-256 original backups
arlockit verify-backups --backup-dir ./work/backups

# 5. Build platform output
# PC patch ZIP with reversible Install/Uninstall scripts:
arlockit pack-patch --target pc --with-installer --overrides-json ./work/overrides.json --out ./output/MyGame_AR_PC.zip

# Nintendo Switch Atmosphere LayeredFS patch ZIP:
arlockit pack-patch --target switch --title-id 0100XXXXXXXXXXXX --overrides-json ./work/overrides.json --out ./output/MyGame_AR_Switch.zip

# PS Vita rePatch ZIP:
arlockit pack-patch --target psvita --title-id PCSE00000 --overrides-json ./work/overrides.json --out ./output/MyGame_AR_Vita.zip

# Android signed APK:
arlockit pack-apk --base-apk ./input/game.apk --overrides-json ./work/overrides.json --out ./output/MyGame_AR.apk --ks ./work/release.jks --ks-pass YOUR_PASS

Console Extraction Companion Tools

Ar-loc-kit operates on extracted game folders and outputs clean patch trees without redistributing copyrighted ROMs. Common community unpackers include:



Nintendo Switch (.nsp/.xci): nstool / hactool

PS4 (.pkg): shadPKG / PS4 PKG Tool

PS3 (.iso/.pkg): RPCS3 / PS3 Decrypter

PS Vita (.vpk): VitaShell / rePatch

Unity / Godot / GameMaker: UnityPy, AssetRipper, msdf-atlas-gen, GDRETools, UndertaleModTool


Running Tests

python -m unittest discover -s tests -v

License

MIT License — see LICENSE. Free for personal, community, and commercial use. This repository provides localization tooling only and never distributes copyrighted game files or ROMs.

