from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

PlatformType = Literal["pc", "android", "switch", "psvita", "ps3", "ps4", "console_generic"]
TranslationMode = Literal["auto", "manual", "hybrid"]
IntroMode = Literal["skip", "subtitles", "inpaint"]
SplashMode = Literal["skip", "append", "replace-slot"]


@dataclass
class TranslationConfig:
    mode: TranslationMode = "auto"
    source_lang: str = "en"
    target_lang: str = "ar"
    mirror_locales: dict[str, str] = field(default_factory=dict)
    apply_bidi: bool = True
    rtl_align_prefix: str = ""
    font_path: str = ""
    font_size: int = 32
    max_line_width_px: int = 0


@dataclass
class IntroVideoConfig:
    mode: IntroMode = "skip"
    source_video: str = ""
    output_video: str = ""


@dataclass
class SplashLogoConfig:
    mode: SplashMode = "skip"
    custom_logo_path: str = ""


@dataclass
class UILayoutConfig:
    subtitle_y_offset_pct: float = 0.0


@dataclass
class ProjectPaths:
    input_source: str = "./input"
    work_dir: str = "./work"
    batches_dir: str = "./work/batches"
    export_dir: str = "./output"


@dataclass
class ProjectConfig:
    game_name: str
    target_platform: PlatformType = "pc"
    engine: str = "generic"
    title_id: str = ""
    translation: TranslationConfig = field(default_factory=TranslationConfig)
    intro_video: IntroVideoConfig = field(default_factory=IntroVideoConfig)
    splash_logo: SplashLogoConfig = field(default_factory=SplashLogoConfig)
    ui_layout: UILayoutConfig = field(default_factory=UILayoutConfig)
    paths: ProjectPaths = field(default_factory=ProjectPaths)

    def save(self, path: Path | str) -> Path:
        out = Path(path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        return out

    @classmethod
    def load(cls, path: Path | str) -> "ProjectConfig":
        raw = json.loads(Path(path).resolve().read_text(encoding="utf-8"))
        return cls(
            game_name=raw["game_name"],
            target_platform=raw.get("target_platform", "pc"),
            engine=raw.get("engine", "generic"),
            title_id=raw.get("title_id", ""),
            translation=TranslationConfig(**raw.get("translation", {})),
            intro_video=IntroVideoConfig(**raw.get("intro_video", {})),
            splash_logo=SplashLogoConfig(**raw.get("splash_logo", {})),
            ui_layout=UILayoutConfig(**raw.get("ui_layout", {})),
            paths=ProjectPaths(**raw.get("paths", {})),
        )
