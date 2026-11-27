import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch

import films
import sample_cut
import studio


class SampleCutTests(unittest.TestCase):
    def test_director_selection_follows_source_clock_and_whole_utterances(self):
        shots = [{"start":i*10, "end":(i+1)*10, "text":f"第 {i+1} 镜"} for i in range(7)]
        shots[3]["sourceCues"] = [{"start":30,"end":32.2},{"start":32.2,"end":35.9},{"start":36,"end":40}]
        selected = sample_cut.segments(shots, [{"shot":1},{"shot":4},{"shot":6}], 70, 30)
        self.assertEqual([s["shot"] for s in selected], [1,4,6])
        self.assertEqual([(s["startFrame"],s["endFrame"]) for s in selected], [(0,180),(966,1077),(1620,1800)])
        self.assertIn("start_sample=1545600:end_sample=1723200", sample_cut.audio_filter(selected,30))

    def test_short_and_legacy_drafts_have_distinct_in_bounds_excerpts(self):
        shots = [{"start":.001,"end":.95,"text":"开头"},{"start":1.1,"end":1.91,"text":"结果"}]
        selected = sample_cut.segments(shots, [], 2, 30)
        self.assertEqual([(s["shot"],s["startFrame"],s["endFrame"]) for s in selected], [(1,1,29),(2,33,58)])
        self.assertEqual(len(sample_cut.segments(shots[:1], [], 1, 30)), 1)

    def test_legacy_review_enters_queue_once_and_mode_survives_deduplication(self):
        with tempfile.TemporaryDirectory() as temp, patch.multiple(studio,DATA=Path(temp),MEDIA=Path(temp)/"media",INBOX=Path(temp)/"inbox"), patch.object(films.POOL,"submit") as submit:
            studio.initialize()
            draft=studio.create_draft({"title":"关键镜头","ip":"xiaojing","text":"领取。送达。","source":"text","template":"paper"})
            draft["director"]={"art":{"frames":[{"shot":1}]}}
            for shot in draft["shots"]:
                shot["directionSource"]="agent"
            with studio.database() as db:
                studio.put(db,"draft",draft)
            data={"draft":draft["id"],"rev":draft["rev"],"reviewLook":True}
            opening=films.start({**data,"sampleMode":"opening","request":studio.uid()},None)
            proof=films.start({**data,"request":studio.uid()},None)
            self.assertNotEqual(opening["id"],proof["id"])
            self.assertEqual(films.start({**data,"request":studio.uid()},None)["id"],proof["id"])
            self.assertEqual(submit.call_count,2)
            with studio.database() as db:
                old=studio.read(db,"film",proof["id"])
                old.pop("sampleMode")
                old.update(state="look_review",reviewLook=True)
                studio.put(db,"film",old)
                newer={**draft,"rev":draft["rev"]+1,"title":"已编辑版本"}
                studio.put(db,"draft",newer)
            films.recover(pending_only=True)
            films.recover(pending_only=True)
            self.assertEqual(submit.call_count,3)
            with studio.database() as db:
                record=studio.read(db,"film",proof["id"])
                self.assertEqual((record["state"],record["sampleMode"]),("sample_running","highlights"))
                self.assertEqual(record["snapshot"],newer)
                self.assertEqual(studio.read(db,"draft",draft["id"]),newer)
                self.assertIn("按当前已编辑 v2",record["phase"])
                self.assertEqual(studio.read(db,"look-archive",proof["id"])["snapshot"],draft)
                self.assertNotIn("snapshot",films.public(record))
                self.assertNotIn("approved",record)
                raw={**newer,"shots":[{**shot,"directionSource":"preset"} for shot in newer["shots"]],"rev":3}
                studio.put(db,"draft",raw)
                other=studio.read(db,"film",opening["id"])
                other.update(state="look_review")
                studio.put(db,"film",other)
            films.recover(pending_only=True)
            self.assertEqual(submit.call_count,3)
            with studio.database() as db:
                stopped=studio.read(db,"film",opening["id"])
                self.assertEqual(stopped["state"],"sample_failed")
                self.assertTrue(stopped["needsDirection"])
                self.assertEqual(studio.read(db,"draft",draft["id"]),raw)
