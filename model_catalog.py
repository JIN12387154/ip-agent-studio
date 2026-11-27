"""Model choices exposed by the connected text planner or its host client."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

import connections as con
import studio as s

CLI = {"codex": "codex.exe", "google": "agy"}
GOOGLE_DEFAULT = "gemini-4-neon-high"
_cache = {}
_locks = {target: threading.Lock() for target in CLI}


def model_id(value):
    name = s.string(value, "模型标识", 180, True)
    if any(not ch.isprintable() for ch in name):
        raise ValueError("模型标识中有无效字符。")
    return name


def cli_catalog(target, refresh):
    with _locks[target]:
        cached = _cache.get(target)
        if cached and not refresh and time.monotonic() < cached[0]:
            return cached[1]
        exe = shutil.which(CLI[target])
        if not exe:
            raise ValueError("这个客户端的命令行入口当前不可用。")
        command = [exe, "debug", "models"] if target == "codex" else [exe, "models"]
        source = s.AGENTS[target] + " 模型目录"
        try:
            run = subprocess.run(command, capture_output=True, check=True, timeout=18,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            output = run.stdout.decode("utf-8-sig")
        except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
            cache_file = Path(os.getenv("CODEX_HOME") or Path.home()/".codex") / "models_cache.json"
            if target != "codex" or not cache_file.is_file():
                raise ValueError("未能读取客户端模型目录，请稍后刷新。") from exc
            output = cache_file.read_text(encoding="utf-8-sig")
            source = "Codex 本机缓存"
        if target == "codex":
            try:
                records = json.loads(output)["models"]
                if not isinstance(records, list):
                    raise TypeError("models")
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError("Codex 返回的模型目录格式有误，请刷新模型。") from exc
            items = [(r["slug"], r.get("display_name") or r["slug"]) for r in records
                     if isinstance(r, dict) and isinstance(r.get("slug"), str)
                     and r.get("visibility", "list") == "list"]
        else:
            items = [line.split("\t", 1) for line in output.splitlines() if "\t" in line]
        models = [{"id": ident.strip(), "label": label.strip() if isinstance(label, str) else ident.strip()}
                  for ident, label in items if 0 < len(ident.strip()) <= 180 and ident.strip().isprintable()]
        if not models:
            raise ValueError("客户端未返回可选模型，请检查登录状态并刷新。")
        ids = [entry["id"] for entry in models]
        default = ids[0] if target == "codex" else (GOOGLE_DEFAULT if GOOGLE_DEFAULT in ids else "")
        result = {"kind": "list", "models": models, "default": default, "source": source}
        _cache[target] = (time.monotonic() + 300, result)
        return result


def catalog(target, mode, bot="", refresh=False):
    s.enum(target, s.AGENTS, "Agent")
    s.enum(mode, ("queue", "direct"), "连接方式")
    if mode == "queue" and target not in {*con.APIS, "doubao"}:
        return {"kind": "client", "models": [], "default": "", "source": "客户端选择"}
    if target in CLI and mode == "direct":
        return cli_catalog(target, refresh)
    if target == "doubao" and bot and mode == "direct":
        return {"kind": "bound", "models": [{"id": bot, "label": bot}], "default": bot,
                "source": "方舟智能体绑定模型"}
    if target in con.APIS and mode == "direct":
        with con.LOCK:
            profile = con.PROFILES.get(target)
        if profile:
            if refresh:
                con.probe_api(target, profile, only_if_current=profile)
                with con.LOCK:
                    profile = con.PROFILES[target]
            ids = profile.get("models") or [profile["model"]]
            return {"kind": "list", "models": [{"id": i, "label": i} for i in ids],
                    "default": profile["model"], "source": "接口模型列表" if profile["verified"] else "接口指定型号"}
    raise ValueError("这个执行端当前无法直接列出模型。")


def resolve(target, mode, value, bot=""):
    """An omitted selection preserves the existing client's default dispatch."""
    requested = model_id(value or "")
    if mode == "queue":
        return requested
    if not requested and target in CLI:
        return GOOGLE_DEFAULT if target == "google" else ""
    choices = catalog(target, mode, bot)
    selected = requested or choices["default"]
    if not any(entry["id"] == selected for entry in choices["models"]):
        raise ValueError("所选模型已不在该 Agent 的目录中，请刷新后重新选择。")
    return selected
