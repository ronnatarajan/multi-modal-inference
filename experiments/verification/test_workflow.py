import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from workflow import export, judgments, read, run


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.models = Mock()
        self.items = [
            {"video": "one.mp4", "qid": str(i), "fact": "PRIVATE-CUE",
             "inference_A": "PRIVATE-A", "inference_B": "PRIVATE-B", "answer": "B"}
            for i in range(2)
        ]
        self.models.describe.return_value = "- Left hand\n- Sings\n- Blue shirt\n- Whispers"
        self.models.decompose.side_effect = lambda value: value
        self.models.classify.side_effect = lambda claims: json.dumps({
            claim["claim_id"]: "audio" if claim["text"] in {"Sings", "Whispers"} else "visual"
            for claim in claims
        })
        self.models.verify.side_effect = self.verify
        self.models.revise.side_effect = lambda _, claims, verdicts, edits: json.dumps({
            "description": "\n".join("- " + edit["text"] for edit in edits if edit["text"]),
            "edits": edits,
        })
        self.models.decide.side_effect = lambda _, items: [
            {"qid": item["qid"], "pred": "A", "correct": False} for item in items
        ]

    def verify(self, video, claims):
        actions = {"Left hand": "needs_update", "Sings": "delete", "Whispers": "unclear"}
        return json.dumps({"judgments": [
            {"claim_id": claim["claim_id"], "action": actions.get(claim["text"], "supported"),
             "evidence": "Observed in the relevant modality",
             "correction": "Right hand" if claim["text"] == "Left hand" else None}
            for claim in claims
        ]})

    def test_baseline(self):
        run(self.path, self.items, {0}, self.models)
        self.assertEqual([call[0] for call in self.models.mock_calls],
                         ["describe", "decompose", "decide"])
        self.models.decide.assert_called_once_with(self.models.describe.return_value, self.items)

    def test_trajectory_resume_and_export(self):
        run(self.path, self.items, {0, 3}, self.models)
        self.assertEqual([call[0] for call in self.models.mock_calls[:8]],
                         ["describe", "decompose", "decide", "classify", "verify",
                          "revise", "decompose", "classify"])
        target = self.path / "video-00000/k3-snapshot.json"
        before = target.read_bytes()
        run(self.path, self.items, {0, 3, 5}, self.models)
        self.assertEqual(before, target.read_bytes())
        self.assertEqual(self.models.describe.call_count, 1)
        self.assertEqual(self.models.verify.call_count, 5)
        self.assertEqual(self.models.decompose.call_count, 2)
        self.assertEqual(self.models.revise.call_count, 1)
        self.assertEqual(self.models.decide.call_count, 3)
        for call in self.models.mock_calls:
            if call[0] != "decide":
                self.assertNotIn("PRIVATE-", repr(call))
        next_claims = self.models.verify.call_args_list[1].args[1]
        self.assertEqual([claim["text"] for claim in next_claims], ["Right hand", "Blue shirt"])
        snapshot = read(self.path / "video-00000/k5-snapshot.json")
        self.assertEqual(snapshot["final_claims"], "- Right hand\n- Blue shirt")
        self.assertEqual(len(snapshot["predictions"]), 2)
        self.assertEqual(self.models.decide.call_args.args[0], snapshot["final_claims"])
        destination = export(self.path)
        blinded, mapping = read(destination / "blinded.json"), read(destination / "private-mapping.json")
        self.assertEqual({row["output_id"] for row in blinded}, set(mapping))
        self.assertEqual({entry["k"] for entry in mapping.values()}, {0, 3, 5})
        self.assertTrue(all(set(row) == {"output_id", "claims"} for row in blinded))

    def test_malformed_is_checkpointed_and_resume_recovers(self):
        self.models.verify.side_effect = ["bad JSON", '{"judgments":[]}']
        with self.assertRaisesRegex(RuntimeError, "verify failed after 2 attempts"):
            run(self.path, self.items, {1}, self.models)
        directory = self.path / "video-00000/round-1"
        self.assertEqual(len(read(directory / "verify.errors.json")), 2)
        self.assertFalse((directory / "verify.json").exists())
        self.models.verify.side_effect = self.verify
        run(self.path, self.items, {1}, self.models)
        self.assertEqual(self.models.describe.call_count, 1)
        self.assertEqual(self.models.classify.call_count, 1)
        self.assertEqual(self.models.verify.call_count, 3)

    def test_saved_baseline_seeds_round_one(self):
        seed = {"one.mp4": {"description": "- Blue shirt", "assertions": "- Blue shirt"}}
        run(self.path, self.items, {3, 5}, self.models, baseline=seed)
        self.models.describe.assert_not_called()
        self.models.decompose.assert_not_called()
        self.assertEqual(self.models.verify.call_count, 5)
        self.assertEqual(self.models.verify.call_args_list[0].args[1][0]["text"], "Blue shirt")
        self.assertEqual(self.models.decide.call_count, 2)
        self.assertFalse((self.path / "video-00000/k0-snapshot.json").exists())

    def test_retry_only_conflicting_cached_judgment(self):
        from workflow import save, verify_with_repair

        claims = [{"claim_id": "A"}, {"claim_id": "B"}]
        valid = {"claim_id": "A", "action": "supported", "evidence": "Visible"}
        bad = dict(valid, claim_id="B", correction="Hand touches chin")
        fixed = dict(bad, action="needs_update")
        save(self.path / "verify.errors.json", [{"raw": json.dumps([valid, bad])}])
        self.models.verify.side_effect = None
        self.models.verify.return_value = json.dumps([fixed])
        repaired = verify_with_repair(self.models, "one.mp4", claims, self.path)
        self.assertEqual(judgments(repaired, claims), [valid, fixed])
        self.models.verify.assert_called_once_with("one.mp4", [claims[1]], feedback=[bad])
        self.assertEqual(read(self.path / "verify-repair-audit.json")[0]["retried_ids"], ["B"])

    def test_invalid_verdicts(self):
        claims = [{"claim_id": "A"}, {"claim_id": "B"}]
        row = {"claim_id": "A", "action": "supported", "evidence": "visible"}
        other = dict(row, claim_id="B")
        self.assertEqual(judgments(json.dumps([row, other]), claims), [row, other])
        cases = [[row], [row, row], [row, dict(other, claim_id="C")],
                 [row, dict(other, action="yes")], [row, dict(other, action="needs_update")],
                 [row, dict(other, action="needs_update", correction="fixed", evidence="")]]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                judgments(json.dumps({"judgments": case}), claims)


if __name__ == "__main__":
    unittest.main()
