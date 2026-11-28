"""Read structured worker output while the job runs, without exposing raw model messages."""
import json
import os
from queue import Empty, Queue
import subprocess
import tempfile
import threading
import time

PROBE_INTERVAL = 8
PROBE_MAX_AGE = 30
SILENCE_NOTICE_SECONDS = 45


class QuietWorker(TimeoutError):
    pass


def owner_gone(pid):
    """Only a confirmed exit may stop a silent assignment owned by another server."""
    if type(pid) is not int or pid<=0 or pid==os.getpid():
        return False
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.OpenProcess.restype=wintypes.HANDLE
        handle=kernel.OpenProcess(0x100000,False,pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error()==87  # ERROR_INVALID_PARAMETER: no such PID
        try:
            return kernel.WaitForSingleObject(wintypes.HANDLE(handle),0)==0
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
    try:
        os.kill(pid,0)
    except ProcessLookupError:
        return True
    except OSError:
        pass
    return False


def probe_state(probe,attempt):
    if not probe or probe.get("attempt")!=attempt:
        probe={}
    at=probe.get("checkedAt")
    state="unknown"
    owner=probe.get("ownerPid")
    if at and 0<=time.time()-at<=PROBE_MAX_AGE and type(owner) is int and owner>0 and not owner_gone(owner):
        if probe.get("kind") in ("cli","render") and type(probe.get("pid")) is int and probe["pid"]>0 and not owner_gone(probe["pid"]):
            state=probe["kind"]+"_alive"
        elif probe.get("kind")=="api":
            state="api_waiting"
    return {"state":state,"checkedAt":at}


def stage_progress(film, task, state):
    """Only persisted production milestones or worker counters may advance a step."""
    full=state in ("full_running","full_failed","complete")
    verified=state=="complete"
    render=film.get("renderProgress") or {}
    if full:
        steps=[("approve","小样已确认"),("render","绘制全片"),("verify","封装与校验"),("complete","全片可播放")]
        assembled=any("合成声音并校验全片" in e["label"] for e in film.get("activity",[]) if e["at"]>=(film.get("approved") or 0))
        current=3 if verified else (2 if assembled else 1)
    else:
        render_label="绘制片头" if film.get("sampleMode")=="opening" or (not film.get("sampleMode") and film.get("sampleHash") and not film.get("sampleSegments")) else "绘制关键片段"
        steps=[("prepare","读取素材"),("outline","拆解全片"),("directions","编排镜头"),("render",render_label),("review","审看有声小样")]
        ready=state=="sample_ready"
        if ready:
            current=4
        elif film.get("planComplete") or (film.get("snapshot") and not film.get("planner")):
            current=3
        elif task.get("sceneCount"):
            current=2
        elif task:
            current=1
        else:
            current=0
    stopped=state in ("needs_attention","sample_failed","full_failed")
    waiting=state in ("awaiting_agent","sample_ready","look_review")
    result=[]
    for i,(key,label) in enumerate(steps):
        status=("done" if i<current or verified else "pending" if i>current else
                "stopped" if stopped else "waiting" if waiting else "active")
        step={"key":key,"label":label,"state":status}
        if key=="directions" and task.get("sceneCount"):
            step.update(done=task.get("completedShots",0),total=task["sceneCount"])
        if key=="render" and render.get("total"):
            step.update(done=render["done"],total=render["total"])
        result.append(step)
    worker=None
    if state in ("sample_running","full_running") and (render or "编码" in film.get("phase","")):
        worker=probe_state(film.get("renderProbe"),film.get("approved") if full else film.get("created"))
    elif state=="sample_running" and film.get("planPending") and not film.get("planComplete") and task.get("status") in ("已领取","提交中"):
        worker=probe_state(task.get("workerProbe"),task.get("started"))
    output_at=task.get("lastOutputAt") or max((e["at"] for e in task.get("activity",[])
        if e["label"].startswith(("全片拆解已保存","可执行镜头已校验"))),default=None)
    return {"steps":result,"stallAfter":None,"silenceAfter":SILENCE_NOTICE_SECONDS,"worker":worker,"lastOutputAt":output_at}


def follow(command, folder, on_line, *, source=b"", log=None, env=None, timeout=None, idle_timeout=None, current=None, on_alive=None):
    """on_line returns True on a recognised worker event. Only those events reset idle time."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with tempfile.TemporaryFile() as input_file:
        input_file.write(source)
        input_file.seek(0)
        proc = subprocess.Popen(command, cwd=folder, env=env, stdin=input_file, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT if log else subprocess.DEVNULL, creationflags=flags)
        lines = Queue()

        def read_output():
            try:
                for line in proc.stdout:
                    lines.put(line)
            finally:
                lines.put(None)

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        started = last_event = next_check = next_probe = time.monotonic()
        eof = False
        try:
            while not eof or proc.poll() is None:
                now = time.monotonic()
                if timeout is not None and now - started >= timeout:
                    raise subprocess.TimeoutExpired(command, timeout)
                if idle_timeout and now - last_event >= idle_timeout:
                    raise QuietWorker(f"连续 {idle_timeout:g} 秒没有收到新的执行进度，已停止本轮执行。")
                if current and now >= next_check:
                    if not current():
                        raise InterruptedError("委托已结束")
                    next_check = now + 2
                if on_alive and now>=next_probe and proc.poll() is None:
                    on_alive(proc.pid)
                    next_probe=now+PROBE_INTERVAL
                try:
                    line = lines.get(timeout=.35)
                except Empty:
                    continue
                if line is None:
                    eof = True
                else:
                    if log:
                        log.write(line)
                    if on_line(line):
                        last_event = time.monotonic()
            return proc.returncode
        finally:
            if proc.poll() is None:
                if os.name == "nt":
                    try:
                        subprocess.run(["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                                       capture_output=True, timeout=8, creationflags=flags)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=8)
            reader.join(timeout=2)
            proc.stdout.close()


def object_line(line):
    try:
        event = json.loads(line)
    except (ValueError, UnicodeDecodeError):
        return {}
    return event if isinstance(event, dict) else {}


def agent_signal(target, event):
    """Only known event kinds can create a label. Message and reasoning text are never copied."""
    if target == "codex":
        kind = event.get("type")
        if kind == "thread.started":
            return "Codex 已建立会话"
        if kind == "turn.started":
            return "Codex 已开始处理本期口播"
        item = event.get("item")
        if isinstance(item, dict) and kind in ("item.started", "item.completed"):
            if item.get("type") == "reasoning":
                return "Codex 正在分析口播与镜头安排"
            if item.get("type") == "agent_message":
                return "Codex 正在整理回复" if kind == "item.started" else "Codex 已返回一段回复"
        if kind == "turn.completed":
            return "Codex 已结束本轮处理"
    elif target == "google":
        message = event.get("message")
        if event.get("event") == "message" and isinstance(message, dict) and message.get("role") in ("assistant", "model"):
            return "Antigravity 已开始返回消息"
    return ""


RENDER_STAGES = {
    "compile": "正在编译画面", "extract_video": "正在准备视频素材", "process_audio": "正在处理音轨",
    "start_browsers": "正在启动渲染器", "capture": "正在逐帧渲染", "encode": "正在编码画面", "assemble": "正在封装视频画面",
}


def render_signal(line):
    prefix = b"@hf-progress "
    if not line.startswith(prefix):
        return None
    event = object_line(line[len(prefix):])
    code = event.get("code")
    if not isinstance(code, str) or code not in RENDER_STAGES:
        return None
    signal = {"label": RENDER_STAGES[code]}
    done, total = event.get("done"), event.get("total")
    if code in ("capture", "encode") and type(done) is int and type(total) is int and 0 <= done <= total and total > 0:
        signal.update(done=done, total=total)
    return signal
