# Can a correct quotation outlive its evidence?

A researcher saves a sentence from a policy. The policy changes the next day.
Should the researcher erase the original quotation, keep using it unchanged,
or do something else?

This lesson uses the fork's [Evidence Replay example](examples/atlas_evidence/README.md).
The policy is fictional. The demonstration uses a fixed response and makes no
model requests. You can audit the saved records directly.

## Check the quotation yourself

Open the [capture](examples/atlas_evidence/evidence/demo-capture.json).
The candidate named `claim-review` quotes “The review period is 30 days.”
The start is 27 and the end is 56. These are positions in the decoded source
text, counted from zero. The end position is excluded.

From the root of a local checkout, run this short check with Python 3.11 or
later. It reads the saved record without changing it.

```python
import json
from pathlib import Path

folder = Path("examples/atlas_evidence/evidence")
capture = json.loads((folder / "demo-capture.json").read_text(encoding="utf-8"))
source = capture["sources"][0]["text"]
message = capture["response"]["choices"][0]["message"]["content"]
claim = json.loads(message)["claims"][0]
passage = source[claim["start"]:claim["end"]]
print(passage, len(passage), passage == claim["quote"])
```

You should see the sentence followed by `29 True`. This establishes that the
characters at those positions match. Read the surrounding text as well. It
explicitly identifies the policy as invented.

## Compare three decisions about the same capture

Inspect the [replay records](examples/atlas_evidence/evidence/demo-replay.json).
For each case, compare `current_review` with `report_receipt.status`.

| Case | Evidence under review | Report |
| --- | --- | --- |
| Original | The 29-character quotation meets the one-character minimum and matches the source. | Accepted |
| Policy changed | The minimum rises to 80 characters. The quotation is 51 characters short. | Blocked |
| Source changed | The minimum returns to one character, but the supplied source has changed. | Blocked |

The [summary](examples/atlas_evidence/evidence/demo-summary.json) records zero
producer calls and one verifier call on each recheck. The old work remains
available for inspection. Its earlier acceptance cannot settle a question
about a different text or a different rule.

## Try it

1. Replace `30` with `60` in a mental copy of the source. Would checking the
   length alone detect the amendment?
2. A colleague claims that every real organisation must finish reviews within
   30 days. The original quotation passed. Which evidence is missing?
3. Another reader says the rechecks cost no computation. Which counter would
   you use to test that statement?

## Answer key

1. No. Both numbers take two characters. The saved quotation would disagree
   with the amended source at the same positions. Keep the historical record,
   label its version and review a new candidate against the amended text.
2. The invented example supplies no authority for real organisations. Even
   the accepted report marks semantic support as `unreviewed`. Establish the
   source's authenticity, scope, applicable version and exceptions separately.
3. `verifier_calls` is one on each recheck. Verification ran even though no
   generation or model request was needed.

The [validation record](examples/atlas_evidence/VALIDATION.md) explains the
test conditions. These results concern Albert Tan Sin Hon's optional Evidence
Replay integration. They do not measure live model quality or the performance
of the upstream Colibri inference engine.
