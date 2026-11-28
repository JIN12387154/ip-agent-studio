"""A full-programme shot list, followed by bounded batches of executable directions."""
import shot_direction as motion
import re

BATCH = 5
ART_GUIDE = {
    "deliverable":"给全片写 art。motif 是反复出现并随剧情变化的主物，light 是这期的材质、光向和颜色分工，host 是主持人何时指引、何时让位。",
    "frames":"从 scenes 中选最多三镜作为审美校样。第一张看开场辨识度，中间选最难讲明的关系，第三张看一次决定或后果。长片选三个不同序号。每项写 shot（从1起）、framing、focus（第一眼看哪里）、before（动作前）、after（可见的结果）。",
    "framing":"stage 为多物件同台；hero 放大一个主物；cutaway 展开上下层的结构或派工；fork 展示通过与退回。后三种以一至三件主物工作。相同构图可以承接连续动作，遇到论点或因果变化时重新安排空间。",
    "review":"试着遮住字幕、缩到手机宽度，看主体在首帧是否可辨，物件是否真的移动到目标、状态是否保持。根据这次台词设计，不搬用参考片的道具、文案或品牌。",
}
STYLES = {
    "paper": {"name":"立体纸艺剧场","art":"用有侧面厚度的纸雕物件、叠层台座和投影搭景。让观众看见谁发出、谁收到、什么发生了变化。",
              "staging":"同一段落尽量延用同一套纸艺机关。先摆清主体，再让票据移动、窗口亮起或印章落下。主持人放在舞台留白。"},
    "editorial": {"name":"现代图文","art":"使用编辑式留白、网格和短标题。每镜用一个清楚的关系图、操作示意或前后对照支撑台词。",
                  "staging":"固定重点物件的位置，逐步揭示关系。并列对比时保持同一标尺，字幕留在底部。"},
    "poster": {"name":"活力海报","art":"用高对比色块、短标题、主次尺度和错位叠放形成海报构图。重点动词落到具体物件。",
               "staging":"开场先见主物件，主动作随台词揭示结果，给结果留停顿。辅助形象避开标题和字幕。"},
}


def units(draft):
    cues = []
    for shot in draft["shots"]:
        originals = shot.get("sourceCues", [])
        group = originals if originals and "".join(c["text"] for c in originals) == shot["text"] else [shot]
        cues.extend({k:c[k] for k in ("start","end","text")} for c in group)
    return cues


def revision_brief(job):
    draft=job["snapshot"]
    revision=job["revision"]
    original=draft.get("director") or {}
    batch=(job.get("outline") or {}).get("scenes",[])[len(job.get("directions",[])):][:BATCH]
    previous=[]
    first=1
    for number,shot in enumerate(draft["shots"],1):
        cues=shot.get("sourceCues",[])
        count=len(cues) if cues and "".join(c["text"] for c in cues)==shot["text"] else 1
        last=first+count-1
        if not batch or (last>=batch[0]["first"] and first<=batch[-1]["last"]):
            direction=shot.get("direction") or {}
            reference={k:shot[k] for k in ("start","end","purpose","visual","action","side","motion") if k in shot}
            reference.update(shot=number,first=first,last=last,
                             direction=direction if batch else {k:direction[k] for k in ("title","scene","layout","framing") if k in direction})
            previous.append(reference)
        first=last+1
    sample=[]
    at=0
    fps=revision["fps"]
    for clip in revision["sampleSegments"]:
        length=clip["endFrame"]-clip["startFrame"]
        sample.append({"shot":clip["shot"],"sampleStart":at/fps,"sampleEnd":(at+length)/fps,
                       "sourceStart":clip["startFrame"]/fps,"sourceEnd":clip["endFrame"]/fps})
        at+=length
    if not sample and revision.get("sampleSeconds"):
        end=revision["sampleSeconds"]
        sample.append({"sampleStart":0,"sampleEnd":end,"sourceStart":0,"sourceEnd":end})
    return {"prompt":revision["prompt"],"parentRev":revision["parentRev"],"previousShots":previous,
            "previousTheme":original.get("theme"),"previousArt":original.get("art"),"reviewedSample":sample,
            "instruction":"这是根据审片意见修改已有小样。对应用户在小样里看的镜头和时间，把意见落实到可执行的编导字段，将修改涉及的关键镜头选入新小样的 art.frames。保留未要求改变的设计、原话顺序和音轨。"}


def brief(job):
    draft = job["snapshot"]
    cues = units(draft)
    base = {"title":draft["title"], "host":draft["host"]["name"], "persona":draft["host"]["bio"],
            "style":STYLES[draft["template"]], "aspect":draft["aspect"], "source":draft["source"],
            "clock":"原声字幕时间" if draft.get("timed") else "文稿估时，渲染时按实际配音对齐"}
    if job.get("revision"):
        base["revision"]=revision_brief(job)
    if draft.get("visualSurvey"):
        base["videoSurvey"] = draft["visualSurvey"]
    if job.get("artReview"):
        base["artGuide"]=ART_GUIDE
    if not job.get("outline"):
        return {**base,"stage":"outline","cues":[{"n":i+1,**c} for i,c in enumerate(cues)],
                "instruction":"通读从开场到收尾的完整素材，先写本片核心表达，再按观众要看懂的关系、动作和场景变化切镜。字幕可能在词中间断开，跨条读懂再合并；同一动作可跨多条字幕。每镜说明这一段讲什么和用所选风格具体画什么。首镜首帧即有可辨的主物件。所有原话按原序覆盖一次，不补写原片事实。返回 theme 和 scenes 数组，每项 first、last 是连续字幕编号（从 1 开始，含两端），purpose 是本镜要表达的意思，visual 是物件、决定性动作与可见结果。"}
    outline = job["outline"]
    start = len(job.get("directions",[]))
    group = outline["scenes"][start:start+BATCH]
    return {**base,"stage":"directions","theme":outline["theme"],"art":outline.get("art"),"wholeFilm":outline["scenes"],
            "shots":[{"index":start+i,**scene,"cues":cues[scene["first"]-1:scene["last"]]} for i,scene in enumerate(group)],
            "previous":job.get("directions",[])[-1:], "directionGuide":motion.GUIDE,
            "instruction":"按全片设计、本批原话和风格逐镜编导。shots 中每项返回原 index（从 0 开始）、action（物件如何变化）、side（left/right/off）、motion（enter/focus/compare/recap）、direction。每个 direction 含短标题 title、场景名 scene、layout、具名 objects 与带时机的 beats。第一帧让观众看见主体。名称用片中角色、工具或物件，避免把字幕做成一排卡。每个动作作用于具体物件，让结尾状态可辨。相邻镜需延续状态时保持场景、布局和物件顺序一致。"}


def words(value,limit,field):
    if not isinstance(value,str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError(f"请填写有效的{field}，最多 {limit} 字。")
    return value.strip()


def art_brief(value, count):
    if not isinstance(value,dict) or not isinstance(value.get("frames"),list) or len(value["frames"])!=min(count,3):
        raise ValueError("请交回全片美术设定和开场、难点、结果三张校样的设计。短片按实际镜数提交。")
    art={k:words(value.get(k),180,name) for k,name in (("motif","主视觉物件"),("light","材质与光色"),("host","主持人调度"))}
    frames=[]
    for item in value["frames"]:
        if not isinstance(item,dict) or type(item.get("shot")) is not int or not 1<=item["shot"]<=count or item.get("framing") not in ("stage","hero","cutaway","fork"):
            raise ValueError("校样须指向有效镜头和已支持的构图。")
        frames.append({**{k:item[k] for k in ("shot","framing")},**{k:words(item.get(k),150,n) for k,n in (("focus","视觉焦点"),("before","动作起点"),("after","可见结果"))}})
    ids=[f["shot"] for f in frames]
    if ids[0]!=1 or ids!=sorted(set(ids)):
        raise ValueError("校样须从第一镜开始，各镜按出现顺序选择。")
    return {**art,"frames":frames}


def outline_for(draft, value, require_art=False):
    if not isinstance(value,dict) or not isinstance(value.get("scenes"),list):
        raise ValueError("全片拆解缺少 scenes 镜头表。")
    count = len(units(draft))
    result = []
    expected = 1
    for i,scene in enumerate(value["scenes"],1):
        if not isinstance(scene,dict):
            raise ValueError(f"第 {i} 镜格式无效。")
        first,last = scene.get("first"),scene.get("last")
        if type(first) is not int or type(last) is not int or first != expected or not first <= last <= count:
            raise ValueError(f"第 {i} 镜应从第 {expected} 段原话开始，且不能越过第 {count} 段。")
        result.append({"first":first,"last":last,"purpose":words(scene.get("purpose"),180,"镜头目的"),
                       "visual":words(scene.get("visual"),280,"画面设计")})
        expected = last+1
    if expected != count+1 or not result:
        raise ValueError(f"全片拆解须覆盖全部 {count} 段原话。")
    plan={"theme":words(value.get("theme"),200,"全片主题"),"scenes":result}
    if require_art or value.get("art"):
        plan["art"]=art_brief(value.get("art"),len(result))
    return plan


def directions_for(changes, start, total):
    if not isinstance(changes,list) or not 1 <= len(changes) <= min(BATCH,total-start):
        raise ValueError(f"请从镜头索引 {start} 起交回一批逐镜指令，每批最多 {BATCH} 镜。")
    directions=[]
    for i,change in enumerate(changes,start):
        try:
            if not isinstance(change,dict) or type(change.get("index")) is not int or change["index"]!=i:
                raise ValueError("镜头索引不连续")
            action=words(change.get("action"),220,"画面动作")
            if action in motion.PRESETS or change.get("side") not in ("left","right","off") or change.get("motion") not in ("enter","focus","compare","recap"):
                raise ValueError("需要具体的动作、主持人位置与动效")
            plan=motion.validate(change.get("direction"))
            if not plan.get("title") or not plan.get("scene"):
                raise ValueError("请给出本镜短标题与场景名")
            directions.append({"index":i,"action":action,"side":change["side"],"motion":change["motion"],"direction":plan})
        except ValueError as exc:
            raise ValueError(f"第 {i+1} 镜未通过校验：{exc}") from exc
    return directions


def normalize_actions(changes, scenes):
    """The model's saved visual description can supply a missing action caption."""
    if not isinstance(changes,list):
        return changes
    result=[]
    for change in changes:
        if not isinstance(change,dict) or type(change.get("index")) is not int or not 0<=change["index"]<len(scenes):
            result.append(change)
            continue
        action=change.get("action")
        if not isinstance(action,str) or not action.strip() or action.strip() in motion.PRESETS:
            action=scenes[change["index"]]["visual"]
        result.append({**change,"action":action.strip()[:220]})
    return result


def repair_current_batch(job, changes):
    """Keep valid authored shots; only repair a malformed shot that actually arrived."""
    start=job["completedShots"]
    scenes=job["outline"]["scenes"]
    total=len(scenes)
    if not isinstance(changes,list) or not 0<len(changes)<=min(BATCH,total-start):
        raise ValueError(f"需要索引 {start} 起的实际模型镜头。")
    framings={f["shot"]:f["framing"] for f in job["outline"].get("art",{}).get("frames",[])}
    result=[]
    for i,item in enumerate(normalize_actions(changes,scenes),start):
        if not isinstance(item,dict) or type(item.get("index")) is not int or item["index"]!=i:
            raise ValueError(f"请重新交回索引 {i} 的镜头。")
        required=framings.get(i+1)
        shot=directions_for([item],i,total)[0]
        if required and shot["direction"].get("framing","stage")!=required:
            shot["direction"]=motion.validate({**shot["direction"],"framing":required})
        plan=shot["direction"]
        if i==0 and required and all(next((b["op"] for b in plan["beats"] if b["target"]==j),"")=="reveal" for j in range(len(plan["objects"]))):
            first=next(b for b in plan["beats"] if b["target"]==0)
            first["op"]="focus"
        result.append(shot)
    return result


def assemble(draft, outline, directions):
    cues = units(draft)
    shots = []
    for scene, design in zip(outline["scenes"],directions,strict=True):
        group = cues[scene["first"]-1:scene["last"]]
        shot={**{k:v for k,v in design.items() if k!="index"},"directionSource":"agent",
                      "start":group[0]["start"],"end":group[-1]["end"],"text":"".join(c["text"] for c in group),
                      "purpose":scene["purpose"],"visual":scene["visual"],"sourceCues":group}
        shot["captions"]=captions(shot)
        shots.append(shot)
    return shots


def captions(shot):
    """Reflow the full sentence across ASR chunks. Use original cue starts and honour pauses."""
    chunks=shot["sourceCues"]
    text=shot["text"]
    starts=[0]
    pos=0
    punctuation="，。！？、；：,;!?\n"
    while pos<len(text):
        cut=min(len(text),pos+22)
        natural=next((i+1 for i in range(pos,cut) if text[i] in punctuation),None)
        if natural is not None:
            cut=natural
        elif cut<len(text):
            # A Latin name that fits on one line should move as a unit.
            word=re.search(r"[A-Za-z0-9._-]+$",text[pos:cut])
            if word and word.start()>0 and re.match(r"[A-Za-z0-9._-]",text[cut]):
                cut=pos+word.start()
        starts.append(cut)
        pos=cut
    duration=shot["end"]-shot["start"]
    cursor=0
    spans=[]
    for cue in chunks:
        spans.append((cursor,cursor+len(cue["text"]),cue))
        cursor+=len(cue["text"])
    timeline=[]
    for left,right in zip(starts,starts[1:]):
        begin,end,cue=next(s for s in spans if s[0]<=left<s[1])
        clock=cue["start"]+(left-begin)/(end-begin)*(cue["end"]-cue["start"])
        timeline.append({"at":(clock-shot["start"])/duration,"text":text[left:right]})
    for before,after in zip(chunks,chunks[1:]):
        if after["start"]-before["end"]>=.20:
            end=(before["end"]-shot["start"])/duration
            restart=(after["start"]-shot["start"])/duration
            following=next((c for c in reversed(timeline) if c["at"]<=restart),None)
            timeline.append({"at":end,"text":""})
            if following: timeline.append({"at":restart,"text":following["text"]})
            timeline.sort(key=lambda c:c["at"])
    return timeline
