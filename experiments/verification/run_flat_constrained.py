"""Opt-in flat verification pilot with constrained Qwen replies."""
import json
from pathlib import Path

import output_schema
import run_verification


class ConstrainedModels(run_verification.Models):
    def __init__(self, data, prompts):
        super().__init__(data, prompts)
        self.metadata["constrained_sources"] = {
            name: run_verification.digest(Path(__file__).with_name(name))
            for name in ("run_flat_constrained.py", "output_schema.py")
        }

    def verify(self, video, claims, feedback=None):
        self.load()
        prompt = self.prompts["verify"] + "\n" + json.dumps(claims, ensure_ascii=False)
        if feedback is not None:
            prompt += ("\nReassess the supplied claims. For a transition, check the start, "
                       "movement, and end. Use unclear if any part is uncertain. "
                       "A correction must be distinct from the claim.")
        prompt += output_schema.request_note()
        sampling = self.qwen.SAMPLING.clone()
        sampling.max_tokens = self.metadata["verify_max_tokens"]
        output_schema.configure(sampling, output_schema.verification(claims))
        output, = self.engine.generate([self.video_request(video, prompt)], sampling)
        return output_schema.ordered_verification(output.outputs[0].text.strip())


if __name__ == "__main__":
    run_verification.Models = ConstrainedModels
    run_verification.main()
