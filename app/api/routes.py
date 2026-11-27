from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .. import jobs, storage
from ..config import MAX_UPLOAD_MB, STATIC_DIR
from ..distill.service import distill, save_report
from ..jobs import Job
from ..llm.client import get_client
from ..llm.report_builder import build_report, load_report, save_report as save_ai_report
from ..metrics.service import import_metrics, list_datasets, load_dataset, seed_metrics
from ..topics.service import create_and_analyze, list_libraries, load_library, save_library
from ..pipeline.orchestrator import analyze_video_job, available_analyzers
from ..schemas import StyleSpec

router = APIRouter()


@router.get("/api/health")
def health() -> dict[str, Any]:
    from ..pipeline.binaries import describe
    from ..pipeline.orchestrator import default_analyzer

    cli = get_client()
    return {
        "ok": True,
        "analyzers": available_analyzers(),
        "default_analyzer": default_analyzer(),
        "capabilities": describe(),
        "llm": {"configured": cli.configured, "model": cli.model, "base_url": cli.base_url},
    }


@router.get("/api/llm/test")
def llm_test() -> dict[str, Any]:
    return get_client().test()


@router.post("/api/llm/configure")
def llm_configure(payload: dict[str, Any]) -> dict[str, Any]:
    """Runtime configure the LLM endpoint without restarting the server."""
    from ..llm.client import LLMClient, set_client

    cli = get_client()
    client = LLMClient(
        base_url=payload.get("base_url", cli.base_url),
        api_key=payload.get("api_key", cli.api_key),
        model=payload.get("model", cli.model),
        timeout=payload.get("timeout", cli.timeout),
    )
    set_client(client)
    return {"configured": client.configured, "model": client.model, "base_url": client.base_url}


@router.get("/api/report/{video_id}")
def get_report(video_id: str, refresh: bool = False) -> dict[str, Any]:
    if not refresh:
        cached = load_report(video_id)
        if cached:
            data = cached.as_dict()
            s = storage.load_style(video_id)
            if s:
                data["_videoMeta"] = {"duration": s.video.duration_sec, "creator": s.video.creator, "analyzer": s.meta.analyzer}
            return data
    spec = storage.load_style(video_id)
    if spec is None:
        raise HTTPException(404, "video not analyzed")
    report = build_report(spec)
    save_ai_report(report)
    data = report.as_dict()
    data["_videoMeta"] = {
        "duration": spec.video.duration_sec,
        "creator": spec.video.creator,
        "analyzer": spec.meta.analyzer,
    }
    return data


@router.get("/report/{video_id}")
def report_page(video_id: str) -> FileResponse:
    return FileResponse(STATIC_DIR / "report.html")


# ---------------- Topic library ----------------

@router.post("/api/libraries")
def create_library(payload: dict[str, Any]) -> dict[str, Any]:
    return create_and_analyze(payload, use_llm=bool(payload.get("use_llm", True)))


@router.get("/api/libraries")
def get_libraries() -> list[dict[str, Any]]:
    return list_libraries()


@router.get("/api/libraries/{library_id}")
def get_library(library_id: str) -> dict[str, Any]:
    data = load_library(library_id)
    if data is None:
        raise HTTPException(404, "library not found")
    return data


@router.post("/api/libraries/{library_id}/reanalyze")
def reanalyze_library(library_id: str, use_llm: bool = True) -> dict[str, Any]:
    data = load_library(library_id)
    if data is None:
        raise HTTPException(404, "library not found")
    from ..schemas.topics import ContentItem
    from ..topics.analyzer import analyze_library

    items = [ContentItem.model_validate(i) for i in data["items"]]
    report = analyze_library(data["name"], data.get("creator", ""), items, use_llm=use_llm)
    report.library_id = library_id
    data["report"] = report.model_dump(mode="json")
    data["mode"] = report.mode
    save_library(data)
    return data


@router.get("/library/{library_id}")
def library_page(library_id: str) -> FileResponse:
    return FileResponse(STATIC_DIR / "library.html")


# ---------------- Traffic metrics ----------------

@router.post("/api/metrics/import")
def metrics_import(payload: dict[str, Any]) -> dict[str, Any]:
    return import_metrics(payload).model_dump(mode="json")


@router.get("/api/metrics/datasets")
def metrics_datasets() -> list[dict[str, Any]]:
    return list_datasets()


@router.get("/api/metrics/datasets/{ds_id}")
def metrics_dataset(ds_id: str) -> dict[str, Any]:
    ds = load_dataset(ds_id)
    if ds is None:
        raise HTTPException(404, "dataset not found")
    return ds.model_dump(mode="json")


@router.post("/api/metrics/seed")
def metrics_seed() -> dict[str, Any]:
    return seed_metrics().model_dump(mode="json")


@router.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "app.html")


@router.get("/studio")
def studio_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "studio.html")



@router.get("/legacy")
def legacy_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@router.post("/api/libraries/seed")
def seed_library(count: int = 12) -> dict[str, Any]:
    """Demo data: no platform scraping, hand-crafted plausible samples."""
    samples = [
        ("上班上多了，反而赚不到钱", "反常识", 1280000, 96000, "知识分享"),
        ("3分钟讲清楚大模型是怎么工作的", "结果前置", 890000, 72000, "知识分享"),
        ("为什么你总是拖延？答案可能不是懒", "痛点共鸣", 760000, 61000, "观点输出"),
        ("小红书新规，逼我停更11万粉账号", "痛点共鸣", 654000, 58000, "热点追踪"),
        ("你有没有发现，越努力的人越穷", "反常识", 920000, 81000, "观点输出"),
        ("我的桌面工作流：效率提升3倍", "利益驱动", 430000, 32000, "生活方式"),
        ("90%的人都用错了这个AI工具", "反常识", 1100000, 88000, "知识分享"),
        ("租房改造｜500块让出租屋变样", "结果前置", 380000, 29000, "生活方式"),
        ("打工人如何建立自己的第二个收入", "身份认同", 720000, 65000, "观点输出"),
        ("一个人做自媒体的第100天", "身份认同", 340000, 28000, "生活方式"),
        ("程序员转行做产品，我后悔了吗", "身份认同", 290000, 19000, "观点输出"),
        ("这条视频可能会得罪很多人", "悬念提问", 850000, 74000, "观点输出"),
    ]
    items = []
    for i, (title, hook, views, likes, cat) in enumerate(samples):
        items.append({
            "item_id": f"seed-{i:03d}",
            "title": title,
            "platform": "抖音",
            "author": "演示创作者",
            "url": f"https://example.com/demo/{i}",
            "views": views,
            "likes": likes,
            "comments": int(likes * 0.08),
            "shares": int(likes * 0.12),
            "collects": int(likes * 0.2),
            "tags": [cat, hook, "效率"] if i % 2 else [cat, hook],
            "description": f"{hook}型开头，{cat}内容",
        })
    return create_and_analyze({
        # Fixed id so repeated seeding overwrites the demo instead of piling up
        # identical "演示选题库" entries in the gallery.
        "library_id": "demo-library",
        "name": "演示选题库 · 知识科普赛道",
        "creator": "演示创作者",
        "format": "items",
        "items": items,
    }, use_llm=False)



@router.post("/api/videos/upload")
async def upload_video(
    file: UploadFile = File(...),
    creator: str = Form(""),
    analyzer: str = Form(""),
    auto_analyze: bool = Form(True),
) -> dict[str, Any]:
    suffix = Path(file.filename or "video.mp4").suffix or ".mp4"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = Path(tmp.name)
    if tmp_path.stat().st_size > MAX_UPLOAD_MB * 1024 * 1024:
        tmp_path.unlink()
        raise HTTPException(413, f"file exceeds {MAX_UPLOAD_MB} MB")

    stored, digest = storage.save_upload(tmp_path, file.filename or f"upload{suffix}")
    tmp_path.unlink()
    video_id = uuid.uuid4().hex[:12]

    if auto_analyze:
        job = jobs.create_job("analyze", {
            "video_path": str(stored),
            "analyzer": analyzer,
            "hints": {"video_id": video_id, "creator": creator},
        })
        jobs.run_in_thread(job, analyze_video_job)
        job_id = job.id
    else:
        job_id = None

    return {
        "video_id": video_id,
        "filename": stored.name,
        "path": str(stored),
        "sha256": digest,
        "job_id": job_id,
        "status": "queued" if job_id else "uploaded",
    }


@router.get("/api/videos")
def list_videos() -> list[dict[str, Any]]:
    return [
        {
            "video_id": s.video.video_id,
            "filename": s.video.filename,
            "creator": s.video.creator,
            "duration_sec": s.video.duration_sec,
            "topic": s.content.topic,
            "analyzer": s.meta.analyzer,
            "generated_at": s.meta.generated_at.isoformat() if s.meta.generated_at else None,
        }
        for s in storage.list_styles()
    ]


@router.get("/api/videos/{video_id}")
def get_video(video_id: str) -> dict[str, Any]:
    spec = storage.load_style(video_id)
    if spec is None:
        raise HTTPException(404, "video not analyzed yet")
    return spec.model_dump(mode="json")


@router.delete("/api/videos/{video_id}")
def delete_video(video_id: str) -> dict[str, bool]:
    return {"deleted": storage.delete_video(video_id)}


@router.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(404, "job not found")
    return job.snapshot()


@router.get("/api/jobs")
def list_jobs() -> list[dict[str, Any]]:
    return [j.snapshot() for j in jobs.list_jobs()]


@router.post("/api/analyze/seeded")
def analyze_seeded(count: int = 5, creator: str = "demo_creator") -> dict[str, Any]:
    """Generate N mock videos (no upload) to demo the full pipeline instantly."""
    from ..pipeline.mock_analyzer import MockAnalyzer

    analyzer = MockAnalyzer()
    ids = []
    dummy = Path("samples/mock/seeded.mp4")
    dummy.parent.mkdir(parents=True, exist_ok=True)
    if not dummy.exists():
        dummy.write_bytes(b"")
    # Deterministic ids so re-seeding replaces the demo set instead of piling up.
    # Only touches seeded-demo-* — real uploads use content-hash ids.
    for old in storage.RESULT_DIR.glob("seeded-demo-*.style.json"):
        try:
            old.unlink()
        except OSError:
            pass
    for i in range(count):
        vid = f"seeded-demo-{i + 1}"
        hints = {"video_id": vid, "creator": creator, "duration_sec": 45 + i * 17}
        result = analyzer.analyze(dummy, hints)
        result.spec.video.filename = f"demo_{i+1}.mp4"
        storage.save_style(result.spec)
        ids.append(vid)
    return {"video_ids": ids, "creator": creator, "count": len(ids)}


@router.post("/api/collections")
def create_collection(payload: dict[str, Any]) -> dict[str, Any]:
    cid = payload.get("id") or uuid.uuid4().hex[:12]
    data = {
        "id": cid,
        "name": payload.get("name", "未命名系列"),
        "creator": payload.get("creator", ""),
        "video_ids": payload.get("video_ids", []),
    }
    storage.save_collection(data)
    return data


@router.get("/api/collections")
def list_collections() -> list[dict[str, Any]]:
    return storage.list_collections()


@router.get("/api/collections/{collection_id}")
def get_collection(collection_id: str) -> dict[str, Any]:
    data = storage.load_collection(collection_id)
    if data is None:
        raise HTTPException(404, "collection not found")
    return data


@router.post("/api/collections/{collection_id}")
def update_collection(collection_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    data = storage.load_collection(collection_id)
    if data is None:
        raise HTTPException(404, "collection not found")
    for key in ("name", "creator", "video_ids"):
        if key in payload:
            data[key] = payload[key]
    storage.save_collection(data)
    return data


@router.post("/api/collections/{collection_id}/distill")
def distill_collection(collection_id: str, use_llm: bool = False) -> dict[str, Any]:
    data = storage.load_collection(collection_id)
    if data is None:
        raise HTTPException(404, "collection not found")
    specs = [s for vid in data["video_ids"] if (s := storage.load_style(vid)) is not None]
    if len(specs) < 2:
        raise HTTPException(400, "至少需要 2 条已分析的视频")
    report = distill(specs, use_llm=use_llm)
    path = save_report(report, collection_id, storage.COLLECTION_DIR)
    data["last_distill"] = {
        "at": datetime.now().isoformat(timespec="seconds"),
        # save_report already appends ".workflow"; with_suffix would double it.
        "report_json": str(path),
        "report_md": str(path.with_name(f"{collection_id}.workflow.md")),
    }
    storage.save_collection(data)
    return report.as_dict()


@router.get("/api/collections/{collection_id}/report.md")
def get_report_md(collection_id: str) -> FileResponse:
    path = storage.COLLECTION_DIR / f"{collection_id}.workflow.md"
    if not path.exists():
        raise HTTPException(404, "report not found")
    return FileResponse(path, media_type="text/markdown; charset=utf-8")


@router.get("/api/feature-catalog")
def feature_catalog() -> list[dict[str, str]]:
    from ..distill.features import feature_catalog as cat

    return cat()
