from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .models import KeepSegment


def probe_audio_duration(audio_path: Path) -> float:
    info = sf.info(str(audio_path))
    if info.frames <= 0 or info.samplerate <= 0:
        raise ValueError(f"Invalid audio file: {audio_path}")
    return float(info.frames) / float(info.samplerate)


def ensure_wav_pcm16(input_path: Path, output_wav: Path, sample_rate: int = 16000) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg not found on PATH")
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(input_path),
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg conversion failed: {proc.stderr[-600:]}")
    return output_wav


def render_clean_audio_ffmpeg(
    input_wav: Path,
    segments: list[KeepSegment],
    output_wav: Path,
    sample_rate: int = 44100,
) -> float:
    """
    使用 ffmpeg filter_complex 无损拼接保留的语音段与压缩后的静音垫片，带 12ms 淡入淡出避免爆音。
    """
    if not segments:
        raise ValueError("Cannot render clean audio from empty segments list.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg not found on PATH")

    duration = probe_audio_duration(input_wav)
    output_wav.parent.mkdir(parents=True, exist_ok=True)

    filter_parts: list[str] = []
    concat_labels: list[str] = []

    for idx, seg in enumerate(segments):
        s = max(0.0, min(seg.start, duration))
        e = max(s + 0.02, min(seg.end, duration))
        seg_dur = e - s
        fade_dur = min(0.012, seg_dur / 4.0)
        lbl = f"a{idx}"
        filter_parts.append(
            f"[0:a]atrim=start={s:.4f}:end={e:.4f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={fade_dur:.4f},"
            f"afade=t=out:st={max(0.0, seg_dur - fade_dur):.4f}:d={fade_dur:.4f}[{lbl}]"
        )
        concat_labels.append(f"[{lbl}]")

        if seg.pad_after_sec > 0.005:
            slbl = f"s{idx}"
            filter_parts.append(
                f"aevalsrc=0:channel_layout=mono:sample_rate={sample_rate}:d={seg.pad_after_sec:.4f}[{slbl}]"
            )
            concat_labels.append(f"[{slbl}]")

    n_inputs = len(concat_labels)
    filter_parts.append(f"{''.join(concat_labels)}concat=n={n_inputs}:v=0:a=1[outa]")
    filter_complex = ";".join(filter_parts)

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(input_wav),
        "-filter_complex",
        filter_complex,
        "-map",
        "[outa]",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg concat failed: {proc.stderr[-800:]}")
    return probe_audio_duration(output_wav)


def compute_rms_60fps(wav_path: Path, fps: int = 60) -> tuple[list[float], float, int]:
    """
    计算 60fps 归一化 RMS 振幅包络，返回 (rms_60fps, duration_sec, total_frames)。
    严格保证 total_frames == len(rms_60fps) 且 |total_frames/fps - duration_sec| < 0.03s。
    """
    data, sr = sf.read(str(wav_path), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if len(data) == 0 or sr <= 0:
        raise ValueError(f"Empty audio data in {wav_path}")

    duration_sec = round(len(data) / float(sr), 4)
    total_frames = max(1, int(round(duration_sec * fps)))
    samples_per_frame = len(data) / float(total_frames)

    raw_rms = np.zeros(total_frames, dtype=np.float32)
    for f in range(total_frames):
        i0 = int(round(f * samples_per_frame))
        i1 = int(round((f + 1) * samples_per_frame))
        chunk = data[i0 : max(i0 + 1, min(i1, len(data)))]
        raw_rms[f] = float(np.sqrt(np.mean(chunk * chunk)))

    p95 = float(np.percentile(raw_rms, 95))
    denom = max(p95, 1e-4)
    norm = np.clip(raw_rms / denom, 0.0, 1.0)
    return [round(float(v), 4) for v in norm], duration_sec, total_frames
