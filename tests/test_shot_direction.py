import copy
import unittest

import shot_direction as directions
import studio
import voice_activity


class ShotDirectionTests(unittest.TestCase):
    def setUp(self):
        self.plan = copy.deepcopy(directions.GUIDE["example"])
        self.shot = {"text":"先接收。", "action":"工单推进到一半，再送回回执。", "side":"left",
                     "motion":"compare", "start":0., "end":3.}

    def test_checks_per_object_in_parallel_plan(self):
        self.assertEqual(directions.validate(self.plan), self.plan)
        for change in ({"target":2}, {"target":True}, {"at":float("nan")}, {"at":.35},
                       {"until":.25}, {"op":"unknown"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan = copy.deepcopy(self.plan)
                plan["beats"][1].update(change)
                directions.validate(plan)
        for invalid in (False, None, 1.2):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                self.plan["beats"][0]["value"] = invalid
                directions.validate(self.plan)

    def test_actions_from_legacy_drafts(self):
        shots = [directions.ensure({**self.shot, "action":line}) for line in
                 ("将第一张工单翻开，右侧指针停住。", "将信封向左退回，右侧印章落下。")]
        self.assertEqual([[b["op"] for b in shot["direction"]["beats"]] for shot in shots],
                         [["flip","block"], ["return","stamp"]])
        self.assertEqual([o["kind"] for o in shots[1]["direction"]["objects"]], ["envelope","stamp"])
        self.assertEqual(directions.compile_shot({**self.shot,"action":"创造特别的氛围"})[1], "fallback")
        self.assertNotIn("direction", self.shot)

    def test_local_gain_links_two_independent_objects(self):
        plan, source = directions.compile_shot({**self.shot, "action":"主持人提问",
                                                 "text":"电平表冲进红区；把增益推杆拉回来，再对着话筒试一次。"})
        self.assertEqual(source, "content")
        self.assertEqual(directions.validate(plan), plan)
        self.assertEqual([o["kind"] for o in plan["objects"]], ["dial","slider","microphone"])
        dial, fader = ([b for b in plan["beats"] if b["target"] == n] for n in (0,1))
        self.assertEqual([b["value"] for b in dial], [.94,.4])
        self.assertGreater(dial[1]["at"], fader[0]["at"])
        self.assertLess(dial[1]["at"], fader[0]["until"])
        self.assertEqual(dial[1]["until"], fader[0]["until"])

    def test_changing_host_position_keeps_agent_choreography(self):
        base = directions.apply(self.shot, self.plan, "agent")
        edit = {"index":0, "text":base["text"], "action":base["action"], "side":"right", "motion":"focus"}
        updated = studio.edit_shot({"shots":[base]}, edit)
        self.assertEqual(updated["side"], "right")
        self.assertEqual(updated["direction"]["layout"], "focus")
        self.assertEqual(updated["direction"]["beats"], self.plan["beats"])
        self.assertEqual(base["direction"]["layout"], "sequence")

    def test_caption_starts_follow_recorded_pause_without_changing_agent_times(self):
        shot = directions.apply({**self.shot,"text":"先盖章，再送回。","end":2.}, self.plan, "agent")
        voice = {"fps":30,"levels":[220]*21+[0]*13+[210]*26}
        voice_activity.time_phrases(shot, voice)
        self.assertEqual([c["text"] for c in shot["captions"]], ["先盖章，","再送回。"])
        self.assertAlmostEqual(shot["captions"][1]["at"], 34/60)
        self.assertEqual(shot["direction"], self.plan)


if __name__ == "__main__":
    unittest.main()
