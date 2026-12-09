"""`python -m belfast_gigs why TITLE`: where did this gig go?

Looks a listing up in the three places a scrape leaves a trace: the gig files on the site,
data/dropped.json (listings the last good run of each adapter left out on purpose, and why) and
data/tombstones.json (gigs removed and kept off). A listing in none of them wasn't in any source
the scraper read.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .dates import london_today
from .paths import DATA_DIR, GIGS_DIR, VENUES_DIR
from .pipeline.match import MATCH, name_score, norm_act
from .pipeline.write import load_gigs
from .venues import VenueIndex

STAGES = {
    "not_music": "not a gig",
    "blocked": "blocked",
    "out_of_area": "outside greater Belfast",
}


def same_act(wanted: str, listed: str) -> bool:
    """True when `listed` is the act `wanted`, allowing extras around it ("OMAR+ + Jordan Villa")."""
    if name_score(wanted, listed) >= MATCH:
        return True
    words, listed_words = norm_act(wanted).split(), norm_act(listed).split()
    # A word counts when it's there or only gained a possessive or plural: "Ramone" in "Ramone's".
    return bool(words) and all(any(lw == w or (lw.startswith(w) and len(lw) - len(w) <= 2) for lw in listed_words) for w in words)


def load_dropped(data_dir: Path = DATA_DIR) -> list[dict[str, Any]]:
    """Every dropped listing, each tagged with the adapter that saw it."""
    try:
        by_adapter = json.loads((data_dir / "dropped.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return [{**d, "adapter": name} for name, items in by_adapter.items() for d in items]


def why(
    title: str,
    date: str | None = None,
    gigs_dir: Path = GIGS_DIR,
    data_dir: Path = DATA_DIR,
    venues_dir: Path = VENUES_DIR,
    today: str | None = None,
) -> str:
    today = today or london_today()
    venues = VenueIndex.load(venues_dir)
    lines = [f"# {title}" + (f" on {date}" if date else "")]

    on_site = []
    for gig in load_gigs(gigs_dir).values():
        names = [str(gig.data.get("headliner") or ""), str(gig.data.get("title") or ""), *map(str, gig.data.get("support") or [])]
        start, end = str(gig.data.get("date") or ""), str(gig.data.get("end_date") or gig.data.get("date") or "")
        if (start <= date <= end if date else end >= today) and any(n and same_act(title, n) for n in names):
            venue = venues.by_slug.get(str(gig.data.get("venue")))
            sources = ", ".join(str(s.get("name")) for s in gig.data.get("sources") or [] if isinstance(s, dict))
            lines.append(f"- On the site: {start}, {venue.name if venue else gig.data.get('venue')} ({gig.path.name}; from {sources or 'a human'})")
            on_site.append(gig)

    dropped_file = (data_dir / "dropped.json").exists()
    for d in load_dropped(data_dir):
        if (d["date"] == date if date else True) and same_act(title, d["title"]):
            stage = STAGES.get(d["stage"], d["stage"])
            lines.append(f"- Left out by the {d['adapter']} adapter: {d['date']}, {d['venue']}, \"{d['title']}\": {stage} ({d['reason']})")

    act = norm_act(title)
    for t in json.loads((data_dir / "tombstones.json").read_text(encoding="utf-8")) if (data_dir / "tombstones.json").exists() else []:
        _, t_date, t_act = (str(t.get("fingerprint", "")).split("|") + ["", ""])[:3]
        if (t_date == date if date else True) and t_act and same_act(act, t_act):
            fix = "add the title to allow_titles in data/overrides.yaml" if t.get("reason") == "reclassified" else "a human deleted it; restore the file to bring it back"
            lines.append(f"- Removed and kept off: {t_date}, {t.get('fingerprint')} ({t.get('reason')}: {fix})")

    if len(lines) == 1:
        lines.append("- No trace: no source the scraper reads listed it on its last run. The venue doesn't list it on its"
                     " own feed yet, or the venue has no adapter.")
        from .adapters import ADAPTERS

        narrowed = [f"{name} ({a.prefiltered})" for name, a in ADAPTERS.items() if a.prefiltered]
        if narrowed:
            lines.append("- Some sources are asked for music only, so their comedy, theatre and the like never arrive: " + "; ".join(narrowed) + ".")
        if not dropped_file:
            lines.append("- data/dropped.json doesn't exist yet, so listings left out on purpose can't be checked until the next scrape.")
    return "\n".join(lines) + "\n"
