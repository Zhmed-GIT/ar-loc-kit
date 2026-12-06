# Android APK Localization Prompt (Laptop or Termux)

```text
Base APK Path: [PUT FULL PATH TO game.apk]
Keystore Path: [PUT FULL PATH TO release.jks]
Translation Mode: [auto | manual]
Intro Video: [skip | subtitles | inpaint]
Splash Logo: [skip | replace-slot] (Logo image path: [NONE])
Subtitle Vertical Offset: [12%]

Follow AGENTS.md and SKILL.md:
1. Extract and inspect the APK structure without modifying the original base APK.
2. Handle translations according to my chosen Translation Mode, shape Arabic via `arlockit/ar_text.py`, and check fonts via `arlockit font-check` / `arlockit font-verify`.
3. Apply my requested subtitle offset, splash logo, or intro video preference only (never cover the original Studio logo unless asked).
4. Repack using `arlockit pack-apk` so `.mp4`, `.so`, and `resources.arsc` stay uncompressed (`ZIP_STORED`), aligned with `zipalign -p 4`, signed with `apksigner`, and verified via `apksigner verify --verbose`.
```
