from __future__ import annotations

from audio_align.aligner import build_alignment_payload
from audio_align.models import WordToken
from audio_align.ng_filter import apply_vad_silence_compression, detect_ng_takes


def test_ng_take_removal_correction_marker_and_repeat() -> None:
    words = [
        # 第一句正常
        WordToken("昨", 0.10, 0.25),
        WordToken("晚", 0.26, 0.40),
        WordToken("改", 0.41, 0.55),
        WordToken("废", 0.56, 0.72),
        # 停顿 1.3s，接着卡壳口误 + 不对
        WordToken("而", 2.02, 2.15),
        WordToken("是", 2.16, 2.30),
        WordToken("我", 2.31, 2.45),
        WordToken("们", 2.46, 2.60),
        WordToken("驱", 2.61, 2.75),
        WordToken("动", 2.76, 2.90),
        WordToken("不", 2.91, 3.05),
        WordToken("对", 3.06, 3.20),
        # 停顿 0.8s，完整重念
        WordToken("而", 4.00, 4.15),
        WordToken("是", 4.16, 4.30),
        WordToken("我", 4.31, 4.45),
        WordToken("们", 4.46, 4.60),
        WordToken("指", 4.61, 4.75),
        WordToken("挥", 4.76, 4.90),
        WordToken("工", 4.91, 5.05),
        WordToken("具", 5.06, 5.20),
    ]
    kept, dropped = detect_ng_takes(words)
    assert len(dropped) == 1
    assert "不对" in str(dropped[0]["dropped_text"])
    assert len(kept) == 2

    compressed = apply_vad_silence_compression(kept, max_pause_sec=0.65, compressed_pause_sec=0.22)
    assert compressed[0].pad_after_sec == 0.22
    assert compressed[1].pad_after_sec == 0.0


def test_build_alignment_payload_validates_schema() -> None:
    words = [
        WordToken("昨", 0.10, 0.30),
        WordToken("晚", 0.31, 0.50),
        WordToken("改", 0.51, 0.75),
        WordToken("废", 0.76, 1.00),
        WordToken("存", 1.20, 1.50),
        WordToken("档", 1.51, 1.90),
    ]
    storyboard = {
        "episode_id": "ep-test",
        "title": "Test",
        "track": "C",
        "hook_title_bilibili": "h1",
        "hook_title_douyin": "h2",
        "hook_title_xhs": "h3",
        "tags": ["git"],
        "douyin_clip_beats": ["beat_01"],
        "beats": [
            {
                "beat_id": "beat_01",
                "title": "Hook",
                "track": "C",
                "emotion": "shocked",
                "spoken_script": "昨晚改废，马上存档。",
                "xhs_card_headline": "昨晚改废",
                "xhs_card_subline": "存档自救",
                "visual_mode": "svg_gsap",
                "cue_keywords": {"crash": "改废", "save": "存档"},
            }
        ],
    }
    duration = 2.0
    total_frames = 120
    rms = [0.2] * total_frames
    payload = build_alignment_payload(
        episode_id="ep-test",
        audio_file_rel="aligned/clean_voice.wav",
        duration_sec=duration,
        total_frames=total_frames,
        rms_60fps=rms,
        words=words,
        storyboard=storyboard,
    )
    assert payload["beats"][0]["cue_points"]["crash"] == 0.51
    assert payload["beats"][0]["cue_points"]["save"] == 1.20
    assert len(payload["rms_60fps"]) == 120
