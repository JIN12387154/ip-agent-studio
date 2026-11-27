import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import director
import films
import production_events as events
import studio


class DirectorTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder=Path(temp.name)
        paths=patch.multiple(studio, DATA=folder, MEDIA=folder/"media", INBOX=folder/"inbox")
        paths.start()
        self.addCleanup(paths.stop)
        studio.initialize()
        self.draft=studio.create_draft({"title":"收单","ip":"xiaojing","source":"text","text":"开工。收件。检查。退回。补件。通过。交付。","template":"paper"})
        self.job=studio.queue("draft",self.draft["id"],"codex",directed=True)
        self.key=self.job["id"]
        self.scenes=[{"first":i,"last":i,"purpose":"说明工单当前状态","visual":"任务票送回执行端"} for i in range(1,8)]

    @staticmethod
    def batch(i):
        return {"index":i,"side":"left","action":"任务单传给执行台","motion":"focus",
                "direction":{"title":"送回工单","scene":"接单台","layout":"sequence",
                             "objects":[{"kind":"ticket","label":"工单"},{"kind":"terminal","label":"执行台"}],
                             "beats":[{"target":0,"op":"slide-right","at":.1,"until":.5}],
                             "links":[{"from":0,"to":1,"label":"派单","at":.1,"until":.7}]}}

    def test_full_coverage_checkpoint_duplicate_and_atomic_final(self):
        self.assertEqual(studio.brief(self.job)["style"]["name"],"立体纸艺剧场")
        self.assertEqual(len(studio.brief(self.job)["cues"]),7)
        with self.assertRaises(ValueError):
            studio.deliver_shots(self.key,"codex",[self.batch(0)])
        with self.assertRaises(ValueError):
            studio.deliver_outline(self.key,"codex",{"theme":"工单流程","scenes":self.scenes[1:]})
        studio.deliver_outline(self.key,"codex",{"theme":"工单流程","scenes":self.scenes})
        first=[self.batch(i) for i in range(5)]
        self.assertEqual(studio.deliver_shots(self.key,"codex",first)["completedShots"],5)
        self.assertEqual(studio.deliver_shots(self.key,"codex",first)["completedShots"],5)
        with self.assertRaises(ValueError):
            studio.deliver_shots(self.key,"codex",[self.batch(6)])
        bad=self.batch(6);bad["direction"]["links"][0]["from"]=8
        with self.assertRaises(ValueError):
            studio.deliver_shots(self.key,"codex",[self.batch(5),bad])
        with studio.database() as db:
            saved=studio.read(db,"job",self.key)
            self.assertEqual(saved["completedShots"],5)
            self.assertEqual([s["index"] for s in director.brief(saved)["shots"]],[5,6])
            self.assertEqual(studio.read(db,"draft",self.draft["id"])["rev"],1)
        self.assertEqual(studio.deliver_shots(self.key,"codex",[self.batch(5),self.batch(6)])["status"],"已交回")
        with studio.database() as db:
            done=studio.read(db,"draft",self.draft["id"])
            self.assertEqual(done["rev"],2)
            self.assertEqual(director.units(done),director.units(self.draft))
            self.assertTrue(all(s["directionSource"]=="agent" for s in done["shots"]))

    def test_reflow_crosses_asr_boundary_and_honours_gap(self):
        shot={"start":0,"end":4,"text":"Codex 当项目经理。继续。","sourceCues":[
            {"start":0,"end":1,"text":"Codex 当项"},{"start":1,"end":2,"text":"目经理。"},{"start":3,"end":4,"text":"继续。"}]}
        caps=director.captions(shot)
        self.assertEqual(caps[0],{"at":0,"text":"Codex 当项目经理。"})
        self.assertEqual(next(c for c in caps if c["at"]==.5)["text"],"")
        self.assertEqual(caps[-1],{"at":.75,"text":"继续。"})

    def test_look_frames_must_be_real_and_match_directed_composition(self):
        art={"motif":"一张工单","light":"左上暖光","host":"左侧让位","frames":[
            {"shot":i,"framing":f,"focus":"工单","before":"工单就位","after":"收到回执"}
            for i,f in ((1,"hero"),(3,"cutaway"),(6,"fork"))]}
        with self.assertRaises(ValueError):
            director.art_brief({**art,"frames":art["frames"][::-1]},7)
        with studio.database() as db:
            j=studio.read(db,"job",self.key);j["artReview"]=True;studio.put(db,"job",j)
        outline={"theme":"让工单抵达","scenes":self.scenes}
        with self.assertRaises(ValueError):
            studio.deliver_outline(self.key,"codex",outline)
        studio.deliver_outline(self.key,"codex",{**outline,"art":art})
        shot=self.batch(0)
        with self.assertRaisesRegex(ValueError,"hero"):
            studio.deliver_shots(self.key,"codex",[shot])
        shot["direction"]["framing"]="hero"
        self.assertEqual(studio.deliver_shots(self.key,"codex",[shot])["completedShots"],1)

    def test_attention_uses_saved_times_and_worker_events_are_sanitised(self):
        f={"state":"sample_running","created":1,"updated":224,"planPending":True,"phase":"等待"}
        j={"status":"待核对","mode":"direct","started":3,"target":"codex","note":"未收到完整回执"}
        self.assertEqual(films.visible_state(f,j),"needs_attention")
        with patch("films.time.time",return_value=999):
            self.assertEqual(films.progress(f,j)["lastAt"],224)
            j["status"]="提交中"
            self.assertEqual(films.visible_state(f,j),"sample_running")
            self.assertEqual(films.progress(f,j)["lastAt"],3)
        line=b'{"type":"item.completed","item":{"type":"reasoning","text":"sensitive test text"}}'
        notes=[]
        command=[sys.executable,"-c","print("+repr(line.decode())+")"]
        code=events.follow(command,None,lambda raw: notes.append(events.agent_signal("codex",events.object_line(raw))) or True,timeout=5)
        self.assertEqual(code,0)
        self.assertEqual(notes,["Codex 正在分析口播与镜头安排"])
        self.assertEqual(events.render_signal(b'@hf-progress {"code":"capture","done":7,"total":30}'),{"label":"正在逐帧渲染","done":7,"total":30})
        begun=copy.deepcopy(f)
        self.assertEqual(films.visible_state(begun,{"status":"待领取"}),"awaiting_agent")
