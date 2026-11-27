"""Read structured worker output while the job runs, without exposing raw model messages."""
import json
import os
from queue import Empty, Queue
import subprocess
import tempfile
import threading
import time


class QuietWorker(TimeoutError):
    pass


def follow(command, folder, on_line, *, source=b"", log=None, env=None, timeout, idle_timeout=None, current=None):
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
        started = last_event = next_check = time.monotonic()
        eof = False
        try:
            while not eof or proc.poll() is None:
                now = time.monotonic()
                if now - started >= timeout:
                    raise subprocess.TimeoutExpired(command, timeout)
                if idle_timeout and now - last_event >= idle_timeout:
                    raise QuietWorker("等待执行端反馈超时")
                if current and now >= next_check:
                    if not current():
                        raise InterruptedError("委托已结束")
                    next_check = now + 2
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
