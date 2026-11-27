from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import character_jobs
import studio


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        workspace=tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        root=Path(workspace.name)
        paths=patch.multiple(studio,DATA=root,MEDIA=root/"media",INBOX=root/"inbox")
        paths.start()
        self.addCleanup(paths.stop)
        studio.initialize()
        self.job=studio.queue("ip","xiaojing","codex")

    def read(self, kind, key):
        with studio.database() as db:
            return studio.read(db,kind,key)

    def test_atomic_claim_and_cancel_even_for_old_records(self):
        key=self.job["id"]
        with self.assertRaises(ValueError):
            studio.claim_job(key,"google","mcp")
        with ThreadPoolExecutor(max_workers=3) as pool:
            claims=list(pool.map(lambda _:studio.claim_job(key,"codex","cli"),range(3)))
        self.assertEqual(sum(first for _,first in claims),1)
        self.assertEqual(studio.queue("ip","xiaojing","codex")["id"],key)
        with self.assertRaises(ValueError):
            studio.claim_job(key,"codex","mcp")
        studio.cancel_job({"id":key})
        self.assertEqual(studio.cancel_job({"id":key})["status"],"已取消")
        with self.assertRaises(ValueError):
            studio.deliver_character(key,"codex",{})
        with self.assertRaises(ValueError):
            studio.claim_job(key,"codex","cli")
        character_jobs.set_issue(claims[0][0],"late error")
        self.assertEqual(self.read("job",key)["status"],"已取消")
        self.assertNotEqual(studio.queue("ip","xiaojing","codex")["id"],key)

    def test_external_drop_is_atomic_and_keeps_existing_views(self):
        key=self.job["id"]
        job,_=studio.claim_job(key,"codex","mcp")
        files=studio.INBOX/key
        for i,slot in enumerate(("side","threequarter","back")):
            Image.new("RGB",(100,120),(90*i,80,10)).save(files/(slot+".png"))
            character_jobs.scan_inboxes()
            self.assertEqual(self.read("ip","xiaojing")["rev"],1)
        character_jobs.scan_inboxes()
        result=self.read("ip","xiaojing")
        self.assertEqual(result["rev"],2)
        self.assertEqual(result["views"]["front"],"/assets/host.webp")
        self.assertEqual(set(result["views"]),set(studio.SLOTS))
        self.assertEqual(self.read("job",key)["status"],"已交回")
        self.assertEqual(studio.deliver_character(key,"codex",{})["status"],"已交回")
        with self.assertRaises(ValueError):
            studio.cancel_job({"id":key})
        self.assertEqual(studio.brief(job)["requestedViews"].keys(),{"threequarter","side","back"})

    def test_sheet_in_slot_order_and_conflicting_jobs(self):
        other=studio.queue("ip","xiaojing","google")
        job,_=studio.claim_job(self.job["id"],"codex","cli")
        work=studio.INBOX/job["id"]/"test-run"
        work.mkdir()
        sheet=Image.new("RGB",(300,120))
        colors=["red","lime","blue"]
        for i,color in enumerate(colors):
            sheet.paste(color,(100*i,0,100*(i+1),120))
        sheet.save(work/"turnaround.png")
        character_jobs.collect(job,work)
        views=self.read("ip","xiaojing")["views"]
        for i,slot in enumerate(("threequarter","side","back")):
            with Image.open(studio.MEDIA/Path(views[slot]).name) as image:
                self.assertGreater(image.getpixel((50,60))[i],240)
        with self.assertRaises(ValueError):
            studio.claim_job(other["id"],"google","mcp")
        self.assertEqual(studio.cancel_job({"id":other["id"]})["status"],"已取消")

    def test_cancelled_storyboard_releases_waiting_film(self):
        draft=studio.create_draft({"title":"测试","ip":"xiaojing","template":"paper","text":"先看这张图。"})
        with studio.database() as db:
            studio.put(db,"film",{"id":"test-film","draft":draft["id"],"rev":draft["rev"],"state":"sample_running"})
        job=studio.queue("draft",draft["id"],"codex",film_id="test-film")
        studio.cancel_job({"id":job["id"]})
        film=self.read("film","test-film")
        self.assertFalse(film["planPending"])
        self.assertEqual(film["state"],"sample_failed")
        with self.assertRaises(ValueError):
            studio.deliver_shots(job["id"],"codex",[])
