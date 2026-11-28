"""Versioned video proofs and their explicitly approved, local full renders."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor

import studio as s
import production_events as events
import sample_cut
import shot_direction
import voice_activity

ROOT = s.DATA / "films"
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ip-film")
FPS = 30
LIMIT = 10.0
HIDDEN = getattr(subprocess,"CREATE_NO_WINDOW",0)
_waiting = set()
_waiting_lock = threading.Lock()
_locked_samples = set()
_cleanup_lock = threading.Lock()
_next_cleanup = 0.0


def remove_sample_files(key):
    folder=ROOT/key
    if not re.fullmatch("[a-f0-9]{32}",key) or folder.resolve()!=ROOT.resolve()/key:
        raise ValueError("小样输出目录无效。")
    with _cleanup_lock:
        try:
            for name in ("sample-picture.mp4","sample.pending.mp4","sample.mp4"):
                (folder/name).unlink(missing_ok=True)
        except PermissionError:
            _locked_samples.add(key)
        else:
            _locked_samples.discard(key)


def retry_sample_cleanup():
    global _next_cleanup
    now=time.monotonic()
    with _cleanup_lock:
        if not _locked_samples or now<_next_cleanup:
            return
        _next_cleanup=now+10
        keys=tuple(_locked_samples)
    for key in keys:
        remove_sample_files(key)


def sample_deleted(key):
    with s.database() as db:
        return bool(s.read(db,"film",key).get("sampleDeleted"))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def set_job(key,**values):
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        job=s.read(db,"film",key)
        s.check_sample(job)
        job.update(values,updated=time.time())
        if "phase" in values:
            job.pop("renderProgress",None)
            job.pop("renderProbe",None)
            s.record_event(job,values["phase"],job["updated"])
        return s.put(db,"film",job)


def can_delete_output(job):
    return job["state"]=="output_deleting" or (job["state"]=="complete" and bool(job.get("fullUrl")))


def public(job):
    return {k:v for k,v in job.items() if k not in ("input","snapshot","activity","activityAt","renderProgress","renderProbe")} | {
        "canDeleteOutput":can_delete_output(job),
        "sampleMode":job.get("sampleMode") or ("opening" if job.get("sampleHash") and not job.get("sampleSegments") else "highlights"),
        "hasLookboard":bool(job.get("snapshot",{}).get("director",{}).get("art"))}


def visible_state(film, task):
    if film["state"] == "sample_running" and film.get("planPending") and not film.get("planComplete"):
        status = task.get("status")
        if status == "待核对" or (not status and film.get("planIssue")):
            return "needs_attention"
        if status == "待领取" or (status == "已领取" and task.get("claimedVia") == "handoff"):
            return "awaiting_agent"
    return film["state"]


def progress(film, task):
    state = visible_state(film, task)
    full = state in ("full_running", "full_failed", "complete")
    start = (film.get("approved") if full else film.get("created")) or film["updated"]
    timeline = []

    def add(at, label):
        if at and at >= start and label:
            timeline.append({"at": at, "label": label})

    add(start, "已确认小样，开始制作全片" if full else "已创建小样任务")
    name = s.AGENTS.get(task.get("target"), "Agent")
    if task:
        direct = task.get("mode") == "direct"
        add(task.get("created"), f"已为 {name} 创建镜头委托")
        if direct:
            add(task.get("started"), f"工作台开始调用 {name}")
        else:
            if task.get("claimedVia") == "handoff":
                add(task.get("claimed"), "已准备客户端领取指令")
            add(task.get("receivedByClient") or (task.get("claimed") if task.get("claimedVia") == "mcp" else None),
                f"{name} 已领取镜头任务")
        if task["status"] == "待核对":
            add(task.get("ended") or film.get("updated"), "镜头委托已暂停，等待核对")
        add(task.get("cancelled"), "已取消镜头委托")
    for entry in (*film.get("activity", ()), *task.get("activity", ())):
        add(entry["at"], entry["label"])
    # Older projects only recorded the most recent film phase and assignment timestamps.
    if not film.get("planPending") and not any(e["at"]==film.get("updated") and e["label"]==film.get("phase") for e in timeline):
        add(film.get("updated"), film.get("phase"))
    timeline.sort(key=lambda e:e["at"])
    last = timeline[-1]
    last_at = max(last["at"], film.get("activityAt",0), task.get("activityAt",0))
    title, detail = last["label"], ""
    pending = film.get("planPending") and not film.get("planComplete")
    if state == "needs_attention":
        title = f"小样已停止，{name} 暂无新进展" if task.get("stopReason") in ("agent_idle","client_idle") else f"小样已暂停 · {name}"
        detail = (task.get("note") or film.get("phase") or "") + " 视频尚未开始渲染。"
        if task.get("stopReason")=="auto_route":
            title="请选择可自动执行的编导模型"
            detail=task.get("note","")+" 已有的转写和素材可以继续使用。"
    elif state == "awaiting_agent":
        title = f"等待 {name} 领取任务"
        detail = "在客户端打开这期委托。收到镜头安排后，工作台会自动开始制作小样。"
    elif pending:
        if task.get("mode") != "direct":
            title = f"{name} 已领取，等待交回镜头"
        if task.get("sceneCount"):
            detail=f"全片已拆成 {task['sceneCount']} 镜，已校验 {task.get('completedShots',0)} 镜。逐镜指令齐全后自动绘制小样。"
        else:
            detail = f"正在等 {name} 交回全片镜头安排，视频尚未开始渲染。"
    elif state.endswith("_failed"):
        title, detail = film["phase"], film.get("error","")
    elif state == "sample_ready":
        title = "小样已可以播放"
    elif state == "look_review":
        title = "请审看构图和关键动作"
        detail = "校样使用本期角色、镜头与绘图代码。采用这版画面方向后开始制作有声小样。"
    elif state == "complete":
        title = "全片已可以播放"
    return {**events.stage_progress(film,task,state),
            "title":title, "detail":detail, "started": start, "lastAt":last_at, "now":time.time(),
            "events":timeline[-32:], "frames":film.get("renderProgress"),
            "canRetryAgent":state=="needs_attention" and task.get("mode")=="direct",
            "canChoosePlanner":state=="needs_attention" and task.get("stopReason")=="auto_route"}


def status(key):
    with s.database() as db:
        db.execute("BEGIN")
        job=s.read(db,"film",key)
        out=public(job)
        task=s.read(db,"job",job["assignment"]) if job.get("assignment") else {}
        out["state"]=visible_state(job,task)
        out["progress"]=progress(job,task)
        out["current"]=not job.get("draft") or s.read(db,"draft",job["draft"])["rev"]==job.get("rev")
        return out


def start(data,asr,submit_plan=None,*,revision=None):
    request=s.string(data.get("request"),"制作标识",64)
    sample_mode=s.enum(data.get("sampleMode","highlights"),("highlights","opening"),"小样范围")
    if not re.fullmatch("[a-f0-9-]{32,36}",request):
        raise ValueError("制作标识无效，请重新打开制作页。")
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        for old in s.rows(db,"film"):
            if old["request"]==request:
                if old.get("sampleDeleted"):
                    raise ValueError("这份小样已删除，请从制作页重新开始。")
                return public(old)
        draft=None
        planner=data.get("planner")
        if data.get("draft"):
            draft=s.read(db,"draft",data["draft"])
            s.check_rev(draft,data.get("rev"))
            chosen=s.enum(data.get("aspect",draft["aspect"]),["9:16","16:9"],"输出画幅")
            if chosen!=draft["aspect"]:
                draft={**draft,"id":s.uid(),"rev":1,"aspect":chosen,"series":"","updated":time.time()}
                s.put(db,"draft",draft)
            existing=next((j for j in s.rows(db,"film") if not j.get("sampleDeleted") and j.get("draft")==draft["id"] and j.get("rev")==draft["rev"]
                           and j.get("sampleMode","opening" if j.get("sampleHash") else "highlights")==sample_mode
                           and (not planner or j.get("planner")==planner) and j["state"]!="sample_failed"),None)
            if existing:
                return public(existing)
        else:
            s.enum(data.get("source"),("text","audio","video"),"内容来源")
            s.enum(data.get("aspect","9:16"),("9:16","16:9"),"输出画幅")
            s.enum(data.get("template"),[t["id"] for t in s.TEMPLATES],"模板")
            ip=s.read(db,"ip",data.get("ip"))
            if not ip["views"].get("front"):
                raise ValueError("请在角色档案中导入正面母图，或选择已有母图的主持人。")
            if data["source"]=="text":
                s.string(data.get("text"),"口播稿",5000)
            else:
                media=s.read(db,"media",data.get("media"))
                if media["kind"]!=data["source"]:
                    raise ValueError("素材类型不匹配。")
            s.string(data.get("title"),"本期标题",90)
        job={"id":s.uid(),"request":request,"draft":draft["id"] if draft else None,"rev":draft["rev"] if draft else None,
             "title":draft["title"] if draft else data["title"],"aspect":draft["aspect"] if draft else data.get("aspect","9:16"),
             "state":"sample_running","phase":"已排队，准备制作小样","created":time.time(),"updated":time.time(),"input":data,
             "sampleMode":sample_mode}
        if draft:
            job["snapshot"]=draft
        if revision:
            job["revision"]=revision
        if planner:
            job["planner"]=planner
        elif draft and draft.get("planner"):
            job.update(planner=draft["planner"],planComplete=True)
        s.put(db,"film",job)
    POOL.submit(produce,job["id"],False,asr,submit_plan)
    return public(job)


def revise(data,asr,submit_plan,resolve_planner):
    """Branch from the exact proof that the viewer saw, including its original cue clock."""
    prompt=s.string(data.get("prompt"),"小样修改意见",2000)
    request=s.string(data.get("request"),"制作标识",64)
    if data.get("confirmed") is not True or not re.fullmatch("[a-f0-9-]{32,36}",request):
        raise ValueError("请在小样审片页提交本次修改意见。")
    parent_id=data.get("id")
    if not isinstance(parent_id,str) or not re.fullmatch("[a-f0-9]{32}",parent_id):
        raise ValueError("小样标识无效。")

    def prior_request(db):
        row=db.execute("SELECT body FROM records WHERE kind='film' AND json_extract(body,'$.request')=?",(request,)).fetchone()
        if row:
            existing=json.loads(row[0])
            previous=existing.get("revision") or {}
            if (previous.get("parentId")!=parent_id or previous.get("parentRev")!=data.get("rev")
                    or previous.get("prompt")!=prompt or previous.get("parentHash")!=data.get("sampleHash")):
                raise ValueError("这次提交标识已用于另一项制作，请重新打开修改窗口。")
            s.check_sample(existing)
            return public(existing)

    with s.database() as db:
        existing=prior_request(db)
        if existing:
            return existing
        parent=s.read(db,"film",parent_id)
        base=parent.get("snapshot") or s.read(db,"draft",parent["draft"])
    route=data.get("planner") or parent.get("planner") or base.get("planner")
    if not route:
        raise ValueError("请先选择一个已连接、可自动执行的编导模型。")
    planner=resolve_planner(route)
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        existing=prior_request(db)
        if existing:
            return existing
        parent=s.read(db,"film",parent_id)
        s.check_sample(parent)
        if (parent["state"]!="sample_ready" or not parent.get("sampleHash")
                or data.get("sampleHash")!=parent["sampleHash"] or data.get("rev")!=parent.get("rev")):
            raise ValueError("只能在当前待确认的小样上提交修改，请刷新后再试。")
        sample=ROOT/parent_id/"sample.mp4"
        if not sample.is_file() or digest(sample)!=parent["sampleHash"]:
            raise ValueError("原小样文件已变化或缺失，请刷新后核对。")
        base=parent.get("snapshot") or s.read(db,"draft",parent["draft"])
        s.check_rev(base,parent["rev"])
        now=time.time()
        draft={**base,"id":s.uid(),"updated":now}
        s.put(db,"draft",draft)
        mode=public(parent)["sampleMode"]
        revision={"parentId":parent_id,"parentRev":parent["rev"],"parentHash":parent["sampleHash"],"prompt":prompt,"sampleMode":mode,
                  "sampleSegments":parent.get("sampleSegments",[]),"sampleSeconds":parent.get("sampleSeconds"),"fps":parent.get("fps") or FPS}
        job={"id":s.uid(),"request":request,"draft":draft["id"],"rev":draft["rev"],"title":draft["title"],
             "aspect":draft["aspect"],"state":"sample_running","phase":"已收到修改意见，准备调用编导模型",
             "created":now,"updated":now,"snapshot":draft,"planner":planner,"revision":revision,
             "input":{k:v for k,v in (parent.get("input") or {}).items() if k in ("enableAudioFx","keepFootage")},
             "sampleMode":mode}
        s.record_event(job,job["phase"],now)
        s.put(db,"film",job)
    POOL.submit(produce,job["id"],False,asr,submit_plan)
    return public(job)


def retry(data,asr,submit_plan=None):
    with s.database() as db:
        job=s.read(db,"film",data.get("id"))
        s.check_sample(job)
        if job["state"]!="sample_failed":
            raise ValueError("只有制作失败的小样可在这里重试。")
        if job.get("needsDirection") and not job.get("planner"):
            raise ValueError("当前草稿缺少可执行镜头，请从草稿页选择编导模型制作小样。")
        inputs={"draft":job["draft"],"rev":s.read(db,"draft",job["draft"])["rev"]} if job.get("draft") else job["input"]
        if job.get("planner") and not job.get("planComplete"):
            inputs={**inputs,"planner":job["planner"]}
    return start({**inputs,"sampleMode":job.get("sampleMode","highlights"),"request":data.get("request")},asr,submit_plan,
                 revision=job.get("revision"))


def approve(data):
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        job=s.read(db,"film",data.get("id"))
        if data.get("confirmed") is not True or not job.get("sampleHash") or data.get("sampleHash")!=job["sampleHash"] or data.get("rev")!=job.get("rev"):
            raise ValueError("请在当前版本的小样播放器中确认。")
        s.check_rev(s.read(db,"draft",job["draft"]),job["rev"])
        if job["state"] in ("full_running","complete"):
            return public(job)
        sample=ROOT/job["id"]/"sample.mp4"
        if job["state"] not in ("sample_ready","full_failed") or not sample.is_file() or digest(sample)!=job["sampleHash"]:
            raise ValueError("当前小样尚未通过文件校验，请先重新制作小样。")
        job.update(state="full_running",phase="已确认这版小样，准备生成全片",approved=time.time(),updated=time.time(),error="")
        job.pop("renderProgress",None)
        s.put(db,"film",job)
    POOL.submit(produce,job["id"],True,None)
    return public(job)


def accept_look(data):
    """Compatibility for an already-open review tab from an older release."""
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        job=s.read(db,"film",data.get("id"))
        if job["state"] != "look_review":
            return public(job)
        ready=queue_legacy_look(db,job)
    if ready:
        POOL.submit(produce,job["id"],False,None)
    return public(job)


def queue_legacy_look(db,job):
    draft=s.read(db,"draft",job["draft"])
    changed=job["rev"]!=draft["rev"]
    phase=f"按当前已编辑 v{draft['rev']} 自动制作关键片段" if changed else "分镜已就绪，已自动排队制作关键片段"
    if changed:
        # Kept under a private record kind: historical design stays local and out of film responses.
        s.put(db,"look-archive",{"id":job["id"],"rev":job["rev"],"snapshot":job["snapshot"]})
    try:
        if not draft.get("director",{}).get("art",{}).get("frames") or not draft.get("shots"):
            raise ValueError("缺少导演方案")
        for shot in draft["shots"]:
            if shot.get("directionSource") not in ("agent","manual"):
                raise ValueError("缺少模型或编辑确认的逐镜指令")
            shot_direction.validate(shot.get("direction"))
    except (ValueError,TypeError,KeyError):
        job.update(state="sample_failed",phase="当前草稿需重新编导",error="请用编导模型整理当前草稿，再制作关键片段。",
                   updated=time.time(),needsDirection=True,planComplete=False,planPending=False)
        s.record_event(job,job["phase"],job["updated"])
        s.put(db,"film",job)
        return False
    job.update(state="sample_running",phase=phase,updated=time.time(),
               rev=draft["rev"],snapshot=draft,title=draft["title"],aspect=draft["aspect"],reviewLook=False,sampleMode="highlights")
    s.record_event(job,job["phase"],job["updated"])
    s.put(db,"film",job)
    return True


def interrupted_film(db,job):
    job.update(state="full_failed" if job["state"]=="full_running" else "sample_failed",
               error="负责接收制作结果的工作台进程已退出，可以继续重试。",phase="制作已中断",updated=time.time())
    job.pop("renderProgress",None)
    job.pop("renderProbe",None)
    s.record_event(job,job["phase"],job["updated"])
    s.put(db,"film",job)


def check_render_owners(db):
    for row in db.execute("""SELECT body FROM records WHERE kind='film'
            AND json_extract(body,'$.state') IN ('sample_running','full_running')
            AND json_extract(body,'$.renderProbe.ownerPid') IS NOT NULL""").fetchall():
        job=json.loads(row[0])
        probe=job["renderProbe"]
        attempt=job.get("approved" if job["state"]=="full_running" else "created")
        if probe.get("attempt")==attempt and events.owner_gone(probe["ownerPid"]):
            interrupted_film(db,job)


def recover(pending_only=False):
    resumed=[]
    discarded=[]
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        for job in s.rows(db,"film"):
            if job.get("outputDeleted") or job["state"]=="output_deleting":
                continue
            if job.get("sampleDeleted"):
                discarded.append(job["id"])
                continue
            if job["state"]=="look_review":
                if queue_legacy_look(db,job):
                    resumed.append(job["id"])
                continue
            if job["state"]=="sample_running" and job.get("reviewLook"):
                job.update(reviewLook=False,sampleMode="highlights")
                s.put(db,"film",job)
            if job.get("planPending") and job["state"]=="sample_running":
                with _waiting_lock:
                    _waiting.add(job["id"])
                continue
            if not pending_only and job["state"] in ("sample_running","full_running"):
                owner=(job.get("renderProbe") or {}).get("ownerPid")
                if not owner or events.owner_gone(owner):
                    interrupted_film(db,job)
    for key in resumed:
        POOL.submit(produce,key,False,None)
    for key in discarded:
        remove_sample_files(key)


def advance_agents():
    """Continue MCP or CLI assignments even when the review page is closed."""
    retry_sample_cleanup()
    with _waiting_lock:
        keys=tuple(_waiting)
    for key in keys:
        ready=False
        with s.database() as db:
            db.execute("BEGIN IMMEDIATE")
            film=s.read(db,"film",key)
            task=s.read(db,"job",film["assignment"])
            if not film.get("planPending") or task["status"]=="已取消":
                pass
            elif film.get("planComplete"):
                film.update(planPending=False,planIssue=False,phase="分镜已交回，准备渲染小样",updated=time.time())
                s.record_event(film,film["phase"],film["updated"])
                s.put(db,"film",film)
                ready=True
            elif s.read(db,"draft",film["draft"])["rev"]!=task["rev"]:
                film.update(state="sample_failed",planPending=False,phase="草稿已更新",error="请从最新草稿重新制作小样。",updated=time.time())
                s.record_event(film,film["phase"],film["updated"])
                s.put(db,"film",film)
            else:
                issue=task["status"]=="待核对"
                if issue!=bool(film.get("planIssue")):
                    phase=(task.get("note") or "请核对 Agent 委托") if issue else "等待 Agent 交回分镜"
                    film.update(planIssue=issue,phase=phase,updated=time.time())
                    s.put(db,"film",film)
                continue
        with _waiting_lock:
            _waiting.discard(key)
        if ready:
            POOL.submit(produce,key,False,None)


def probe_render(key,full,attempt,pid):
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        job=s.read(db,"film",key)
        if (job["state"]!=("full_running" if full else "sample_running")
                or job.get("approved" if full else "created")!=attempt or job.get("sampleDeleted")):
            raise InterruptedError("渲染已结束")
        job["renderProbe"]={"kind":"render","pid":pid,"ownerPid":os.getpid(),"attempt":attempt,"checkedAt":time.time()}
        s.put(db,"film",job)


def run(cmd,folder,env=None,timeout=300,on_line=None,current=None,on_alive=None):
    with (folder/"production.log").open("ab") as log:
        command=[str(x) for x in cmd]
        if on_line:
            code=events.follow(command,folder,on_line,env=env,log=log,timeout=timeout,current=current,on_alive=on_alive)
        else:
            code=subprocess.run(command,cwd=folder,stdout=log,stderr=subprocess.STDOUT,env=env,timeout=timeout,creationflags=HIDDEN).returncode
    if code:
        raise RuntimeError(f"{Path(str(cmd[0])).stem} 执行失败。请查看本期制作日志。")


def audio_plan(draft,folder):
    shots=[dict(shot_direction.ensure(sh)) for sh in draft["shots"]]
    wav=folder/"voice.wav"
    if draft["source"]=="text":
        pieces=[]
        for sh in shots:
            if sh.get("sourceCues"):
                sh["sourceCues"]=[dict(c) for c in sh["sourceCues"]]
            pieces.extend(sh.get("sourceCues") or [sh])
        (folder/"speech.json").write_text(s.packed([c["text"] for c in pieces]),encoding="utf-8-sig")
        run(["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",s.APP/"speech.ps1","-Folder",folder],folder,timeout=max(120,len(pieces)*9))
        total=0
        with wave.open(str(wav),"wb") as out:
            out.setparams((1,2,22050,0,"NONE","not compressed"))
            for i,sh in enumerate(pieces):
                part=folder/f"voice-{i:04}.wav"
                with wave.open(str(part),"rb") as voice:
                    if (voice.getnchannels(),voice.getsampwidth(),voice.getframerate())!=(1,2,22050) or voice.getnframes()<1:
                        raise ValueError("本机中文配音没有生成有效音轨。")
                    sh["start"]=total/22050
                    out.writeframes(voice.readframes(voice.getnframes()))
                    total+=voice.getnframes()
                    sh["end"]=total/22050
                part.unlink()
        for sh in shots:
            if sh.get("sourceCues"):
                sh.update(start=sh["sourceCues"][0]["start"],end=sh["sourceCues"][-1]["end"])
        length=total/22050
    else:
        run(["ffmpeg","-y","-v","error","-i",s.MEDIA/draft["media"]["file"],"-map","0:a:0","-vn","-ar","48000","-c:a","pcm_s16le",wav],folder)
        length=float(subprocess.check_output(["ffprobe","-v","error","-select_streams","a:0","-show_entries",
            "stream=duration","-of","default=noprint_wrappers=1:nokey=1",str(wav)],creationflags=HIDDEN))
        length=max(length, float(draft["media"]["duration"]),shots[-1]["end"])
    if length<=0:
        raise ValueError("音轨时长无效。")
    return shots,math.ceil(length*FPS)/FPS


def materials(job,folder):
    draft=job["snapshot"]
    shots,total=audio_plan(draft,folder)
    front=draft["host"]["views"].get("front")
    if not front:
        raise ValueError("这个版本缺少主持人母图，请选择已有形象的角色制作。")
    host=s.APP/"web"/front.lstrip("/") if front in s.BUILTIN_VIEWS else s.MEDIA/Path(s.check_view(front)).name
    shutil.copy2(host,folder/"host.webp")
    for asset in ("shot-motion.js","shot-motion.css","paper-stage.js","paper-set.js"):
        shutil.copy2(s.APP/"web"/asset,folder/asset)
    modules=s.APP/"node_modules"
    shutil.copy2(modules/"gsap/dist/gsap.min.js",folder/"gsap.min.js")
    package=s.PAPER_PACKAGE
    font=package/"runtime/fonts/NotoSansSC-VF.ttf"
    if not font.is_file():
        font=s.runtime_path("IP_STUDIO_FONT",Path(os.environ.get("SystemRoot","C:/Windows"))/"Fonts/simhei.ttf")
    shutil.copy2(font,folder/"studio.ttf")
    if draft["template"]=="paper" and s.PAPER_ENGINE and any(sh["directionSource"]=="preset" for sh in shots):
        web=package/"assets/web"
        shutil.copy2(web/"fibers.svg",folder/"fibers.svg")
        esbuild=modules/"esbuild/bin/esbuild"
        run(["node",esbuild,web/"paper3d.js","--bundle","--format=iife","--global-name=Paper","--outfile=paper.js"],folder)
    voice=voice_activity.measure(folder/"voice.wav",shots,FPS)
    for shot in shots:
        voice_activity.time_phrases(shot,voice)
    spec={"style":draft["template"],"name":draft["host"]["name"],"title":draft["title"],"shots":shots,"total":total,"aspect":draft["aspect"],
          "rig":"foldbird" if front=="/assets/foldbird.webp" else "image","voice":voice}
    if job.get("sampleMode","highlights")=="highlights":
        frames=draft.get("director",{}).get("art",{}).get("frames",[])
        spec["highlights"]=sample_cut.segments(shots,frames,total,FPS)
    (folder/"spec.json").write_text(s.packed(spec),encoding="utf-8")
    shutil.copy2(s.APP/"film.html",folder/"layout.template")
    return spec


def encode(key,spec,folder,full):
    total=spec["total"]
    excerpts=[] if full else spec.get("highlights",[])
    seconds=sum(p["endFrame"]-p["startFrame"] for p in excerpts)/FPS if excerpts else (total if full else min(total,LIMIT))
    if excerpts:
        numbers="、".join(str(p["shot"]) for p in excerpts)
        set_job(key,sampleSegments=excerpts,phase=f"已选取第 {numbers} 镜，准备绘制关键片段")
    width,height=(720,1280) if spec["aspect"]=="9:16" else (1280,720)
    phase="全片" if full else "小样"
    # Both runs use the same copy of the character, recording, timeline and layout.
    html_text=(folder/"layout.template").read_text(encoding="utf-8")
    substitutions={"WIDTH":str(width),"HEIGHT":str(height),"CLASS":spec["style"]+(" wide" if width>height else ""),
        "PAPER_JS":'<script src="paper.js"></script>' if (folder/"paper.js").is_file() else "",
        "PAPER_TEXTURE":"url('fibers.svg')" if (folder/"fibers.svg").is_file() else "none",
        "HOST":('<div id="host" class="host"><div class="host-portrait"><img src="host.webp" alt=""></div>'
                '<svg class="host-waves" viewBox="0 0 60 55" aria-hidden="true"><g fill="none" stroke="#f2ce83" stroke-width="3.8" stroke-linecap="round">'
                '<path d="M7 23q7 6 3 11"/><path d="M18 14q14 11 9 25"/><path d="M30 6q20 15 17 36"/></g></svg></div>'
                if "host-portrait" in html_text else '<img id="host" class="host" src="host.webp" alt="">'),
        "DURATION":str(round(seconds,8)),"SPEC":s.packed({**spec,"excerpts":excerpts,"fps":FPS}).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")}
    html_text=re.sub(r"__(WIDTH|HEIGHT|CLASS|PAPER_JS|PAPER_TEXTURE|HOST|DURATION|SPEC)__",lambda m:substitutions[m[1]],html_text)
    (folder/"index.html").write_text(html_text,encoding="utf-8")
    env=dict(os.environ,DO_NOT_TRACK="1",HYPERFRAMES_SKIP_SKILLS="1",HYPERFRAMES_FFMPEG_PATH=shutil.which("ffmpeg") or "ffmpeg",HYPERFRAMES_FFPROBE_PATH=shutil.which("ffprobe") or "ffprobe")
    browser=s.runtime_path("HYPERFRAMES_BROWSER_PATH",Path(os.getenv("ProgramFiles","C:/Program Files"))/"Google/Chrome/Application/chrome.exe")
    if browser.is_file():
        env["HYPERFRAMES_BROWSER_PATH"]=str(browser)
    cli=s.APP/"node_modules/hyperframes/bin/hyperframes.mjs"
    name="full" if full else "sample"
    video=folder/(name+"-picture.mp4")
    set_job(key,phase=f"检查{phase}画面与时间线")
    run(["node",cli,"check",folder],folder,env,timeout=180)
    rendering=set_job(key,phase=f"编码{phase} · {seconds:.1f} 秒")
    attempt=rendering["approved" if full else "created"]
    previous, last_label, last_write = None, "", 0

    def report_frame(line):
        nonlocal previous, last_label, last_write
        item = events.render_signal(line)
        if not item or item==previous:
            return False
        previous=item
        now = time.monotonic()
        if item["label"] != last_label or now - last_write >= .8 or ("total" in item and item["done"] == item["total"]):
            with s.database() as db:
                db.execute("BEGIN IMMEDIATE")
                record = s.read(db,"film",key)
                s.check_sample(record)
                if record.get("renderProgress") != item:
                    s.record_event(record,item["label"])
                    record["renderProgress"] = item
                    s.put(db,"film",record)
            last_label, last_write = item["label"], now
        return True

    run(["node",cli,"render",folder,"--workers","1","--fps",str(FPS),"--quality","standard","--output",video],
        folder,env,None,report_frame,None if full else lambda:not sample_deleted(key),
        on_alive=lambda pid:probe_render(key,full,attempt,pid))
    set_job(key,phase=f"合成声音并校验{phase}")
    tmp=folder/(name+".pending.mp4")
    audio_options=["-filter_complex",sample_cut.audio_filter(excerpts,FPS),"-map","[speech]"] if excerpts else ["-map","1:a:0","-af","apad"]
    run(["ffmpeg","-y","-v","error","-i",video,"-i",folder/"voice.wav","-map","0:v:0",*audio_options,"-c:v","copy","-c:a","aac","-ar","48000","-b:a","144k","-t",f"{seconds:.8f}","-metadata","comment=制作工具：不露脸 IP 创作台（作者：地球带货日记）","-movflags","+faststart",tmp],folder)
    meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(tmp)],creationflags=HIDDEN))
    v=next((v for v in meta["streams"] if v["codec_type"]=="video"),{})
    a=next((v for v in meta["streams"] if v["codec_type"]=="audio"),{})
    if v.get("codec_name")!="h264" or a.get("codec_name")!="aac" or (v["width"],v["height"])!=(width,height) or any(abs(float(st["duration"])-seconds)>.1 for st in (v,a)):
        raise ValueError("导出文件的画面、音轨或时长未通过检查。")
    final=folder/(name+".mp4")
    tmp.replace(final)
    video.unlink(missing_ok=True)
    return {name+"Url":f"/films/{key}/{name}.mp4",name+"Seconds":seconds,name+"Hash":digest(final),
            "total":total,"width":width,"height":height,"fps":FPS}


def produce(key,full,asr,submit_plan=None):
    folder=ROOT/key
    folder.mkdir(parents=True,exist_ok=True)
    try:
        with s.database() as db:
            job=s.read(db,"film",key)
        if job.get("sampleDeleted") and not full:
            return
        if full:
            spec=json.loads((folder/"spec.json").read_text(encoding="utf-8"))
        else:
            if "snapshot" not in job:
                data=job["input"]
                if data["source"]!="text":
                    set_job(key,phase="正在本机识别原声和字幕")
                    asr(data["media"])
                draft=s.create_draft(data,film_id=key)
                job=set_job(key,draft=draft["id"],rev=draft["rev"],snapshot=draft,phase=f"已整理 {len(draft['shots'])} 段口播")
            if job.get("planner") and not job.get("planComplete"):
                if not submit_plan:
                    raise ValueError("未找到所选模型的制作入口，请重新打开制作页。")
                route=job["planner"]
                if job["snapshot"]["source"]=="video":
                    set_job(key,phase="正在按时间扫描全片画面变化，提取关键帧")
                submit_plan({"kind":"draft","id":job["draft"],**route,"confirmed":True},film_id=key)
                with _waiting_lock:
                    _waiting.add(key)
                return
            set_job(key,phase="正在合成中文配音" if job["snapshot"]["source"]=="text" else "正在对齐原声与画面")
            spec=materials(job,folder)
        values=encode(key,spec,folder,full)
        set_job(key,state="complete" if full else "sample_ready",phase="全片已生成" if full else "小样已生成，等待确认",**values)
    except s.DeletedSample:
        pass
    except Exception as exc:
        with (folder/"production.log").open("a",encoding="utf-8") as f:
            f.write("\n"+str(exc)+"\n")
        try:
            set_job(key,state="full_failed" if full else "sample_failed",phase="制作遇到问题",error=str(exc)[:300])
        except s.DeletedSample:
            pass
    finally:
        if not full and sample_deleted(key):
            remove_sample_files(key)
