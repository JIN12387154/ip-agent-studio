"""Discover project-scoped MCP clients and explicitly configured model endpoints."""
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import threading
import tomllib
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

import studio as s
import model_transport

CLIENTS = {
    "codex":("OpenAI Codex",".codex/config.toml",("codex.exe","codex")),
    "google":("Google Antigravity",".agents/mcp_config.json",("agy",)),
    "workbuddy":("WorkBuddy",".workbuddy/mcp.json",("WorkBuddy",)),
    "claude":("Claude Code",".mcp.json",("claude",)),
    "cursor":("Cursor",".cursor/mcp.json",("cursor","cursor-agent")),
    "gemini":("Gemini CLI",".gemini/settings.json",("gemini",)),
    "copilot":("GitHub Copilot · VS Code",".vscode/mcp.json",("code",)),
}
APIS={"openai":"OpenAI API","deepseek":"DeepSeek API","qwen":"通义千问 API","localapi":"本地模型 API","customapi":"自定义兼容 API"}
LOCK=threading.RLock()
PROFILES={}
DIRECT_CLI = {"codex":"codex", "google":"agy"}


def cli_executable(target):
    """Locate the native CLI even when Explorer starts the workbench with a shorter PATH."""
    name=DIRECT_CLI.get(target)
    if not name:
        return None
    override=s.runtime_path("IP_STUDIO_"+name.upper(), "")
    if override!=Path("."):
        return str(override) if override.is_absolute() and override.is_file() else None
    native=name+".exe" if os.name=="nt" else name
    if target=="codex" and (runtime:=os.getenv("CODEX_APP_RUNTIME_CLI_PATH")):
        runtime=Path(runtime)
        if runtime.is_absolute() and runtime.name.lower()==native and runtime.is_file():
            return str(runtime)
    if found:=shutil.which(native):
        return found
    if os.name!="nt":
        return None
    local=Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData/Local")
    if target=="google":
        candidates=[local/"agy/bin/agy.exe",Path.home()/"bin/agy.exe"]
    else:
        desktop=local/"OpenAI/Codex/bin"
        candidates=[desktop/native]
        # Updates may leave more than one versioned directory; a helper-only one has no CLI.
        versions=[]
        for path in desktop.glob("*/codex.exe"):
            try:
                versions.append((path.stat().st_mtime_ns, path))
            except OSError:
                continue
        candidates.extend(path for _,path in sorted(versions,reverse=True))
        npm=Path(os.environ.get("APPDATA") or Path.home()/"AppData/Roaming")/"npm/node_modules/@openai/codex"
        architecture=platform.machine().lower()
        arches={"amd64":("x64","x86_64"), "x86_64":("x64","x86_64"), "arm64":("arm64","aarch64"), "aarch64":("arm64","aarch64")}
        if architecture in arches:
            suffix,triple=arches[architecture]
            vendor=f"vendor/{triple}-pc-windows-msvc"
            vendor_roots=[npm/f"node_modules/@openai/codex-win32-{suffix}"/vendor, npm/vendor]
            candidates.extend(root/part/native for root in vendor_roots for part in ("bin","codex"))
    return next((str(path) for path in candidates if path.is_file()),None)


def client_entry(target):
    return {"command":str(s.PY_MCP),"args":["-X","utf8",str(s.APP/"agent_bridge.py"),"--client",target],
            "env":{"IP_STUDIO_DATA":str(s.DATA),"PYTHONUTF8":"1"}}


def config(target):
    s.enum(target,[*CLIENTS,"other"],"客户端")
    return {("servers" if target=="copilot" else "mcpServers"):{"ip-studio":client_entry(target)}}


def toml_block(target):
    entry=client_entry(target)
    q=lambda v:json.dumps(v,ensure_ascii=False)
    return ('[mcp_servers.ip-studio]\ncommand = '+q(entry["command"])+'\nargs = '+q(entry["args"])+
            '\nenv = { '+", ".join(k+" = "+q(v) for k,v in entry["env"].items())+' }\n')


def current(path,target):
    if not path.is_file():
        return {},None
    raw=path.read_text(encoding="utf-8-sig")
    if target=="codex":
        data=tomllib.loads(raw)
        return raw,data.get("mcp_servers",{}).get("ip-studio")
    data=json.loads(raw)
    key=next(iter(config(target)))
    if not isinstance(data,dict) or not isinstance(data.get(key,{}),dict):
        raise ValueError("现有配置格式无法合并。")
    return data,data.get(key,{}).get("ip-studio")


def configured(root,target):
    try:
        return current(root/CLIENTS[target][1],target)[1]==client_entry(target)
    except (OSError,ValueError,TypeError,AttributeError):
        return False


def install(root,target):
    s.enum(target,CLIENTS,"接入端")
    path=root/CLIENTS[target][1]
    with LOCK:
        try:
            contents,entry=current(path,target)
        except (ValueError,TypeError,AttributeError) as exc:
            raise ValueError("已有配置含注释或特殊格式，已保留。可展开设置手动合并。") from exc
        if entry==client_entry(target):
            return {"path":str(path),"project":str(root)}
        if entry is not None:
            raise ValueError("已有不同的同名配置，请核对后手动合并。")
        if target=="codex":
            text=(contents or "").rstrip()+"\n\n"+toml_block(target)
            tomllib.loads(text)
        else:
            cfg=config(target)
            key=next(iter(cfg))
            contents.setdefault(key,{}).update(cfg[key])
            text=json.dumps(contents,ensure_ascii=False,indent=2)
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_name(path.name+"."+s.uid()+".tmp")
        tmp.write_text(text,encoding="utf-8")
        tmp.replace(path)
        return {"path":str(path),"project":str(root)}


def detected(target):
    if target in DIRECT_CLI and cli_executable(target):
        return True
    extra={"workbuddy":[Path(os.environ.get("LOCALAPPDATA",Path.home()))/"Programs/WorkBuddy/WorkBuddy.exe",
                        s.runtime_path("IP_STUDIO_WORKBUDDY",s.APP/".tools/WorkBuddy.exe")],
           "claude":[Path.home()/".local/bin/claude.exe"]}
    return any(shutil.which(binary) for binary in CLIENTS[target][2]) or any(p.is_file() for p in extra.get(target,[]))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def base_url(value):
    value=s.string(value,"接口地址",500).rstrip("/")
    u=urlsplit(value)
    if not u.hostname or u.username or u.password or u.query or u.fragment or (
        u.scheme!="https" and not (u.scheme=="http" and u.hostname in ("127.0.0.1","localhost","::1"))):
        raise ValueError("请输入 HTTPS 接口地址，本机服务可用 HTTP。")
    return value


def api_request(profile,path,payload=None,timeout=8):
    headers={"Accept":"application/json"}
    if profile["key"]:
        headers["Authorization"]="Bearer "+profile["key"]
    data=None
    if payload is not None:
        data=s.packed(payload).encode()
        headers["Content-Type"]="application/json"
    req=Request(base_url(profile["base"])+path,data=data,headers=headers)
    with build_opener(NoRedirect(),*model_transport.handlers()).open(req,timeout=timeout) as res:
        return json.loads(res.read(2_500_000))


def defaults():
    env=os.getenv
    values={}
    for k,key,base,model in [
        ("openai",env("OPENAI_API_KEY",""),env("OPENAI_BASE_URL") or env("OPENAI_API_BASE") or "https://api.openai.com/v1",env("OPENAI_MODEL") or env("OPENAI_MODEL_ID","")),
        ("deepseek",env("DEEPSEEK_API_KEY",""),env("DEEPSEEK_BASE_URL") or "https://api.deepseek.com/v1",env("DEEPSEEK_MODEL","")),
        ("qwen",env("DASHSCOPE_API_KEY",""),env("DASHSCOPE_BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1",env("DASHSCOPE_MODEL",""))]:
        if key or (k=="openai" and (env("OPENAI_BASE_URL") or env("OPENAI_API_BASE"))):
            values[k]={"base":base,"key":key,"model":model}
    return values


def probe_api(target,profile,timeout=6,only_if_current=None):
    base=base_url(profile["base"])
    normalized={**profile,"base":base}
    try:
        reply=api_request(normalized,"/models",timeout=timeout)
        ids=list(dict.fromkeys(v["id"] for v in reply.get("data",[]) if isinstance(v,dict)
                 and isinstance(v.get("id"),str) and 0<len(v["id"])<=180 and v["id"].isprintable()))
        if not ids:
            raise ValueError("接口已响应，但没有可用模型。")
        non_text=("embed","tts","whisper","image","moderation","rerank","transcribe","sora","realtime")
        candidates=[i for i in ids if not any(t in i.lower() for t in non_text)]
        model=profile["model"] or next(iter(candidates),"")
        if not model:
            raise ValueError("请指定可生成文字的模型。")
        if model not in ids:
            raise ValueError("接口已响应，所填模型未列出。请检查模型标识。")
        normalized["models"]=[i for i in ids if i==model or i in candidates]
        normalized["model"]=model
        normalized["verified"]=True
        msg="已读取模型列表 · "+model
    except HTTPError as exc:
        # Some compatible gateways deliberately omit model discovery.
        if exc.code in (404,405) and profile.get("model"):
            normalized["verified"]=False
            normalized["models"]=[profile["model"]]
            msg="参数已配置；该接口未提供模型列表，待实单验证"
        else:
            raise ValueError(f"接口返回 HTTP {exc.code}，请检查地址、凭据或权限。") from exc
    except (TimeoutError,URLError,OSError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError("接口未能返回模型清单，请检查地址或服务运行状态。") from exc
    with LOCK:
        if only_if_current is not None and PROFILES.get(target) is not only_if_current:
            raise ValueError("连接配置已更新，请重新读取模型列表。")
        PROFILES[target]=normalized
    return msg


def save_api(data):
    key=s.string(data.get("key",""),"API Key",2000,True)
    if not key.isascii() or any(c.isspace() for c in key):
        if key:
            raise ValueError("API Key 格式无效。")
    model=s.string(data.get("model",""),"模型标识",180,True)
    target=s.enum(data.get("target","customapi"),APIS,"API")
    msg=probe_api(target,{"base":base_url(data.get("base")),"key":key,"model":model})
    return {"message":msg}


def states(root):
    result={k:{"detected":detected(k),"configured":configured(root,k)} for k in CLIENTS}
    available=defaults()
    with LOCK:
        for k in APIS:
            p=PROFILES.get(k,{})
            result[k]={"detected":k in available,"configured":bool(p),"verified":p.get("verified",False),"model":p.get("model",""),"base":p.get("base","")}
    return result


def auto(root,probe_mcp,ark):
    report=[]
    for k in CLIENTS:
        if not detected(k) and not configured(root,k):
            report.append({"id":k,"message":"未检测到客户端"})
            continue
        try:
            install(root,k)
            msg="项目配置已就绪，待客户端加载"
            if k=="copilot":
                msg="已为 VS Code 写入配置，待 Copilot 启用"
        except (ValueError,OSError) as exc:
            msg=str(exc)
        report.append({"id":k,"message":msg})
    try:
        result=probe_mcp()
        report.append({"id":"mcp","message":f"本地握手成功，读到 {len(result['tools'])} 个工具"})
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        report.append({"id":"mcp","message":str(exc)})
    with LOCK:
        profiles={**defaults(),**PROFILES}
    for k,p in profiles.items():
        try:
            msg=probe_api(k,p)
        except (ValueError,OSError) as exc:
            msg=str(exc)
            with LOCK:
                if PROFILES.get(k) is p:
                    PROFILES[k]={**p,"verified":False}
        report.append({"id":k,"message":msg})
    if "localapi" not in profiles:
        # These are the published loopback API defaults, not a network or port scan.
        for url in ("http://127.0.0.1:11434/v1","http://127.0.0.1:1234/v1"):
            try:
                msg=probe_api("localapi",{"base":url,"key":"","model":""},timeout=.7)
                report.append({"id":"localapi","message":msg})
                break
            except (ValueError,OSError):
                continue
    report.append({"id":"doubao","message":"已载入方舟参数，待实单验证" if ark["key"] and ark["bot"] else "缺少方舟 Bot ID 或 API Key"})
    if not profiles and "localapi" not in PROFILES:
        report.append({"id":"customapi","message":"未发现已配置的模型 API，可添加地址和模型。"})
    return report


def completion(target,prompt,model=""):
    with LOCK:
        profile=dict(PROFILES.get(target,{}))
    if not profile:
        raise RuntimeError("请先连接这个模型 API。")
    selected=model or profile["model"]
    if selected not in (profile.get("models") or [profile["model"]]):
        raise RuntimeError("接口中的所选模型已变化，请重新选择。")
    response=api_request(profile,"/chat/completions",{"model":selected,"stream":False,
        "messages":[{"role":"user","content":prompt}]},timeout=None)
    return response["choices"][0]["message"]["content"]
