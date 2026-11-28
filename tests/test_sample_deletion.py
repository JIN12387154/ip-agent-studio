from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import films
import sample_deletion
import server
import studio


class SampleDeletionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        paths = patch.multiple(studio, DATA=root, MEDIA=root/"media", INBOX=root/"inbox")
        paths.start()
        self.addCleanup(paths.stop)
        films_root = patch.object(films, "ROOT", root/"films")
        films_root.start()
        self.addCleanup(films_root.stop)
        studio.initialize()
        self.key = studio.uid()
        self.folder = films.ROOT/self.key
        self.folder.mkdir(parents=True)
        (self.folder/"sample.mp4").write_bytes(b"proof")
        self.film = {"id":self.key, "draft":"source-draft", "rev":2,
                     "state":"sample_ready", "sampleHash":"hash", "sampleUrl":"/sample", "sampleSeconds":10}
        self.put("draft", {"id":"source-draft", "rev":2})
        self.put("film", self.film)

    def put(self, kind, item):
        with studio.database() as db:
            studio.put(db, kind, item)

    def read(self, kind, key):
        with studio.database() as db:
            return studio.read(db, kind, key)

    def delete(self, mode="sample", confirmed=True):
        return sample_deletion.delete_sample({"id":self.key,"confirmed":confirmed,"mode":mode})

    def test_deleted_last_version_does_not_reappear_as_a_draft(self):
        draft = {"id":"source-draft", "title":"同名项目", "rev":2, "ip":"xiaojing",
                 "template":"paper", "aspect":"16:9", "series":"", "updated":1, "by":"本机", "shots":[]}
        self.put("draft", draft)
        self.put("draft", {**draft, "id":"independent"})
        self.put("film", self.film)
        self.delete()
        state = server.get_state()
        self.assertEqual([d["id"] for d in state["drafts"]], ["independent"])
        self.assertEqual(state["films"], [])
        self.assertEqual(self.read("draft", draft["id"]), draft)

        # A sibling version still belongs in the library, even when only its full video remains.
        sibling = {**self.film, "id":studio.uid(), "sampleDeleted":True, "state":"complete", "fullUrl":"/full"}
        self.put("film", sibling)
        state = server.get_state()
        self.assertEqual([f["id"] for f in state["films"]], [sibling["id"]])
        self.assertEqual({d["id"] for d in state["drafts"]}, {"source-draft","independent"})

    def test_only_target_proof_removed_and_retries_idempotent(self):
        with self.assertRaises(ValueError):
            self.delete(confirmed=False)
        self.put("film", {**self.film, "state":"complete", "fullUrl":"/full"})
        (self.folder/"sample.pending.mp4").write_bytes(b"temporary")
        (self.folder/"full.mp4").write_bytes(b"finished")
        original = studio.MEDIA/"source.mp4"
        original.write_bytes(b"original")
        with ThreadPoolExecutor(2) as pool:
            self.assertTrue(all(result["deleted"] for result in pool.map(lambda _: self.delete(), range(2))))
        self.assertFalse((self.folder/"sample.mp4").exists())
        self.assertFalse((self.folder/"sample.pending.mp4").exists())
        self.assertEqual((self.folder/"full.mp4").read_bytes(), b"finished")
        self.assertEqual(original.read_bytes(), b"original")
        film = self.read("film", self.key)
        self.assertNotIn("sampleUrl", film)
        self.assertEqual(film["state"], "complete")
        self.assertEqual(self.read("draft", film["draft"])["rev"], 2)
        self.assertIsNone(sample_deletion.disposition(film))

    def test_full_render_wins_and_active_sample_requires_explicit_stop(self):
        for state in ("sample_running", "full_running"):
            self.put("film", {**self.film, "state":state})
            with self.assertRaises(ValueError):
                self.delete()
            self.assertTrue((self.folder/"sample.mp4").exists())
            self.assertNotIn("sampleDeleted", self.read("film", self.key))
        self.put("film", {**self.film,"state":"full_running"})
        with self.assertRaises(ValueError):
            self.delete("stop")

    def test_deleted_local_worker_cannot_publish_late_result(self):
        entered=threading.Event()
        finish=threading.Event()
        self.put("film",{**self.film,"state":"sample_running","snapshot":{"source":"text"}})
        def encode(key,spec,folder,full):
            entered.set()
            if not finish.wait(5):
                raise RuntimeError("test timeout")
            (folder/"sample.mp4").write_bytes(b"late write")
            return {"sampleUrl":"/late","sampleHash":"late"}
        with patch.object(films,"materials",return_value={}), patch.object(films,"encode",side_effect=encode), ThreadPoolExecutor(1) as pool:
            worker=pool.submit(films.produce,self.key,False,None)
            self.assertTrue(entered.wait(5))
            try:
                self.assertEqual(sample_deletion.disposition(self.read("film",self.key)),"stop")
                self.delete("stop")
                self.assertTrue(self.read("film",self.key)["sampleDeleted"])
            finally:
                finish.set()
            worker.result(timeout=5)
        done=self.read("film",self.key)
        self.assertEqual(done["phase"],"小样已删除")
        self.assertNotIn("sampleUrl",done)
        self.assertFalse((self.folder/"sample.mp4").exists())
        with self.assertRaises(studio.DeletedSample):
            films.retry({"id":self.key,"request":studio.uid()},None)

    def test_shared_asr_finishes_without_submitting_deleted_task_or_changing_source(self):
        entered=threading.Event()
        finish=threading.Event()
        original=studio.MEDIA/"original.wav"
        original.write_bytes(b"source")
        draft_ids_before={r[0] for r in self.db_drafts()}
        data={"source":"audio","media":"original"}
        self.put("film",{**self.film,"state":"sample_running","input":data})
        def asr(media):
            entered.set()
            self.assertTrue(finish.wait(5))
            self.assertEqual(original.read_bytes(),b"source")
        with ThreadPoolExecutor(1) as pool:
            worker=pool.submit(films.produce,self.key,False,asr)
            self.assertTrue(entered.wait(5))
            try:
                self.delete("stop")
            finally:
                finish.set()
            worker.result(timeout=5)
        with self.assertRaises(studio.DeletedSample):
            studio.queue("draft","source-draft","codex",film_id=self.key)
        self.assertEqual({r[0] for r in self.db_drafts()},draft_ids_before)
        self.assertEqual(self.read("film",self.key)["phase"],"小样已删除")

    @staticmethod
    def db_drafts():
        with studio.database() as db:
            return db.execute("SELECT id FROM records WHERE kind='draft'").fetchall()

    def test_locked_file_is_hidden_immediately_and_removed_after_release(self):
        self.put("film",{**self.film,"state":"sample_running"})
        with patch.object(Path,"unlink",side_effect=PermissionError("busy")):
            self.delete("stop")
        self.assertTrue(self.read("film",self.key)["sampleDeleted"])
        self.assertTrue((self.folder/"sample.mp4").exists())
        with patch.object(films,"_next_cleanup",0.0):
            films.retry_sample_cleanup()
        self.assertFalse((self.folder/"sample.mp4").exists())

    def test_waiting_assignment_cancelled_in_same_transaction(self):
        key = studio.uid()
        job = {"id":key, "status":"待核对", "filmId":self.key}
        self.put("job", job)
        self.put("film", {**self.film, "state":"sample_running", "assignment":key, "planPending":True})
        with self.assertRaises(ValueError):
            self.delete("sample")
        self.delete("cancel")
        self.assertEqual(self.read("job", key)["status"], "已取消")
        self.assertFalse(self.read("film", self.key)["planPending"])
