# Console Localization Prompt (Switch / PS Vita / PS3 / PS4)

```text
Extracted Game Data Path: [PUT FULL PATH TO EXTRACTED ROMFS / GAME FOLDER]
Target Console: [switch | psvita | ps3 | ps4]
Title ID: [e.g. 0100XXXXXXXXXXXX or PCSE00000]
Translation Mode: [auto | manual]

Follow AGENTS.md and SKILL.md:
1. Inspect the extracted console files, detect the engine/font/text formats, and back up originals with SHA-256 verification.
2. Audit and repair/merge Arabic fonts using `arlockit font-check` / `arlockit font-repair`.
3. Extract or translate batches according to my Translation Mode, run `arlockit qa` + `arlockit font-verify`, and apply strong-RTL sentinel shaping via `arlockit/ar_text.py`.
4. Package ONLY modified override files into a clean redistributable patch ZIP using `arlockit pack-patch --target [switch|psvita|custom] --title-id [TITLE_ID]`.
```
