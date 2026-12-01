"""Qwen JSON schemas and adapters for the existing checkpoint format."""
import json

from workflow import object_json


def obj(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


TEXT = {"type": "string", "minLength": 1}
NIL = {"type": "null"}
MOMENT = {"type": "integer", "minimum": 1, "maximum": 6}
OBSERVATION = obj({"kind": {"enum": ["speech", "face", "body", "surroundings"]},
                   "text": {**TEXT, "maxLength": 240}})
DESCRIPTION = obj({"moments": {"type": "array", "minItems": 1, "maxItems": 6,
                                "items": obj({"observations": {"type": "array", "minItems": 1,
                                                               "maxItems": 24, "items": OBSERVATION}})}})
VERDICT = {"anyOf": [
    obj({"action": {"enum": ["supported", "delete", "unclear"]}, "evidence": TEXT, "correction": NIL}),
    obj({"action": {"enum": ["needs_update"]}, "evidence": TEXT, "correction": TEXT}),
]}


def verification(claims, timeline=False):
    ids = [c["claim_id"] for c in claims]
    fields = {"judgments": obj(dict.fromkeys(ids, VERDICT))}
    if timeline:
        fields["timing"] = obj({
            "status": {"enum": ["supported", "needs_update", "unclear"]},
            "groups": {"type": "array", "items": {"type": "array", "items": MOMENT}},
            "moves": {"type": "object", "properties": dict.fromkeys(ids, MOMENT),
                      "additionalProperties": False},
            "missing_evidence": {"type": "string"},
        })
    return obj(fields)


def ordered_verification(raw):
    try:
        payload = object_json(raw)
        payload["judgments"] = [dict(row, claim_id=key)
                                for key, row in payload["judgments"].items()]
    except (ValueError, KeyError, AttributeError, TypeError):
        return raw  # Preserve malformed raw output for the existing validator and audit.
    return json.dumps(payload, ensure_ascii=False)


def configure(sampling, schema):
    from vllm.sampling_params import StructuredOutputsParams

    sampling.structured_outputs = StructuredOutputsParams(json=schema)


def request_note(timeline=False):
    note = ("\nThe enforced schema uses a judgments object keyed by claim ID instead of an array. "
            "Do not repeat the ID inside a judgment.")
    if timeline:
        note += " Always include timing.missing_evidence; use an empty string when nothing is missing."
    return note
