"""Structured contracts for the research loop. All outputs are rechecked locally."""

from .synthesis import object_schema

TEXT = {"type": "string"}


def array(item):
    return {"type": "array", "items": item}


PLAN = object_schema({"subquestions": array(TEXT), "queries": array(TEXT)})
SEARCH = object_schema({"selected_urls": array(TEXT)})
DRAFT = object_schema({"claims": array(object_schema({"claim": TEXT, "passage_ids": array(TEXT)})), "gaps": array(TEXT)})
VERIFY = object_schema({"verdicts": array(object_schema({
    "claim_id": TEXT,
    "verdict": {"type": "string", "enum": ["supported", "contradicted", "insufficient"]},
    "reason": TEXT,
    "evidence": array(object_schema({"passage_id": TEXT, "quote": TEXT})),
}))})
REFLECT = object_schema({"open_questions": array(TEXT), "follow_up_queries": array(TEXT), "done": {"type": "boolean"}})


def strings(value, name, maximum, length=600):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValueError(f"Invalid {name} list")
    if any(not isinstance(x, str) or not 1 <= len(x.strip()) <= length for x in value):
        raise ValueError(f"Invalid {name} text")
    return [x.strip() for x in value]

