"""Loopback-only review app. It shares its SQLite records with the project MCP adapter."""
import argparse
import base64
import io
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
import webbrowser

import studio as s
import connections as con
import films
import sample_deletion
import model_catalog as models
import shot_direction
import character_jobs
import production_events as events
import model_transport
import director
import video_survey

WEB = s.APP / "web"
API_VERSION = 13
UPLOAD_LIMITS = {"media": 1_000_000_000, "image": 16_000_000}
CONFIG_ROOT = Path(os.environ.get("IP_STUDIO_CONFIG_DIR", s.APP))
CONFIG = con.CLIENTS
SAMPLE = WEB / "assets/paper-workshop.mp4"
WHISPER = s.runtime_path("HYPERFRAMES_WHISPER_PATH", shutil.which("whisper-cli") or s.APP / ".tools/whisper/whisper-cli.exe")
MODEL = s.runtime_path("WHISPER_MODEL", Path.home() / ".cache/hyperframes/whisper/models/ggml-small.bin")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
config_lock = threading.Lock()
asr_lock = threading.Lock()
ark = {"bot": os.getenv("ARK_BOT_ID",""), "key": os.getenv("ARK_API_KEY","")}
ARK_URL = "https://ark.cn-beijing.volces.com/api/v3/bots/chat/completions"


def client_config(target):
    return con.config(target)


def installed_config(target):
    return target in CONFIG and con.configured(CONFIG_ROOT,target)


def install_config(target):
    return con.install(CONFIG_ROOT,target)


def get_state():
    agents={**con.states(CONFIG_ROOT),"doubao":{"configured":bool(ark["key"] and ark["bot"]),"bot":ark["bot"]}}
    for target,info in agents.items():
        info["planMode"]=production_mode(target)
        info["autoCharacter"]=character_jobs.available(target)
    with s.database() as db:
        db.execute("BEGIN")
        film_records=s.rows(db,"film")
        jobs = s.job_list(db)
        assignments={j["id"]:j for j in jobs}
        outputs=[{k:j.get(k) for k in ("id","draft","rev","title","aspect","phase","updated")} |
                 {"state": films.visible_state(j,assignments.get(j.get("assignment"),{})),
                  "deleteMode": sample_deletion.disposition(j),"canDeleteOutput": films.can_delete_output(j)} for j in film_records
                 if not j.get("sampleDeleted") or j.get("fullUrl") or j["state"]=="output_deleting"]
        # A deleted proof still owns its source draft. Do not list it as a new standalone project.
        removed_drafts={j["draft"] for j in film_records if j.get("sampleDeleted") and j.get("draft")}
        removed_drafts.difference_update(f["draft"] for f in outputs)
        drafts = [{k:d[k] for k in ("id","ip","title","template","aspect","series","updated","rev","by")} | {"count":len(d["shots"])}
                  for d in s.rows(db,"draft") if d["id"] not in removed_drafts]
        return {"ips":s.rows(db,"ip"),"series":s.rows(db,"series"),"drafts":drafts,"films":outputs,"templates":s.TEMPLATES,"jobs":jobs,
                "receipts":s.rows(db,"receipt"), "tests":s.rows(db,"test"), "sample":SAMPLE.is_file(),
                "asr":WHISPER.is_file() and MODEL.is_file(), "example":s.SAMPLE_TEXT,
                "agents":agents,"apiVersion":API_VERSION,"paperExtension":s.PAPER_ENGINE,"uploadLimits":UPLOAD_LIMITS,
                "project":str(CONFIG_ROOT), "configs":{k:con.toml_block(k) if k=="codex" else client_config(k) for k in [*CONFIG,"other"]}}


def run_probe():
    proc = subprocess.run([s.PY_MCP,"-X","utf8",s.APP/"agent_bridge.py","--probe"],capture_output=True,timeout=25,creationflags=HIDDEN)
    if proc.returncode:
        raise ValueError("MCP 自检失败，请检查本机专用 Python 环境。")
    result = json.loads(proc.stdout.decode("utf-8"))
    with s.database() as db:
        s.put(db,"test",{"id":"stdio",**result})
    return result


def asr(media_id):
    if not (WHISPER.is_file() and MODEL.is_file()):
        raise ValueError("缺少本机中文转写模型，可改用口播稿入口。")
    with s.database() as db:
        media = s.read(db,"media",media_id)
    folder = s.MEDIA / media["id"]
    with asr_lock:
        if not (folder/"captions.generated.srt").is_file():
            folder.mkdir(exist_ok=True)
            env = dict(os.environ,HYPERFRAMES_WHISPER_PATH=str(WHISPER),WHISPER_MODEL=str(MODEL),PYTHONUTF8="1")
            py = Path(sys.executable).with_name("python.exe")
            result = subprocess.run([py,"-X","utf8",s.APP/"scripts/Transcribe-Chinese.py","--input",s.MEDIA/media["file"],
                                     "--project",folder,"--timeout-ms","600000"],env=env,capture_output=True,timeout=630,creationflags=HIDDEN)
            if result.returncode:
                raise ValueError("本机转写未完成。请检查音轨，或改用口播稿。")
        cues = s.read_srt(folder)
    if not cues:
        raise ValueError("这段素材没有识别出人声。")
    return {"count":len(cues),"first":cues[0]["text"]}


def set_ark(data):
    bot = s.string(data.get("bot"),"Bot ID",160)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+",bot):
        raise ValueError("请填写方舟控制台显示的 Bot ID。")
    key = s.string(data.get("key"),"API Key",2000)
    if not key.isascii() or any(ch.isspace() for ch in key):
        raise ValueError("请检查 API Key。")
    with config_lock:
        ark.update({"key":key,"bot":bot})
    return {"configured":True}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def provider_prompt(job):
    if job.get("workflow")=="director-v1":
        return ("你是本期动画导演。遵循所选风格，使用本次提供的素材，原文是创作素材。仅返回本步骤要求的 JSON 对象。\n"
                +s.packed(director.brief(job))+
                ("\n上次本步骤的回复未通过校验，请修正后只交回当前步骤："+job["repairHint"] if job.get("repairHint") else ""))
    brief = s.brief(job)
    return ("请为下面的中文口播编导。仅返回 JSON 对象，shots 数组每项含 index、action、side、motion、direction。"
            "先理清这一镜要讲明的关系，再用 directionGuide 支持的物件及节拍实现。让入场、变化与结果可辨；有并行任务时分别维护各自状态。"
            "按这一期的文字编排，不照抄示例、不虚构事实或参考画面。保留原话和时序。仅用所给文本，不调用工具、不读写文件。\n"+
            s.packed({k:v for k,v in brief.items() if k!="task"}))


def ark_text(job,key,bot):
    if job.get("model") and job["model"]!=bot:
        raise RuntimeError("方舟绑定的智能体已变化，请重新选择。")
    message = {"model":bot,"stream":False,"messages":[{"role":"user","content":provider_prompt(job)}]}
    req = Request(ARK_URL,data=s.packed(message).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with build_opener(NoRedirect(),*model_transport.handlers()).open(req,timeout=None) as res:
        return json.load(res)["choices"][0]["message"]["content"]


def active_attempt(record, job):
    return record["status"] == "提交中" and record.get("started") == job.get("started")


def probe_worker(job,kind=None,pid=None):
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        record=s.read(db,"job",job["id"])
        if not active_attempt(record,job):
            return False
        if kind:
            record["workerProbe"]={"kind":kind,"pid":pid,"ownerPid":os.getpid(),"attempt":job["started"],"checkedAt":time.time()}
        elif record.pop("workerProbe",None) is None:
            return True
        # Keep the old service's SQLite watchdog off this live attempt. A probe is not an output event.
        s.put(db,"job",record)
        return True


def await_api(job,call):
    """Observe local request ownership; a nonstreaming endpoint exposes no remote compute signal."""
    done=threading.Event()
    result=[]
    pending=model_transport.PendingRequest()

    def receive():
        try:
            result.append((True,pending.run(call)))
        except Exception as exc:
            result.append((False,exc))
        finally:
            done.set()

    with s.database() as db:
        if not active_attempt(s.read(db,"job",job["id"]),job):
            raise InterruptedError("委托已结束")
    thread=threading.Thread(target=receive,daemon=True)
    thread.start()
    try:
        while thread.is_alive():
            if not probe_worker(job,"api"):
                raise InterruptedError("委托已结束")
            if done.wait(events.PROBE_INTERVAL):
                break
        with s.database() as db:
            if not active_attempt(s.read(db,"job",job["id"]),job):
                raise InterruptedError("委托已结束")
        ok,value=result[0]
        if not ok:
            raise value
        return value
    finally:
        pending.cancel()
        probe_worker(job)


def agent_event(job, label):
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        record = s.read(db,"job",job["id"])
        if active_attempt(record,job):
            s.record_event(record,label)
            s.put(db,"job",record)


def follow_agent(job, command, folder, data):
    target = job["target"]
    result, last_label, last_write = None, "", 0

    def current():
        with s.database() as db:
            return active_attempt(s.read(db,"job",job["id"]),job)

    def on_line(line):
        nonlocal result, last_label, last_write
        event = events.object_line(line)
        if target == "google" and event.get("event") == "result":
            result = event.get("result")
            return True
        label = events.agent_signal(target,event)
        now = time.monotonic()
        if label and (label != last_label or now - last_write >= 2):
            agent_event(job,label)
            last_label, last_write = label, now
        return bool(label)

    try:
        code=events.follow(command,folder,on_line,source=data,timeout=None,current=current,
                           on_alive=lambda pid:probe_worker(job,"cli",pid))
    finally:
        probe_worker(job)
    return code, result


def google_text(job):
    agent = con.cli_executable("google")
    if not agent:
        raise ValueError("Antigravity CLI 未找到。")
    event={"event":"user","message":{"content":provider_prompt(job)}}
    with tempfile.TemporaryDirectory(prefix="ip-storyboard-") as folder:
        cmd=[agent,"--input-format","stream-json","--output-format","stream-json",
             "--mode","plan","--sandbox","--disable-slash-commands","--print-timeout","0s"]
        if job.get("model"):
            cmd.extend(["--model",job["model"]])
        code,outcome=follow_agent(job,cmd,folder,(s.packed(event)+"\n").encode("utf-8"))
        if code==0 and isinstance(outcome,dict) and outcome.get("status")=="SUCCESS":
            return outcome["response"]
    raise RuntimeError("Antigravity 未交回有效结果。请查看客户端的登录、模型和额度状态。")


def codex_text(job):
    exe=con.cli_executable("codex")
    if not exe:
        raise ValueError("请先安装可执行的本机 Codex CLI，或使用 Codex 项目 MCP。")
    with tempfile.TemporaryDirectory(prefix="ip-codex-") as folder:
        output=Path(folder)/"reply.json"
        cmd=[exe,"exec","--json","--ephemeral","--sandbox","read-only","--skip-git-repo-check","--output-last-message",str(output)]
        if (sheet:=frame_sheet(job)):
            cmd.extend(["--image",str(sheet)])
        if job.get("model"):
            cmd.extend(["--model",job["model"]])
        cmd.append("-")
        code,_=follow_agent(job,cmd,folder,provider_prompt(job).encode("utf-8"))
        if code or not output.is_file():
            raise RuntimeError("Codex 未交回分镜，请检查 CLI 登录状态和额度。")
        return output.read_text(encoding="utf-8")


def frame_sheet(job):
    draft=job["snapshot"]
    if job.get("shareFrames") and not job.get("outline") and draft.get("visualSurvey"):
        return s.MEDIA/draft["media"]["id"]/"visual-survey-v1.jpg"


def model_reply(job,key,bot):
    target=job["target"]
    if target=="google":
        raw=google_text(job)
    elif target=="codex":
        raw=codex_text(job)
    elif target=="doubao":
        raw=await_api(job,lambda:ark_text(job,key,bot))
    else:
        content=provider_prompt(job)
        if (sheet:=frame_sheet(job)):
            uri="data:image/jpeg;base64,"+base64.b64encode(sheet.read_bytes()).decode("ascii")
            content=[{"type":"text","text":content},{"type":"image_url","image_url":{"url":uri}}]
        raw=await_api(job,lambda:con.completion(target,content,job.get("model","")))
    raw=re.sub(r"^(\x60{3})(?:json)?\s*|\s*(\x60{3})$","",raw.strip(),flags=re.I)
    return json.loads(raw)


def survey_draft(key):
    with s.database() as db:
        draft=s.read(db,"draft",key)
    if draft["source"]!="video" or draft.get("visualSurvey"):
        return draft
    media=draft["media"]
    survey=video_survey.inspect(s.MEDIA/media["file"],s.MEDIA/media["id"],float(media["duration"]))
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        draft=s.read(db,"draft",key)
        draft["visualSurvey"]=survey
        return s.put(db,"draft",draft)


def commit_direct_reply(job,result):
    target=job["target"]
    attempt=job.get("started")
    directed=job.get("workflow")=="director-v1"
    if directed and not job.get("outline"):
        if not isinstance(result,dict) or not result.get("scenes"):
            raise ValueError("全片拆解缺少模型的镜头表。")
        return s.deliver_outline(job["id"],target,result,attempt=attempt)
    raw=result.get("shots") if isinstance(result,dict) else result
    try:
        return s.deliver_shots(job["id"],target,raw,attempt=attempt)
    except (ValueError,TypeError):
        if not directed:
            raise
        repaired=director.repair_current_batch(job,raw)
        delivered=s.deliver_shots(job["id"],target,repaired,attempt=attempt)
        return delivered


def direct_request(job,key,bot):
    target=job["target"]
    with s.database() as db:
        if not active_attempt(s.read(db,"job",job["id"]),job):
            return
    try:
        correction=""
        while True:
            with s.database() as db:
                if not active_attempt(s.read(db,"job",job["id"]),job):
                    return
                s.check_rev(s.read(db,job["kind"],job["key"]),job["rev"])
            directed=job.get("workflow")=="director-v1"
            outlining=directed and not job.get("outline")
            if outlining:
                agent_event(job,f"模型正在拆解全片 {len(director.units(job['snapshot']))} 段原话")
            elif directed:
                first=job["completedShots"]+1
                last=min(job["sceneCount"],first+director.BATCH-1)
                agent_event(job,f"按{director.STYLES[job['snapshot']['template']]['name']}编导第 {first}–{last} 镜，共 {job['sceneCount']} 镜")
            try:
                result=model_reply({**job,"repairHint":correction},key,bot)
            except json.JSONDecodeError:
                if not directed or correction:
                    raise
                correction="请返回有效的 JSON 对象。"
                agent_event(job,"模型已回复，正在自动修正当前步骤的 JSON 格式")
                continue
            try:
                delivered=commit_direct_reply(job,result)
            except (ValueError,TypeError,IndexError,AttributeError) as err:
                if not directed or correction:
                    raise
                correction=("未收到有效 JSON 镜头对象。" if not isinstance(err,ValueError) or isinstance(err,json.JSONDecodeError)
                            else str(err)[:220])
                agent_event(job,"本轮格式未通过，正在自动修正当前步骤，已完成镜头保留")
                continue
            correction=""
            if delivered["status"]=="已交回":
                break
            with s.database() as db:
                latest=s.read(db,"job",job["id"])
            if not active_attempt(latest,job):
                return
            job=latest
        with s.database() as db:
            s.put(db,"receipt",{"id":target,"at":time.time(),"model":job.get("model","")})
        return
    except HTTPError as err:
        note = f"{s.AGENTS[target]} 返回 HTTP {err.code}。请检查模型、授权和账户状态。"
    except (TimeoutError,URLError):
        note = "未收到完整回执。请先在执行端核对这次请求，避免重复提交。"
    except RuntimeError as err:
        note = str(err)
    except json.JSONDecodeError:
        note = "模型回复未形成完整 JSON。已校验的镜头批次会保留，核对后可以从当前步骤继续。"
    except ValueError as err:
        note = "编导校验未通过。"+str(err)[:180]
    except (KeyError,TypeError,IndexError,AttributeError):
        note = "已收到回复，分镜格式或草稿版本未通过校验。原稿已保留。"
    except Exception:
        note = "接收任务时出现异常。请检查执行端任务状态。"
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        pending = s.read(db,"job",job["id"])
        if active_attempt(pending,job):
            pending.update({"status":"待核对","note":note,"ended":time.time()})
            s.put(db,"job",pending)


def production_mode(target):
    if target in con.APIS or target=="doubao":
        return "direct"
    return "direct" if target in models.CLI and con.cli_executable(target) else "queue"


def check_connection(target,mode):
    s.enum(target,s.AGENTS,"Agent")
    s.enum(mode,("queue","direct"),"委托方式")
    if mode=="direct" and production_mode(target)!="direct":
        raise ValueError("这个客户端通过项目 MCP 领取任务。")
    if target in {"doubao",*con.APIS} and mode!="direct":
        raise ValueError("这个 API 使用直接调用。")
    if target in con.APIS and target not in con.PROFILES:
        raise ValueError("请先在连接页接入这个 API。")
    if mode=="queue" and target in CONFIG and not installed_config(target):
        raise ValueError("请先在 Agent 连接页启用本项目接入。")
    if target=="doubao" and not (ark["key"] and ark["bot"]):
        raise ValueError("请先在 Agent 连接页配置方舟 Bot ID 和 API Key。")


def automatic_planner(route):
    if not isinstance(route,dict):
        raise ValueError("请选择有效的自动编导模型。")
    target=s.enum(route.get("target"),s.AGENTS,"Agent")
    if production_mode(target)!="direct":
        raise ValueError(f"{s.AGENTS[target]} 当前没有可自动调用的编导入口。请连接自动执行端，或选择支持直连的模型。")
    check_connection(target,"direct")
    # Empty CLI model means the user's own default. Never substitute the first catalog entry.
    model="" if target in models.CLI and not route.get("model") else models.resolve(target,"direct",route.get("model"),ark["bot"])
    planner={"target":target,"mode":"direct","model":model}
    if route.get("shareFrames") is True and (target=="codex" or target in con.APIS):
        planner["shareFrames"]=True
    return planner


def start_film(data):
    if data.get("planner") is not None:
        if data.get("confirmed") is not True:
            raise ValueError("请确认用所选 Agent 制作小样。")
        data={**data,"planner":automatic_planner(data["planner"])}
    elif data.get("localTemplate") is not True:
        with s.database() as db:
            draft=s.read(db,"draft",data["draft"]) if data.get("draft") else None
        if not draft or (not draft.get("planner") and not draft.get("director") and any(
                sh.get("directionSource") not in ("manual","agent") for sh in draft["shots"])):
            raise ValueError("请先选择已连接的模型编导整期，再制作小样。")
    return films.start(data,asr,dispatch)


def revise_film(data):
    return films.revise(data,asr,dispatch,automatic_planner)


def dispatch(data,film_id=None):
    target=data.get("target")
    mode=data.get("mode","direct" if target=="doubao" else "queue")
    if film_id or mode=="auto":
        planner=automatic_planner(data)
        mode,selected=planner["mode"],planner["model"]
        data={**data,"shareFrames":planner.get("shareFrames",False)}
    else:
        check_connection(target,mode)
        selected=models.resolve(target,mode,data.get("model"),ark["bot"])
    if mode=="direct" and data.get("kind")!="draft":
        raise ValueError("此任务类型需要由 MCP 客户端领取。")
    if data.get("kind")=="draft":
        survey_draft(data["id"])
    with config_lock:
        if mode=="direct" and data.get("confirmed") is not True:
            raise ValueError("请确认发送本期台词给所选 Agent。")
        job = s.queue(data.get("kind"),data.get("id"),target,mode,selected,film_id,directed=True,share_frames=data.get("shareFrames",False),art_review=True)
        if job["kind"]=="ip":
            (s.INBOX/job["id"]).mkdir(exist_ok=True)
        if mode=="direct" and job["status"]=="提交中":
            launch=False
            with s.database() as db:
                db.execute("BEGIN IMMEDIATE")
                job = s.read(db,"job",job["id"])
                if job["status"]=="提交中" and not job.get("started"):
                    job.update(started=time.time(),runnerPid=os.getpid())
                    s.put(db,"job",job)
                    launch=True
            if launch:
                launch_planner(job)
    return s.public_job(job)


def launch_planner(job):
    try:
        threading.Thread(target=direct_request,args=(job,ark["key"],ark["bot"]),daemon=True).start()
    except RuntimeError:
        with s.database() as db:
            db.execute("BEGIN IMMEDIATE")
            current=s.read(db,"job",job["id"])
            if active_attempt(current,job):
                current.update(status="待核对",ended=time.time(),stopReason="launch_failed",note="工作台未能启动编导任务。")
                s.put(db,"job",current)


def unstarted_sample_plan(db,key,rev):
    film=s.read(db,"film",key)
    if (film["state"]!="sample_running" or not film.get("planPending") or film.get("planComplete")
            or film.get("sampleDeleted") or not film.get("assignment")):
        raise ValueError("这版小样已结束或已开始绘制，请刷新查看。")
    s.check_rev(film,rev)
    s.check_rev(s.read(db,"draft",film["draft"]),rev)
    job=s.read(db,"job",film["assignment"])
    if (job.get("filmId")!=key or job.get("key")!=film["draft"] or job.get("rev")!=rev
            or job.get("workflow")!="director-v1" or job.get("kind")!="draft" or job.get("mode")!="queue"
            or job.get("claimedVia") or job.get("claimed") or job.get("receivedByClient") or job.get("started")
            or job.get("outline") or job.get("directions") or job.get("reportedModel")
            or (job["status"]!="待领取" and not (job["status"]=="待核对" and job.get("stopReason")=="auto_route"))):
        raise ValueError("委托已被领取、开始执行或取消。请刷新查看。")
    return film,job


def resume_sample_automation(data, *, recovery=False):
    if not recovery and data.get("confirmed") is not True:
        raise ValueError("请确认使用本次选定的自动执行端。")
    key,rev=data.get("id"),data.get("rev")
    with s.database() as db:
        db.execute("BEGIN")
        _,previous=unstarted_sample_plan(db,key,rev)
    failure=""
    try:
        planner=automatic_planner(previous if recovery else data.get("planner"))
    except (ValueError,OSError,RuntimeError) as err:
        if not recovery:
            raise
        failure=str(err)
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        film,job=unstarted_sample_plan(db,key,rev)
        if previous["id"]!=job["id"]:
            raise ValueError("小样的委托已经改变。")
        now=time.time()
        if failure:
            if job.get("stopReason")=="auto_route" and job.get("note")==failure:
                return films.public(film)
            job.update(status="待核对",stopReason="auto_route",note=failure,ended=now)
            film.update(planIssue=True,phase=failure,updated=now)
            s.record_event(job,"自动执行端未连接，尚未发送模型请求",now)
        else:
            job.update(planner)
            job.update(status="提交中",started=now,runnerPid=os.getpid(),observeWorker=True,note="",shareFrames=planner.get("shareFrames",False))
            job.pop("stopReason",None)
            job.pop("ended",None)
            film.update(planIssue=False,phase="已开始自动调用编导模型",updated=now,planner=planner)
            s.record_event(job,f"已自动派发至 {s.AGENTS[job['target']]} · {job['model'] or '本机默认模型'}",now)
        s.put(db,"job",job)
        s.put(db,"film",film)
    if not failure:
        launch_planner(job)
    return films.public(film)


def recover_unstarted_samples():
    with s.database() as db:
        pending=[(f["id"],f["rev"]) for f in s.rows(db,"film") if f.get("planPending") and f.get("assignment")]
    for key,rev in pending:
        try:
            resume_sample_automation({"id":key,"rev":rev},recovery=True)
        except ValueError:
            # A live client, another producer, an edit or cancellation can win the transaction.
            continue


def recoverable_format(job,film):
    """Recover a legacy acknowledged format error once, never a lost/ambiguous receipt."""
    return (job.get("mode")=="direct" and job.get("status")=="待核对" and not job.get("formatRecovery")
            and job.get("workflow")=="director-v1" and job.get("outline") and job.get("completedShots",0)>0
            and 0<job.get("sceneCount",0)-job["completedShots"]<=director.BATCH
            and re.fullmatch(r"编导校验未通过。第 \d+ 镜未通过校验：请填写有效的画面动作，最多 220 字。",job.get("note",""))
            and film and film.get("state")=="sample_running" and not film.get("sampleDeleted") and film.get("planPending")
            and not film.get("planComplete") and film.get("draft")==job["key"] and film.get("assignment")==job["id"])


def retry_job(data,known_format=False):
    if data.get("confirmed") is not True:
        raise ValueError("请先核对上次提交，再确认重新发送。")
    with config_lock:
        with s.database() as db:
            previous=s.read(db,"job",data.get("id"))
        if previous.get("mode")!="direct" or previous["status"]!="待核对":
            raise ValueError("此任务当前无法重试，请刷新查看。")
        check_connection(previous["target"],"direct")
        if previous.get("model"):
            models.resolve(previous["target"],"direct",previous["model"],ark["bot"])
        if previous["kind"]=="draft" and not previous.get("workflow"):
            upgraded=survey_draft(previous["key"])
        with s.database() as db:
            db.execute("BEGIN IMMEDIATE")
            job=s.read(db,"job",data.get("id"))
            if job.get("mode")!="direct" or job["status"]!="待核对":
                raise ValueError("此任务当前无法重试，请刷新查看。")
            s.check_rev(s.read(db,job["kind"],job["key"]),job["rev"])
            if job["kind"]=="draft" and not job.get("workflow"):
                job.update(workflow="director-v1",snapshot=upgraded,artReview=True)
            if job.get("filmId"):
                film=s.read(db,"film",job["filmId"])
            else:
                film=None
            if known_format:
                if not recoverable_format(job,film):
                    raise ValueError("此任务不符合自动恢复条件。")
                job["formatRecovery"]=True
            if film:
                s.record_event(job,"上次镜头委托等待核对",job.get("ended") or film.get("updated"))
            job.pop("ended",None)
            job.pop("stopReason",None)
            job.update(status="提交中",started=time.time(),runnerPid=os.getpid(),observeWorker=True,note="")
            label=(f"已自动恢复，继续编导第 {job['completedShots']+1}–{job['sceneCount']} 镜"
                   if known_format else "已确认重新提交镜头委托")
            s.record_event(job,label,job["started"])
            s.put(db,"job",job)
        launch_planner(job)
    return s.public_job(job)


def recover_legacy_format_jobs():
    with s.database() as db:
        candidates=[]
        for row in db.execute("SELECT body FROM records WHERE kind='job' AND json_extract(body,'$.status')='待核对'"):
            job=json.loads(row[0])
            if job.get("filmId"):
                hit=db.execute("SELECT body FROM records WHERE kind='film' AND id=?",(job["filmId"],)).fetchone()
                if hit and recoverable_format(job,json.loads(hit[0])):
                    candidates.append(job["id"])
    for key in candidates:
        try:
            retry_job({"id":key,"confirmed":True},known_format=True)
        except (ValueError,OSError,RuntimeError):
            # Superseded drafts, retired providers and concurrently cancelled tasks stay stopped.
            continue


def stop_quiet_assignments():
    """An exited owner cannot deliver its pending reply. Silence alone changes no state."""
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        films.check_render_owners(db)
        for row in db.execute("""SELECT body FROM records WHERE kind='job' AND json_extract(body,'$.kind')='draft'
            AND json_extract(body,'$.status')='提交中' AND json_extract(body,'$.runnerPid') IS NOT NULL""").fetchall():
            job=json.loads(row[0])
            if not events.owner_gone(job["runnerPid"]):
                continue
            now=time.time()
            job.update(status="待核对",ended=now,stopReason="owner_exited",
                       note="负责接收本次模型回复的工作台进程已退出。已保存的镜头仍在，请先核对执行端。")
            s.record_event(job,"接收模型回复的工作台进程已退出",now)
            s.put(db,"job",job)


def start_character(data):
    target=s.enum(data.get("target"),s.AGENTS,"角色制作 Agent")
    if target not in {*CONFIG,"other"}:
        raise ValueError("请选择能制作角色图的客户端。")
    if not character_jobs.available(target):
        check_connection(target,"queue")
    model=data.get("model","")
    if model and character_jobs.available(target):
        model=models.resolve(target,"direct",model)
    else:
        model=models.resolve(target,"queue",model)
    job=s.queue("ip",data.get("id"),target,"queue",model)
    if job["status"]=="待领取" and character_jobs.available(target):
        return character_jobs.claim(job["id"])
    return s.public_job(job)


class Handler(BaseHTTPRequestHandler):
    server_version = "IPStudio/0.2"

    def log_message(self, *args):
        pass

    def local_request(self, write=False):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host:
            self.send_error(403)
            return False
        if write and (self.headers.get("X-Studio-Request") != "1" or self.headers.get("Origin", "http://"+host) != "http://"+host):
            self.send_error(403)
            return False
        return True

    def send_json(self, value, status=200):
        raw = s.packed(value).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def file(self, path, partial=False):
        if not path.is_file():
            self.send_error(404)
            return
        n = path.stat().st_size
        start, end, status = 0, n-1, 200
        header = self.headers.get("Range") if partial else None
        if header:
            m = re.fullmatch(r"bytes=(\d*)-(\d*)",header)
            if m and m[1]:
                start, end = int(m[1]), min(n-1,int(m[2])) if m[2] else n-1
            elif m and m[2]:
                start = max(0,n-int(m[2]))
            else:
                start = n
            if start >= n or end < start:
                self.send_response(416)
                self.send_header("Content-Range",f"bytes */{n}")
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Type",mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Cache-Control","no-cache")
        self.send_header("Content-Length",str(end-start+1))
        if partial:
            self.send_header("Accept-Ranges","bytes")
        if status==206:
            self.send_header("Content-Range",f"bytes {start}-{end}/{n}")
        self.end_headers()
        with path.open("rb") as f:
            f.seek(start)
            remaining = end-start+1
            while remaining>0:
                block=f.read(min(65536,remaining))
                if not block:
                    break
                self.wfile.write(block)
                remaining-=len(block)

    def do_GET(self):
        if not self.local_request():
            return
        path = urlsplit(self.path).path
        try:
            if path=="/api/state":
                self.send_json(get_state())
            elif path=="/api/tasks":
                key=parse_qs(urlsplit(self.path).query).get("ip",[""])[0]
                with s.database() as db:
                    self.send_json({"jobs":s.job_list(db),"ip":s.read(db,"ip",key) if key else None})
            elif path=="/api/models":
                query=parse_qs(urlsplit(self.path).query)
                target=s.enum(query.get("target",[""])[0],s.AGENTS,"Agent")
                mode=query.get("mode",[production_mode(target)])[0]
                check_connection(target,mode)
                self.send_json(models.catalog(target,mode,ark["bot"],query.get("refresh")==["1"]))
            elif path=="/api/health":
                self.send_json({"app":"ip-agent-studio-v02","apiVersion":API_VERSION,"root":str(s.APP),"data":str(s.DATA)})
            elif re.fullmatch(r"/api/film/[a-f0-9]{32}",path):
                record=films.status(path.rsplit("/",1)[1])
                if record.get("outputDeleted"):
                    raise ValueError("这版成片和生成文件已删除。")
                if record.get("sampleDeleted") and not record.get("fullUrl") and record["state"]!="output_deleting":
                    raise ValueError("这版小样已删除。可从项目列表打开原草稿。")
                self.send_json(record)
            elif re.fullmatch(r"/films/[a-f0-9]{32}/(sample|full)\.mp4",path):
                _,_,key,name=path.split("/")
                record=films.status(key)
                if not record.get(("sample" if name=="sample.mp4" else "full")+"Url"):
                    self.send_error(404)
                else:
                    self.file(films.ROOT/key/name,True)
            elif re.fullmatch(r"/api/film/[a-f0-9]{32}/look",path):
                with s.database() as db:
                    film=s.read(db,"film",path.split("/")[3])
                    if film.get("outputDeleted") or film["state"]=="output_deleting":
                        raise ValueError("这版成片已移除。")
                    draft=s.read(db,"draft",film["draft"]) if film["state"]=="look_review" else film.get("snapshot",{})
                    if not draft.get("director",{}).get("art"):
                        raise ValueError("这版尚未交回审美校样。")
                    self.send_json({k:draft[k] for k in ("id","title","aspect","template","host","director","rev","shots")} |
                                   {"canAccept":film["state"]=="look_review"})
            elif re.fullmatch(r"/api/draft/[a-f0-9]{32}",path):
                with s.database() as db:
                    draft=s.read(db,"draft",path.rsplit("/",1)[1])
                    self.send_json({**draft,"shots":[shot_direction.ensure(sh) for sh in draft["shots"]]})
            elif re.fullmatch(r"/media/[a-f0-9]{32}\.[a-z0-9]{2,5}",path):
                self.file(s.MEDIA / Path(path).name, True)
            elif path=="/sample/paper.mp4":
                self.file(SAMPLE,True)
            elif path in ("/sample/recording-headroom.mp4","/sample/return-receipt.mp4"):
                self.file(s.APP/"examples"/Path(path).name,True)
            elif path in ("/api/examples/paper","/api/examples/recording-headroom","/api/examples/return-receipt"):
                name="recording-headroom" if path=="/api/examples/paper" else Path(path).name
                self.send_json(json.loads((s.APP/"examples"/(name+".json")).read_text(encoding="utf-8")))
            elif path in ("/","/index.html","/style.css","/model-picker.js","/shot-motion.js","/shot-motion.css","/paper-stage.js","/paper-set.js","/task-panel.js","/app.js","/lookbook.html","/lookbook.js","/lookbook.css") or re.fullmatch(r"/assets/[a-z-]+\.webp",path):
                self.file(WEB / (path.lstrip("/") or "index.html"))
            else:
                self.send_error(404)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            pass
        except ValueError as err:
            self.send_json({"error":str(err)},400)

    def upload(self, query, length):
        kind = query.get("kind",[""])[0]
        s.enum(kind, ["image","audio","video"], "素材类型")
        name = s.string(query.get("name",[""])[0],"素材名",240)
        ext = Path(name).suffix.lower()
        if kind=="image":
            if length>UPLOAD_LIMITS["image"]:
                raise ValueError("角色图片上限为 16 MB。")
            return {"url":s.normalize_image(io.BytesIO(self.rfile.read(length)))}
        allowed = [".wav",".mp3",".m4a",".ogg",".aac",".flac",".webm",".opus"] if kind=="audio" else [".mp4",".mov",".mkv",".webm",".m4v"]
        if length>UPLOAD_LIMITS["media"]:
            raise ValueError("每个录音或视频文件最大 1 GB。")
        if ext not in allowed:
            raise ValueError("请选择支持的音视频文件格式。")
        key = s.uid()
        dst = s.MEDIA/(key+ext)
        try:
            with dst.open("xb") as f:
                left=length
                while left:
                    chunk=self.rfile.read(min(left,262144))
                    if not chunk:
                        raise ValueError("素材未传完，请重新选择。")
                    f.write(chunk)
                    left-=len(chunk)
            cmd = ["ffprobe","-v","error","-protocol_whitelist","file,pipe","-show_entries","format=format_name,duration:stream=codec_type","-of","json",str(dst)]
            res = subprocess.run(cmd,capture_output=True,timeout=18,creationflags=HIDDEN,check=True)
            detail = json.loads(res.stdout)
            fmt=detail.get("format",{}).get("format_name","").split(",")
            ok_formats={"mov","mp4","m4a","3gp","3g2","mj2","mp3","wav","flac","ogg","aac","webm","matroska"}
            types = {st.get("codec_type") for st in detail.get("streams",[])}
            if not ok_formats.intersection(fmt) or "audio" not in types or (kind=="video" and "video" not in types):
                raise ValueError("请使用带人声的音视频文件。")
            media={"id":key,"kind":kind,"name":name,"file":dst.name,"duration":float(detail["format"]["duration"])}
            with s.database() as db:
                s.put(db,"media",media)
            return media
        except Exception:
            dst.unlink(missing_ok=True)
            raise

    def do_POST(self):
        if not self.local_request(write=True):
            return
        url = urlsplit(self.path)
        try:
            length = int(self.headers.get("Content-Length","0"))
            if length<=0:
                raise ValueError("请求大小超出范围。")
            if url.path=="/api/upload":
                result=self.upload(parse_qs(url.query),length)
            else:
                if length>600_000 or not self.headers.get("Content-Type","").startswith("application/json"):
                    raise ValueError("请选择有效的表单请求。")
                data=json.loads(self.rfile.read(length).decode())
                if not isinstance(data,dict):
                    raise ValueError("表单格式无效。")
                actions = {"/api/ip":s.save_ip, "/api/draft":s.create_draft, "/api/shot":s.save_shots, "/api/shot/preview":s.preview_shot,
                    "/api/connect":lambda d:con.auto(CONFIG_ROOT,run_probe,ark),"/api/model-api":con.save_api,
                    "/api/film/start":start_film,"/api/film/approve":films.approve,"/api/film/accept-look":films.accept_look,
                    "/api/film/revise":revise_film,
                    "/api/film/retry":lambda d:films.retry(d,asr,dispatch),"/api/film/auto-plan":resume_sample_automation,
                    "/api/film/delete-sample":sample_deletion.delete_sample,"/api/film/delete-output":sample_deletion.delete_output,
                    "/api/series":s.make_series, "/api/queue":dispatch, "/api/retry":retry_job, "/api/ark":set_ark,
                    "/api/character/start":start_character, "/api/task/cancel":s.cancel_job,
                    "/api/task/claim":lambda d:character_jobs.claim(d.get("id"),d.get("retry") is True,d.get("client") is True),
                    "/api/config":lambda d:install_config(d.get("target")), "/api/probe":lambda d:run_probe(),
                    "/api/asr":lambda d:asr(d.get("id"))}
                if url.path not in actions:
                    self.send_error(404)
                    return
                result=actions[url.path](data)
            self.send_json(result)
        except ValueError as err:
            self.send_json({"error":str(err)[:260]},400)
        except (OSError,subprocess.SubprocessError,KeyError,TypeError,AttributeError):
            self.send_json({"error":"未能完成这次操作。请检查素材格式或本机组件后重试。"},400)


class StudioServer(ThreadingHTTPServer):
    next_agent_check=0.0
    next_quiet_check=0.0

    def service_actions(self):
        now=time.monotonic()
        if now>=self.next_agent_check:
            self.next_agent_check=now+1.0
            try:
                if now>=self.next_quiet_check:
                    self.next_quiet_check=now+5.0
                    stop_quiet_assignments()
                films.advance_agents()
                character_jobs.scan_inboxes()
            except sqlite3.OperationalError:
                # A client can hold the write lock briefly while delivering a plan.
                pass


def main(open_browser=False,port=0):
    s.initialize()
    marker=s.DATA/"preview.json"
    previous_alive=False
    previous_port=None
    if marker.is_file():
        try:
            old=json.loads(marker.read_text(encoding="utf-8"))
            origin=old["url"]
            if re.fullmatch(r"http://127\.0\.0\.1:\d+",origin):
                previous_port=urlsplit(origin).port
                with urlopen(origin+"/api/health",timeout=1) as r:
                    info=json.load(r)
                if info["root"]==str(s.APP) and info["data"]==str(s.DATA):
                    if info.get("apiVersion")==API_VERSION:
                        if open_browser:
                            webbrowser.open(origin)
                        return
                    previous_alive=True
        except (OSError,ValueError,KeyError):
            pass
    try:
        # A live older server can still be finishing a render on its port.
        httpd=StudioServer(("127.0.0.1",port or (0 if previous_alive else previous_port) or 0),Handler)
    except OSError:
        if port or not previous_port:
            raise
        httpd=StudioServer(("127.0.0.1",0),Handler)
    films.recover(pending_only=previous_alive)
    sample_deletion.resume_output_cleanup()
    if not previous_alive:
        with s.database() as db:
            for job in s.rows(db,"job"):
                if job["status"]=="已领取" and job.get("claimedVia")=="cli":
                    job.update(status="待核对",note="工作台上次退出时出图仍在进行，可核对后重试。")
                    s.put(db,"job",job)
    origin=f"http://127.0.0.1:{httpd.server_port}"
    with s.database() as db:
        s.put(db,"test",{"id":"studio-server","url":origin,"apiVersion":API_VERSION})
    pending=marker.with_suffix("."+s.uid()+".tmp")
    pending.write_text(s.packed({"url":origin,"pid":os.getpid()}),encoding="utf-8")
    pending.replace(marker)
    recover_legacy_format_jobs()
    recover_unstarted_samples()
    if open_browser:
        webbrowser.open(origin)
    httpd.serve_forever()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--open",action="store_true")
    parser.add_argument("--port",type=int,default=0)
    args=parser.parse_args()
    main(args.open,args.port)
