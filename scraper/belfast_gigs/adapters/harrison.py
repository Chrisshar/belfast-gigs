"""The Harrison Chambers of Distinction (Malone Road): the /music page plus each event page.

The /music page lists upcoming music events as `article.event-row` cards (previously a Squarespace
`.summary-item-record-type-event` summary block). Each event page carries schema.org Event /
MusicEvent JSON-LD with the times. Times are local clock times, so any "+0000" / "+00:00" offset is
ignored.
robots.txt forbids Squarespace's ?format=json and ?format=ical feeds, so this reads HTML only.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import time

from ..http import Http, parse_html
from ..models import RawEvent
from ..text import ticket_provider, web_url
from .base import Adapter

SITE = "https://www.chambersofdistinction.com"
LISTING = f"{SITE}/music"
VENUE = "The Harrison Chambers of Distinction"
_TICKETS = re.compile(r"ticketsource|eventbrite|citizenticket|ticketmaster|skiddle|fixr|tickettailor|ticketsolve|seetickets|dice\.fm", re.I)
_SERIES = re.compile(r"^blue room sessions?\s*[:\-–]\s*", re.I)
_LOCAL = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})")
_EVENT_DATE = re.compile(r"\b(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b")
_EVENT_TYPES = {"Event", "MusicEvent"}


class Harrison(Adapter):
    name = "harrison"
    authority = 1
    licence = "Public pages on chambersofdistinction.com; robots.txt allows event pages (not the JSON/iCal feeds)."

    def fetch(self, http: Http) -> list[RawEvent]:
        events = []
        now_ms = time.time() * 1000
        for item in parse_listing(http.get_text(LISTING)):
            # Skip past events rather than fetching their detail pages.
            if not item["ends_ms"] or item["ends_ms"] < now_ms:
                continue
            event = parse_event(item, http.get_text(SITE + item["path"]))
            if event:
                events.append(event)
        return events


def _date_end_ms(text: str) -> int | None:
    m = _EVENT_DATE.search(text)
    if not m:
        return None
    for fmt in ("%d %b %Y", "%d %B %Y"):
        try:
            dt = datetime.strptime(m.group(1), fmt).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            return int(dt.timestamp() * 1000)
        except ValueError:
            continue
    return None


def parse_listing(html: str) -> list[dict]:
    items, seen = [], set()
    doc = parse_html(html)
    # Current site layout: <article class="event-row"> cards.
    for el in doc.css("article.event-row"):
        links = el.css("a.event-title::attr(href)").getall() or el.css("a::attr(href)").getall()
        if not links or str(links[0]) in seen:
            continue
        seen.add(str(links[0]))
        title = el.css("a.event-title")
        excerpt = el.css(".event-info p")
        date_el = el.css(".event-date")
        date_text = date_el[0].get_all_text(separator=" ").strip() if date_el else ""
        items.append(
            {
                "path": str(links[0]),
                "title": title[0].get_all_text(separator=" ").strip() if title else "",
                "excerpt": excerpt[0].get_all_text(separator=" ").strip() if excerpt else "",
                "ends_ms": _date_end_ms(date_text),
            }
        )
    if items:
        return items

    # Legacy Squarespace summary block layout.
    for el in doc.css(".summary-item-record-type-event"):
        links = el.css(".summary-title a::attr(href)").getall() or el.css("a::attr(href)").getall()
        if not links or str(links[0]) in seen:
            continue
        seen.add(str(links[0]))
        title = el.css(".summary-title a")
        excerpt = el.css(".summary-excerpt")
        ends = el.attrib.get("data-upcoming-event-end") or ""
        items.append(
            {
                "path": str(links[0]),
                "title": title[0].get_all_text(separator=" ").strip() if title else "",
                "excerpt": excerpt[0].get_all_text(separator=" ").strip() if excerpt else "",
                "ends_ms": int(ends) if ends.isdigit() else None,
            }
        )
    return items


def _event_jsonld(html: str) -> dict | None:
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for it in data if isinstance(data, list) else data.get("@graph", [data]):
            if not isinstance(it, dict):
                continue
            typ = it.get("@type")
            if typ in _EVENT_TYPES or (isinstance(typ, list) and any(t in _EVENT_TYPES for t in typ)):
                return it
    return None


def parse_event(item: dict, html: str) -> RawEvent | None:
    ld = _event_jsonld(html)
    start = _LOCAL.match((ld or {}).get("startDate") or "")
    if not start:
        return None
    end = _LOCAL.match((ld or {}).get("endDate") or "")
    title = item["title"] or re.sub(r"\s+—\s+The Harrison.*$", "", (ld or {}).get("name", "")).strip()
    # Hrefs are hand-typed in Squarespace and sometimes lack the scheme ("www.ticketsource.com/...").
    tickets = [u for h in parse_html(html).css("a::attr(href)").getall() if _TICKETS.search(str(h)) and (u := web_url(h))]
    series = _SERIES.match(title)
    text = f"{title} {item['excerpt']}"
    return RawEvent(
        source="harrison",
        source_key=f"harrison:{item['path'].rstrip('/').rsplit('/', 1)[-1]}",
        source_url=SITE + item["path"],
        title=title,
        headliner=title[series.end():].strip() if series else None,
        venue_name=VENUE,
        room="Blue Room" if "blue room" in text.lower() else None,
        date=start[1],
        end_date=end[1] if end and end[1] != start[1] and end[2] > "06:00" else None,  # past midnight isn't a second day
        start_time=start[2],
        tickets=[(ticket_provider(t), t) for t in dict.fromkeys(tickets)],
        is_music_hint=True,  # the venue's own music listing (the odd DJ night is caught by the rules)
    )
