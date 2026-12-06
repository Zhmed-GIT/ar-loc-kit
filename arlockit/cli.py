from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .assets_patch import replace_unity_texture_safe, restore_all_backups, restore_file, verify_backups
from .batch_manager import backup_directory_zip, compute_progress, mirror_locale_folders, run_qa
from .config import ProjectConfig
from .font_tools import inspect_arabic_font, merge_arabic_fallback, repair_presentation_forms, verify_batches_with_font
from .packers import pack_android_apk, pack_dropin_patch


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="arlockit",
        description="Universal Arabic game localization toolkit (PC, Console, Mobile).",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    # init
    p_init = sub.add_parser("init", help="Create a new project.json with user preferences.")
    p_init.add_argument("game_name")
    p_init.add_argument("--platform", default="pc", choices=["pc", "android", "switch", "psvita", "ps3", "ps4", "console_generic"])
    p_init.add_argument("--engine", default="generic")
    p_init.add_argument("--translation-mode", default="auto", choices=["auto", "manual", "hybrid"])
    p_init.add_argument("--intro-mode", default="skip", choices=["skip", "subtitles", "inpaint"])
    p_init.add_argument("--splash-mode", default="skip", choices=["skip", "append", "replace-slot"])
    p_init.add_argument("--subtitle-offset", type=float, default=0.0, help="Raise bottom subtitles by percentage (e.g. 12.0)")
    p_init.add_argument("--title-id", default="")
    p_init.add_argument("--out", type=Path, default=Path("./project.json"))

    # qa
    p_qa = sub.add_parser("qa", help="Audit all JSON translation batches.")
    p_qa.add_argument("batches_dir", type=Path)
    p_qa.add_argument("--allow-latin", nargs="*", default=[])

    # progress
    p_prog = sub.add_parser("progress", help="Compute translation completion progress.")
    p_prog.add_argument("batches_dir", type=Path)
    p_prog.add_argument("--out", type=Path, default=None)

    # mirror
    p_mir = sub.add_parser("mirror", help="Mirror translated primary locale folders into secondary duplicates.")
    p_mir.add_argument("batches_dir", type=Path)
    p_mir.add_argument("--src", default="_ENG")
    p_mir.add_argument("--dst", default="_GBR")

    # backup
    p_bk = sub.add_parser("backup", help="Archive a translations folder into a ZIP.")
    p_bk.add_argument("source_dir", type=Path)
    p_bk.add_argument("output_zip", type=Path)

    # font-check
    p_fc = sub.add_parser("font-check", help="Inspect a TTF/OTF font for Arabic & Presentation Forms-B coverage.")
    p_fc.add_argument("font_path", type=Path)

    # font-repair
    p_fr = sub.add_parser("font-repair", help="Map missing isolated Presentation Forms-B glyphs (U+FE80..U+FEF1) to base Arabic.")
    p_fr.add_argument("font_path", type=Path)
    p_fr.add_argument("output_font", type=Path)

    # font-verify
    p_fv = sub.add_parser("font-verify", help="Verify all characters in translated JSON batches exist in a font.")
    p_fv.add_argument("font_path", type=Path)
    p_fv.add_argument("batches_dir", type=Path)
    p_fv.add_argument("--no-shape", action="store_true", help="Check raw logical Unicode without reshaping first.")

    # font-merge
    p_fm = sub.add_parser("font-merge", help="Merge a base game font with an OFL Arabic fallback font.")
    p_fm.add_argument("base_font", type=Path)
    p_fm.add_argument("arabic_font", type=Path)
    p_fm.add_argument("output_font", type=Path)

    # splash & backups
    p_sp = sub.add_parser("splash", help="Safely replace a Unity splash Texture2D with SHA-256 backup.")
    p_sp.add_argument("asset_file", type=Path)
    p_sp.add_argument("texture_name")
    p_sp.add_argument("image_path", type=Path)
    p_sp.add_argument("--backup-dir", type=Path, default=Path("./work/backups"))

    p_rs = sub.add_parser("restore", help="Restore an original backed-up asset file.")
    p_rs.add_argument("asset_file", type=Path)
    p_rs.add_argument("--backup-dir", type=Path, default=Path("./work/backups"))

    p_vb = sub.add_parser("verify-backups", help="Verify SHA-256 integrity of all backed-up original assets.")
    p_vb.add_argument("--backup-dir", type=Path, default=Path("./work/backups"))

    p_ra = sub.add_parser("restore-all", help="Restore all original assets recorded in backup_manifest.json.")
    p_ra.add_argument("--backup-dir", type=Path, default=Path("./work/backups"))

    # pack-apk
    p_apk = sub.add_parser("pack-apk", help="Stream-repack, align, sign, and verify an Android APK.")
    p_apk.add_argument("--base-apk", type=Path, required=True)
    p_apk.add_argument("--overrides-json", type=Path, required=True)
    p_apk.add_argument("--out", type=Path, required=True)
    p_apk.add_argument("--ks", type=Path, required=True)
    p_apk.add_argument("--ks-pass", required=True)
    p_apk.add_argument("--ks-alias", default=None)

    # pack-patch (PC / Switch / PS Vita / Console)
    p_pat = sub.add_parser("pack-patch", help="Build a clean drop-in patch ZIP for PC or Console.")
    p_pat.add_argument("--overrides-json", type=Path, required=True)
    p_pat.add_argument("--out", type=Path, required=True)
    p_pat.add_argument("--target", default="pc", choices=["pc", "switch", "psvita", "custom"])
    p_pat.add_argument("--title-id", default="")
    p_pat.add_argument("--prefix", default="")
    p_pat.add_argument("--with-installer", action="store_true", help="Bundle reversible Install/Uninstall scripts (PC target).")

    args = parser.parse_args()

    if args.cmd == "init":
        cfg = ProjectConfig(
            game_name=args.game_name,
            target_platform=args.platform,
            engine=args.engine,
            title_id=args.title_id,
        )
        cfg.translation.mode = args.translation_mode
        cfg.intro_video.mode = args.intro_mode
        cfg.splash_logo.mode = args.splash_mode
        cfg.ui_layout.subtitle_y_offset_pct = args.subtitle_offset
        out = cfg.save(args.out)
        print(f"Created project config: {out}")
        return 0

    if args.cmd == "qa":
        rep = run_qa(args.batches_dir, set(args.allow_latin))
        print(
            f"QA: total={rep.total_items} empty={rep.empty_count} "
            f"tag_mismatch={rep.tag_mismatch_count} cjk={rep.cjk_leak_count} "
            f"latin_warnings={rep.latin_warnings}"
        )
        for err in rep.errors[:30]:
            print(" ", err)
        return 0 if rep.passed else 1

    if args.cmd == "progress":
        summary = compute_progress(args.batches_dir, args.out)
        pct = (summary["translated_strings"] / summary["total_strings"] * 100) if summary["total_strings"] else 0.0
        print(
            f"Progress: {summary['completed_batches']}/{summary['total_batches']} batches | "
            f"{summary['translated_strings']}/{summary['total_strings']} strings ({pct:.1f}%)"
        )
        return 0

    if args.cmd == "mirror":
        count = mirror_locale_folders(args.batches_dir, args.src, args.dst)
        print(f"Mirrored {count} strings from *{args.src} -> *{args.dst}")
        return 0

    if args.cmd == "backup":
        out = backup_directory_zip(args.source_dir, args.output_zip)
        print(f"Saved backup ZIP: {out}")
        return 0

    if args.cmd == "font-check":
        audit = inspect_arabic_font(args.font_path)
        print(f"Font: {audit.font_path}")
        print(f"  Base Arabic:         {audit.base_present}/{audit.base_total}")
        print(f"  Isolated PFB:        {audit.isolated_pfb_present}/{audit.isolated_pfb_total}")
        print(f"  Contextual PFB:      {audit.contextual_pfb_present}/{audit.contextual_pfb_total}")
        print(f"  Needs fallback font: {audit.needs_arabic_fallback}")
        print(f"  Needs PFB repair:    {audit.needs_isolated_repair}")
        print(f"  Ready for reshaped:  {audit.ready_for_reshaped_arabic}")
        return 0 if audit.ready_for_reshaped_arabic else 1

    if args.cmd == "font-repair":
        count = repair_presentation_forms(args.font_path, args.output_font)
        print(f"Repaired {count} isolated Presentation Forms-B cmap entries -> {args.output_font.resolve()}")
        return 0

    if args.cmd == "font-verify":
        missing = verify_batches_with_font(args.font_path, args.batches_dir, shape_first=not args.no_shape)
        if not missing:
            print("OK: 100% of glyphs in translated batches are covered by font.")
            return 0
        print(f"MISSING {len(missing)} glyph(s): " + ", ".join(missing[:40]))
        return 1

    if args.cmd == "font-merge":
        out = merge_arabic_fallback(args.base_font, args.arabic_font, args.output_font)
        print(f"Merged Arabic fallback font -> {out}")
        return 0

    if args.cmd == "splash":
        out = replace_unity_texture_safe(args.asset_file, args.texture_name, args.image_path, args.backup_dir)
        print(f"Updated texture in {out}")
        return 0

    if args.cmd == "restore":
        out = restore_file(args.asset_file, args.backup_dir)
        print(f"Restored original file: {out}")
        return 0

    if args.cmd == "verify-backups":
        ok, issues = verify_backups(args.backup_dir)
        if ok:
            print(f"OK: All SHA-256 backups in {args.backup_dir.resolve()} verified.")
            return 0
        for issue in issues:
            print(" ", issue)
        return 1

    if args.cmd == "restore-all":
        restored = restore_all_backups(args.backup_dir)
        print(f"Restored {len(restored)} original file(s).")
        return 0

    if args.cmd == "pack-apk":
        overrides = json.loads(args.overrides_json.resolve().read_text(encoding="utf-8"))
        out = pack_android_apk(args.base_apk, overrides, args.out, args.ks, args.ks_pass, args.ks_alias)
        print(f"SUCCESS: Signed & verified APK -> {out}")
        return 0

    if args.cmd == "pack-patch":
        overrides = json.loads(args.overrides_json.resolve().read_text(encoding="utf-8"))
        prefix = args.prefix
        if args.target == "switch":
            if not args.title_id:
                raise SystemExit("--title-id is required for --target switch")
            prefix = f"atmosphere/contents/{args.title_id}/romfs"
        elif args.target == "psvita":
            if not args.title_id:
                raise SystemExit("--title-id is required for --target psvita")
            prefix = f"rePatch/{args.title_id}"
        out = pack_dropin_patch(
            overrides,
            args.out,
            prefix=prefix,
            include_pc_installer=args.with_installer and args.target == "pc",
        )
        print(f"SUCCESS: Built patch archive -> {out}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
