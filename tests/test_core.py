from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np

from arlockit.ar_text import (
    ENGINE_TOKEN_RE,
    contains_arabic,
    shape_preserving_tags,
)
from arlockit.assets_patch import (
    backup_file_once,
    resolve_case_insensitive,
    restore_all_backups,
    restore_file,
    verify_backups,
)
from arlockit.batch_manager import compute_progress, export_batches, mirror_locale_folders, run_qa
from arlockit.config import ProjectConfig
from arlockit.font_tools import ISOLATED_PFB_TO_BASE
from arlockit.packers import pack_dropin_patch
from arlockit.video_inpaint import inpaint_vertical_gradient


class _IdentityReshaper:
    @staticmethod
    def reshape(text: str) -> str:
        return text


def _simple_rtl_bidi(text: str, base_dir: str = "R") -> str:
    # Deterministic pure-Python reversal for testing sentinel & paired-tag logic
    # even in environments without python-bidi installed.
    return text[::-1]


class TestArLocKit(unittest.TestCase):
    def test_engine_token_regex_preserves_tags_and_ignores_percentages(self) -> None:
        self.assertEqual(
            ENGINE_TOKEN_RE.findall('[if exp="f.a==1"]مرحبا %s[endif]'),
            ['[if exp="f.a==1"]', "%s", "[endif]"],
        )
        self.assertEqual(ENGINE_TOKEN_RE.findall("50% done"), [])
        self.assertEqual(
            ENGINE_TOKEN_RE.findall("لديك {count:plural:عنصر|{} عناصر}"),
            ["{count:plural:عنصر|{} عناصر}"],
        )
        self.assertTrue(contains_arabic("مرحبا بالعالم"))
        self.assertFalse(contains_arabic("Hello World"))

    def test_strong_rtl_sentinel_preserves_placeholder_and_paired_tags(self) -> None:
        with (
            mock.patch("arlockit.ar_text._get_reshaper", return_value=_IdentityReshaper),
            mock.patch("arlockit.ar_text._get_bidi_display", return_value=_simple_rtl_bidi),
        ):
            # 1. Mid-sentence variable stays in visual RTL position
            out_var = shape_preserving_tags("مرحبا {name}!")
            self.assertIn("{name}", out_var)
            # Reversed logically: "!{name} ابحرم"
            self.assertEqual(out_var, "!{name} ابحرم")

            # 2. Paired rich-text tags stay in valid <open>...</close> parser order!
            out_rich = shape_preserving_tags("مرحبا <color=red>صديقي</color>!")
            self.assertEqual(out_rich, "!<color=red>يقيدص</color> ابحرم")

            # 3. KAG control tags stay in exact script execution order
            out_kag = shape_preserving_tags('[if exp="f.a==1"]مرحبا[else]وداعا[endif]')
            self.assertEqual(out_kag, '[if exp="f.a==1"]ابحرم[else]اعادو[endif]')

    def test_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "project.json"
            cfg = ProjectConfig(game_name="Barnyard", target_platform="android", engine="pc_port")
            cfg.translation.mode = "manual"
            cfg.ui_layout.subtitle_y_offset_pct = 12.5
            cfg.save(cfg_path)

            loaded = ProjectConfig.load(cfg_path)
            self.assertEqual(loaded.game_name, "Barnyard")
            self.assertEqual(loaded.translation.mode, "manual")
            self.assertEqual(loaded.ui_layout.subtitle_y_offset_pct, 12.5)

    def test_batch_export_mirror_progress_and_qa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            batches = {
                "Subs_ENG/batch_001.json": [
                    {"id": "1", "source": "Hello %s", "translated": "مرحبا %s"},
                    {"id": "2", "source": "[w]Ready?", "translated": "[w]مستعد؟"},
                ],
                "Subs_GBR/batch_001.json": [
                    {"id": "1", "source": "Hello %s", "translated": ""},
                    {"id": "2", "source": "[w]Ready?", "translated": ""},
                ],
            }
            out_dir, out_zip = export_batches(batches, root / "batches", root / "batches.zip")
            self.assertTrue((out_dir / "manifest.json").exists())
            self.assertTrue(out_zip and out_zip.exists())

            mirrored = mirror_locale_folders(out_dir, "_ENG", "_GBR")
            self.assertEqual(mirrored, 2)

            prog = compute_progress(out_dir)
            self.assertEqual(prog["completed_batches"], 2)
            self.assertEqual(prog["translated_strings"], 4)

            qa = run_qa(out_dir)
            self.assertTrue(qa.passed)
            self.assertEqual(qa.empty_count, 0)
            self.assertEqual(qa.tag_mismatch_count, 0)

    def test_sha256_backup_verify_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = root / "Logo1.jpg"
            img.write_bytes(b"ORIGINAL_CONTENT")
            found = resolve_case_insensitive(root / "logo1.jpg")
            self.assertEqual(found.name, "Logo1.jpg")

            bk_dir = root / "backups"
            backup_file_once(img, bk_dir)
            ok, issues = verify_backups(bk_dir)
            self.assertTrue(ok)
            self.assertEqual(issues, [])

            img.write_bytes(b"MODIFIED_CONTENT")
            restored = restore_all_backups(bk_dir)
            self.assertEqual(len(restored), 1)
            self.assertEqual(img.read_bytes(), b"ORIGINAL_CONTENT")

    def test_font_pfb_mapping_integrity(self) -> None:
        # Ensure all 36 isolated Presentation Forms-B map to valid Arabic base codepoints
        self.assertEqual(len(ISOLATED_PFB_TO_BASE), 36)
        self.assertEqual(ISOLATED_PFB_TO_BASE[0xFE8D], 0x0627)  # Alef
        self.assertEqual(ISOLATED_PFB_TO_BASE[0xFEF1], 0x064A)  # Yeh

    def test_vertical_gradient_small_bbox_border_safe(self) -> None:
        img = np.full((64, 64, 3), 120, dtype=np.uint8)
        out = inpaint_vertical_gradient(img, (0, 0, 20, 16))
        self.assertEqual(out.shape, img.shape)
        self.assertFalse(np.isnan(out).any())

    def test_pack_dropin_patch_pc_installer_and_switch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "text.bin"
            f.write_bytes(b"DATA")

            pc_zip = pack_dropin_patch({"data/text.bin": f}, root / "pc_patch.zip", include_pc_installer=True)
            with zipfile.ZipFile(pc_zip, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("Install-Arabic.bat", names)
                self.assertIn("Uninstall-Arabic.bat", names)
                self.assertIn("install_arabic.sh", names)
                self.assertIn("uninstall_arabic.sh", names)
                self.assertIn("patch_files/data/text.bin", names)

            sw_zip = pack_dropin_patch(
                {"data/text.bin": f},
                root / "sw_patch.zip",
                prefix="atmosphere/contents/0100000000010000/romfs",
            )
            with zipfile.ZipFile(sw_zip, "r") as zf:
                self.assertIn("atmosphere/contents/0100000000010000/romfs/data/text.bin", zf.namelist())



    def test_font_check_repair_and_verify_real_ttf(self) -> None:
        try:
            from fontTools.fontBuilder import FontBuilder
            from fontTools.pens.ttGlyphPen import TTGlyphPen
        except ImportError:
            self.skipTest("fontTools not installed")

        from arlockit.font_tools import (
            inspect_arabic_font,
            repair_presentation_forms,
            verify_glyph_coverage,
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            fb = FontBuilder(1000, isTTF=True)
            glyphs = [".notdef", "space", "alef", "beh", "yeh"]
            fb.setupGlyphOrder(glyphs)
            fb.setupCharacterMap({0x20: "space", 0x0627: "alef", 0x0628: "beh", 0x064A: "yeh"})
            pen = TTGlyphPen(None)
            fb.setupGlyf({g: pen.glyph() for g in glyphs})
            fb.setupHorizontalMetrics({g: (500, 0) for g in glyphs})
            fb.setupHorizontalHeader(ascent=800, descent=-200)
            fb.setupNameTable({"familyName": "TestAr", "styleName": "Regular"})
            fb.setupOS2()
            fb.setupPost()

            in_ttf = tmp_p / "in.ttf"
            out_ttf = tmp_p / "out.ttf"
            fb.save(str(in_ttf))

            before = inspect_arabic_font(in_ttf)
            self.assertEqual(before.isolated_pfb_present, 0)
            self.assertTrue(before.needs_isolated_repair)

            repaired = repair_presentation_forms(in_ttf, out_ttf)
            self.assertEqual(repaired, 3)

            after = inspect_arabic_font(out_ttf)
            self.assertEqual(after.isolated_pfb_present, 3)
            self.assertEqual(verify_glyph_coverage(out_ttf, ["\uFE8D\uFE8F\uFEF1"], shape_first=False), [])


if __name__ == "__main__":
    unittest.main()
