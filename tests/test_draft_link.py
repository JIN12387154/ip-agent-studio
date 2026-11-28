from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import films
import sample_deletion
import studio


class DraftLinkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        paths = patch.multiple(studio, DATA=root, MEDIA=root / "media", INBOX=root / "inbox")
        paths.start()
        self.addCleanup(paths.stop)
        outputs = patch.object(films, "ROOT", root / "films")
        outputs.start()
        self.addCleanup(outputs.stop)
        studio.initialize()
        self.key = studio.uid()
        self.source = {"title": "示例", "ip": "xiaojing", "template": "paper", "text": "画出纸片。"}
        with studio.database() as db:
            studio.put(db, "film", {"id": self.key, "state": "sample_running"})

    def test_deletion_between_draft_creation_and_worker_update_keeps_link(self):
        draft = studio.create_draft(self.source, film_id=self.key)
        self.assertEqual(studio.create_draft(self.source, film_id=self.key)["id"], draft["id"])
        sample_deletion.delete_sample({"id": self.key, "mode": "stop", "confirmed": True})
        with self.assertRaises(studio.DeletedSample):
            films.set_job(self.key, draft=draft["id"], rev=draft["rev"], snapshot=draft)
        with studio.database() as db:
            film = studio.read(db, "film", self.key)
            self.assertTrue(film["sampleDeleted"])
            self.assertEqual((film["draft"], film["rev"]), (draft["id"], draft["rev"]))
            self.assertEqual(studio.read(db, "draft", film["draft"]), draft)

    def test_link_failure_rolls_back_new_draft(self):
        with studio.database() as db:
            before = studio.rows(db, "draft")
        save = studio.put
        def fail_link(db, kind, row):
            if kind == "film":
                raise RuntimeError("link failed")
            return save(db, kind, row)

        with patch.object(studio, "put", side_effect=fail_link), self.assertRaisesRegex(RuntimeError, "link failed"):
            studio.create_draft(self.source, film_id=self.key)
        with studio.database() as db:
            self.assertEqual(studio.rows(db, "draft"), before)
            self.assertNotIn("draft", studio.read(db, "film", self.key))
