import json

from belfast_gigs import explain, frontmatter


def test_why_finds_every_trace(site):
    frontmatter.write(site["gigs"] / "2027-01-21-limelight-nubiyan-twist.md", {
        "id": "a", "title": "Nubiyan Twist", "headliner": "Nubiyan Twist", "venue": "limelight", "date": "2027-01-21",
        "sources": [{"name": "Limelight", "key": "limelight:1"}],
    })
    (site["data"] / "dropped.json").write_text(json.dumps({"limelight": [
        {"key": "limelight:2", "title": "OMAR+ + Jordan Villa", "venue": "Limelight 1", "date": "2026-12-11",
         "stage": "not_music", "reason": "source marks it as non-music"},
    ]}), encoding="utf-8")
    (site["data"] / "tombstones.json").write_text(json.dumps([
        {"fingerprint": "oh-yeah|2027-05-14|warrington runcorn new town development plan", "reason": "reclassified"},
    ]), encoding="utf-8")

    def why(title, date=None):
        return explain.why(title, date, site["gigs"], site["data"], site["venues"], today="2026-12-09")

    assert "On the site: 2027-01-21, Limelight" in why("Nubiyan Twist")
    assert "On the site" not in why("Nubiyan Twist", "2027-01-31")  # Songkick's date: no gig that day
    omar = why("Omar")
    assert "Left out by the limelight adapter" in omar and "not a gig (source marks it as non-music)" in omar
    assert "allow_titles" in why("Warrington-Runcorn New Town Development Plan")
    assert "No trace" in why("Peter Hook & The Light")


def test_why_says_when_drops_were_never_recorded(site):
    out = explain.why("Anyone", None, site["gigs"], site["data"], site["venues"], today="2026-12-09")
    assert "No trace" in out and "dropped.json doesn't exist yet" in out


def test_same_act_allows_extras_but_not_other_acts():
    assert explain.same_act("Omar", "OMAR+ + Jordan Villa")
    assert explain.same_act("Marky Ramone", "Marky Ramone's Blitzkrieg")
    assert not explain.same_act("The Lilacs", "The Tubs")
