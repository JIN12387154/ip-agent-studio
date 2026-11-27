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
import shot_direction
import voice_activity

ROOT = s.DATA / "films"
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ip-film")
FPS = 30
LIMIT = 10.0
HIDDEN = getattr(subprocess,"CREATE_NO_WINDOW",0)
_waiting = set()
_waiting_lock = threading.Lock()


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def set_job(key,**values):
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        job=s.read(db,"film",key)
        job.update(values,updated=time.time())
        return s.put(db,"film",job)


def public(job):
    return {k:v for k,v in job.items() if k not in ("input","snapshot")}


def status(key):
    with s.database() as db:
        job=s.read(db,"film",key)
        out=public(job)
        out["current"]=not job.get("draft") or s.read(db,"draft",job["draft"])["rev"]==job.get("rev")
        return out


def start(data,asr,submit_plan=None):
    request=s.string(data.get("request"),"制作标识",64)
    if not re.fullmatch("[a-f0-9-]{32,36}",request):
        raise ValueError("制作标识无效，请重新打开制作页。")
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        for old in s.rows(db,"film"):
            if old["request"]==request:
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
            existing=next((j for j in s.rows(db,"film") if j.get("draft")==draft["id"] and j.get("rev")==draft["rev"]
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
             "state":"sample_running","phase":"已排队，准备制作小样","created":time.time(),"updated":time.time(),"input":data}
        if draft:
            job["snapshot"]=draft
        if planner:
            job["planner"]=planner
        elif draft and draft.get("planner"):
            job.update(planner=draft["planner"],planComplete=True)
        s.put(db,"film",job)
    POOL.submit(produce,job["id"],False,asr,submit_plan)
    return public(job)


def retry(data,asr,submit_plan=None):
    with s.database() as db:
        job=s.read(db,"film",data.get("id"))
        if job["state"]!="sample_failed":
            raise ValueError("只有制作失败的小样可在这里重试。")
        inputs={"draft":job["draft"],"rev":s.read(db,"draft",job["draft"])["rev"]} if job.get("draft") else job["input"]
        if job.get("planner") and not job.get("planComplete"):
            inputs={**inputs,"planner":job["planner"]}
    return start({**inputs,"request":data.get("request")},asr,submit_plan)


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
        s.put(db,"film",job)
    POOL.submit(produce,job["id"],True,None)
    return public(job)


def recover():
    with s.database() as db:
        for job in s.rows(db,"film"):
            if job.get("planPending") and job["state"]=="sample_running":
                with _waiting_lock:
                    _waiting.add(job["id"])
                continue
            if job["state"] in ("sample_running","full_running"):
                job.update(state="full_failed" if job["state"]=="full_running" else "sample_failed",
                           error="上次服务在制作期间退出，可以继续重试。",phase="制作已中断")
                s.put(db,"film",job)


def advance_agents():
    """Continue MCP or CLI assignments even when the review page is closed."""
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
                s.put(db,"film",film)
                ready=True
            elif s.read(db,"draft",film["draft"])["rev"]!=task["rev"]:
                film.update(state="sample_failed",planPending=False,phase="草稿已更新",error="请从最新草稿重新制作小样。",updated=time.time())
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


def run(cmd,folder,env=None,timeout=300):
    with (folder/"production.log").open("ab") as log:
        result=subprocess.run([str(x) for x in cmd],cwd=folder,stdout=log,stderr=subprocess.STDOUT,env=env,timeout=timeout,creationflags=HIDDEN)
    if result.returncode:
        raise RuntimeError(f"{Path(str(cmd[0])).stem} 执行失败。请查看本期制作日志。")


def audio_plan(draft,folder):
    shots=[dict(shot_direction.ensure(sh)) for sh in draft["shots"]]
    wav=folder/"voice.wav"
    if draft["source"]=="text":
        (folder/"speech.json").write_text(s.packed([sh["text"] for sh in shots]),encoding="utf-8-sig")
        run(["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",s.APP/"speech.ps1","-Folder",folder],folder,timeout=max(120,len(shots)*9))
        total=0
        with wave.open(str(wav),"wb") as out:
            out.setparams((1,2,22050,0,"NONE","not compressed"))
            for i,sh in enumerate(shots):
                part=folder/f"voice-{i:04}.wav"
                with wave.open(str(part),"rb") as voice:
                    if (voice.getnchannels(),voice.getsampwidth(),voice.getframerate())!=(1,2,22050) or voice.getnframes()<1:
                        raise ValueError("本机中文配音没有生成有效音轨。")
                    sh["start"]=total/22050
                    out.writeframes(voice.readframes(voice.getnframes()))
                    total+=voice.getnframes()
                    sh["end"]=total/22050
                part.unlink()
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
    for asset in ("shot-motion.js","shot-motion.css","paper-stage.js"):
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
    (folder/"spec.json").write_text(s.packed(spec),encoding="utf-8")
    shutil.copy2(s.APP/"film.html",folder/"layout.template")
    return spec


def encode(key,spec,folder,full):
    total=spec["total"]
    seconds=total if full else min(total,LIMIT)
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
        "DURATION":str(round(seconds,8)),"SPEC":s.packed(spec).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")}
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
    set_job(key,phase=f"编码{phase} · {seconds:.1f} 秒")
    run(["node",cli,"render",folder,"--workers","1","--fps",str(FPS),"--quality","standard","--output",video],folder,env,max(360,int(seconds*12)))
    set_job(key,phase=f"合成声音并校验{phase}")
    tmp=folder/(name+".pending.mp4")
    run(["ffmpeg","-y","-v","error","-i",video,"-i",folder/"voice.wav","-map","0:v:0","-map","1:a:0","-c:v","copy","-af","apad","-c:a","aac","-ar","48000","-b:a","144k","-t",f"{seconds:.8f}","-metadata","comment=制作工具：不露脸 IP 创作台（作者：地球带货日记）","-movflags","+faststart",tmp],folder)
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
        if full:
            spec=json.loads((folder/"spec.json").read_text(encoding="utf-8"))
        else:
            if "snapshot" not in job:
                data=job["input"]
                if data["source"]!="text":
                    set_job(key,phase="正在本机识别原声和字幕")
                    asr(data["media"])
                draft=s.create_draft(data)
                job=set_job(key,draft=draft["id"],rev=draft["rev"],snapshot=draft)
            if job.get("planner") and not job.get("planComplete"):
                if not submit_plan:
                    raise ValueError("未找到所选模型的制作入口，请重新打开制作页。")
                route=job["planner"]
                submit_plan({"kind":"draft","id":job["draft"],**route,"confirmed":True},film_id=key)
                with _waiting_lock:
                    _waiting.add(key)
                return
            set_job(key,phase="正在合成中文配音" if job["snapshot"]["source"]=="text" else "正在对齐原声与画面")
            spec=materials(job,folder)
        values=encode(key,spec,folder,full)
        set_job(key,state="complete" if full else "sample_ready",phase="全片已生成" if full else "小样已生成，等待确认",**values)
    except Exception as exc:
        with (folder/"production.log").open("a",encoding="utf-8") as f:
            f.write("\n"+str(exc)+"\n")
        set_job(key,state="full_failed" if full else "sample_failed",phase="制作遇到问题",error=str(exc)[:300])
