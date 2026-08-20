# -*- coding: utf-8 -*-
"""Build TalentMatch 8/20 voiceover: timeline, SRT, MiniMax TTS, muxed mp4."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

VIDEO = Path(r"C:\Users\34254\Videos\8月20日的match1-4.mp4")
VIDEO_OUT = Path(r"C:\Users\34254\Videos\8月20日的match1-4_配音.mp4")
DESKTOP = Path(r"C:\Users\34254\Desktop")
DOCS = Path(r"D:\2\docs\competition-delivery")
WORK = DESKTOP / "TalentMatch_0820_vo"
FFMPEG = Path(r"C:\Users\34254\AppData\Local\com.minimax.hub\current\resources\ffmpeg\ffmpeg.exe")
FFPROBE = Path(r"C:\Users\34254\AppData\Local\com.minimax.hub\current\resources\ffmpeg\ffprobe.exe")
VIDEO_DURATION = 429.50
VOICE_ID = "Friendly_Person"
MODEL = "speech-2.8-hd"
SPEED = 1.15

# start, end, text, screen. Times are planned windows; TTS is placed at start and padded.
LINES: list[dict] = [
    # 00:00–00:27 片头
    {"start": 0.40, "end": 5.00, "text": "招聘里真正难的，不只是找到一份简历。", "screen": "片头海报：人岗智能匹配链路系统 / TALENTMATCH"},
    {"start": 5.35, "end": 13.90, "text": "更重要的是弄清：岗位需要什么样的人，候选人为什么合适，评估之后下一步怎么推进。", "screen": "海报六个能力点与底部价值点"},
    {"start": 14.25, "end": 22.70, "text": "TalentMatch 把岗位趋势、岗位管理、人才评估、面试协同和人才培养，连成一条完整流程。", "screen": "海报主标题与四个价值点"},
    {"start": 23.05, "end": 27.20, "text": "让每一次判断都有依据，也能继续跟踪。", "screen": "切页「找到更合适的人」"},
    # 00:27–00:54 首页 + 登录
    {"start": 27.50, "end": 34.10, "text": "进入首页。系统把复杂招聘信息，整理成 HR 能直接使用的答案。", "screen": "产品预览页：把复杂的招聘信息整理成 HR 能直接使用的答案"},
    {"start": 34.40, "end": 41.00, "text": "打开真实岗位，就能看到职责、任职要求和核心能力。", "screen": "首页推荐岗位卡片，打开资深前端工程师详情"},
    {"start": 41.30, "end": 47.40, "text": "接下来登录，进入完整招聘工作台。", "screen": "登录弹窗，演示账号登录中"},
    {"start": 47.80, "end": 54.10, "text": "登录后，岗位、评估、面试和培养，都在同一套工作台里。", "screen": "登录后扫过导航、特别关注"},
    # 00:54–01:09 流程切页
    {"start": 54.40, "end": 59.60, "text": "我们从一次完整招聘流程开始。", "screen": "切页「一次完整招聘流程」"},
    {"start": 60.10, "end": 66.80, "text": "正式发布岗位前，先回答：现在市场到底需要什么？", "screen": "切页「先看市场，再定方向」"},
    # 01:09–01:27 招聘趋势
    {"start": 67.80, "end": 75.20, "text": "进入招聘趋势。按岗位和技能，查看当前需求，以及不同年份的差异。", "screen": "招聘趋势：AI算法工程师 + PyTorch"},
    {"start": 75.50, "end": 82.40, "text": "比如看 AI 算法工程师搭配 PyTorch，切换两个年份，就能看到需求怎么变。", "screen": "时间对比 2023 与 2025，合计 357、同比 +108"},
    {"start": 82.70, "end": 86.90, "text": "数据对不上时会直接说明，不会为了出结果而强行估算。", "screen": "同年对比出现「数据不足」，再切到有效年份"},
    # 01:27–01:58 岗位管理 + 新岗位发现
    {"start": 87.20, "end": 93.40, "text": "确定方向后，进入岗位管理。五百多个在招岗位，集中到同一个入口。", "screen": "切页「从在招岗位，发现新需求」；在招岗位列表"},
    {"start": 93.70, "end": 100.80, "text": "可以按岗位或城市快速查找。打开详情，能看到职责、任职要求和核心能力。", "screen": "打开腾讯云 CodeBuddy 岗位详情；搜索「前端」"},
    {"start": 101.10, "end": 106.40, "text": "企业内部有新需求，也可以直接创建岗位。", "screen": "岗位管理列表与添加入口"},
    {"start": 106.70, "end": 112.90, "text": "招聘数据里反复出现的新角色，会整理进新岗位发现。", "screen": "新岗位发现，切到已批准"},
    {"start": 113.20, "end": 119.60, "text": "比如 AI Agent 工程师、数据治理工程师，批准后才会进入正式招聘体系。", "screen": "已批准：AI Agent工程师、数据治理工程师、大模型运维工程师"},
    # 01:58–02:42 能力变化 + 核验
    {"start": 120.00, "end": 125.80, "text": "岗位名称不变，真正需要的能力也可能一直在变。", "screen": "岗位能力变化：Java开发工程师"},
    {"start": 126.10, "end": 134.40, "text": "选择 Java 开发工程师和两个时间点，就能看到哪些要求新增、提高，哪些正在退出。", "screen": "2025-07-15 至 2026-01-20，11 项要求变化"},
    {"start": 134.70, "end": 139.80, "text": "招聘人员据此判断：哪些该写进新版职位描述。", "screen": "变化明细，切到岗位要求核验"},
    {"start": 140.10, "end": 145.80, "text": "准备写进职位描述的条件，还可以做岗位要求核验。", "screen": "输入核验问题"},
    {"start": 146.10, "end": 154.40, "text": "系统会逐条检查：哪些有招聘数据支持，哪些依据不足，哪些更适合人工确认。", "screen": "写入 Spring Boot 与 Rust 两条要求"},
    {"start": 154.70, "end": 162.80, "text": "熟悉 Java 与 Spring Boot 能找到市场依据；精通 Rust 量子编译框架，就会被单独拦出。", "screen": "核验结果：1 条有数据支持，1 条建议人工确认"},
    {"start": 163.10, "end": 168.40, "text": "岗位要求不再只靠经验填写，可以被检查，也能回看依据。", "screen": "核验结果页，准备进入图谱"},
    # 02:42–03:06 图谱
    {"start": 168.80, "end": 176.20, "text": "进入岗位能力图谱。岗位、技能和能力维度，放在同一张关系图里。", "screen": "岗位能力图谱全画布"},
    {"start": 176.50, "end": 183.80, "text": "可以按分类和月份筛选。点击岗位，就能看到相关核心技能。", "screen": "筛选后端与基础设施；点开游戏与客户端工程师"},
    {"start": 184.10, "end": 189.80, "text": "职位描述里的分散内容，变成一张可探索的能力地图。", "screen": "岗位节点详情"},
    # 03:06–04:12 人岗评估
    {"start": 190.10, "end": 194.40, "text": "上传一份简历，开始人岗评估。", "screen": "切页「上传一份简历，开始评估」"},
    {"start": 194.70, "end": 201.80, "text": "进入人岗评估。画布右侧可以用画笔和文字做讨论标注。", "screen": "空画布，草稿批注演示"},
    {"start": 202.10, "end": 209.60, "text": "点一键添加简历后，系统会整理姓名、技能、经验和目标岗位。", "screen": "生成林辰候选人卡片"},
    {"start": 209.90, "end": 216.80, "text": "每一项都保留在原文中的位置。打开卡片，就能检查解析结果。", "screen": "展开解析与抽取证据"},
    {"start": 217.10, "end": 224.40, "text": "确认岗位后开始评估。先有整体匹配结果，但不止一个分数。", "screen": "点智能评估"},
    {"start": 224.70, "end": 232.60, "text": "必备能力和加分能力分开看。这个分数不是录用概率，而是当前岗位要求覆盖了多少。", "screen": "林辰 66 分，良好匹配，前端开发工程师"},
    {"start": 232.90, "end": 238.40, "text": "比如林辰匹配前端开发工程师，得到良好匹配。", "screen": "林辰评估结果卡片"},
    {"start": 238.70, "end": 245.80, "text": "真实招聘通常不止一份简历。把第二位候选人放进同一块画布。", "screen": "添加已有：陈子航评估中"},
    {"start": 246.10, "end": 253.40, "text": "两人评估完成后，点最优人才选择，系统会标出当前更突出的人。", "screen": "最优人才：陈子航；林辰仍保留在画布上"},
    {"start": 253.70, "end": 257.20, "text": "每个人的优势、缺口和证据都还在。", "screen": "双人结果并排"},
    # 04:12–04:48 评估结果 + 对比
    {"start": 257.60, "end": 263.40, "text": "进入评估结果，可按优秀匹配或待复核筛人。", "screen": "评估结果：陈子航卓越匹配，建议优先进入技术面试"},
    {"start": 263.70, "end": 271.40, "text": "同一页能看到推荐建议、匹配维度、匹配依据、能力差距和风险说明。", "screen": "陈子航评估详情"},
    {"start": 271.70, "end": 278.40, "text": "给团队看时，可导出脱敏报告。重点人选也可以加入特别关注。", "screen": "导出 PDF / DOCX，下载栏出现脱敏报告"},
    {"start": 278.70, "end": 285.40, "text": "点查看完整能力图谱，还能回到这个人具备什么、还缺什么。", "screen": "人才能力图谱"},
    {"start": 285.70, "end": 291.20, "text": "两个人并排判断时，进入候选人横向对比。", "screen": "候选人横向对比页"},
    {"start": 291.50, "end": 297.80, "text": "技能、经验、学历、项目和协作，会分五栏展开，按岗位重点做选择。", "screen": "五维对比与 AI 对比分析"},
    # 04:48–05:15 面试
    {"start": 298.10, "end": 302.60, "text": "评估结束，可以直接安排面试。", "screen": "切页「评估结束，直接安排面试」"},
    {"start": 302.90, "end": 310.80, "text": "候选人和目标岗位会自动带入。页面还会给出轮次、时间和问题方向上的建议。", "screen": "创建面试：责任人、面试官、面试重点"},
    {"start": 311.10, "end": 318.20, "text": "创建后进入排期中心。待排期、待反馈和超时事项，会优先显示。", "screen": "排期日历、面试记录列表"},
    {"start": 318.50, "end": 323.20, "text": "面试官、轮次和提醒规则，都可以在这里统一配置。", "screen": "面试配置：内部成员、标准流程"},
    # 05:15–05:51 培养
    {"start": 323.50, "end": 329.40, "text": "暂时有能力缺口的人，也可以把差距变成培养任务。", "screen": "创建培养方案：陈子航，高级后端工程师，90 天"},
    {"start": 329.70, "end": 337.20, "text": "系统读取最近一次评估的岗位、分数和能力差距，生成分阶段任务。", "screen": "方案详情：差距、学习资源、30/60/90 任务"},
    {"start": 337.50, "end": 344.80, "text": "每项任务都有阶段、负责人和验收标准，也可以按差距匹配学习资源。", "screen": "阶段任务与学习资源"},
    {"start": 345.10, "end": 352.40, "text": "任务完成后，填写复评分数，以及项目链接、验收记录或证书编号。", "screen": "林辰培养复评与成果证据"},
    {"start": 352.70, "end": 358.80, "text": "系统会对比培养前后的结果。人才培养不再只是一句建议。", "screen": "陈子航方案进度到已完成"},
    # 05:51–06:36 亮点回看
    {"start": 359.20, "end": 364.80, "text": "再看几个关键点。第一，岗位要求可以被核验。", "screen": "切页「岗位要求，先核验再招聘」"},
    {"start": 365.10, "end": 372.80, "text": "有数据支持的条件会标出来；依据不足的，会交给负责人确认。", "screen": "回看核验结果，展开历史核验记录"},
    {"start": 373.10, "end": 381.20, "text": "第二，评估结论能回到原始证据。命中技能可以回到简历，也能对应岗位要求。", "screen": "人岗评估：命中技能回简历"},
    {"start": 381.50, "end": 387.20, "text": "没有依据的内容，不会直接当成可靠结论。", "screen": "评估证据回看"},
    {"start": 387.50, "end": 393.80, "text": "第三，同时支持看清一个人和比较一群人。", "screen": "双人画布与最优人才"},
    {"start": 394.10, "end": 401.80, "text": "单人看优势与短板，多人按同一岗位标准比较。", "screen": "陈子航人才图谱、横向对比再看一眼"},
    # 06:36–07:09 跟进收束
    {"start": 402.10, "end": 409.40, "text": "评估之后，结果还能继续跟进。合适的人进面试，有潜力的人进培养。", "screen": "切页「评估之后，结果继续跟进」"},
    {"start": 409.70, "end": 416.40, "text": "面试工作台能接到待办，培养方案能记录任务和复评。", "screen": "创建面试步骤、面试工作台"},
    {"start": 416.70, "end": 424.20, "text": "从岗位到人才，再到面试和培养，全程围绕同一份记录推进。", "screen": "横向对比快切、评估结果操作区"},
    {"start": 424.50, "end": 429.20, "text": "TalentMatch 让岗位要求有依据，让判断能解释，也让培养结果可以复查。", "screen": "再次打开培养方案，定格人才培养页"},
]

SECTIONS = [
    ("01_open", 0, 4),
    ("02_home", 4, 8),
    ("03_flow", 8, 10),
    ("04_trend", 10, 13),
    ("05_jobs", 13, 18),
    ("06_verify", 18, 25),
    ("07_graph", 25, 28),
    ("08_assess", 28, 39),
    ("09_result", 39, 45),
    ("10_interview", 45, 49),
    ("11_train", 49, 54),
    ("12_highlight", 54, 60),
    ("13_close", 60, 64),
]


def fmt_ts(sec: float, srt: bool = False) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    if srt:
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    if h:
        return f"{h:d}:{m:02d}:{s:02d}.{ms:03d}"[:10]
    return f"{m:02d}:{s:02d}.{ms // 10:02d}"


def pause_after(i: int) -> float:
    if i >= len(LINES) - 1:
        return 0.0
    gap = LINES[i + 1]["start"] - LINES[i]["end"]
    return max(0.25, min(0.80, round(gap, 2))) if gap > 0 else 0.30


def section_prompt(a: int, b: int) -> str:
    parts: list[str] = []
    for i in range(a, b):
        parts.append(LINES[i]["text"])
        if i < b - 1:
            gap = LINES[i + 1]["start"] - LINES[i]["end"]
            pause = max(0.25, min(1.20, round(gap if gap > 0 else 0.30, 2)))
            parts.append(f"<#{pause}#>")
    return "".join(parts)


def write_docs() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    md_lines = [
        "# TalentMatch 8月20日成片台词时间轴",
        "",
        "对应视频：`C:\\\\Users\\\\34254\\\\Videos\\\\8月20日的match1-4.mp4`",
        f"成片时长：**7 分 09 秒**（{VIDEO_DURATION:.1f} 秒）",
        "",
        "配音以本片画面为准。桌面操作稿和 `1.txt` 只作语气参考，和本片不一致的地方已经改掉。",
        "",
        "MiniMax：`speech-2.8-hd` / `Friendly_Person` / speed `1.15` / `language_boost=Chinese`",
        "停顿：句间用 MiniMax `<#x#>`（秒，0.01–99.99，不可连续两个停顿标签）；段与段之间用静音对齐画面。",
        "",
        "---",
        "",
    ]
    last_sec = None
    sec_names = {
        0: "00:00–00:27　片头海报",
        4: "00:27–00:54　首页 → 登录",
        8: "00:54–01:09　完整流程切页",
        10: "01:09–01:27　招聘趋势",
        13: "01:27–01:58　在招岗位 → 新岗位发现",
        18: "01:58–02:48　岗位能力变化 + 要求核验",
        25: "02:48–03:10　岗位能力图谱",
        28: "03:10–04:17　人岗评估",
        39: "04:17–04:58　评估结果 → 横向对比",
        45: "04:58–05:23　安排面试",
        49: "05:23–05:59　人才培养",
        54: "05:59–06:42　重点回看",
        60: "06:42–07:09　继续跟进 + 收束",
    }
    for i, line in enumerate(LINES):
        if i in sec_names:
            md_lines += [f"## {sec_names[i]}", "", "| 时间 | 台词 | 停顿 | 画面 |", "|------|------|------|------|"]
        nxt_pause = pause_after(i)
        pause_cell = f"句后 {nxt_pause:.2f}s" if i < len(LINES) - 1 else "片尾留白"
        md_lines.append(
            f"| **{fmt_ts(line['start'])} – {fmt_ts(line['end'])}** | {line['text']} | {pause_cell} | {line['screen']} |"
        )
        if i + 1 in sec_names or i == len(LINES) - 1:
            md_lines += ["", "---", ""]
    md_lines += [
        "## 本片相对旧稿改掉的地方",
        "",
        "- 首页口播对准「把复杂招聘信息整理成 HR 能直接使用的答案」，不念旧稿里的岗位规模 / 热门技能，因为本段没有滚到那一块。",
        "- 不念登录邮箱、页面英文装饰、画布上的手写数字、记事本、Word 启动弹窗。",
        "- 新岗位发现只讲已批准列表，不提待审核空状态。",
        "- 能力变化口播不报旧片的 2023 日期；本片是 2025-07-15 到 2026-01-20。",
        "- 林辰画布结果是良好匹配，陈子航是卓越匹配。对比页数字如有出入，口播不念冲突分数。",
        "- 04:51 之后是亮点回看和闭环快切，不当成全新功能再讲一遍。",
        "- 结尾定格培养方案，不说回到首页。",
        "",
        "## 自审清单",
        "",
        "生成后按下面几条核对。",
        "",
        "1. 每句实际时长不超过时间窗，空镜不超过 1.5 秒无人声，除非切页需要呼吸。",
        "2. 切页句要在切页还在时读完，不要拖到下一屏功能页。",
        "3. 禁说：记事本 / test2.txt、Word 弹窗、OPENING 等英文装饰、待审核空列表、获取最新趋势、58 分、回首页。",
        "4. 趋势页可以提「数据不足」，因为画面确实出现过。",
        "5. 结尾落在人才培养方案，不要补「回到首页主标题」。",
        "",
    ]
    (DOCS / "TalentMatch_0820_成片台词时间轴.md").write_text("\n".join(md_lines), encoding="utf-8")

    srt = []
    for i, line in enumerate(LINES, 1):
        srt += [
            str(i),
            f"{fmt_ts(line['start'], True)} --> {fmt_ts(line['end'], True)}",
            line["text"],
            "",
        ]
    srt_text = "\n".join(srt)
    (DOCS / "TalentMatch_0820_成片台词.srt").write_text(srt_text, encoding="utf-8")
    (DESKTOP / "TalentMatch_0820_成片台词.srt").write_text(srt_text, encoding="utf-8")

    mx = [
        "# TalentMatch 8月20日 MiniMax 合成文本",
        "",
        "模型：`speech-2.8-hd`",
        "音色：`Friendly_Person`",
        "语速：`1.15`",
        "语言增强：`Chinese`",
        "情感：默认（不填）",
        "",
        "下面按段给出可直接粘贴到 MiniMax 的文本。`<#x#>` 是句间停顿秒数，不要连续写两个停顿标签。",
        "生成后用静音把每一段对齐到段首时间。",
        "",
    ]
    for name, a, b in SECTIONS:
        start = LINES[a]["start"]
        end = LINES[b - 1]["end"]
        mx += [
            f"## {name}　{fmt_ts(start)} – {fmt_ts(end)}",
            "",
            "```",
            section_prompt(a, b),
            "```",
            "",
        ]
    (DOCS / "TalentMatch_0820_MiniMax合成文本.md").write_text("\n".join(mx), encoding="utf-8")
    (DESKTOP / "TalentMatch_0820_MiniMax合成文本.md").write_text("\n".join(mx), encoding="utf-8")
    print("wrote docs")


def load_auth() -> tuple[str | None, str | None]:
    key = os.environ.get("MINIMAX_API_KEY") or os.environ.get("MINIMAX_GROUP_TOKEN")
    group = os.environ.get("MINIMAX_GROUP_ID")
    token_file = Path(os.environ.get("TEMP", r"C:\Users\34254\AppData\Local\Temp")) / "minimax-hub-gateway-token"
    group_file = Path(os.environ.get("TEMP", r"C:\Users\34254\AppData\Local\Temp")) / "minimax-hub-gateway-group-id"
    if not key and token_file.exists():
        key = token_file.read_text(encoding="utf-8").strip()
    if not group and group_file.exists():
        group = group_file.read_text(encoding="utf-8").strip()
    return key or None, group or None


def t2a(text: str, filename: str) -> tuple[Path, float]:
    key, group = load_auth()
    if not key:
        raise RuntimeError("No MiniMax credential available")
    body = {
        "model": MODEL,
        "text": text,
        "stream": False,
        "language_boost": "Chinese",
        "output_format": "hex",
        "voice_setting": {
            "voice_id": VOICE_ID,
            "speed": SPEED,
            "vol": 1,
            "pitch": 0,
        },
        "audio_setting": {
            "sample_rate": 32000,
            "bitrate": 128000,
            "format": "mp3",
            "channel": 1,
        },
        "pronunciation_dict": {
            "tone": [
                "TalentMatch/Talent Match",
                "PyTorch/PyTorch",
                "Spring Boot/Spring Boot",
            ]
        },
        "subtitle_enable": True,
    }
    endpoints = []
    if group:
        endpoints.append(f"https://api.minimaxi.com/v1/t2a_v2?GroupId={group}")
        endpoints.append(f"https://api.minimax.chat/v1/t2a_v2?GroupId={group}")
    endpoints.append("https://api.minimaxi.com/v1/t2a_v2")
    last_err = None
    data = None
    for url in endpoints:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            last_err = f"{url} HTTP {e.code} {e.read()[:300]!r}"
        except Exception as e:  # noqa: BLE001
            last_err = f"{url} {e}"
    if data is None:
        raise RuntimeError(last_err or "t2a failed")
    base_resp = data.get("base_resp") or {}
    if base_resp.get("status_code") not in (0, None) and "data" not in data:
        raise RuntimeError(f"MiniMax error: {base_resp}")
    audio_hex = (data.get("data") or {}).get("audio")
    if not audio_hex:
        raise RuntimeError(f"no audio in response keys={list(data.keys())} base={base_resp}")
    out = WORK / f"{filename}.mp3"
    out.write_bytes(bytes.fromhex(audio_hex))
    extra = data.get("extra_info") or {}
    duration = float(extra.get("audio_length") or 0) / 1000.0
    if duration <= 0:
        duration = probe_duration(out)
    sub = data.get("data", {}).get("subtitle_file")
    if sub:
        (WORK / f"{filename}_subtitle.json").write_text(
            sub if isinstance(sub, str) else json.dumps(sub, ensure_ascii=False),
            encoding="utf-8",
        )
    return out, duration


def probe_duration(path: Path) -> float:
    r = subprocess.run(
        [str(FFPROBE), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(r.stdout.strip())


def make_silence(path: Path, seconds: float) -> None:
    subprocess.run(
        [
            str(FFMPEG), "-y", "-f", "lavfi", "-i", "anullsrc=r=32000:cl=mono",
            "-t", f"{max(0.01, seconds):.3f}", "-c:a", "libmp3lame", "-q:a", "4", str(path),
        ],
        check=True,
        capture_output=True,
    )


def concat_mp3(parts: list[Path], out: Path) -> None:
    lst = WORK / "concat.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    subprocess.run(
        [str(FFMPEG), "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
        check=True,
        capture_output=True,
    )


def generate_audio() -> Path:
    WORK.mkdir(parents=True, exist_ok=True)
    report = []
    clips: list[Path] = []
    cursor = 0.0
    lead = WORK / "_lead.mp3"
    make_silence(lead, LINES[0]["start"])
    clips.append(lead)
    cursor = LINES[0]["start"]

    for name, a, b in SECTIONS:
        prompt = section_prompt(a, b)
        path, dur = t2a(prompt, name)
        window = LINES[b - 1]["end"] - LINES[a]["start"]
        overrun = dur - window
        report.append(
            {
                "section": name,
                "planned_start": LINES[a]["start"],
                "planned_end": LINES[b - 1]["end"],
                "actual": round(dur, 3),
                "window": round(window, 3),
                "overrun": round(overrun, 3),
                "chars": len(prompt.replace("<#", "").replace("#>", "")),
            }
        )
        print(f"{name}: {dur:.2f}s / window {window:.2f}s overrun={overrun:.2f}")
        gap_before = LINES[a]["start"] - cursor
        if gap_before > 0.02:
            sil = WORK / f"_gap_{name}.mp3"
            make_silence(sil, gap_before)
            clips.append(sil)
            cursor += gap_before
        use = path
        if overrun > 0.35:
            sped = WORK / f"{name}_fit.mp3"
            tempo = min(1.12, dur / window)
            subprocess.run(
                [str(FFMPEG), "-y", "-i", str(path), "-filter:a", f"atempo={tempo:.4f}", str(sped)],
                check=True,
                capture_output=True,
            )
            use = sped
            dur = probe_duration(use)
            report[-1]["fitted"] = round(dur, 3)
            report[-1]["tempo"] = round(tempo, 4)
            print(f"  fitted -> {dur:.2f}s tempo={tempo:.3f}")
        clips.append(use)
        cursor += dur
        remain = LINES[b - 1]["end"] - cursor
        # keep remaining silence until next section start; next loop handles gap_before

    tail = VIDEO_DURATION - cursor
    if tail > 0.05:
        sil = WORK / "_tail.mp3"
        make_silence(sil, tail)
        clips.append(sil)
        cursor += tail

    voice = WORK / "TalentMatch_0820_voiceover.mp3"
    concat_mp3(clips, voice)
    wav_check = probe_duration(voice)
    (WORK / "review.json").write_text(json.dumps({"duration": wav_check, "sections": report}, ensure_ascii=False, indent=2), encoding="utf-8")
    final_mp3 = DESKTOP / "TalentMatch_0820_voiceover.mp3"
    subprocess.run([str(FFMPEG), "-y", "-i", str(voice), "-c:a", "libmp3lame", "-q:a", "2", str(final_mp3)], check=True, capture_output=True)
    print("voice duration", wav_check)
    return final_mp3


def mux(voice: Path) -> None:
    subprocess.run(
        [
            str(FFMPEG), "-y",
            "-i", str(VIDEO),
            "-i", str(voice),
            "-c:v", "copy",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "48000",
            "-shortest",
            "-movflags", "+faststart",
            str(VIDEO_OUT),
        ],
        check=True,
        capture_output=True,
    )
    print("muxed", VIDEO_OUT)


def self_review() -> None:
    review = json.loads((WORK / "review.json").read_text(encoding="utf-8"))
    forbidden = ["记事本", "test2", "Word", "OPENING", "MARKET FIRST", "待审核", "获取最新趋势", "58分", "回首页", "admin@", "2023年7月"]
    hits = []
    for line in LINES:
        for w in forbidden:
            if w.lower() in line["text"].lower():
                hits.append((w, line["text"]))
    over = [s for s in review["sections"] if s.get("overrun", 0) > 0.6 and "fitted" not in s]
    print("FORBIDDEN_HITS", hits)
    print("UNFIXED_OVERRUNS", over)
    print("VOICE_DURATION", review["duration"])


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    write_docs()
    if mode == "docs":
        sys.exit(0)
    voice = generate_audio()
    mux(voice)
    self_review()
