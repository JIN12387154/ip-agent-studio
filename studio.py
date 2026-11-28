"""Shared local records for the creation desk and its MCP clients."""
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import uuid
from contextlib import contextmanager
import shot_direction
import director

APP = Path(__file__).resolve().parent
DATA = Path(os.environ.get("IP_STUDIO_DATA", APP / ".local")).resolve()
MEDIA = DATA / "media"
INBOX = DATA / "角色交付"
PY_MCP = APP / ".venv/Scripts/python.exe"
if not PY_MCP.is_file():
    PY_MCP = Path(sys.executable).with_name("python.exe")


def runtime_path(name, default):
    """A per-machine path can be set by environment or in the ignored local settings."""
    settings = APP / ".local/runtime.json"
    value = os.environ.get(name)
    if not value and settings.is_file():
        value = json.loads(settings.read_text(encoding="utf-8-sig")).get(name)
    return Path(value or default).expanduser()


paper_dirs = (APP / "optional/storybook-cartoon-3d", APP.parent / "storybook-cartoon-3d")
PAPER_PACKAGE = runtime_path("IP_STUDIO_PAPER", next((p for p in paper_dirs if (p/"assets/web/paper3d.js").is_file()), paper_dirs[0]))
PAPER_ENGINE = all((PAPER_PACKAGE / "assets/web" / f).is_file() for f in
                   ("paper3d.js","mechanisms.js","direction.js","spring.js","fibers.svg"))

TEMPLATES = [
    {"id":"paper","name":"立体纸艺剧场","description":"把本期要点做成可动的纸艺装置。参考样片展示另一期定制场景。","kind":"13 秒实片节选"},
    {"id": "editorial", "name": "现代图文", "description": "留白、重点词和按顺序展开的步骤。", "kind": "代码动画"},
    {"id": "poster", "name": "活力海报", "description": "放大关键一句，用色块带动节奏。", "kind": "代码动画"},
]
SLOTS = {"front": "正面母图", "threequarter": "四分之三侧面", "side": "侧面", "back": "背面"}
BUILTIN_VIEWS = {"/assets/host.webp","/assets/foldbird.webp"}
AGENTS = {"google": "Google Antigravity", "workbuddy": "WorkBuddy", "doubao": "豆包 · 方舟智能体", "other": "其他 MCP 客户端"}
AGENTS.update({"codex":"OpenAI Codex","claude":"Claude Code","gemini":"Gemini CLI","cursor":"Cursor","copilot":"GitHub Copilot",
               "openai":"OpenAI API","deepseek":"DeepSeek API","qwen":"通义千问 API","localapi":"本地模型 API","customapi":"自定义兼容 API"})
MOTIONS = ["enter","focus","compare","recap"]
OPEN_JOBS = ("待领取", "已领取", "提交中", "待核对")
SAMPLE_TEXT = "为什么竖屏素材导出后，两边会有黑边？先打开项目设置，看画布是不是横屏。把画布改成九比十六，再检查画面边缘。"


def uid():
    return uuid.uuid4().hex


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def string(value, name, limit=140, optional=False):
    if not isinstance(value, str) or (not optional and not value.strip()) or len(value) > limit:
        raise ValueError(f"请检查{name}，最多 {limit} 字。")
    return value.strip()


def enum(value, choices, label):
    if value not in choices:
        raise ValueError(f"{label}无效。")
    return value


@contextmanager
def database():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / "studio.sqlite3", timeout=8)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    MEDIA.mkdir(parents=True, exist_ok=True)
    INBOX.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, body TEXT NOT NULL, updated REAL, PRIMARY KEY (kind,id))")
        db.execute("CREATE INDEX IF NOT EXISTS by_kind_updated ON records(kind,updated DESC)")
        # Old clients can still be connected during an in-place desktop upgrade.
        db.execute("""CREATE TRIGGER IF NOT EXISTS keep_cancelled_job
            BEFORE UPDATE ON records WHEN OLD.kind='job' AND json_extract(OLD.body,'$.status')='已取消'
            AND json_extract(NEW.body,'$.status')!='已取消'
            BEGIN SELECT RAISE(ABORT,'assignment cancelled'); END""")
        # Pre-upgrade services may still scan this database while their own films finish.
        db.execute("""CREATE TRIGGER IF NOT EXISTS keep_observed_model_wait
            BEFORE UPDATE ON records WHEN OLD.kind='job' AND json_extract(OLD.body,'$.observeWorker')=1
            AND json_extract(NEW.body,'$.status')='待核对'
            AND json_extract(NEW.body,'$.stopReason') IN ('agent_idle','client_idle')
            BEGIN SELECT RAISE(IGNORE); END""")
        sample = {"id": "xiaojing", "name": "小镜", "bio": "帮第一次剪视频的人解决一个具体问题。", "tone": "亲切、直截了当",
                  "look": "圆框眼镜、短黑发、米白上衣，讲重点时用右手指向画面。", "views": {"front": "/assets/host.webp"}, "rev": 1}
        db.execute("INSERT OR IGNORE INTO records VALUES ('ip',?,?,?)", (sample["id"], packed(sample), 0))
        bird={"id":"foldbird","name":"阿折","bio":"用纸艺机关演示一个具体问题。","tone":"简短、清楚",
              "look":"暖黄色折纸鸟，青绿色翅膀和珊瑚色围巾。","views":{"front":"/assets/foldbird.webp"},"rev":1}
        db.execute("INSERT OR IGNORE INTO records VALUES ('ip',?,?,?)",(bird["id"],packed(bird),-1))


def read(db, kind, key):
    row = db.execute("SELECT body FROM records WHERE kind=? AND id=?", (kind, key)).fetchone()
    if row is None:
        raise ValueError("找不到这条记录，请刷新后重试。")
    return json.loads(row[0])


def rows(db, kind):
    return [json.loads(r[0]) for r in db.execute("SELECT body FROM records WHERE kind=? ORDER BY updated DESC", (kind,))]


def put(db, kind, data):
    db.execute("INSERT INTO records VALUES (?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body,updated=excluded.updated",
               (kind, data["id"], packed(data), time.time()))
    return data


def record_event(item, label, at=None):
    at = time.time() if at is None else at
    events = item.setdefault("activity", [])
    if not events or events[-1]["label"] != label:
        events.append({"at": at, "label": label})
        del events[:-32]
    item["activityAt"] = at


def check_rev(record, rev):
    if record["rev"] != rev:
        raise ValueError("此版本已更新。请刷新查看最新内容，再保存修改。")


def check_view(value):
    if isinstance(value, str) and value in BUILTIN_VIEWS:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"/media/[a-f0-9]{32}\.webp", value):
        raise ValueError("请先选择本机图片。")
    if not (MEDIA / Path(value).name).is_file():
        raise ValueError("角色图片未找到。")
    return value


def save_ip(data):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        key = data.get("id")
        old = read(db, "ip", key) if key else None
        if old:
            check_rev(old, data.get("rev"))
        views = {enum(k, SLOTS, "视角"): check_view(v) for k, v in data.get("views", {}).items()}
        new = {"id": key or uid(), "name": string(data.get("name"), "角色名", 28),
            "bio": string(data.get("bio", ""), "栏目受众与定位", 220, True), "tone": string(data.get("tone", ""), "说话方式", 90, True),
            "look": string(data.get("look", ""), "外观描述", 400, True), "views": views, "rev": old["rev"] if old else 1}
        if new == old:
            return old
        if old:
            new["rev"] += 1
        return put(db, "ip", new)


def estimated_shots(text):
    # Preserve every sentence. Split on actual punctuation, including shorter spoken fragments.
    chunks = [s.strip() for s in re.findall(r'[^。！？!?\n]+[。！？!?]*|[。！？!?]+', text) if s.strip()]
    spans = []
    for chunk in chunks:
        spans.extend(chunk[i:i+115] for i in range(0, len(chunk), 115))
    result, at = [], 0.0
    for chunk in spans:
        end = round(at + max(1.6, len(chunk) / 4.5), 2)
        result.append({"text": chunk, "start": at, "end": end})
        at = end
    return result


def srt_clock(stamp):
    h, m, s, ms = re.split(r"[:,.]", stamp)
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def read_srt(source):
    text = (source / "captions.generated.srt").read_text(encoding="utf-8-sig")
    segments = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        lines = block.splitlines()
        if len(lines) < 3:
            continue
        start, end = [srt_clock(x.strip()) for x in lines[1].split("-->")]
        segments.append({"start": start, "end": end, "text": "".join(lines[2:]).strip()})
    return segments


class DeletedSample(ValueError):
    """The owner deleted this proof while a worker was still active."""


def check_sample(film):
    if film.get("sampleDeleted"):
        raise DeletedSample("这版小样已删除。")


def create_draft(data,film_id=None):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        film = read(db, "film", film_id) if film_id else None
        if film is not None:
            check_sample(film)
            if film.get("draft"):
                existing = read(db, "draft", film["draft"])
                check_rev(existing, film["rev"])
                return existing
        ip = read(db, "ip", data.get("ip"))
        template = enum(data.get("template"), [t["id"] for t in TEMPLATES], "模板")
        aspect = enum(data.get("aspect", "9:16"), ["9:16", "16:9"], "画幅")
        source = enum(data.get("source", "text"), ["text", "audio", "video"], "素材类型")
        media = None
        if source == "text":
            transcript = string(data.get("text"), "口播稿", 5000)
            cues = estimated_shots(transcript)
        else:
            media = read(db, "media", data.get("media"))
            if media["kind"] != source:
                raise ValueError("素材类型不匹配。")
            if not (MEDIA / media["id"] / "captions.generated.srt").is_file():
                raise ValueError("请先完成本机转写。")
            cues = read_srt(MEDIA / media["id"])
        if not cues:
            raise ValueError("没有可用的台词，请检查素材。")
        roles = ["主持人提问", "图解展开", "指向重点", "收束观点"]
        for i, cue in enumerate(cues):
            role = roles[-1] if len(cues) > 1 and i == len(cues)-1 else roles[min(i, 2)]
            motion = "compare" if re.search("对比|对照|黑边|分别",cue["text"]) else ("enter" if i==0 else ("recap" if i==len(cues)-1 else "focus"))
            cue.update({"action": role, "motion":motion, "side": "left" if i % 2 == 0 else "right"})
            shot_direction.apply(cue)
        series = data.get("series") or ""
        if series:
            read(db, "series", series)
        draft = {"id": uid(), "ip": ip["id"], "host": ip, "title": string(data.get("title"), "作品标题", 90),
                 "template": template, "aspect": aspect, "source": source, "media": media, "shots": cues,
                 "series": series, "rev": 1, "updated": time.time(), "by": "本地素材拆分", "timed": source != "text"}
        put(db, "draft", draft)
        if film is not None:
            film.update(draft=draft["id"], rev=draft["rev"])
            put(db, "film", film)
        return draft


def edit_shot(draft, data):
    index = data.get("index")
    if type(index) is not int or not 0 <= index < len(draft["shots"]):
        raise ValueError("镜头编号无效。")
    previous = draft["shots"][index]
    shot = {**previous,
            "text":string(data.get("text"),"字幕",5000 if previous.get("sourceCues") else 500),
            "action":string(data.get("action"),"镜头动作",220),
            "side":enum(data.get("side",previous["side"]),["left","right","off"],"主持人位置"),
            "motion":enum(data.get("motion",previous.get("motion","enter")),MOTIONS,"动效")}
    if shot["text"]!=previous["text"]:
        shot.pop("sourceCues",None)
        shot.pop("captions",None)
    if "direction" in data:
        return shot_direction.apply(shot,data["direction"])
    if previous.get("directionSource") in ("agent","manual") and shot["action"]==previous["action"]:
        if shot["motion"]!=previous.get("motion"):
            layout = {"compare":"compare","focus":"focus"}.get(shot["motion"],"sequence")
            shot["direction"]={**previous["direction"],"layout":layout}
        return shot
    if shot.get("direction") and all(shot.get(k)==previous.get(k) for k in ("text","action","motion")):
        return shot
    shot_direction.apply(shot)
    if shot["directionSource"]=="preset" and shot["motion"]!=previous.get("motion"):
        shot["directionSource"]="manual-preset"
    return shot


def preview_shot(data):
    with database() as db:
        draft=read(db,"draft",data.get("id"))
        check_rev(draft,data.get("rev"))
        shot=edit_shot(draft,data)
        return {"direction":shot["direction"],"directionSource":shot["directionSource"]}


def save_shots(data):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        draft = read(db, "draft", data.get("id"))
        check_rev(draft, data.get("rev"))
        edited=edit_shot(draft,data)
        if edited.get("sourceCues"):
            edited["captions"]=director.captions(edited)
        draft["shots"][data["index"]]=edited
        draft.update({"rev": draft["rev"]+1, "updated": time.time(), "by": "手动修订"})
        return put(db, "draft", draft)


def make_series(data):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        d = read(db, "draft", data.get("draft"))
        name = string(data.get("name"), "栏目名", 45)
        series = put(db, "series", {"id": uid(), "name": name, "ip": d["ip"], "aspect": d["aspect"], "template": d["template"]})
        d.update({"series": series["id"], "updated": time.time()})
        put(db, "draft", d)
        return series


def queue(kind, key, target, mode="queue", model="", film_id=None, directed=False, share_frames=False, art_review=False):
    enum(target, AGENTS, "Agent")
    enum(kind, ["draft","ip"], "任务类型")
    if kind == "ip" and target in {"doubao","openai","deepseek","qwen","localapi","customapi"}:
        raise ValueError("这个 API 支持文字分镜。角色出图请选择支持交付图片的客户端。")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if film_id:
            film=read(db,"film",film_id)
            check_sample(film)
        item = read(db, kind, key)
        for job in rows(db, "job"):
            same_assignment = (job["kind"] == kind and job["key"] == key and job["rev"] == item["rev"]
                               and job["target"] == target and job.get("mode","queue") == mode
                               and job.get("model","") == model and job.get("filmId") == film_id)
            if same_assignment and job["status"] in (*OPEN_JOBS, "已交回"):
                return job
        task = put(db, "job", {"id": uid(), "kind": kind, "key": key, "rev": item["rev"], "target": target, "model":model, "filmId":film_id,
            "title": item.get("title") or item["name"], "mode":mode, "status": "提交中" if mode=="direct" else "待领取",
            "created": time.time(), "note": "", "snapshot": item,
            **({"revision":film["revision"]} if film_id and film.get("revision") else {}),
            **({"observeWorker":True} if kind=="draft" else {}),
            **({"workflow":"director-v1","shareFrames":share_frames is True,"artReview":art_review} if directed and kind=="draft" else {})})
        if film_id:
            check_rev(item,film["rev"])
            if film["draft"]!=key:
                raise ValueError("本期委托与草稿不匹配。")
            phase="等待 "+AGENTS[target]+(" 交回分镜" if mode=="direct" else " 在客户端领取并交回分镜")
            film.update(assignment=task["id"],planPending=True,phase=phase,updated=time.time())
            if mode=="direct":
                film["planner"]={"target":target,"mode":mode,"model":model}
                if share_frames:
                    film["planner"]["shareFrames"]=True
            put(db,"film",film)
        return task


def public_job(job):
    return {k:v for k,v in job.items() if k not in ("snapshot","outline","directions","workerProbe","runnerPid","observeWorker")}


def job_list(db):
    result = []
    for job in rows(db, "job"):
        out = public_job(job)
        out["canCancel"] = job["status"] in OPEN_JOBS
        if out["canCancel"] and read(db, job["kind"], job["key"])["rev"] != job["rev"]:
            out["status"] = "原版本已更新"
        result.append(out)
    return result


def requested_slots(ip):
    missing = [slot for slot in SLOTS if not ip["views"].get(slot)]
    return missing or [slot for slot in SLOTS if slot != "front"]


def claim_job(key, target, via, model_used="", retry=False):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        job = matching_job(db, key, target)
        restart = job["status"]=="待核对" and ((retry and job.get("claimedVia")=="cli")
                   or (via=="mcp" and job.get("stopReason")=="client_idle"))
        if job.get("mode", "queue") != "queue" or (job["status"] not in ("待领取", "已领取") and not restart):
            raise ValueError("这项任务当前无法领取。")
        check_rev(read(db, job["kind"], job["key"]), job["rev"])
        if job["kind"] == "ip":
            (INBOX/job["id"]).mkdir(exist_ok=True)
        first = job["status"] == "待领取" or restart
        if not first and job.get("claimedVia") == "cli" and via != "cli":
            raise ValueError("工作台已启动该 Agent。可在当前任务中查看进度。")
        if model_used:
            job["reportedModel"] = reported_model(job, model_used)
        if first:
            job.update(status="已领取", claimed=time.time(), claimedVia=via, note="")
            job.pop("stopReason",None)
            job.pop("ended",None)
        elif via == "mcp" and job.get("claimedVia") == "handoff":
            job["claimedVia"] = via
        if job.get("filmId") and via == "mcp" and not job.get("receivedByClient"):
            job["receivedByClient"] = time.time()
        if via=="mcp" and job["kind"]=="draft":
            record_event(job,"客户端已读取当前编导步骤")
        put(db, "job", job)
        return job, first


def cancel_job(data):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        job = read(db, "job", data.get("id"))
        if job["status"] == "已取消":
            return public_job(job)
        if job["status"] not in OPEN_JOBS:
            raise ValueError("任务已经结束，请查看最新结果。")
        job.update(status="已取消", cancelled=time.time(), note="")
        put(db, "job", job)
        if job.get("filmId"):
            film = read(db, "film", job["filmId"])
            if film.get("assignment") == job["id"] and film.get("planPending"):
                film.update(state="sample_failed", planPending=False, planIssue=False,
                            phase="分镜委托已取消", error="可以重新制作这版小样。", updated=time.time())
                put(db, "film", film)
        return public_job(job)


def brief(job):
    item = job["snapshot"]
    model_note = (" 用户指定模型 "+job["model"]+"，请在客户端选择该型号，交回时填写 model_used。"
                  if job.get("mode")=="queue" and job.get("model") else "")
    if job["kind"] == "ip":
        return {"task": public_job(job), "name": item["name"], "description": item["look"], "persona": item["bio"],
                "masterImage": str((APP/"web"/item["views"]["front"].lstrip("/")) if item["views"].get("front") in BUILTIN_VIEWS else (MEDIA / Path(item["views"]["front"]).name)) if item["views"].get("front") else None,
                "deliverTo": str(INBOX / job["id"]), "requestedViews": {k:SLOTS[k] for k in requested_slots(item)},
                "instruction":"按母图和外观说明绘制 requestedViews 中每个角度。将图片写入 deliverTo，使用视角键作文件名（如 side.png），工作台会自动收图。也可直接调用 deliver_character 交回文件映射。"+model_note}
    if job.get("workflow")=="director-v1":
        data=director.brief(job)
        if data["stage"]=="outline":
            data["delivery"]="先调用 deliver_outline 交回全片拆解，然后重新领取本任务读取第一批镜头。"
            if job.get("shareFrames") and item.get("visualSurvey"):
                data["keyframeSheet"]=str(MEDIA/item["media"]["id"]/"visual-survey-v1.jpg")
        else:
            data["delivery"]="用 deliver_storyboard 交回本批，每批保存后重新领取，直至所有镜头完成。"
        return {"task":public_job(job),**data}
    return {"task": public_job(job), "role": item["host"]["name"], "persona": item["host"]["bio"],
            "template": item["template"], "aspect": item["aspect"],
            "shots": [{"index":i, "text":s["text"], "start":s["start"], "end":s["end"]} for i,s in enumerate(item["shots"])],
            "directionGuide":shot_direction.GUIDE,
            "instruction":"按本期台词逐镜返回 action、motion、side 和可执行的 direction。参考 directionGuide 的格式，重选本镜物件和动作。保持原句、顺序、时间。motion 选 enter、focus、compare、recap，side 选 left、right、off。"+model_note}


def matching_job(db, key, target, kind=None):
    job = read(db, "job", key)
    if job["target"] != target or (kind and kind != job["kind"]):
        raise ValueError("这项任务不属于当前接入端或类型不匹配。")
    return job


def reported_model(job, value):
    model_used=string(value,"客户端回报模型",180,True)
    if job.get("mode")=="queue" and job.get("model") and model_used!=job["model"]:
        raise ValueError("这项委托指定了 "+job["model"]+"。请用该模型完成，并在 model_used 中回报型号。")
    return model_used


def finish_job(db, job, item, model_used):
    item["rev"] += 1
    if job["kind"] == "draft":
        item.update({"by": AGENTS[job["target"]], "updated": time.time(),
                     "planner":{"target":job["target"],"model":job.get("model",""),"mode":job.get("mode","queue")}})
        if model_used:
            item["planner"]["reportedModel"]=model_used
    if model_used:
        job["reportedModel"]=model_used
    put(db, job["kind"], item)
    job.update({"status": "已交回", "ended": time.time(), "note": f"已保存到版本 {item['rev']}"})
    put(db, "job", job)
    if job.get("filmId"):
        film=read(db,"film",job["filmId"])
        if film.get("assignment")==job["id"] and film.get("planPending"):
            film.update(snapshot=item,rev=item["rev"],planner=item["planner"],planComplete=True,updated=time.time())
            record_event(film, f"已校验并保存 {len(item['shots'])} 个镜头", job["ended"])
            put(db,"film",film)
    return public_job(job)


def deliver_outline(key,target,outline,model_used="",attempt=None):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        job=matching_job(db,key,target,"draft")
        if job.get("mode")=="direct" and attempt is None:
            raise ValueError("这项委托已由工作台自动执行。")
        if job.get("workflow")!="director-v1" or (attempt is not None and job.get("started")!=attempt):
            raise ValueError("这项委托未等待本次全片拆解。")
        reported_model(job,model_used)
        if job["status"] not in ("待领取","已领取","提交中","已交回"):
            raise ValueError("委托已结束。")
        plan=director.outline_for(job["snapshot"],outline,job.get("artReview"))
        if job.get("outline")==plan:
            return public_job(job)
        if job.get("outline"):
            raise ValueError("此版本已锁定全片镜头表。")
        check_rev(read(db,"draft",job["key"]),job["rev"])
        job.update(outline=plan,sceneCount=len(plan["scenes"]),completedShots=0,directions=[])
        record_event(job,f"全片拆解已保存：{len(director.units(job['snapshot']))} 段原话编为 {job['sceneCount']} 镜")
        job["lastOutputAt"]=job["activityAt"]
        put(db,"job",job)
        return public_job(job)


def save_directed_batch(db,job,changes,model_used):
    if not job.get("outline"):
        raise ValueError("请先交回覆盖全部原话的全片拆解。")
    done=len(job["directions"])
    start=changes[0].get("index") if isinstance(changes,list) and changes and isinstance(changes[0],dict) else None
    if type(start) is not int or not 0 <= start <= done:
        raise ValueError(f"下一批应从索引 {done} 开始。")
    batch=director.directions_for(director.normalize_actions(changes,job["outline"]["scenes"]),start,job["sceneCount"])
    for frame in job["outline"].get("art",{}).get("frames",[]):
        offset=frame["shot"]-1-start
        if 0<=offset<len(batch):
            design=batch[offset]["direction"]
            if design.get("framing","stage")!=frame["framing"]:
                raise ValueError(f"第 {frame['shot']} 镜需要落实美术方案中的 {frame['framing']} 构图。")
            if frame["shot"]==1 and all(next((b["op"] for b in design["beats"] if b["target"]==i),"")=="reveal" for i in range(len(design["objects"]))):
                raise ValueError("开场的所有主体都在等待入场。请让主物从首帧可见。")
    if start<done or job["status"]=="已交回":
        if batch==job["directions"][start:start+len(batch)]:
            return public_job(job)
        raise ValueError("这批镜头与已保存的指令不一致。")
    draft=read(db,"draft",job["key"])
    check_rev(draft,job["rev"])
    job["directions"].extend(batch)
    done=len(job["directions"])
    job["completedShots"]=done
    record_event(job,f"可执行镜头已校验 {done} / {job['sceneCount']}")
    job["lastOutputAt"]=job["activityAt"]
    if done < job["sceneCount"]:
        put(db,"job",job)
        return public_job(job)
    shots=director.assemble(job["snapshot"],job["outline"],job["directions"])
    if job.get("revision"):
        visual_keys=("start","end","side","motion","direction")
        def visuals(items):
            return [[s.get(k) for k in visual_keys] for s in items]
        previous=job["snapshot"]
        revision=job["revision"]
        old_clips=revision.get("sampleSegments") or (previous.get("director") or {}).get("art",{}).get("frames",[])
        old_selection=sorted({clip["shot"] for clip in old_clips})
        new_selection=sorted({frame["shot"] for frame in job["outline"].get("art",{}).get("frames",[])})
        if (visuals(previous["shots"])==visuals(shots)
                and (revision.get("sampleMode")=="opening" or old_selection==new_selection)):
            raise ValueError("模型交回的画面和选段与原小样相同，请将修改意见落实到镜头构图、动作或选段。")
    draft["shots"]=shots
    draft["director"]={**job["outline"],"style":draft["template"],"sourceCount":len(director.units(job["snapshot"]))}
    return finish_job(db,job,draft,model_used)


def deliver_shots(key, target, changes, model_used="", attempt=None):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        job = matching_job(db, key, target, "draft")
        if job.get("mode")=="direct" and attempt is None:
            raise ValueError("这项委托已由工作台自动执行。")
        if attempt is not None and job.get("started") != attempt:
            raise ValueError("这次调用已结束。")
        if job.get("workflow")=="director-v1":
            if job["status"] not in ("待领取","已领取","提交中","已交回"):
                raise ValueError("委托已结束。")
            return save_directed_batch(db,job,changes,reported_model(job,model_used))
        if job["status"] == "已交回":
            return public_job(job)
        if job["status"] not in ("待领取", "已领取", "提交中"):
            raise ValueError("任务已结束。")
        model_used=reported_model(job,model_used)
        draft = read(db, "draft", job["key"])
        check_rev(draft, job["rev"])
        if not isinstance(changes,list) or len(changes) != len(draft["shots"]):
            raise ValueError("交回的镜头数量不匹配。")
        for i, change in enumerate(changes):
            if not isinstance(change,dict) or type(change.get("index")) is not int or change["index"] != i:
                raise ValueError("镜头序号须从 0 连续递增。")
            draft["shots"][i].update({"action": string(change.get("action"), "镜头动作", 220),
                "motion":enum(change.get("motion",draft["shots"][i].get("motion","enter")),MOTIONS,"预演动作"),
                "side": enum(change.get("side"), ["left","right","off"], "主持人位置")})
            shot_direction.apply(draft["shots"][i],change.get("direction"),"agent")
        return finish_job(db, job, draft, model_used)


def normalize_image(source):
    from PIL import Image, ImageOps
    from io import BytesIO
    with Image.open(source) as raw:
        if raw.width * raw.height > 32_000_000:
            raise ValueError("图片过大，请用 3200 像素以内的角色图。")
        im = ImageOps.exif_transpose(raw).convert("RGBA")
        im.thumbnail((1400,1400), Image.Resampling.LANCZOS)
        buf = BytesIO()
        im.save(buf, "WEBP", quality=92)
    name = uid()+".webp"
    (MEDIA / name).write_bytes(buf.getvalue())
    return "/media/"+name


def deliver_character(key, target, files, model_used="", attempt=None):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        job = matching_job(db, key, target, "ip")
        if job["status"] == "已交回":
            return public_job(job)
        if job["status"] not in ("待领取", "已领取", "提交中"):
            raise ValueError("这项角色任务已经结束。")
        if attempt is not None and attempt!=job.get("claimed"):
            raise ValueError("此领取记录已由后续制作接替。")
        model_used=reported_model(job,model_used)
        ip = read(db,"ip",job["key"])
        check_rev(ip,job["rev"])
        required=requested_slots(job["snapshot"])
        if not isinstance(files,dict) or not set(required)<=files.keys()<=SLOTS.keys():
            raise ValueError("请交回本次要求的所有视角图。")
        paths = {}
        for slot in required:
            name=files[slot]
            root = (INBOX / job["id"]).resolve()
            path = (root / string(name,"文件名",120)).resolve()
            if path.parent != root or not path.is_file() or path.suffix.lower() not in {".jpg",".jpeg",".png",".webp"} or path.stat().st_size > 16_000_000:
                raise ValueError("请将每张图片放进本次任务的交付目录。")
            paths[slot] = path
        saved = {}
        try:
            for slot, path in paths.items():
                saved[slot]=normalize_image(path)
            ip["views"] = {**ip["views"], **saved}
            return finish_job(db,job,ip,model_used)
        except Exception:
            for url in saved.values():
                (MEDIA/Path(url).name).unlink(missing_ok=True)
            raise
