"""Built-in real analyzer using open-source CV/audio parts directly.

This is the "roll-your-own" backend that wires the same libraries used by
reverse-video / openvideo / VideoAnalyzer into one pipeline:

    ffprobe        -> technical metadata
    PySceneDetect  -> cuts / shot boundaries
    OpenCV + numpy -> colour, brightness, motion, rule-of-thirds
    RapidOCR       -> on-screen text (optional)
    faster-whisper -> transcript + word timestamps (optional)
    librosa        -> BPM / energy (optional)

All heavy deps are imported lazily: missing packages degrade to empty values
with an explicit limitation note instead of crashing. Install what you need
from requirements-analyser.txt / README.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from ..schemas import (
    AnalyzerMeta,
    ContentProfile,
    Evidence,
    StyleSpec,
    TimedSpan,
    VideoIdentity,
)
from .base import AnalyzerResult, BaseAnalyzer
from .binaries import ffmpeg_exe, ffprobe_exe

# faster-whisper models are heavy to load; keep one per size per process.
_ASR_MODELS: dict[str, Any] = {}
ASR_ENABLED = os.getenv("REELDISTILL_ASR", "1") != "0"
ASR_MODEL_SIZE = os.getenv("REELDISTILL_ASR_MODEL", "small")


def _whisper_model(size: str):
    """Load (and cache) a faster-whisper model; respects HF_ENDPOINT mirrors."""
    if size in _ASR_MODELS:
        return _ASR_MODELS[size]
    from faster_whisper import WhisperModel

    model = WhisperModel(size, device="cpu", compute_type="int8")
    _ASR_MODELS[size] = model
    return model


def _transcribe(path: Path) -> dict[str, Any]:
    """Optional ASR. Empty dict means "no transcript", never a guessed one."""
    if not ASR_ENABLED:
        return {}
    try:
        import faster_whisper  # noqa: F401
        import soundfile as sf
    except ImportError:
        return {}
    wav = _decode_audio(path, sr=16000, max_sec=600)
    if wav is None:
        return {}
    try:
        # Feed the decoded waveform instead of a path: faster-whisper's own
        # loader goes through PyAV, and its API drifts between av releases
        # (av 19 dropped the metadata_errors kwarg it still passes).
        samples, sr = sf.read(str(wav), dtype="float32", always_2d=False)
        if getattr(samples, "ndim", 1) > 1:
            samples = samples.mean(axis=1)
        model = _whisper_model(ASR_MODEL_SIZE)
        segments, info = model.transcribe(
            samples, language=None, vad_filter=True, beam_size=1,
            condition_on_previous_text=False,
        )
        segs = [
            {"start": round(s.start, 2), "end": round(s.end, 2), "text": (s.text or "").strip()}
            for s in segments
        ]
        segs = [s for s in segs if s["text"]]
        return {
            "text": "".join(s["text"] for s in segs).strip(),
            "segments": segs,
            "language": getattr(info, "language", "") or "",
        }
    except Exception:
        return {}
    finally:
        shutil.rmtree(wav.parent, ignore_errors=True)


def _content_from_transcript(
    tr: dict[str, Any], duration: float, cuts: list[float]
) -> tuple[ContentProfile, dict[str, Any]]:
    """Turn a transcript into ContentProfile + voice stats — only what the text supports.

    Semantic judgements (topic / core message) stay blank on purpose: those need
    an LLM reading the transcript, they are not something ASR can tell us.
    """
    segs = tr.get("segments") or []
    text = (tr.get("text") or "").strip()
    if not text:
        return ContentProfile(topic_confidence="unknown"), {}

    pauses = [
        round(segs[i + 1]["start"] - segs[i]["end"], 2)
        for i in range(len(segs) - 1)
        if segs[i + 1]["start"] - segs[i]["end"] > 0.4
    ]
    char_count = len(text.replace(" ", ""))
    voice = {
        "chars_per_minute": round(char_count / (duration / 60), 1) if duration else None,
        "pause_count": len(pauses),
        "avg_pause_sec": round(sum(pauses) / len(pauses), 2) if pauses else None,
        "language": tr.get("language", ""),
        "char_count": char_count,
    }

    # 用剪辑点把口播切成「段」；没有剪辑点时按时间等分，否则整条视频只有一段
    cut_bounds = [c for c in cuts if 0 < c < duration]
    if len(cut_bounds) >= 2:
        bounds = [0.0] + cut_bounds + [duration]
    elif duration:
        n = 6
        bounds = [duration * i / n for i in range(n + 1)]
    else:
        bounds = [0.0]
    spans: list[TimedSpan] = []
    for i in range(len(bounds) - 1):
        s, e = bounds[i], bounds[i + 1]
        span_text = " ".join(x["text"] for x in segs if s <= x["start"] < e)
        spans.append(TimedSpan(
            start=round(s, 2), end=round(e, 2),
            label=(span_text[:28] or f"第{i + 1}段"),
            confidence="measured",
        ))

    return (
        ContentProfile(
            hook=segs[0]["text"][:60] if segs else "",
            transcript_excerpt=text[:400],
            structure=spans[:12],
            topic_confidence="unknown",
        ),
        voice,
    )


def _ffprobe(path: Path) -> dict[str, Any]:
    exe = ffprobe_exe()
    if exe is None:
        return {}
    try:
        out = subprocess.check_output(
            [
                exe, "-v", "error", "-show_streams", "-show_format",
                "-of", "json", str(path),
            ],
            text=True,
            timeout=60,
        )
        return json.loads(out)
    except (FileNotFoundError, subprocess.SubprocessError, json.JSONDecodeError):
        return {}


def _scene_detect(path: Path, duration: float = 0.0) -> tuple[list[float], list[dict]]:
    """Return (cut_timestamps, shot_spans).

    N scenes mean N-1 cuts: the first scene starts at 0 and is not a cut. The
    scene list used to be counted as cuts directly, which inflated every count
    by one and put a phantom cut at t=0 in the rhythm curve.
    """
    try:
        from scenedetect import detect, ContentDetector
    except ImportError:
        return [], []
    threshold = float(os.getenv("REELDISTILL_CUT_THRESHOLD", "27"))
    try:
        scene_list = detect(str(path), ContentDetector(threshold=threshold))
    except Exception:
        return [], []
    starts = [s[0].get_seconds() for s in scene_list]
    cuts = [t for t in starts if t > 0.05]
    scenes = [
        {"start": s[0].get_seconds(), "end": s[1].get_seconds()}
        for s in scene_list
    ]
    if not scenes and duration:
        scenes = [{"start": 0.0, "end": duration}]
    return cuts, scenes


def _frame_stats(path: Path, scenes: list[dict], duration: float = 0.0) -> dict[str, Any]:
    """Sample frames and compute colour/brightness/motion stats.

    Frame sampling must not depend on scene detection: when a video has no
    detectable cuts (slow explainers, crossfades) scene list is empty and we
    would otherwise report *no* colour data at all.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return {}

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return {}
    # One frame per scene, or an even spread when there are no scenes.
    targets = [sc["start"] for sc in scenes[:200]]
    if not targets and duration > 0:
        targets = [duration * (i + 0.5) / 12 for i in range(12)]
    if not targets:
        targets = [0.0]

    brightness, saturation, palette = [], [], []
    thirds_hits, samples = 0, 0
    try:
        for t in targets:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            samples += 1
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            brightness.append(float(hsv[:, :, 2].mean()) / 255)
            saturation.append(float(hsv[:, :, 1].mean()) / 255)
            # crude rule-of-thirds proxy: look for strong vertical edges near 1/3, 2/3
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 50, 150)
            h, w = edges.shape
            left = edges[:, int(w * 0.28):int(w * 0.39)].mean()
            right = edges[:, int(w * 0.61):int(w * 0.72)].mean()
            center = edges[:, int(w * 0.45):int(w * 0.55)].mean()
            if max(left, right) > center * 1.2:
                thirds_hits += 1
            # dominant colours via tiny kmeans
            small = cv2.resize(frame, (64, 64)).reshape((-1, 3))
            if len(small) >= 3:
                _, labels, centers = cv2.kmeans(
                    np.float32(small), 4, None,
                    (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0),
                    3, cv2.KMEANS_PP_CENTERS,
                )
                for c in centers:
                    b, g, r = (int(x) for x in c)
                    palette.append(f"#{r:02x}{g:02x}{b:02x}")
    finally:
        cap.release()

    # dedupe palette preserving order
    seen: set[str] = set()
    uniq = [c for c in palette if not (c in seen or seen.add(c))][:8]
    return {
        "brightness_mean": round(sum(brightness) / len(brightness), 3) if brightness else None,
        "saturation_mean": round(sum(saturation) / len(saturation), 3) if saturation else None,
        "palette_hex": uniq,
        "rule_of_thirds_ratio": round(thirds_hits / samples, 3) if samples else None,
    }


def _decode_audio(path: Path, sr: int = 22050, max_sec: int = 180) -> Path | None:
    """Decode any container to mono wav so librosa/soundfile can read it.

    soundfile only understands wav/flac/ogg, so an .mp4 would otherwise fail and
    every audio statistic would silently disappear.
    """
    exe = ffmpeg_exe()
    if exe is None:
        return None
    out = Path(tempfile.mkdtemp(prefix="reel-audio-")) / "audio.wav"
    try:
        subprocess.run(
            [exe, "-v", "error", "-y", "-i", str(path), "-t", str(max_sec),
             "-vn", "-ac", "1", "-ar", str(sr), str(out)],
            check=True, timeout=240, capture_output=True,
        )
    except (subprocess.SubprocessError, OSError):
        return None
    return out if out.exists() and out.stat().st_size > 0 else None


def _estimate_tempo(librosa, y, sr: int) -> float | None:
    """librosa has moved the tempo API twice (beat.tempo -> rhythm.tempo -> feature.tempo)."""
    candidates = []
    feat = getattr(librosa, "feature", None)
    if feat is not None:
        if fn := getattr(feat, "tempo", None):          # librosa >= 1.0
            candidates.append(fn)
        if (rhythm := getattr(feat, "rhythm", None)) is not None and (fn := getattr(rhythm, "tempo", None)):
            candidates.append(fn)                        # librosa 0.10
    if (beat := getattr(librosa, "beat", None)) is not None and (fn := getattr(beat, "tempo", None)):
        candidates.append(fn)                            # librosa < 0.10

    for fn in candidates:
        try:
            val = fn(y=y, sr=sr)
            val = float(val[0]) if hasattr(val, "__len__") else float(val)
            if val > 0:
                return val
        except Exception:
            continue
    try:                                                 # last resort, stable across versions
        val, _ = librosa.beat.beat_track(y=y, sr=sr)
        val = float(val[0]) if hasattr(val, "__len__") else float(val)
        return val if val > 0 else None
    except Exception:
        return None


def _audio_stats(path: Path) -> dict[str, Any]:
    try:
        import librosa
        import numpy as np
    except ImportError:
        return {}
    wav = _decode_audio(path)
    if wav is None:
        return {}
    try:
        y, sr = librosa.load(str(wav), sr=22050, mono=True, duration=180)
    except Exception:
        return {}
    finally:
        shutil.rmtree(wav.parent, ignore_errors=True)
    if len(y) < sr:
        return {}
    # librosa 1.0 removed librosa.beat.tempo; _estimate_tempo covers all versions.
    tempo = _estimate_tempo(librosa, y, sr)
    rms = librosa.feature.rms(y=y)[0]
    peak = float(rms.max()) or 1e-9
    overall = float(np.sqrt(np.mean(np.square(y)))) or 1e-9
    return {
        "bpm": round(tempo, 1) if tempo else None,
        "silence_ratio": round(float((rms < peak * 0.02).mean()), 3),
        "loudness_dbfs": round(20 * float(np.log10(overall)), 1),
    }


class BuiltinAnalyzer(BaseAnalyzer):
    name = "builtin"
    version = "0.1"

    def analyze(self, video_path: Path, hints: dict | None = None) -> AnalyzerResult:
        hints = hints or {}
        probe = _ffprobe(video_path)
        fmt = probe.get("format", {})
        vstream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
        duration = float(fmt.get("duration") or vstream.get("duration") or 0) or hints.get("duration_sec", 0)

        cuts, scenes = _scene_detect(video_path, duration)
        fstats = _frame_stats(video_path, scenes, duration)
        astats = _audio_stats(video_path)
        transcript = _transcribe(video_path)
        content, voice_transcript = _content_from_transcript(transcript, duration, cuts)

        limitations: list[str] = []
        if not cuts:
            limitations.append("未检测到剪辑点（scenedetect 不可用，或视频本身无切镜）")
        if not fstats:
            limitations.append("画面统计缺失（opencv 不可用或无法解码）")
        if not astats:
            limitations.append("音频统计缺失（ffmpeg/librosa 不可用，或视频无音轨）")
        if astats:
            limitations.append("响度为 dBFS 近似值，非 EBU R128 的 LUFS 标准测量")
        if voice_transcript:
            limitations.append("语速按中文字符/分钟统计，与英文单词口径不同")
        else:
            limitations.append(
                "未获得口播文本（视频无语音/纯音乐，或 ASR 未启用），"
                "选题与核心信息等内容语义字段留空而非猜测"
            )
        limitations.append("选题与核心信息的语义判断需要大模型读转写文本，规则模式不做推断")

        spec = StyleSpec(
            video=VideoIdentity(
                video_id=hints.get("video_id") or video_path.stem,
                filename=video_path.name,
                creator=hints.get("creator"),
                duration_sec=round(float(duration), 2),
                resolution=(vstream.get("width"), vstream.get("height")) if vstream.get("width") else None,
                fps=float(vstream.get("avg_frame_rate", "0/1").split("/")[0]) / max(1, float(vstream.get("avg_frame_rate", "0/1").split("/")[1])) if "/" in str(vstream.get("avg_frame_rate", "")) else None,
                uploaded_at=datetime.now(),
            ),
            content=content,
            visual={
                "color": {
                    "palette_hex": fstats.get("palette_hex", []),
                    "brightness_mean": fstats.get("brightness_mean"),
                    "saturation_mean": fstats.get("saturation_mean"),
                },
                "composition": {
                    "rule_of_thirds_ratio": fstats.get("rule_of_thirds_ratio"),
                },
            },
            editing={
                "cuts": self._cut_stats(cuts, scenes, duration),
                "pacing": {
                    "curve": self._pacing_curve(cuts, duration),
                },
            },
            audio={
                "voice": {
                    "loudness_lufs": astats.get("loudness_dbfs"),
                    "words_per_minute": voice_transcript.get("chars_per_minute"),
                    "pause_count": voice_transcript.get("pause_count"),
                    "avg_pause_sec": voice_transcript.get("avg_pause_sec"),
                },
                "music": {
                    "bpm": astats.get("bpm"),
                    "has_music": bool(astats) and (astats.get("silence_ratio") or 1) < 0.9,
                    "bed_loudness_lufs": astats.get("loudness_dbfs"),
                },
                "silence_ratio": astats.get("silence_ratio"),
                "confidence": "measured" if astats else "unknown",
            },
            evidence=Evidence(
                claims=[{"claim": f"{len(cuts)} cuts detected", "confidence": "measured", "source": "PySceneDetect ContentDetector"}],
            ),
            meta=AnalyzerMeta(
                analyzer=self.name,
                analyzer_version=self.version,
                generated_at=datetime.now(),
                model_notes="built-in analyzer: ffprobe + PySceneDetect + OpenCV + librosa; markup/audio models optional",
                limitations=limitations,
            ),
        )
        return AnalyzerResult(
            spec=spec,
            raw_artifacts={"cuts": json.dumps(cuts[:500]), "scenes": json.dumps(scenes[:200])},
            notes=f"Detected {len(cuts)} cuts across {len(scenes)} scenes",
        )

    @staticmethod
    def _cut_stats(cuts: list[float], scenes: list[dict], duration: float) -> dict[str, Any]:
        """Shot statistics. Shots = cuts + 1, so averages divide by shot count."""
        shots = [s["end"] - s["start"] for s in scenes if s["end"] > s["start"]]
        n_shots = len(shots) or (len(cuts) + 1 if cuts else 0)
        if not duration or not n_shots:
            return {"total_cuts": len(cuts), "cut_types": {"auto_detected": len(cuts)}}
        shots_sorted = sorted(shots) if shots else []
        return {
            "total_cuts": len(cuts),
            "cuts_per_minute": round(len(cuts) / (duration / 60), 1),
            "avg_shot_length_sec": round(duration / n_shots, 2),
            "median_shot_length_sec": round(shots_sorted[len(shots_sorted) // 2], 2) if shots_sorted else None,
            "shortest_shot_sec": round(min(shots_sorted), 2) if shots_sorted else None,
            "longest_shot_sec": round(max(shots_sorted), 2) if shots_sorted else None,
            "cut_types": {"auto_detected": len(cuts)},
        }

    @staticmethod
    def _pacing_curve(cuts: list[float], duration: float, bins: int = 8) -> list[float]:
        if not duration:
            return []
        counts = [0] * bins
        for t in cuts:
            i = min(bins - 1, int(t / duration * bins))
            counts[i] += 1
        bin_sec = duration / bins
        return [round(c / bin_sec * 60, 2) for c in counts]
