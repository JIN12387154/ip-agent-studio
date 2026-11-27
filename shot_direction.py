"""Executable shot directions. Times are fractions of the actual spoken shot."""
import math
import re

LAYOUTS = ("sequence", "compare", "focus")
KINDS = ("card", "ticket", "envelope", "stamp", "dial", "slider", "microphone", "reel", "terminal", "folder", "phone", "beacon")
OPS = ("reveal", "focus", "flip", "slide-left", "slide-right", "progress", "block", "return", "complete", "stamp", "tick")
PRESETS = {"主持人提问", "图解展开", "指向重点", "收束观点"}
VERBS = (
    ("return", r"回传|退回|送回|返回"),
    ("block", r"停住|停下|暂停|遇阻|卡住|阻塞"),
    ("stamp", r"盖章|盖印|落章|压印|印章.{0,5}落下"),
    ("flip", r"翻开|翻转|翻页|翻面|展开"),
    ("slide-left", r"向左|左移"), ("slide-right", r"向右|右移"),
    ("tick", r"转动|旋转|刻度|摆动"),
    ("complete", r"验收|完成|收齐|打勾|收束"),
    ("progress", r"进度|推进|填充"), ("reveal", r"出现|露出|进入|入场"),
    ("focus", r"聚焦|突出|强调|点亮|标出|放大|指向"),
)
NOUNS = re.compile(r"增益推杆|增益推子|电平表|压力表|温度表|仪表盘|进度条|麦克风|话筒|推子|推杆|滑块|刻度盘|指针|线轴|转盘|齿轮|回执|信封|印章|工单|票据|抽屉|卡片|标签|按钮|标题|图纸|轨道")
GUIDE = {
    "purpose":"先按台词判断观众需要看清的关系，再决定物件、出场顺序与状态。应能从画面验证动作。只用输入已给的信息。",
    "layout":list(LAYOUTS), "objectKinds":list(KINDS), "operations":list(OPS),
    "framing":"美术校样指定的构图填入 direction.framing：hero 取一个主物特写，cutaway 用剖面展开结构，fork 用岔路表达判断，stage 为常规同台。前面三种最多三件主物。",
    "initial":"物件可用 initial 设置表针、推杆或进度的初值，取 0 到 1。",
    "links":"表达指挥、传递、返工、审核时可给 links 数组。每条含 from、to（物件索引）、label（短动词）、at、until。代码会在两个具体物件间绘制带时机的传递轨迹。terminal 是执行窗口，folder 是文件夹，phone 是手机，beacon 是监控灯。",
    "rules":"每镜 1–6 个物件、1–24 个动作。target 是本镜 objects 的零基序号。at 和 until 是本镜实际时长的比例，0≤at<until≤1。按 at 排序，同一物件的动作不可重叠，不同物件可同时工作。progress 必须给 0–1 的 value，block 可给停下时的 value。可给本镜短标题 title。相邻镜要承接时使用同一个 scene、layout 与相同的 objects 顺序。圆表、推杆、线轴、信封等按语义选用，主件在变化时让名称保持稳定，并留出结果停留时间。",
    "example":{"layout":"sequence","objects":[{"label":"工单","kind":"ticket"},{"label":"回执","kind":"envelope"}],
               "beats":[{"target":0,"op":"progress","at":0.05,"until":0.38,"value":0.55},
                        {"target":0,"op":"block","at":0.38,"until":0.50},
                        {"target":1,"op":"return","at":0.42,"until":0.75},
                        {"target":0,"op":"complete","at":0.77,"until":0.90}]}
}


def fraction(value):
    if type(value) not in (int, float) or not 0 <= value <= 1 or not math.isfinite(value):
        raise ValueError("动作时间和进度须为 0 到 1 之间的有限数字。")
    return value


def validate(plan):
    if not isinstance(plan, dict) or plan.get("layout") not in LAYOUTS:
        raise ValueError("逐镜指令需要有效的 layout（sequence、compare 或 focus）。")
    objects, beats = plan.get("objects"), plan.get("beats")
    if not isinstance(objects, list) or not 1 <= len(objects) <= 6:
        raise ValueError("每镜需要 1–6 个具名物件。")
    if not isinstance(beats, list) or not 1 <= len(beats) <= 24:
        raise ValueError("每镜需要 1–24 个可执行动作。")
    targets, cues = [], []
    for obj in objects:
        if not isinstance(obj, dict):
            raise ValueError("物件需要 label 和 kind。")
        label, kind = obj.get("label"), obj.get("kind", "card")
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 20 or not label.strip().isprintable() or kind not in KINDS:
            raise ValueError("物件须有 1–20 字的可读名称及支持的造型。")
        obj_out={"label":label.strip(),"kind":kind}
        if "initial" in obj:
            obj_out["initial"]=fraction(obj["initial"])
        targets.append(obj_out)
    last_start, end_by_target = -1, [0] * len(targets)
    for beat in beats:
        if not isinstance(beat, dict):
            raise ValueError("动作需要 target、op、at、until。")
        target, op = beat.get("target"), beat.get("op")
        if type(target) is not int or not 0 <= target < len(targets) or op not in OPS:
            raise ValueError("动作的目标序号或动作名无效。")
        at, until = fraction(beat.get("at")), fraction(beat.get("until"))
        if at < last_start or at < end_by_target[target] or until <= at:
            raise ValueError("动作须按起点排序，同一物件的动作不能重叠，结束时间须晚于起点。")
        cue = {"target":target,"op":op,"at":at,"until":until}
        if op == "progress" or (op == "block" and "value" in beat):
            cue["value"] = fraction(beat.get("value"))
        last_start, end_by_target[target] = at, until
        cues.append(cue)
    normalized = {"layout":plan["layout"],"objects":targets,"beats":cues}
    if "framing" in plan:
        framing=plan["framing"]
        if framing not in ("stage","hero","cutaway","fork") or (framing!="stage" and len(targets)>3):
            raise ValueError("主物特写、结构剖面和判断岔道支持一至三件主物；多物件请用 stage。")
        normalized["framing"]=framing
    if "links" in plan:
        links=plan["links"]
        if not isinstance(links,list) or len(links)>12:
            raise ValueError("每镜最多 12 条物件连线。")
        normalized["links"]=[]
        for link in links:
            if not isinstance(link,dict):
                raise ValueError("连线格式有误。")
            a,b,label=link.get("from"),link.get("to"),link.get("label")
            at,until=fraction(link.get("at")),fraction(link.get("until"))
            if any(type(i) is not int or not 0<=i<len(targets) for i in (a,b)) or a==b or until<=at or not isinstance(label,str) or not 1<=len(label.strip())<=12 or not label.isprintable():
                raise ValueError("连线需要两个不同的有效物件、短动词和有效时间。")
            normalized["links"].append({"from":a,"to":b,"at":at,"until":until,"label":label.strip()})
    for key in ("scene","title"):
        if key in plan:
            val=plan[key]
            if not isinstance(val,str) or len(val)>32 or (val and not val.isprintable()):
                raise ValueError("场景标识和本镜标题应为 32 字以内的可读文字。")
            if val.strip(): normalized[key]=val.strip()
    return normalized


def kind_for(label):
    if re.search(r"信封|回执", label): return "envelope"
    if re.search(r"印章|盖印", label): return "stamp"
    if re.search(r"指针|刻度|电平表|压力表|温度表|仪表", label): return "dial"
    if re.search(r"推杆|推子|进度条|滑块", label): return "slider"
    if re.search(r"话筒|麦克风",label): return "microphone"
    if re.search(r"线轴|转盘|齿轮",label): return "reel"
    if re.search(r"工单|票据|任务|订单", label): return "ticket"
    return "card"


def compile_shot(shot):
    action, text, motion = shot.get("action",""), shot.get("text",""), shot.get("motion","enter")
    layout = {"compare":"compare","focus":"focus"}.get(motion,"sequence")
    labels, actions = [], []
    for clause in re.split(r"[。！？，,；;、\n]+", action):
        op = next((name for name, pattern in VERBS if re.search(pattern, clause)), None)
        named = re.search(r"[「“](.{1,20}?)[」”]", clause) or NOUNS.search(clause)
        if not op or not named or len(actions) >= 24:
            continue
        label = named.group(1) if named.lastindex else named.group()
        if label not in labels:
            if len(labels) == 6: continue
            labels.append(label)
        event = {"target":labels.index(label),"op":op}
        pct = re.search(r"(\d{1,3})\s*[%％]", clause)
        if op == "progress" or (op == "block" and pct):
            event["value"] = min(1, int(pct[1])/100) if pct else 1
        actions.append(event)
    origin = "text" if actions else ("preset" if action in PRESETS else "fallback")
    if not actions and origin=="preset":
        for clause in re.finditer(r"[^。！？，,；;、\n]+",text):
            phrase=clause.group()
            prop=NOUNS.search(phrase)
            if not prop: continue
            label=prop.group()
            if label not in labels:
                if len(labels)==6: continue
                labels.append(label)
            op=next((name for name,pattern in VERBS if re.search(pattern,phrase)),"focus")
            event={"target":labels.index(label),"op":op,"offset":clause.start()/max(1,len(text))}
            if op=="progress": event["value"]=1
            if kind_for(label) in ("slider","dial") and re.search(r"红区|过载|过高|拉回|回调|往回|降低",phrase):
                event.update(op="progress",value=.94 if re.search(r"红区|过载|过高",phrase) else .4)
            elif kind_for(label) in ("microphone","reel") and op=="focus":
                event["op"]="tick"
            actions.append(event)
            if len(actions)==24: break
        if actions: origin="content"
    if not actions:
        labels = [part.strip()[:20] for part in re.split(r"[，。！？、；：,.!?;\n]+",text) if part.strip()][:4] or ["要点"]
        op = {"enter":"reveal","focus":"focus","compare":"focus","recap":"complete"}.get(motion,"reveal")
        actions = [{"target":i,"op":op} for i in range(len(labels))]
    for i, beat in enumerate(actions):
        if "offset" in beat:
            start=beat.pop("offset")
            following=actions[i+1]["offset"] if i+1<len(actions) else 1
            beat.update(at=round(start,5),until=round(start+(following-start)*.8,5))
        else:
            beat.update(at=round(0.04+0.82*i/len(actions),5),until=round(0.04+0.82*(i+0.85)/len(actions),5))
    objects=[{"label":x,"kind":kind_for(x)} for x in labels]
    if origin=="content":
        for obj in objects:
            if obj["kind"]=="slider": obj["initial"]=.78
            if obj["kind"]=="dial": obj["initial"]=.16
        # An audio gain control also changes the previously introduced level meter.
        meters=[i for i,obj in enumerate(objects) if obj["label"]=="电平表"]
        for control in tuple(actions):
            obj=objects[control["target"]]
            if meters and "增益" in obj["label"] and control["op"]=="progress" and len(actions)<24:
                meter=meters[0]
                if any(b["target"]==meter and b["until"]<=control["at"] for b in actions):
                    actions.append({**control,"target":meter,"at":round(control["at"]+(control["until"]-control["at"])*.16,5)})
        actions.sort(key=lambda b:b["at"])
    return {"layout":layout,"objects":objects,"beats":actions}, origin


def apply(shot, plan=None, origin="manual"):
    if plan is None:
        shot["direction"], shot["directionSource"] = compile_shot(shot)
    else:
        shot["direction"], shot["directionSource"] = validate(plan), origin
    return shot


def ensure(shot):
    return shot if shot.get("direction") else apply(dict(shot))
