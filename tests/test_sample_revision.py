"""Feedback on a proof must reach the director and leave the reviewed version intact."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import director
import films
import server
import studio


class SampleRevisionTests(unittest.TestCase):
    old_visual = "上一版的紫色信封"
    feedback = "把紫色信封换成蓝色纸船，开场时从左侧滑入。"
    route = {"target": "codex", "model": "", "mode": "direct"}

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(studio, DATA=root, MEDIA=root/"media", INBOX=root/"inbox"))
        self.enterContext(patch.multiple(films, ROOT=root/"films", _waiting=set()))
        self.submit = self.enterContext(patch.object(films.POOL, "submit"))
        self.launch = self.enterContext(patch.object(server, "launch_planner"))
        self.enterContext(patch.object(server.con, "cli_executable", return_value="test-codex"))
        studio.initialize()
        self.draft = studio.create_draft({"title":"小样测试", "ip":"xiaojing", "template":"paper",
                                          "source":"text", "text":"准时交付。"})
        self.draft["shots"][0]["action"] = self.old_visual
        self.draft["shots"][0]["direction"]["title"] = self.old_visual
        self.draft["shots"][0]["direction"]["scene"] = "邮局"
        self.draft["shots"][0]["direction"]["beats"][0]["op"] = "slide-right"
        self.draft["shots"][0]["directionSource"] = "agent"
        key = studio.uid()
        self.path = films.ROOT/key/"sample.mp4"
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"original proof")
        t = time.time()
        self.original = {"id":key, "draft":self.draft["id"], "snapshot":self.draft,
                         "request":studio.uid(), "rev":self.draft["rev"], "title":self.draft["title"],
                         "aspect":"9:16", "created":t, "updated":t, "state":"sample_ready",
                         "phase":"小样已生成，等待确认", "sampleHash":films.digest(self.path),
                         "sampleUrl":f"/films/{key}/sample.mp4", "sampleMode":"highlights",
                         "planner":self.route, "sampleSegments":[{"shot":1,"startFrame":0,"endFrame":20}]}
        with studio.database() as db:
            studio.put(db, "draft", self.draft)
            studio.put(db, "film", self.original)
        self.data = {"id":key, "rev":self.original["rev"], "sampleHash":self.original["sampleHash"],
                     "confirmed":True, "prompt":self.feedback, "request":studio.uid()}

    def read(self, kind, key):
        with studio.database() as db:
            return studio.read(db, kind, key)

    def assert_original_intact(self):
        self.assertEqual(self.path.read_bytes(), b"original proof")
        self.assertEqual(self.read("film", self.original["id"]), self.original)
        self.assertEqual(self.read("draft", self.draft["id"]), self.draft)

    def pending_revision(self):
        child = server.revise_film(self.data)
        self.assertNotEqual(child["id"], self.original["id"])
        self.assertNotEqual(child["draft"], self.draft["id"])
        task, *args = self.submit.call_args.args
        task(*args)
        self.launch.assert_called_once()
        return child, self.launch.call_args.args[0]

    @staticmethod
    def outline():
        return {"theme":"蓝色纸船", "scenes":[{"first":1, "last":1, "purpose":"交付", "visual":"蓝船入场"}],
                   "art":{"motif":"蓝船", "light":"暖光", "host":"左侧", "frames":[
                       {"shot":1, "framing":"stage", "focus":"船", "before":"左侧", "after":"抵达"}]}}

    def test_feedback_reaches_outline_and_directions_then_only_a_sample_is_scheduled(self):
        child, job = self.pending_revision()
        direction = {"index":0, "side":"left", "action":"蓝船滑入码头", "motion":"focus",
                     "direction":{"title":"蓝船抵达", "scene":"码头", "layout":"sequence",
                                  "objects":[{"kind":"ticket","label":"蓝船"}],
                                  "beats":[{"target":0, "op":"slide-right", "at":.1, "until":.8}]}}
        prompts = []
        replies = iter([self.outline(), {"shots":[direction]}])
        def codex_reply(job, command, folder, payload):
            prompts.append(payload.decode("utf-8"))
            output = Path(command[command.index("--output-last-message")+1])
            output.write_text(json.dumps(next(replies), ensure_ascii=False), encoding="utf-8")
            return 0, None

        with patch.object(server, "follow_agent", side_effect=codex_reply):
            server.direct_request(job, "", "")
        self.assertEqual(self.read("job", job["id"])["status"], "已交回")
        self.assertEqual(len(prompts), 2)
        for prompt in prompts:
            self.assertIn(self.feedback, prompt)
        self.assertIn(self.old_visual, prompts[0])
        revised = self.read("draft", child["draft"])
        self.assertEqual(revised["shots"][0]["action"], direction["action"])
        self.assertEqual(director.units(revised), director.units(self.draft))
        self.submit.reset_mock()
        films.advance_agents()
        self.submit.assert_called_once_with(films.produce, child["id"], False, None)
        with self.assertRaises(ValueError):
            films.approve({**self.data, "id":child["id"]})
        self.assert_original_intact()

        # Mark only the new proof ready, as the encoder would do after validating its MP4.
        next_path = films.ROOT/child["id"]/"sample.mp4"
        next_path.write_bytes(b"revised proof")
        ready = films.set_job(child["id"], state="sample_ready", phase="小样已生成，等待确认",
                              sampleUrl=f"/films/{child['id']}/sample.mp4", sampleHash=films.digest(next_path))
        for confirmation, sample_hash in ((False, ready["sampleHash"]), (True, self.data["sampleHash"])):
            with self.assertRaises(ValueError):
                films.approve({"id":ready["id"], "rev":ready["rev"], "confirmed":confirmation,
                               "sampleHash":sample_hash})
        again = server.revise_film({"id":ready["id"], "rev":ready["rev"], "sampleHash":ready["sampleHash"],
                                    "confirmed":True, "prompt":"再把船缩小一点。", "request":studio.uid()})
        self.assertEqual(again["revision"]["parentId"], ready["id"])
        self.assertEqual(self.read("film", ready["id"])["state"], "sample_ready")
        self.assertEqual(next_path.read_bytes(), b"revised proof")
        self.assert_original_intact()

    def test_model_failure_preserves_old_proof_without_falling_back_to_old_render(self):
        child, job = self.pending_revision()
        self.submit.reset_mock()
        with patch.object(server, "follow_agent", side_effect=RuntimeError("测试模型暂不可用")):
            server.direct_request(job, "", "")
        films.advance_agents()
        self.assertEqual(films.status(child["id"])["state"], "needs_attention")
        self.assertIn("测试模型暂不可用", films.status(child["id"])["progress"]["detail"])
        self.submit.assert_not_called()
        self.assert_original_intact()

    def test_unchanged_visuals_are_not_reissued_as_a_new_proof(self):
        child, job = self.pending_revision()
        self.submit.reset_mock()
        old_shot = self.draft["shots"][0]
        same = {key:old_shot[key] for key in ("side", "motion", "direction")}
        same.update(index=0, action="口头宣称已经改好")
        def old_visual_reply(task, key, bot):
            return {"shots":[same]} if task.get("outline") else self.outline()

        with patch.object(server, "model_reply", side_effect=old_visual_reply):
            server.direct_request(job, "", "")
        films.advance_agents()
        self.assertEqual(films.status(child["id"])["state"], "needs_attention")
        self.submit.assert_not_called()
        self.assert_original_intact()

    def test_double_submit_allocates_one_branch_and_other_feedback_gets_another(self):
        with ThreadPoolExecutor(2) as pool:
            same = list(pool.map(server.revise_film, [self.data, self.data]))
        self.assertEqual(same[0]["id"], same[1]["id"])
        self.assertEqual(self.submit.call_count, 1)
        other = server.revise_film({**self.data, "prompt":"结尾慢一些。", "request":studio.uid()})
        self.assertNotEqual(other["id"], same[0]["id"])
        self.assertNotEqual(other["draft"], same[0]["draft"])
        self.assertEqual(self.submit.call_count, 2)
        self.assert_original_intact()

    def test_empty_stale_and_unconfirmed_requests_create_nothing(self):
        for changes in ({"prompt":"  "}, {"confirmed":False}, {"sampleHash":"stale"}, {"rev":87}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                server.revise_film({**self.data, **changes})
        self.submit.assert_not_called()
        with studio.database() as db:
            self.assertEqual(len(studio.rows(db, "film")), 1)
            self.assertEqual(len(studio.rows(db, "draft")), 1)
        self.assert_original_intact()

    def test_historical_proof_uses_its_own_snapshot_and_legacy_proof_can_choose_a_planner(self):
        updated = {**self.draft, "rev":self.draft["rev"]+1, "title":"较晚的独立编辑"}
        with studio.database() as db:
            studio.put(db, "draft", updated)
        first = server.revise_film(self.data)
        self.assertEqual(self.read("draft", first["draft"])["title"], self.draft["title"])

        legacy = {key:value for key,value in self.original.items() if key not in ("snapshot", "planner")}
        with studio.database() as db:
            studio.put(db, "film", legacy)
            studio.put(db, "draft", self.draft)
        self.submit.reset_mock()
        fresh = {**self.data, "request":studio.uid()}
        with self.assertRaises(ValueError):
            server.revise_film(fresh)
        self.submit.assert_not_called()
        child = server.revise_film({**fresh, "planner":self.route})
        self.assertEqual(child["planner"], self.route)
        self.assertEqual(child["revision"]["parentId"], legacy["id"])
