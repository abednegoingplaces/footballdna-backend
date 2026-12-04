"""Import watch-party venues from OpenStreetMap (free, exact coordinates).

Runs on the server (Overpass API) in a background thread so the admin page
returns immediately. Re-running updates venues instead of duplicating them,
using the OSM id. Imported venues are "Community" (not verified) and credited
to OpenStreetMap on the venues page, as its licence (ODbL) requires.

Scope per country:
  full=True  -> every named bar, pub, biergarten and nightclub (used for Kenya)
  full=False -> only football-related places (soccer-tagged, sports bars, fan
                zones); importing every pub in large countries would overflow
                the free database.
"""
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.core.database import SessionLocal
from app.modules.venues.models import Venue

log = logging.getLogger("uvicorn.error")

OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
HEADERS = {"User-Agent": "FootballDNA/1.0 (+https://footballdna-frontend.vercel.app)"}

FULL = """
  nwr["amenity"~"^(bar|pub|biergarten|nightclub)$"]["name"](area.a);
  nwr["amenity"]["sport"~"soccer"]["name"](area.a);
"""
FOOTBALL_ONLY = """
  nwr["amenity"~"^(bar|pub|biergarten|restaurant|cafe|nightclub)$"]["sport"~"soccer"]["name"](area.a);
  nwr["amenity"~"^(bar|pub|biergarten)$"]["name"~"sport|football|soccer|fan ?zone|goal|stadium",i](area.a);
  nwr["amenity"~"^(bar|pub)$"]["sport"]["name"](area.a);
"""

# One job at a time; the admin page polls this.
status: dict = {"running": False, "queue": [], "done": [], "current": None, "error": None, "started_at": None}
_lock = threading.Lock()


def _query(iso: str, full: bool) -> str:
    body = FULL if full else FOOTBALL_ONLY
    return f'[out:json][timeout:180];area["ISO3166-1"="{iso}"][admin_level=2]->.a;({body});out center tags;'


def _fetch(iso: str, full: bool) -> list[dict]:
    last: Optional[Exception] = None
    for attempt in range(3):
        for url in OVERPASS:
            try:
                r = httpx.post(url, data={"data": _query(iso, full)}, headers=HEADERS, timeout=200)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    return r.json().get("elements", [])
                last = RuntimeError(f"{url} -> {r.status_code}")
            except (httpx.HTTPError, ValueError) as exc:
                last = exc
        time.sleep(30 * (attempt + 1))  # servers busy: back off and retry
    raise RuntimeError(f"Overpass unavailable for {iso}: {last}")


def _address(t: dict) -> str:
    street = " ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street")) if x)
    return street or t.get("addr:full") or t.get("addr:suburb") or t.get("addr:city") or ""


def import_country(iso: str, country_name: str, full: bool) -> int:
    elements = _fetch(iso, full)
    db = SessionLocal()
    saved = 0
    try:
        existing = {
            v.external_id: v
            for v in db.query(Venue).filter(Venue.source == "osm", Venue.country == country_name).all()
        }
        for e in elements:
            t = e.get("tags") or {}
            name = (t.get("name") or "").strip()
            lat = e.get("lat") or (e.get("center") or {}).get("lat")
            lng = e.get("lon") or (e.get("center") or {}).get("lon")
            if not name or lat is None or lng is None:
                continue
            ext = f"{e['type']}/{e['id']}"
            city = t.get("addr:city") or t.get("addr:town") or t.get("addr:village")
            fields = dict(
                name=name[:120],
                address=(_address(t) or city or country_name)[:200],
                city=city,
                county=t.get("addr:county") or t.get("addr:state"),
                country=country_name,
                area=t.get("addr:suburb") or t.get("addr:neighbourhood"),
                lat=float(lat),
                lng=float(lng),
            )
            v = existing.get(ext)
            if v:
                for k, val in fields.items():
                    setattr(v, k, val)
            else:
                db.add(Venue(**fields, source="osm", external_id=ext, verified=False))
            saved += 1
            if saved % 500 == 0:
                db.commit()
        db.commit()
    finally:
        db.close()
    return saved


def _run() -> None:
    while True:
        with _lock:
            if not status["queue"]:
                status["running"] = False
                status["current"] = None
                return
            job = status["queue"].pop(0)
            status["current"] = job
        try:
            n = import_country(job["code"], job["name"], job["full"])
            status["done"].append({**job, "venues": n})
            log.info("OSM import %s: %s venues", job["code"], n)
        except Exception as exc:  # keep going with the next country
            status["done"].append({**job, "venues": 0, "error": str(exc)[:200]})
            log.error("OSM import %s failed: %s", job["code"], exc)
        time.sleep(5)  # be polite to the public Overpass servers


def start(countries: list[dict]) -> dict:
    """countries: [{"code": "KE", "name": "Kenya", "full": true}, ...]"""
    with _lock:
        status["queue"].extend(countries)
        status["error"] = None
        if not status["running"]:
            status["running"] = True
            status["done"] = []
            status["started_at"] = datetime.now(timezone.utc).isoformat()
            threading.Thread(target=_run, daemon=True).start()
    return snapshot()


def snapshot() -> dict:
    with _lock:
        return {
            "running": status["running"],
            "current": status["current"],
            "queued": len(status["queue"]),
            "done": status["done"][-300:],
            "started_at": status["started_at"],
        }
