from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

import soundfile as sf
import typer

from .aligner import build_alignment_payload
from .audio_ops import (
    compute_rms_60fps,
    ensure_wav_pcm16,
    probe_audio_duration,
    render_clean_audio_ffmpeg,
)
from .funasr_engine import FunASREngine
from .ng_filter import apply_vad_silence_compression, detect_ng_takes

app = typer.Typer(help="Vibe Media Factory 后置真声切废片与毫秒对齐引擎")


@app.callback()
def _root() -> None:
    """Audio alignment CLI."""


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


@app.command("align")
def align_episode(
    episode: str = typer.Option(..., "--episode", "-e", help="期数目录名，如 ep01-no-need-learn-git"),
    raw_voice: Path | None = typer.Option(None, "--raw-voice", help="原始干声路径（默认 episodes/<ep>/raw_voice.wav）"),
    storyboard: Path | None = typer.Option(None, "--storyboard", help="storyboard.json 路径"),
    out_dir: Path | None = typer.Option(None, "--out-dir", help="输出目录（默认 episodes/<ep>/aligned）"),
    max_pause_ms: int = typer.Option(650, "--max-pause-ms", help="超过此毫秒的长停顿将被压缩"),
    compressed_pause_ms: int = typer.Option(220, "--compressed-pause-ms", help="长停顿压缩后的目标时长(ms)"),
) -> None:
    ep_dir = _repo_root() / "episodes" / episode
    raw_path = (raw_voice or (ep_dir / "raw_voice.wav")).resolve()
    sb_path = (storyboard or (ep_dir / "storyboard.json")).resolve()
    aligned_dir = (out_dir or (ep_dir / "aligned")).resolve()

    if not raw_path.exists():
        raise FileNotFoundError(f"Raw voice file not found: {raw_path}")
    if not sb_path.exists():
        raise FileNotFoundError(f"Storyboard file not found: {sb_path}")

    sb_data = json.loads(sb_path.read_text(encoding="utf-8-sig"))
    aligned_dir.mkdir(parents=True, exist_ok=True)
    clean_wav = aligned_dir / "clean_voice.wav"
    align_json = aligned_dir / "alignment.json"
    ng_report = aligned_dir / "ng_report.json"

    engine = FunASREngine(device="cpu")

    with tempfile.TemporaryDirectory(prefix="vibe_align_") as tmp:
        tmp_dir = Path(tmp)
        asr_input_16k = ensure_wav_pcm16(raw_path, tmp_dir / "raw_16k.wav", sample_rate=16000)
        raw_duration = probe_audio_duration(asr_input_16k)

        typer.echo(f"[1/4] Pass-1 FunASR transcribing raw audio ({raw_duration:.2f}s)...")
        raw_words = engine.transcribe_words(asr_input_16k)

        typer.echo(f"[2/4] Detecting NG takes & compressing >{max_pause_ms}ms silences to {compressed_pause_ms}ms...")
        kept_segments, dropped_log = detect_ng_takes(raw_words)
        compressed_segments = apply_vad_silence_compression(
            kept_segments,
            max_pause_sec=max_pause_ms / 1000.0,
            compressed_pause_sec=compressed_pause_ms / 1000.0,
        )
        clean_duration = render_clean_audio_ffmpeg(raw_path, compressed_segments, clean_wav, sample_rate=44100)
        typer.echo(
            f"      Clean audio rendered: {raw_duration:.2f}s -> {clean_duration:.2f}s "
            f"(dropped {len(dropped_log)} NG takes)"
        )

        typer.echo("[3/4] Pass-2 FunASR exact word timestamp extraction on clean_voice.wav...")
        clean_16k = ensure_wav_pcm16(clean_wav, tmp_dir / "clean_16k.wav", sample_rate=16000)
        clean_words = engine.transcribe_words(clean_16k)

    typer.echo("[4/4] Computing 60fps RMS envelope & validating alignment.schema.json...")
    rms_60fps, duration_sec, total_frames = compute_rms_60fps(clean_wav, fps=60)
    drift_ms = abs(total_frames / 60.0 - duration_sec) * 1000.0

    payload = build_alignment_payload(
        episode_id=sb_data["episode_id"],
        audio_file_rel="aligned/clean_voice.wav",
        duration_sec=duration_sec,
        total_frames=total_frames,
        rms_60fps=rms_60fps,
        words=clean_words,
        storyboard=sb_data,
        fps=60,
    )
    align_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    align_js = aligned_dir / "alignment_data.js"
    align_js.write_text(
        "window.__ALIGNMENT__ = "
        + json.dumps(payload, ensure_ascii=False)
        + ";\nwindow.__STORYBOARD__ = "
        + json.dumps(sb_data, ensure_ascii=False)
        + ";\n",
        encoding="utf-8",
    )
    ng_report.write_text(
        json.dumps(
            {
                "raw_duration_sec": round(raw_duration, 4),
                "clean_duration_sec": round(clean_duration, 4),
                "frame_drift_ms": round(drift_ms, 3),
                "dropped_ng_takes": dropped_log,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    typer.echo(
        f"OK: {align_json} (duration={duration_sec:.3f}s, frames={total_frames}, drift={drift_ms:.2f}ms)"
    )


@app.command("synth-voice")
def synth_voice(
    text_segments: list[str] = typer.Option(..., "--seg", help="分段语音文本（可多次传入，段间插入指定静音）"),
    pause_sec: float = typer.Option(0.25, "--pause-sec", help="段间静音时长(秒)"),
    out: Path = typer.Option(..., "--out", help="输出 WAV 路径"),
    voice: str = typer.Option("zh-CN-YunxiNeural", "--voice", help="edge-tts 中文声线"),
    rate: str = typer.Option("+8%", "--rate", help="语速调整"),
) -> None:
    """使用 edge-tts 合成多段中文测试/样片语音并按指定静音拼接为 PCM WAV。"""
    import edge_tts
    import numpy as np

    async def _gen_all(tmp_dir: Path) -> list[Path]:
        wavs: list[Path] = []
        for idx, seg_text in enumerate(text_segments):
            mp3_path = tmp_dir / f"seg_{idx}.mp3"
            wav_path = tmp_dir / f"seg_{idx}.wav"
            comm = edge_tts.Communicate(seg_text, voice=voice, rate=rate)
            await comm.save(str(mp3_path))
            ensure_wav_pcm16(mp3_path, wav_path, sample_rate=44100)
            wavs.append(wav_path)
        return wavs

    with tempfile.TemporaryDirectory(prefix="vibe_tts_") as tmp:
        seg_wavs = asyncio.run(_gen_all(Path(tmp)))
        chunks: list[np.ndarray] = []
        sr = 44100
        silence = np.zeros(int(round(pause_sec * sr)), dtype=np.float32)
        for i, wp in enumerate(seg_wavs):
            data, file_sr = sf.read(str(wp), dtype="float32")
            if data.ndim > 1:
                data = data.mean(axis=1)
            sr = file_sr
            chunks.append(data)
            if i < len(seg_wavs) - 1 and pause_sec > 0:
                chunks.append(silence)
        merged = np.concatenate(chunks)
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), merged, sr, subtype="PCM_16")
        typer.echo(f"OK: synthesized {len(merged) / sr:.2f}s voice to {out}")


if __name__ == "__main__":
    app()
