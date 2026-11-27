"""Run a connected character artist, or collect files from a project MCP client."""
import os
import shutil
import subprocess
import tempfile
import threading
import time

from PIL import Image
import model_catalog
import studio as s


def available(target):
    return target in model_catalog.CLI and bool(shutil.which(model_catalog.CLI[target]))


def set_issue(job, message):
    with s.database() as db:
        db.execute("BEGIN IMMEDIATE")
        current=s.read(db, "job", job["id"])
        if current["status"]=="已领取" and current.get("claimed")==job.get("claimed"):
            current.update(status="待核对", note=message)
            s.put(db, "job", current)


def picture(folder, stem):
    for ext in (".png",".webp",".jpg",".jpeg"):
        path=folder/(stem+ext)
        if path.is_file() and path.resolve().parent==folder.resolve():
            return path
    return None


def output_files(folder, slots):
    return {slot:path for slot in slots if (path:=picture(folder,slot))}


def collect(job, folder):
    """Stage a complete set before the transactional import; never replace an existing mother image."""
    slots=s.requested_slots(job["snapshot"])
    files=output_files(folder,slots)
    inbox=s.INBOX/job["id"]
    temporary=[]
    try:
        if len(files)!=len(slots):
            sheet=picture(folder,"turnaround")
            if not sheet:
                raise ValueError("缺少"+ "、".join(s.SLOTS[k] for k in slots if k not in files)+"。")
            columns=2 if len(slots)==4 else len(slots)
            rows=2 if len(slots)==4 else 1
            with Image.open(sheet) as im:
                if sheet.stat().st_size>16_000_000 or im.width*im.height>32_000_000 or im.width//columns<64 or im.height//rows<64 or (columns>1 and im.width<im.height):
                    raise ValueError("角色视图排版图的尺寸与约定不符。")
                for i,slot in enumerate(slots):
                    if slot in files:
                        continue
                    x,y=i%columns,i//columns
                    tile=im.crop((im.width*x//columns,im.height*y//rows,im.width*(x+1)//columns,im.height*(y+1)//rows))
                    path=inbox/(s.uid()+".png")
                    temporary.append(path)
                    tile.save(path)
                    files[slot]=path
        names={}
        for slot,path in files.items():
            if path.parent!=inbox:
                if path.stat().st_size>16_000_000:
                    raise ValueError("单张视图超过大小上限。")
                staged=inbox/(s.uid()+path.suffix)
                temporary.append(staged)
                shutil.copyfile(path,staged)
                path=staged
            names[slot]=path.name
        model=job.get("model","") if job.get("claimedVia")=="cli" else job.get("reportedModel","")
        return s.deliver_character(job["id"],job["target"],names,model,attempt=job.get("claimed"))
    finally:
        for path in temporary:
            path.unlink(missing_ok=True)


def still_running(job):
    with s.database() as db:
        current=s.read(db,"job",job["id"])
    return current["status"]=="已领取" and current.get("claimed")==job.get("claimed")


def run_cli(job, folder):
    detail=s.brief(job)
    reference=detail["masterImage"]
    if reference:
        with Image.open(reference) as master:
            master.convert("RGBA").save(folder/"reference.png")
    slots=list(detail["requestedViews"])
    spec="、".join(f"{s.SLOTS[k]}（{k}.png）" for k in slots)
    grid="从左到右、从上到下的 2×2 格" if len(slots)==4 else f"单行从左到右 {len(slots)} 个等宽格"
    prompt=(f"为角色 {detail['name']} 制作可复用的真实角色视图。设定：{detail['description']}。"
            +("先查看本目录的 reference.png，保持角色身份、服饰、配色和画风。" if reference else "")
            +f"使用可用的图像生成功能绘制 {spec}，各自完整全身、相同尺度、纯净背景。"
             f"将生成的实际图片保存到当前目录的指定文件。如果工具只输出一张图，请用{grid}依次排好所需角度，"
             "保存为 turnaround.png，每格一个完整角色，无标题、文字或分割线。每个角度都要重新绘制。"
             "只操作这个工作目录。若出图能力不可用，说明失败；不要交付空图或重复母图。")
    exe=shutil.which(model_catalog.CLI[job["target"]])
    if not exe:
        raise ValueError("客户端命令行不可用，请检查接入设置。")
    model=["--model",job["model"]] if job.get("model") else []
    if job["target"]=="codex":
        command=[exe,"exec","--ephemeral","--sandbox","workspace-write","--skip-git-repo-check",*model]
        if reference:
            command.extend(["--image",str(folder/"reference.png")])
        command.append("-")
        data=prompt.encode("utf-8")
    else:
        command=[exe,"--input-format","stream-json","--output-format","stream-json","--mode","accept-edits",
                 "--sandbox","--disable-slash-commands","--print-timeout","600s",*model]
        data=(s.packed({"event":"user","message":{"content":prompt}})+"\n").encode("utf-8")
    with tempfile.TemporaryFile() as source, (folder/"agent.log").open("wb") as log:
        if not still_running(job):
            return False
        source.write(data)
        source.seek(0)
        proc=subprocess.Popen(command,cwd=folder,stdin=source,stdout=log,stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        deadline=time.monotonic()+620
        try:
            while proc.poll() is None:
                if not still_running(job):
                    return False
                if time.monotonic()>deadline:
                    raise ValueError("等待出图超时。请核对客户端账户、出图能力后重试。")
                try:
                    proc.wait(timeout=.6)
                except subprocess.TimeoutExpired:
                    continue
            if proc.returncode:
                raise ValueError("客户端未完成出图。请检查客户端登录、额度和图像生成工具。")
        finally:
            if proc.poll() is None:
                if os.name=="nt":
                    try:
                        subprocess.run(["taskkill.exe","/PID",str(proc.pid),"/T","/F"],capture_output=True,
                                       timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
                    except (OSError,subprocess.TimeoutExpired):
                        pass
                if proc.poll() is None:
                    proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3)
    return True


def produce(job):
    try:
        folder=s.INBOX/job["id"]/("run-"+s.uid())
        folder.mkdir()
        if run_cli(job,folder):
            collect(job,folder)
    except (ValueError,OSError,subprocess.SubprocessError,Image.DecompressionBombError) as exc:
        set_issue(job,"本次出图未入库。"+str(exc)[:180])


def claim(key, retry=False, use_client=False):
    with s.database() as db:
        job=s.read(db,"job",key)
    local=not use_client and job["kind"]=="ip" and available(job["target"])
    job,first=s.claim_job(key,job["target"],"cli" if local else "handoff",retry=retry)
    if first and local:
        threading.Thread(target=produce,args=(job,),daemon=True).start()
    return s.public_job(job)


_seen={}


def scan_inboxes():
    with s.database() as db:
        active=[j for j in s.rows(db,"job") if j["kind"]=="ip" and j["status"]=="已领取"
                and j.get("claimedVia")!="cli" and (not j.get("model") or j.get("reportedModel")==j["model"])
                and s.read(db,"ip",j["key"])["rev"]==j["rev"]]
    for key in set(_seen)-{j["id"] for j in active}:
        _seen.pop(key,None)
    for job in active:
        key=job["id"]
        folder=s.INBOX/key
        slots=s.requested_slots(job["snapshot"])
        files=output_files(folder,slots)
        if len(files)!=len(slots):
            sheet=picture(folder,"turnaround")
            if not sheet:
                _seen.pop(key,None)
                continue
            files["turnaround"]=sheet
        try:
            stamp=tuple((p.name,p.stat().st_size,p.stat().st_mtime_ns) for p in files.values())
        except OSError:
            continue
        previous=_seen.get(key)
        if previous!=(stamp,False):
            if previous!=(stamp,True):
                _seen[key]=(stamp,False)
            continue
        _seen[key]=(stamp,True)
        try:
            collect(job,folder)
        except (ValueError,OSError,Image.DecompressionBombError) as exc:
            # A partially written or replaced image may become readable on the next change.
            with s.database() as db:
                db.execute("BEGIN IMMEDIATE")
                current=s.read(db,"job",key)
                if current["status"]=="已领取":
                    current["note"]="等待完整图片："+str(exc)[:140]
                    s.put(db,"job",current)
