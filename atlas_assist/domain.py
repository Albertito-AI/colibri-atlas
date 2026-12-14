"""Locate quotation drift between two supplied Evidence Replay snapshots."""

DESCRIPTION = (
    "Compare two texts from the same source. Verify a quote at its prior "
    "zero-based Unicode offsets (end exclusive), then locate exact candidates "
    "for human review. No claim approval or capture edits."
)
_TEXT = {"type": "string", "maxLength": 12000}
_OFFSET = {"type": "integer", "minimum": 0, "maximum": 12000}
SCHEMA = {
    "type": "object", "required": ["before", "after", "quote", "start", "end"],
    "additionalProperties": False,
    "properties": {
        "before": _TEXT, "after": _TEXT, "start": _OFFSET, "end": _OFFSET,
        "quote": {"type": "string", "minLength": 1, "maxLength": 1000},
    },
}
EXAMPLE = {
    "before": "Draft. Review in 30 days.",
    "after": "Revised draft. Review in 30 days.",
    "quote": "Review in 30 days.", "start": 7, "end": 25,
}


def analyse(data: dict) -> dict:
    old, new = data["before"], data["after"]
    start, end, quote = data["start"], data["end"], data["quote"]
    if not quote.strip() or end > len(old) or old[start:end] != quote:
        raise ValueError("Check the quotation and original Unicode offsets first.")

    # Include overlaps. A repeated passage is ambiguous even when the old
    # offset still points to identical characters in the new text.
    count = 0
    first = []
    position = new.find(quote)
    while position != -1:
        count += 1
        if count <= 5:
            stop = position + len(quote)
            first.append({
                "start": position, "end": stop,
                "left_context_changed": old[max(0, start-40):start] != new[max(0, position-40):position],
                "right_context_changed": old[end:end+40] != new[stop:stop+40],
            })
        position = new.find(quote, position + 1)
    same_offset = new[start:end] == quote
    return {
        "source_changed": old != new,
        "same_offset_matches": same_offset,
        "finding": (
            "absent" if not count else "ambiguous" if count > 1 else
            "same_position" if same_offset else "moved"
        ),
        "occurrences": count, "first_five": first,
        "scope": "Context flags compare up to 40 code points each side. Semantic support is unreviewed.",
        "next": (
            "Review the new text and rerun Evidence Replay. Keep the original capture intact."
            if old != new else "Check the full surrounding passage and its relevance to the claim."
        ),
    }
