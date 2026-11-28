from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import films
import server
import studio


class AutomaticPlannerTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        paths=patch.multiple(studio,DATA=root,MEDIA=root/"media",INBOX=root/"inbox")
        paths.start()
        self.addCleanup(paths.stop)
        studio.initialize()
        self.draft=studio.create_draft({"ip":"xiaojing","title":"测试口播","template":"paper","source":"text","text":"三种方法。"})
        clock=time.time()
        self.film={"id":studio.uid(),"draft":self.draft["id"],"rev":self.draft["rev"],"state":"sample_running",
                   "snapshot":self.draft,"created":clock,"updated":clock,"planner":{"target":"codex","mode":"queue","model":""}}
        with studio.database() as db:
            studio.put(db,"film",self.film)

    def queued(self,target="codex",model=""):
        return studio.queue("draft",self.draft["id"],target,"queue",model,self.film["id"],directed=True,share_frames=True,art_review=True)

    def read(self,kind,key):
        with studio.database() as db:
            return studio.read(db,kind,key)

    def test_new_sample_replaces_queue_and_keeps_explicit_model(self):
        with patch.object(server,"production_mode",return_value="direct"), patch.object(server.models,"resolve",return_value="exact") as resolve, patch.object(films,"start") as start:
            server.start_film({"planner":{"target":"codex","mode":"queue","model":"exact","shareFrames":True},"confirmed":True})
        resolve.assert_called_once_with("codex","direct","exact",server.ark["bot"])
        self.assertEqual(start.call_args.args[0]["planner"],{"target":"codex","model":"exact","mode":"direct","shareFrames":True})
        with patch.object(server,"production_mode",return_value="queue"), patch.object(films,"start") as start:
            with self.assertRaisesRegex(ValueError,"自动调用"):
                server.start_film({"planner":{"target":"cursor","mode":"queue"},"confirmed":True})
            start.assert_not_called()

    def test_adoption_is_atomic_and_preserves_default_and_source(self):
        job=self.queued()
        with patch.object(server,"production_mode",return_value="direct"), patch.object(server,"launch_planner") as launch, patch.object(server.models,"resolve") as resolve:
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda _:server.recover_unstarted_samples(),range(2)))
        launch.assert_called_once()
        resolve.assert_not_called()
        latest=self.read("job",job["id"])
        self.assertEqual(latest["model"],"")
        self.assertTrue(latest["shareFrames"])
        self.assertEqual(latest["status"],"提交中")
        self.assertEqual(latest["snapshot"],job["snapshot"])
        self.assertEqual(self.read("film",self.film["id"])["planner"]["mode"],"direct")
        with self.assertRaisesRegex(ValueError,"无法领取"):
            studio.claim_job(job["id"],"codex","mcp")
        with self.assertRaisesRegex(ValueError,"自动执行"):
            studio.deliver_outline(job["id"],"codex",{})
        with self.assertRaisesRegex(ValueError,"自动执行"):
            studio.deliver_shots(job["id"],"codex",[])

    def test_manual_or_claimed_tasks_are_not_launched(self):
        manual=studio.queue("draft",self.draft["id"],"codex","queue",directed=True)
        job=self.queued()
        studio.claim_job(job["id"],"codex","mcp")
        with patch.object(server,"launch_planner") as launch:
            server.recover_unstarted_samples()
        launch.assert_not_called()
        self.assertEqual(self.read("job",manual["id"])["status"],"待领取")
        self.assertEqual(self.read("job",job["id"])["status"],"已领取")

    def test_unsupported_agent_can_be_reselected_on_same_proof(self):
        job=self.queued("cursor","exact")
        with patch.object(server,"production_mode",return_value="queue"), patch.object(server,"launch_planner") as launch:
            server.recover_unstarted_samples()
            launch.assert_not_called()
        view=films.status(self.film["id"])
        self.assertEqual(view["state"],"needs_attention")
        self.assertTrue(view["progress"]["canChoosePlanner"])
        with patch.object(server,"production_mode",return_value="direct"), patch.object(server,"launch_planner") as launch:
            request={"id":view["id"],"rev":view["rev"],"planner":{"target":"codex","mode":"direct"}}
            with self.assertRaisesRegex(ValueError,"确认"):
                server.resume_sample_automation(request)
            result=server.resume_sample_automation({**request,"confirmed":True})
            launch.assert_called_once()
        self.assertEqual(result["id"],view["id"])
        self.assertEqual(result["assignment"],job["id"])
        self.assertEqual(self.read("job",job["id"])["target"],"codex")
        self.assertFalse(self.read("job",job["id"])["shareFrames"])

    def test_superseded_draft_and_cancelled_proof_do_not_run(self):
        job=self.queued()
        with studio.database() as db:
            studio.put(db,"draft",{**self.draft,"rev":self.draft["rev"]+1})
        with patch.object(server,"launch_planner") as launch:
            server.recover_unstarted_samples()
            launch.assert_not_called()
            with studio.database() as db:
                studio.put(db,"draft",self.draft)
            studio.cancel_job({"id":job["id"]})
            server.recover_unstarted_samples()
            launch.assert_not_called()
