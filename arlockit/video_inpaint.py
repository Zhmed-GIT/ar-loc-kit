from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def inpaint_harmonic(
    img_rgb: np.ndarray,
    mask_bool: np.ndarray,
    bbox: tuple[int, int, int, int],
    n_iter: int = 90,
    feather_px: int = 2,
) -> np.ndarray:
    """Laplacian harmonic inpainting with feathered borders (no dark rectangular patches)."""
    x0, y0, x1, y1 = bbox
    sub = img_rgb[y0:y1, x0:x1].astype(np.float32).copy()
    m = mask_bool[y0:y1, x0:x1]

    blur = np.array(
        Image.fromarray(np.clip(sub, 0, 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(12)
        ),
        dtype=np.float32,
    )
    cur = np.where(m[..., None], blur, sub)

    for _ in range(n_iter):
        avg = 0.25 * (
            np.roll(cur, 1, axis=0)
            + np.roll(cur, -1, axis=0)
            + np.roll(cur, 1, axis=1)
            + np.roll(cur, -1, axis=1)
        )
        cur[m] = avg[m]

    m_soft = (
        np.array(
            Image.fromarray((m.astype(np.uint8) * 255)).filter(
                ImageFilter.GaussianBlur(feather_px)
            ),
            dtype=np.float32,
        )[..., None]
        / 255.0
    )

    out = img_rgb.astype(np.float32).copy()
    out[y0:y1, x0:x1] = sub * (1.0 - m_soft) + cur * m_soft
    return np.clip(out, 0, 255).astype(np.uint8)


def inpaint_vertical_gradient(
    img_rgb: np.ndarray,
    bbox: tuple[int, int, int, int],
    sample_band: int = 10,
    blur_radius: int = 14,
) -> np.ndarray:
    """Smooth vertical gradient patch for credit text over shaded backgrounds."""
    x0, y0, x1, y1 = bbox
    h, w = img_rgb.shape[:2]
    f = img_rgb.astype(np.float32)

    top_slice = f[max(0, y0 - sample_band) : y0, x0:x1]
    bot_slice = f[y1 : min(h, y1 + sample_band), x0:x1]
    if top_slice.size == 0:
        top_slice = f[y0 : min(h, y0 + 1), x0:x1]
    if bot_slice.size == 0:
        bot_slice = f[max(0, y1 - 1) : y1, x0:x1]

    top_row = np.median(top_slice, axis=0, keepdims=True)
    bot_row = np.median(bot_slice, axis=0, keepdims=True)
    wy = np.linspace(0.0, 1.0, y1 - y0, dtype=np.float32)[:, None, None]
    patch = top_row * (1.0 - wy) + bot_row * wy

    pad_y = min(12, max(0, (y1 - y0) // 6))
    pad_x = min(18, max(0, (x1 - x0) // 6))
    m = np.zeros((h, w), dtype=np.float32)
    m[y0 + pad_y : y1 - pad_y, x0 + pad_x : x1 - pad_x] = 1.0
    alpha = (
        np.array(
            Image.fromarray((m * 255).astype(np.uint8)).filter(
                ImageFilter.GaussianBlur(blur_radius)
            ),
            dtype=np.float32,
        )[..., None]
        / 255.0
    )

    out = f.copy()
    out[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1.0 - alpha[y0:y1, x0:x1]) + patch * alpha[y0:y1, x0:x1]
    return np.clip(out, 0, 255).astype(np.uint8)


def encode_frames_with_source_audio(
    frames_pattern: Path | str,
    original_video: Path | str,
    output_video: Path | str,
    fps: float = 30.0,
    codec: str = "libx264",
    preset: str = "fast",
    crf: int = 18,
    threads: int | None = None,
) -> Path:
    """
    Cross-platform FFmpeg muxer keeping original_video 100% untouched.
    Supports libx264, libx265, h264_nvenc, h264_qsv, hevc_qsv, or h264_videotoolbox.
    """
    orig = Path(original_video).resolve()
    out = Path(output_video).resolve()
    if orig == out:
        raise ValueError("Refusing to overwrite original untouched video file.")
    out.parent.mkdir(parents=True, exist_ok=True)

    worker_threads = threads or max(2, os.cpu_count() or 4)
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", str(frames_pattern),
        "-i", str(orig),
        "-map", "0:v:0",
        "-map", "1:a:0?",
        "-c:v", codec,
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-threads", str(worker_threads),
    ]
    if codec in {"libx264", "libx265"}:
        cmd.extend(["-preset", preset, "-crf", str(crf)])
    cmd.append(str(out))

    subprocess.run(cmd, check=True)
    return out
