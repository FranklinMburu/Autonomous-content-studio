"""Print reviewer scores safely (24 Dec 2026).

A Short the AI reviewer never answered (timeout, spent free quota) carries None scores. On 17 Dec (run 49987611843)
formatting them with ":g" crashed, killed the publish step and Franklin got none of the three Shorts: a quota failure must cost
quality, never the Short. Every place that prints a score goes through here; tests/test_clips.py fails if a raw
`:g}` on a score comes back.
"""

NA = "n/a"


def score(v, spec="g"):
    """One score as text: `score(8.0) == "8"`, `score(None) == "n/a"`, `score(7.5, ".1f") == "7.5"`."""
    return NA if v is None else format(v, spec)


def scores_line(scores, sep=" "):
    """All scores as 'moment 8 hook 9 ...' (sep=' ') or 'moment 8, hook 9, ...' (sep=', '); None prints as n/a."""
    return sep.join(f"{k} {score(v)}" for k, v in scores.items())
