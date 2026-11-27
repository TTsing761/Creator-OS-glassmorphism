# ReelDistill · 个人自媒体工作台

一个本地优先的自媒体数据分析工作台。主界面为**中性色玻璃拟态**（磨砂白面板浮在柔和灰米色背景上，胶囊按钮 + 悬浮 Dock），顶部有概览/明细/新增/风格分段切换，**底部有 app 式标签栏**（工作台 / 流量 / 视频 / 选题 / 设置，点击即切）。左侧为分类树，右侧为详情抽屉；报告页与选题看板共用同一套玻璃皮肤。早期 Fish 风格三栏工作台保留在 `/studio`。

**四大模块**（左侧导航）：
- **工作台**：跨平台流量概览、最近分析、工作流引导
- **流量数据**：抖音 / 小红书 / 哔哩哔哩 内容表现表（播放、点赞、评论、互动率、涨粉）
- **视频分析**：上传视频 → AI 拆解选题/内容结构/风格 → 弹出独立可视化报告页
- **爆款选题库**：导入外部热门内容元数据 → AI 拆解选题与 Hook → 创作者画像与爆款对比

**当前状态**：`builtin` 真实分析器已跑通（ffmpeg + OpenCV + PySceneDetect + librosa + faster-whisper），可输出切镜数/镜头长度/主色板/亮度/饱和度/BPM/静音比/响度，以及口播转写文本；无依赖时自动回落到 `mock`。所有数据本地处理，不主动访问任何平台。

---

## 1. 快速开始（无需 GPU / ffmpeg）

```bash
cd E:\WorkBuddy\reel-distill
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 命令行端到端演示
python scripts/demo.py

# Web 界面
python -m app.main
# 浏览器打开 http://127.0.0.1:8765  （内容馆风格主界面）
# /studio 是 Fish 风格三栏工作台，/legacy 是更早的单页界面
# 顶部「✦ 演示数据」一键生成流量 + 视频 + 选题库演示数据
# 独立报告页 /report/{video_id}，选题库看板 /library/{library_id}
```

Web 界面点右上角「生成演示数据」→ 进入「系列与工作流」→ 点「蒸馏工作流」，即可看到完整报告。

导出供外部分析器使用的 schema：

```bash
python scripts/export_schema.py   # -> schemas/style.schema.json
```

---

## 2. 四种分析器后端

| 后端 | 状态 | 依赖 | 用途 |
|---|---|---|---|
| `mock` | 可用 | 无 | 端到端演示、蒸馏算法调试 |
| `builtin` | 可用（降级） | ffmpeg, scenedetect, opencv-python, librosa | 自己拼的开源零件流水线 |
| `reverse-video` | 适配器就绪 | 外部 skill 输出的 style.json | 最完整的风格拆解（12 维） |
| `openvideo` | 适配器就绪 | Node 24+, openvideo CLI 或已有 run 目录 | 抖音短视频场景 |

### 接 `travishshaikh/reverse-video`（MIT）

它是 Claude Code skill，不是 Python 库。流程：

1. 安装 skill（注意 README 里的 clone 地址是 `kelano86/reverse-video`，与仓库页 `travishshaikh/reverse-video` 不一致，先确认归属，建议 fork 锁定）。
2. 对视频运行 `reverse <视频路径>`，得到目录：`teardown.md`、`style.json`、`img/`、`work/`。
3. 在本系统上传视频时选择 `reverse-video` 分析器，并在 hints 里传 `import_dir`：

```python
from app.pipeline.orchestrator import analyze_video
spec = analyze_video(Path("video.mp4"), "reverse-video", {"import_dir": "/path/to/teardown", "creator": "张三"})
```

适配器把它的 style.json 映射到统一 `StyleSpec`，未映射字段保持安全默认值，限制项写入 `meta.limitations`。

### 接 `JackLee992/openvideo`（MIT）

1. `npm i -g openvideo`（或 clone 后 build），Node 24+。
2. `openvideo analyze ./video.mp4` 生成 `runs/<id>/{VIDEO_STYLE.md, shot-breakdown.json, edit-rhythm.json, captions.json, ...}`。
3. 选择 `openvideo` 分析器，hints 传 `import_dir` 指向该 run 目录；或直接传 `import_dir`，适配器跳过 CLI 调用。

真实抖音链接需要 cookie，本项目不碰登录态——只分析用户自己上传的文件。

### 接 `builtin`（自拼开源零件）

```bash
# 一次性：装依赖 + 把 ffmpeg/ffprobe 下载到 tools/bin（无需管理员/改 PATH）
.venv/Scripts/python.exe -m pip install -r requirements-analyser.txt
.venv/Scripts/python.exe scripts/setup_tools.py

# 自检：一条命令看这台机器到底测出了什么
.venv/Scripts/python.exe scripts/analyze_file.py 你的视频.mp4
```

能力：ffprobe 元数据、PySceneDetect 切镜（含中位/最短/最长镜头）、OpenCV 调色板/亮度/饱和度/三分构图、
librosa BPM/静音比/响度、节奏曲线，以及 **faster-whisper 语音转写**（口播原文 + 按剪辑点切段的结构时间轴）。

二进制查找顺序：`FFMPEG_BIN`/`FFPROBE_BIN` 环境变量 → `tools/bin/` → 系统 PATH。
缺依赖时自动降级并在报告里标注限制，不会崩。

可选环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `REELDISTILL_ANALYZER` | `auto` | `auto` 有依赖就用 builtin，否则 mock；也可强制 `builtin`/`mock` |
| `REELDISTILL_ASR` | `1` | 设为 `0` 跳过语音转写（更快） |
| `REELDISTILL_ASR_MODEL` | `small` | faster-whisper 模型规格，国内建议配 `HF_ENDPOINT=https://hf-mirror.com` |
| `REELDISTILL_CUT_THRESHOLD` | `27` | 切镜灵敏度，越高越严格 |

`GET /api/health` 会返回 `capabilities`（ffmpeg/opencv/scenedetect/librosa 是否就绪）与 `default_analyzer`。

---

## 3. 统一数据契约 `StyleSpec`

所有分析器输出同一 schema（`app/schemas/style.py`），分九组：

- **video**：身份与技术元数据
- **content**：选题、核心信息、结构分段、钩子、CTA
- **visual**：色调（调色板/亮度/饱和/冷暖）、构图、镜头语言（景别/运镜/人脸）
- **editing**：剪辑点/频率/类型、节奏曲线、转场
- **captions**：位置/字体/颜色/每条词数/停留/强调方式
- **audio**：人声（语速/停顿/响度）、配乐（BPM/流派/情绪）、音效、静音比
- **narrative**：语气、情绪曲线、叙事结构、人设
- **evidence**：结论 + 置信度标签（measured / heard / seen / inferred）
- **meta**：分析器版本、限制、置信度统计

置信度标签沿用 reverse-video 的做法，避免把 LLM 推断伪装成测量结果。

---

## 4. 蒸馏层（本项目自研部分）

`app/distill/` 四步：

1. **features.py**：把 `StyleSpec` 展平成 43 维特征（30 数值 + 13 类别），带中文标签与分组。
2. **variance.py**：数值特征算变异系数，类别特征算主导度/熵 → 分 `invariant`（稳定风格）/ `variable`（可变内容）/ `semi-stable`。
3. **cluster.py**：z-score 标准化后 HDBSCAN（自动排除离群），fallback KMeans；输出簇画像。
4. **sop.py**：把不变量变成「稳定模板」，变量变成「每期槽位」，生成 Markdown 工作流手册（选题策略、脚本骨架、拍摄清单、剪辑字幕规范、配乐规范、复用流程）。可选接 OpenAI 兼容 LLM 做自然语言润色，**不允许编造新数值**。

关键设计：**先规则后 LLM**。规则版可离线、可复现、可验证；LLM 只做表达优化。

---

## 5. 热门选题库（导入式，不抓取）

对应"抓热门视频 → 分析选题"这类平台的核心能力，但**不自己写爬虫、不碰登录态和平台 ToS**。你用 MediaCrawler / CreatorHub 导出数据，或手动粘贴，系统只做拆解与归纳。

入口：主界面「热门选题库」→「打开选题库看板」，或直接访问 `/library/{id}`。支持三种导入：
- **CSV 粘贴**：自动识别中英文表头（标题/播放量/点赞/评论/标签…，兼容 MediaCrawler 导出）。
- **逐行文本**：`标题 | 链接 | 作者 | 点赞数`
- **JSON 粘贴**：数组或含 `items/data/videos` 的对象。

分析内容：每条产出选题品类、Hook 类型、情绪基调、互动评分、 virality 分层（按相对分位）、可复制性 1-10、"为什么火"和"怎么借鉴"；跨内容归纳创作者画像（领域定位、代表性 Hook、最佳选题方向、风格一致性）与**爆款 vs 普通内容对比**（Hook/选题/可复制性/标题长度/标签数）。

看板：数据 KPI、Hook 与选题分布、播放量×互动率散点、爆款对比表、TOP 内容、逐条明细。接了大模型接口时走 AI 分析，否则规则版（顶部标注）。

**边界**：不访问任何平台，只分析你有权使用的数据；只抽象结构与选题角度，不复制他人文案、素材、人设。

## 6. 大模型接口与 AI 报告

报告页与大模型接口已接通。接口走标准 OpenAI 兼容 `/v1/chat/completions`，一份配置可接云端 API 或本地模型。

**配置方式**（二选一）：
- Web 界面 → 「模型接口」页 → 填 Base URL / Key / 模型名 → 保存（仅本次运行有效，可点「测试连接」验证）。
- 复制 `.env.example` 为 `.env` 或设置环境变量，重启后永久生效。

示例：
```
# DeepSeek 云端
REELDISTILL_LLM_BASE_URL=https://api.deepseek.com/v1
REELDISTILL_LLM_API_KEY=sk-xxx
REELDISTILL_LLM_MODEL=deepseek-chat

# 本地 Ollama（Key 留空）
REELDISTILL_LLM_BASE_URL=http://127.0.0.1:11434/v1
REELDISTILL_LLM_MODEL=deepseek-r1:7b
```

**报告流程**：上传或分析完成 → 自动弹出独立报告页 `/report/{video_id}` → 也可在视频卡片点「查看 AI 报告」。报告页分四区：内容分析（含结构时间轴）、镜头剪辑（节奏曲线 + 剪辑类型分布）、风格档案（五维雷达图 + 调色板）、AI 综合结论。

**关于数据来源的诚实边界**：节奏曲线、调色板、剪辑分布等图表数据强校验来自测量结果，LLM 无法编造；文字解读在配置模型后由 LLM 生成，未配置时降级为规则版（报告顶部会明确标注 `规则版` / `AI · 模型名`）。当前 `mock` 分析器产出的是模拟测量值——要分析真实视频，需换用 `builtin` 或接入 reverse-video / openvideo 的真实拆解结果。

## 7. API

```
GET    /api/health
POST   /api/videos/upload          multipart: file, creator, analyzer, auto_analyze
GET    /api/videos                 视频列表
GET    /api/videos/{id}            完整 style.json
DELETE /api/videos/{id}
GET    /api/jobs/{id}              任务状态
POST   /api/analyze/seeded?count=6&creator=xxx   生成演示数据
POST   /api/collections            创建系列
GET    /api/collections
POST   /api/collections/{id}/distill?use_llm=false
GET    /api/collections/{id}/report.md
GET    /api/feature-catalog
```

---

## 8. 当前不做（明确边界）

- 版权合规：只抽象风格与结构，不复制素材、文案原句、音乐、人物形象。报告末尾固定输出边界提醒。
- 平台下载：不碰抖音/YouTube 登录态与 ToS，只处理用户上传文件。
- 生成视频：style.json 可直接喂给 `hypit-ai/hypit` 等下游工具，但本初稿不含生成能力。
- 生产级任务队列：当前用线程池 + 内存任务表；规模上来后换 Celery/Temporal + PostgreSQL。

---

## 9. 许可注意（正式使用前核对）

| 项目 | 许可 | 注意 |
|---|---|---|
| reverse-video | MIT | 依赖的 Demucs htdemucs 权重许可 unclear（部分训练数据仅研究用） |
| openvideo | MIT | — |
| PySceneDetect / OpenCV / faster-whisper | BSD / Apache / MIT | — |
| reelpack-alpha | **FSL-1.1-MIT** | 非标准 MIT，商用有限制；且 macOS only |
| Essentia | AGPL / 商业双许可 | 商用需确认 |
| hypit | Apache-2.0 with conditions | 下游生成时注意附加条件 |

当前项目仅本地学习与原型验证，不商用。
