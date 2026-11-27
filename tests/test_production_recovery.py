from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import films
import production_events as events
import server
import studio as s


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        paths=patch.multiple(s,DATA=root,MEDIA=root/"media",INBOX=root/"inbox")
        paths.start()
        self.addCleanup(paths.stop)
        s.initialize()
        self.draft=s.create_draft({"title":"派单","ip":"xiaojing","source":"text","text":"开单。领单。交回。","template":"paper"})
        self.outline={"theme":"派单","scenes":[{"first":i,"last":i,"purpose":"传递工单","visual":"工单从纸夹滑到交付台"}
                                                 for i in range(1,len(self.draft["shots"])+1)]}

    def job(self,mode="direct"):
        task=s.queue("draft",self.draft["id"],"codex",mode,directed=True)
        if mode=="direct":
            with s.database() as db:
                task["started"]=time.time()
                s.put(db,"job",task)
        return task

    def changes(self):
        return [{"index":i,"action":"推"*223 if i==1 else "","motion":"focus","side":"left",
                 "direction":{"scene":"工作台","title":"纸夹交付","layout":"focus",
                              "objects":[{"kind":"ticket","label":"工单"}],
                              "beats":[{"target":0,"op":"slide-right","at":.1,"until":.6}]}}
                for i in range(len(self.outline["scenes"]))]

    def test_resume_current_batch_on_confirmed_malformed_response(self):
        job=self.job()
        with patch.object(server,"model_reply",side_effect=[self.outline,{"shots":[]},{"shots":self.changes()}]) as reply:
            server.direct_request(job,"","")
        self.assertEqual(reply.call_count,3)
        self.assertTrue(reply.call_args.args[0]["repairHint"])
        with s.database() as db:
            self.assertEqual(s.read(db,"job",job["id"])["status"],"已交回")
            shots=s.read(db,"draft",self.draft["id"])["shots"]
            self.assertEqual(shots[0]["action"],self.outline["scenes"][0]["visual"])
            self.assertEqual(len(shots[1]["action"]),220)
            self.assertEqual(shots[0]["direction"]["title"],"纸夹交付")

    def test_lost_response_never_auto_resubmits(self):
        job=self.job()
        with patch.object(server,"model_reply",side_effect=TimeoutError()) as reply:
            server.direct_request(job,"","")
        self.assertEqual(reply.call_count,1)
        with s.database() as db:
            self.assertEqual(s.read(db,"job",job["id"])["status"],"待核对")

    def test_stalled_mcp_can_resume_but_unclaimed_tasks_do_not_time_out(self):
        task=self.job(mode="queue")
        server.stop_quiet_assignments()
        with s.database() as db:
            self.assertEqual(s.read(db,"job",task["id"])["status"],"待领取")
        s.claim_job(task["id"],"codex","mcp")
        with patch("server.time.time",return_value=time.time()+events.AGENT_IDLE_SECONDS+10):
            server.stop_quiet_assignments()
        with s.database() as db:
            stopped=s.read(db,"job",task["id"])
            self.assertEqual(stopped["stopReason"],"client_idle")
        task,claimed=s.claim_job(task["id"],"codex","mcp")
        self.assertTrue(claimed)
        self.assertNotIn("stopReason",task)

    def test_watchdog_terminates_a_silent_worker(self):
        with self.assertRaisesRegex(events.QuietWorker,"停止"):
            events.follow([sys.executable,"-c","import time;time.sleep(10)"],None,lambda _:False,
                          timeout=6,idle_timeout=.1)

    def test_legacy_recovery_requires_exact_format_error_and_current_film(self):
        job=self.job()
        job.update(status="待核对",outline=self.outline,completedShots=1,sceneCount=3,
                   note="编导校验未通过。第 2 镜未通过校验：请填写有效的画面动作，最多 220 字。")
        film={"state":"sample_running","planPending":True,"draft":job["key"],"assignment":job["id"]}
        self.assertTrue(server.recoverable_format(job,film))
        for change in ({"note":"未收到完整回执"},{"formatRecovery":True},{"sceneCount":42},{"status":"已取消"}):
            self.assertFalse(server.recoverable_format({**job,**change},film))
        self.assertFalse(server.recoverable_format(job,{**film,"assignment":"other"}))

    def test_progress_uses_real_counts(self):
        film={"state":"sample_running","planPending":True,"created":1,"updated":2}
        task={"status":"提交中","mode":"direct","sceneCount":19,"completedShots":15,"started":2}
        p=films.progress(film,task)
        self.assertEqual([(s["state"]) for s in p["steps"]],["done","done","active","pending","pending"])
        self.assertEqual((p["steps"][2]["done"],p["steps"][2]["total"]),(15,19))
        self.assertEqual(p["stallAfter"],events.AGENT_IDLE_SECONDS)
        task.update(status="待核对")
        self.assertEqual(films.progress(film,task)["steps"][2]["state"],"stopped")
