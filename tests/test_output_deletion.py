from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import films
import sample_deletion
import server
import studio


class OutputDeletionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.enterContext(patch.multiple(studio,DATA=root,MEDIA=root/"media",INBOX=root/"inbox"))
        self.enterContext(patch.object(films,"ROOT",root/"films"))
        studio.initialize()
        self.draft=studio.create_draft({"ip":"xiaojing","template":"paper","source":"text","text":"测试内容。","title":"测试成片"})
        self.key=studio.uid()
        self.folder=films.ROOT/self.key
        (self.folder/"render"/"cache").mkdir(parents=True)
        for name in ("full.mp4","sample.mp4","spec.json","voice.wav","render/cache/one.png"):
            (self.folder/name).write_bytes(b"output")
        self.film={"id":self.key,"draft":self.draft["id"],"title":"测试成片","rev":self.draft["rev"],"state":"complete",
                   "phase":"全片已生成","sampleUrl":"/sample", "fullUrl":"/full","updated":1, "request":studio.uid()}
        self.put(self.film)

    def put(self,film):
        with studio.database() as db:
            studio.put(db,"film",film)

    def delete(self):
        return sample_deletion.delete_output({"id":self.key,"confirmed":True})

    def test_delete_completed_version_even_after_sample_deleted(self):
        self.put({**self.film,"sampleDeleted":True,"sampleUrl":None})
        other_id=studio.uid()
        self.put({**self.film,"id":other_id})
        other_file=films.ROOT/other_id/"full.mp4"
        other_file.parent.mkdir()
        other_file.write_bytes(b"sibling")
        original=studio.MEDIA/"source.mp4"
        original.write_bytes(b"source")
        self.assertTrue(films.status(self.key)["canDeleteOutput"])
        with ThreadPoolExecutor(2) as pool:
            self.assertTrue(all(r["deleted"] for r in pool.map(lambda _:self.delete(), range(2))))
        self.assertEqual(set(films.ROOT.iterdir()),{other_file.parent})
        self.assertEqual(other_file.read_bytes(),b"sibling")
        self.assertEqual(original.read_bytes(),b"source")
        self.assertEqual([f["id"] for f in server.get_state()["films"]],[other_id])
        with studio.database() as db:
            self.assertEqual(studio.read(db,"draft",self.draft["id"]),self.draft)
            self.assertTrue(studio.read(db,"film",self.key)["outputDeleted"])
        sample_deletion.delete_output({"id":other_id,"confirmed":True})
        self.assertEqual(server.get_state()["drafts"],[])

    def test_requires_confirmation_and_finished_version(self):
        with self.assertRaises(ValueError):
            sample_deletion.delete_output({"id":self.key})
        with self.assertRaises(ValueError):
            sample_deletion.delete_output({"id":"../media","confirmed":True})
        for state in ("sample_ready","full_running","full_failed"):
            self.put({**self.film,"state":state})
            with self.assertRaises(ValueError):
                self.delete()
            self.assertTrue((self.folder/"full.mp4").exists())

    def test_locked_cleanup_remains_retryable_and_resumes_after_restart(self):
        with patch.object(sample_deletion.shutil,"rmtree",side_effect=PermissionError("file in use")):
            with self.assertRaisesRegex(ValueError,"关闭"):
                self.delete()
        pending=server.get_state()["films"][0]
        self.assertEqual(pending["state"],"output_deleting")
        self.assertTrue(pending["canDeleteOutput"])
        self.assertFalse(films.status(self.key).get("fullUrl"))
        self.assertFalse(self.folder.exists())
        self.assertTrue((films.ROOT/(".deleting-"+self.key)/"full.mp4").is_file())
        films.recover()
        sample_deletion.resume_output_cleanup()
        self.assertEqual(list(films.ROOT.iterdir()),[])
        self.assertEqual(server.get_state()["films"],[])
        self.assertEqual(server.get_state()["drafts"],[])

    def test_wrong_output_root_never_deletes_source_files(self):
        outside=studio.MEDIA/self.key
        outside.mkdir()
        original=outside/"full.mp4"
        original.write_bytes(b"original")
        with patch.object(films,"ROOT",studio.MEDIA):
            with self.assertRaisesRegex(ValueError,"目录无效"):
                self.delete()
        self.assertEqual(original.read_bytes(),b"original")
        self.assertTrue(films.status(self.key)["canDeleteOutput"])
