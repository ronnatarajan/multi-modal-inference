import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from timeline import checked_verification, initial_timeline, render, repeated_observations, run
from workflow import read


def source(count=3):
    return json.dumps({"moments": [{"observations": [
        {"kind": "body", "text": f"Action {i}."} for i in range(count)
    ]}]})


def verdict(value, groups, status):
    return json.dumps({"judgments": [
        {"claim_id": c["claim_id"], "action": "supported", "evidence": "Visible"}
        for c in value["claims"]
    ], "timing": {"status": status, "groups": groups, "moves": {}}})


class TimelineTest(unittest.TestCase):
    def test_run_converges_and_resumes(self):
        models = Mock()
        models.describe.return_value = source()
        models.verify_timeline.side_effect = lambda _, value: verdict(value, [[1]], "supported")
        models.decide.return_value = [{"qid": "q"}]
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            items = [{"video": "clip.mp4", "qid": "q"}]
            for _ in range(2):
                run(directory, items, {0, 3, 5}, models)
            for k in (3, 5):
                snapshot = read(directory / "video-00000" / f"k{k}-snapshot.json")
                self.assertEqual(snapshot["actual_rounds"], 1)
            models.describe.assert_called_once()
            models.verify_timeline.assert_called_once()
            self.assertEqual(models.decide.call_count, 2)
            models.decompose.assert_not_called()

    def test_timing_only_reorder(self):
        value = initial_timeline(json.dumps({"moments": [
            {"observations": [{"kind": "body", "text": f"Action {i}."}]} for i in range(1, 4)
        ]}))
        result = checked_verification(verdict(value, [[1], [3], [2]], "needs_update"), value)
        self.assertEqual(result["timeline"]["claims"], value["claims"])
        self.assertIn("Moment 2: Action 3.", render(result["timeline"]))
        self.assertFalse(result["converged"])

    def test_identity_moves_are_not_timing_edits(self):
        value = initial_timeline(json.dumps({"moments": [
            {"observations": [{"kind": "body", "text": f"Action {i}."}]} for i in (1, 2)
        ]}))
        raw = json.loads(verdict(value, [[1], [2]], "supported"))
        raw["timing"]["moves"] = {"c1": 1, "c2": 2}
        result = checked_verification(json.dumps(raw), value)
        self.assertTrue(result["converged"])
        self.assertEqual(result["timeline"]["claims"], value["claims"])
        raw["timing"]["moves"]["c1"] = 2
        with self.assertRaisesRegex(ValueError, "Timing action and edit disagree"):
            checked_verification(json.dumps(raw), value)

    def test_cross_moment_repetition_reaches_verification(self):
        value = initial_timeline(json.dumps({"moments": [
            {"observations": [{"kind": "speech", "text": "No touch."}]}
            for _ in range(6)
        ]}))
        groups = repeated_observations(value["claims"])
        self.assertEqual(groups, [[{"claim_id": f"c{i}", "moment": i} for i in range(1, 7)]])
        result = checked_verification(verdict(value, value["groups"], "supported"), value)
        self.assertEqual(result["timeline"]["claims"], value["claims"])

    def test_oversize_and_repetition_rejected(self):
        with self.assertRaisesRegex(ValueError, "24 observations"):
            initial_timeline(source(919))
        repeated = {"kind": "body", "text": "Turns left."}
        with self.assertRaisesRegex(ValueError, "Repeated"):
            initial_timeline(json.dumps({"moments": [{"observations": [repeated, repeated]}]}))
