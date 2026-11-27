"""Deterministic fake analyzer for end-to-end demos without GPU/models.

Produces plausible StyleSpec values seeded by video_id so the same video always
gets the same result, and different videos vary enough for distillation to have
something to discover.
"""

from __future__ import annotations

import hashlib
import random
from datetime import datetime
from pathlib import Path

from ..schemas import (
    AnalyzerMeta,
    AudioStyle,
    CaptionStyle,
    ContentProfile,
    EditingStyle,
    Evidence,
    MusicStats,
    NarrativeStyle,
    SfxStats,
    StyleSpec,
    TimedSpan,
    VideoIdentity,
    VisualStyle,
    VoiceStats,
)
from ..schemas.style import (
    CameraStats,
    ColorStats,
    CompositionStats,
    CutStats,
    PacingStats,
    TransitionStats,
)
from .base import AnalyzerResult, BaseAnalyzer

TOPICS = [
    ("AI 工具测评", " ai工具 效率 生产力", "知识科普"),
    ("3分钟看懂大模型", "大模型 原理 科普", "知识科普"),
    ("我的桌面工作流", "工作流 桌面 效率", "生活方式"),
    ("为什么你总是拖延", "拖延 心理 成长", "观点表达"),
    ("低成本改造出租屋", "出租屋 改造 家居", "生活方式"),
    ("程序员转行做产品", "职业 转型 产品", "观点表达"),
]

PALETTES = [
    ["#1a1a2e", "#16213e", "#0f3460", "#e94560"],
    ["#f7f7f2", "#e8e4d9", "#d4a373", "#6b705c"],
    ["#0d0d0d", "#262626", "#f5f5f5", "#ffd166"],
    ["#fdf6e3", "#93a1a1", "#657b83", "#268bd2"],
]

TONES = ["冷静克制、略带调侃", "热情鼓动、节奏明快", "亲切叙事、像朋友聊天", "犀利直白、观点先行"]


class MockAnalyzer(BaseAnalyzer):
    name = "mock"
    version = "0.1.0"

    def analyze(self, video_path: Path, hints: dict | None = None) -> AnalyzerResult:
        hints = hints or {}
        seed_src = hints.get("video_id") or video_path.stem
        seed = int(hashlib.md5(seed_src.encode()).hexdigest()[:8], 16)
        rnd = random.Random(seed)

        creator = hints.get("creator") or "demo_creator"
        duration = float(hints.get("duration_sec") or rnd.uniform(45, 180))
        topic, kw, category = rnd.choice(TOPICS)
        palette = rnd.choice(PALETTES)
        tone = rnd.choice(TONES)

        cuts = rnd.randint(int(duration * 0.4), int(duration * 1.6))
        wpm = rnd.uniform(180, 300)
        bpm = rnd.choice([None, 92.0, 110.0, 128.0, 140.0])

        spec = StyleSpec(
            video=VideoIdentity(
                video_id=hints.get("video_id") or video_path.stem,
                filename=video_path.name,
                creator=creator,
                duration_sec=round(duration, 1),
                resolution=(1080, 1920),
                fps=30.0,
                aspect_ratio="9:16",
                uploaded_at=datetime.now(),
                file_size_bytes=video_path.stat().st_size if video_path.exists() else None,
                sha256=hashlib.sha256(seed_src.encode()).hexdigest(),
            ),
            content=ContentProfile(
                topic=topic,
                subtopic=f"{topic}·{rnd.choice(['入门', '进阶', '避坑', '实测'])}",
                core_message=f"用{int(duration//3)}秒讲清楚「{topic}」的核心逻辑",
                content_category=category,
                target_audience=rnd.choice(["职场新人", "效率爱好者", "大学生", "内容创作者"]),
                keywords=[k.strip() for k in kw.split(" ")],
                key_points=[f"要点{i+1}：{rnd.choice(['先给结论', '再拆步骤', '举反例', '对比方案'])}" for i in range(3)],
                structure=[
                    TimedSpan(start=0, end=3, label="钩子：反常识提问", confidence="inferred"),
                    TimedSpan(start=3, end=min(12, duration * 0.15), label="承诺收益", confidence="inferred"),
                    TimedSpan(start=min(12, duration * 0.15), end=duration * 0.8, label="正文：三点展开", confidence="inferred"),
                    TimedSpan(start=duration * 0.8, end=duration, label="收尾：行动号召", confidence="inferred"),
                ],
                hook=rnd.choice(["你有没有发现，", "别再这样做了！", "90% 的人都搞错了：", "三分钟，帮你省下三天"]),
                hook_words=["你有没有发现", "别再", "90%", "三分钟"],
                cta=rnd.choice(["关注我，每天一个效率技巧", "评论区告诉我你的看法", "收藏这条，下次直接照做"]),
                transcript_excerpt=f"（示例转写）今天聊聊{topic}。首先……",
                topic_confidence="inferred",
            ),
            visual=VisualStyle(
                color=ColorStats(
                    palette_hex=palette,
                    dominant_temperature=rnd.choice(["冷色", "暖色", "中性偏冷"]),
                    brightness_mean=round(rnd.uniform(0.3, 0.7), 3),
                    contrast=round(rnd.uniform(0.4, 0.8), 3),
                    saturation_mean=round(rnd.uniform(0.25, 0.7), 3),
                    grade_name=rnd.choice(["低饱和冷调", "暖色生活感", "高对比电影感", "明亮极简"]),
                    light_vs_dark=rnd.choice(["dark", "light"]),
                ),
                composition=CompositionStats(
                    rule_of_thirds_ratio=round(rnd.uniform(0.4, 0.9), 3),
                    face_onscreen_ratio=round(rnd.uniform(0.3, 0.95), 3),
                    face_avg_size_ratio=round(rnd.uniform(0.15, 0.4), 3),
                    face_position=rnd.choice(["居中", "偏左三分线", "偏右三分线"]),
                    subject_count_mean=round(rnd.uniform(1, 2.5), 2),
                ),
                camera=CameraStats(
                    shot_scales={"特写": round(rnd.uniform(0.2, 0.5), 3), "中景": round(rnd.uniform(0.3, 0.6), 3), "全景": round(rnd.uniform(0.05, 0.25), 3)},
                    movements={"固定": round(rnd.uniform(0.4, 0.8), 3), "推近": round(rnd.uniform(0.05, 0.3), 3), "平移": round(rnd.uniform(0.05, 0.25), 3)},
                    push_in_count=rnd.randint(0, 8),
                    zoom_count=rnd.randint(0, 5),
                    handheld_ratio=round(rnd.uniform(0, 0.3), 3),
                ),
                visual_motif=[rnd.choice(["大字标题卡", "屏幕录制", "手写批注", "道具演示"])],
                confidence="measured",
            ),
            editing=EditingStyle(
                cuts=CutStats(
                    total_cuts=cuts,
                    cuts_per_minute=round(cuts / (duration / 60), 1),
                    cut_types={"硬切": cuts - rnd.randint(0, cuts // 5), "跳切": rnd.randint(0, cuts // 5), "缩放转场": rnd.randint(0, 4)},
                    avg_shot_length_sec=round(duration / max(cuts, 1), 2),
                    median_shot_length_sec=round(duration / max(cuts, 1) * 0.9, 2),
                    shortest_shot_sec=round(rnd.uniform(0.3, 0.8), 2),
                    longest_shot_sec=round(rnd.uniform(4, 12), 2),
                ),
                pacing=PacingStats(
                    curve=[round(rnd.uniform(1.2, 4.5), 2) for _ in range(8)],
                    curve_labels=[f"{i*12.5:.0f}%" for i in range(8)],
                    opening_cuts_per_min=round(rnd.uniform(3, 8), 1),
                    middle_cuts_per_min=round(rnd.uniform(2, 6), 1),
                    ending_cuts_per_min=round(rnd.uniform(2, 7), 1),
                    cut_on_beat_ratio=round(rnd.uniform(0.1, 0.7), 3) if bpm else None,
                ),
                transitions=TransitionStats(types={"硬切": cuts, "黑场": rnd.randint(0, 2)}, dominant="硬切"),
                confidence="measured",
            ),
            captions=CaptionStyle(
                has_captions=True,
                position=rnd.choice(["画面下方居中", "画面中部", "跟随说话人"]),
                font_style_guess=rnd.choice(["粗体无衬线", "圆体", "手写体"]),
                font_color=rnd.choice(["白色+黑描边", "白色", "黄色"]),
                background_style=rnd.choice(["半透明黑底", "无底", "描边"]),
                words_per_caption_mean=round(rnd.uniform(6, 14), 1),
                avg_hold_sec=round(rnd.uniform(0.8, 2.2), 2),
                emphasis_style=rnd.choice(["关键词变色", "放大", "加下划线"]),
                language="zh",
                confidence="seen",
            ),
            audio=AudioStyle(
                voice=VoiceStats(
                    words_per_minute=round(wpm, 1),
                    pause_count=rnd.randint(3, 20),
                    avg_pause_sec=round(rnd.uniform(0.2, 0.8), 2),
                    loudness_lufs=round(rnd.uniform(-18, -12), 1),
                    tone_description=tone,
                    voice_type=rnd.choice(["真人解说", "真人解说", "TTS"]),
                ),
                music=MusicStats(
                    has_music=bpm is not None,
                    bpm=bpm,
                    genre=rnd.choice(["lo-fi", "电子", "轻音乐", "无"]) if bpm else "",
                    mood=rnd.choice(["轻快", "沉稳", "紧张推进", ""]) if bpm else "",
                    instruments=rnd.sample(["鼓", "贝斯", "钢琴", "合成器"], k=rnd.randint(1, 3)) if bpm else [],
                    bed_loudness_lufs=round(rnd.uniform(-30, -22), 1) if bpm else None,
                    music_start_sec=round(rnd.uniform(0, 5), 1) if bpm else None,
                    cue_timings=[round(duration * f, 1) for f in (0.15, 0.5, 0.85)] if bpm else [],
                ),
                sfx=SfxStats(
                    sfx_count=rnd.randint(0, 12),
                    sfx_types=rnd.sample(["whoosh", "点击", "提示音", "转场音效"], k=rnd.randint(0, 3)),
                    sfx_positions=[round(duration * rnd.random(), 1) for _ in range(rnd.randint(0, 4))],
                ),
                silence_ratio=round(rnd.uniform(0.02, 0.15), 3),
                confidence="heard",
            ),
            narrative=NarrativeStyle(
                tone=tone,
                tone_words=[rnd.choice(["克制", "活泼", "犀利", "真诚"]), rnd.choice(["专业", "接地气", "幽默"])],
                emotion_curve=[round(rnd.uniform(0.2, 0.9), 2) for _ in range(8)],
                emotion_labels=["好奇", "认同", "惊讶", "信服"],
                storytelling_pattern=rnd.choice(["问题-方案-证据", "结论-三点论证-号召", "故事-转折-道理"]),
                sentence_style=rnd.choice(["短句为主", "长短交替", "口语化长句"]),
                persona=rnd.choice(["理性分析者", "邻家朋友", "行业老兵"]),
                confidence="inferred",
            ),
            evidence=Evidence(
                claims=[
                    {"claim": "开场即抛出钩子", "confidence": "inferred", "source": "transcript + timing"},
                    {"claim": "硬切为主", "confidence": "measured", "source": "frame diff"},
                ],
                keyframe_paths=[],
            ),
            meta=AnalyzerMeta(
                analyzer=self.name,
                analyzer_version=self.version,
                generated_at=datetime.now(),
                model_notes="mock data - deterministic from video_id seed",
                limitations=["所有数值为模拟值，仅用于流水线与蒸馏逻辑演示"],
                confidence_summary={"measured": 3, "seen": 2, "heard": 1, "inferred": 6},
            ),
        )

        return AnalyzerResult(spec=spec, raw_artifacts={}, notes="mock analyzer: no real media processing")
