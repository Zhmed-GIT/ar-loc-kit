# Manual Translation — Rebuild After Translating

Use this prompt after you have manually translated the extracted JSON batches:

```text
Translated Batches Path: [PUT FULL PATH TO YOUR TRANSLATED BATCHES FOLDER OR ZIP]
Project Config: [./project.json]

Follow AGENTS.md:
1. Do NOT re-translate or overwrite my manual Arabic translations.
2. If duplicate regional folders exist (e.g., Subs_ENG -> Subs_GBR, Locale_ENG -> Locale_GBR), mirror my translated primary folders automatically using `arlockit mirror`.
3. Run `arlockit qa` and `arlockit font-verify` and report any missing tags, empty entries, or missing font glyphs before building.
4. Shape and wrap Arabic dialogue via `arlockit/ar_text.py`, apply my configured subtitle vertical offset from project.json, inject the files back into the game workspace, and package the final build using `arlockit pack-patch` or `arlockit pack-apk`.
```
