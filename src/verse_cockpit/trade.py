"""Handelsrouten: welche Ware wo kaufen und wo verkaufen, passend zu Kapital, Frachtraum und Standort.

Preise, Terminals und Schiffsdaten kommen von UEX Corp (https://uexcorp.space), von Spielern gemeldet und daher
teils veraltet. Es wird immer der komplette Datensatz geladen und lokal gerechnet: Standort, Schiff und Kontostand
verlassen den Rechner nicht.
"""

from __future__ import annotations

import json
import re
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

UEX_API = "https://api.uexcorp.space/2.0"
SOURCE = "UEX Corp (uexcorp.space), von Spielern gemeldet"
CACHE_TTL = 30 * 60  # UEX aktualisiert stündlich und empfiehlt 30 Minuten Cache
ENDPOINTS = ("commodities_prices_all", "terminals", "vehicles")

# Nähe eines Terminals zum Spieler (siehe proximity)
NEAR_LABELS = {4: "hier", 3: "gleicher Mond", 2: "gleicher Planet", 1: "gleiches System", 0: "anderes System"}


class MarketError(Exception):
    """UEX nicht erreichbar und kein Zwischenspeicher vorhanden."""


def _user_agent() -> str:
    try:
        version = metadata.version("verse-cockpit")
    except metadata.PackageNotFoundError:
        version = "dev"
    return f"verse-cockpit/{version} (+https://github.com/mjochum64/verse-cockpit)"


# Zertifikatsdateien der gängigen Linux-Distributionen (Debian/Ubuntu/Arch, Fedora/RHEL, openSUSE, Alpine)
CA_BUNDLES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem",
              "/etc/ssl/cert.pem")


def _ssl_context(bundles=CA_BUNDLES) -> ssl.SSLContext:
    """Standard-TLS-Kontext; findet er keine Stammzertifikate, die Datei der Distribution laden.

    Das gepackte Linux-Programm bringt das OpenSSL des Build-Rechners (Ubuntu) mit, das in /usr/lib/ssl sucht.
    Auf Arch, Fedora usw. liegt dort nichts, und jede HTTPS-Verbindung scheiterte an der Zertifikatsprüfung.
    """
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats().get("x509_ca"):
        for path in bundles:
            if Path(path).is_file():
                ctx.load_verify_locations(cafile=path)
                break
    return ctx


def _fetch(endpoint: str, timeout: float = 30) -> list[dict]:
    req = urllib.request.Request(f"{UEX_API}/{endpoint}", headers={"User-Agent": _user_agent(), "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
        body = json.loads(resp.read())
    if body.get("status") != "ok" or not isinstance(body.get("data"), list):
        raise MarketError(f"UEX {endpoint}: {body.get('status')} {body.get('message', '')}".strip())
    return body["data"]


def load_market(cache_dir: Path, refresh: bool = False, fetch=_fetch, now: float | None = None) -> dict:
    """Preise, Terminals und Schiffe; aus dem Zwischenspeicher, wenn jünger als CACHE_TTL.

    Ist UEX nicht erreichbar, wird ein älterer Zwischenspeicher genommen (mit Hinweis in "stale").
    """
    now = time.time() if now is None else now
    cache_dir.mkdir(parents=True, exist_ok=True)
    market: dict = {"stale": [], "fetched_at": {}}
    for name in ENDPOINTS:
        path = cache_dir / f"uex-{name}.json"
        cached = None
        if path.is_file():
            try:
                cached = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                cached = None
        if cached and not refresh and now - cached.get("fetched_at", 0) < CACHE_TTL:
            data, fetched = cached["data"], cached["fetched_at"]
        else:
            try:
                data, fetched = fetch(name), now
                path.write_text(json.dumps({"fetched_at": fetched, "data": data}), encoding="utf-8")
            except (urllib.error.URLError, TimeoutError, OSError, MarketError, json.JSONDecodeError) as err:
                if not cached:
                    raise MarketError(f"UEX nicht erreichbar ({err}) und keine gespeicherten Daten") from err
                data, fetched = cached["data"], cached["fetched_at"]
                market["stale"].append(name)
        market[name] = data
        market["fetched_at"][name] = fetched
    return market


# ---- Namen vergleichen ------------------------------------------------------

def _norm(name: str | None) -> str:
    """„Stanton System“ → „stanton“, Satzzeichen und Groß-/Kleinschreibung egal."""
    s = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()
    return re.sub(r" system$", "", s)


def find_vehicle(vehicles: list[dict], name: str) -> dict | None:
    """Schiff zum Namen aus der Telemetrie („RSI Aurora Mk I MR“) oder zur Eingabe des Spielers („Cutlass Black“)."""
    want = _norm(name)
    if not want:
        return None
    for key in ("name_full", "name", "slug"):
        for v in vehicles:
            if _norm(v.get(key)) == want:
                return v
    hits = [v for v in vehicles if want in _norm(v.get("name_full"))]
    return hits[0] if len(hits) == 1 else None


def proximity(terminal: dict, location: list[str]) -> int:
    """4 = gleiche Station/Stadt/Außenposten, 3 = gleicher Mond, 2 = gleicher Planet, 1 = gleiches System, 0 = sonst."""
    here = {_norm(x) for x in location if x}
    if not here:
        return 0
    levels = ((4, ("space_station_name", "city_name", "outpost_name")), (3, ("moon_name",)),
              (2, ("planet_name", "orbit_name")), (1, ("star_system_name",)))
    for level, keys in levels:
        if any(_norm(terminal.get(k)) in here for k in keys if terminal.get(k)):
            return level
    return 0


def location_system(terminals: list[dict], location: list[str]) -> str | None:
    """Sternsystem des Spielers, so wie UEX es nennt („Stanton System“ in der Telemetrie → „Stanton“)."""
    systems = {_norm(t.get("star_system_name")): t.get("star_system_name") for t in terminals if t.get("star_system_name")}
    for part in location:
        if _norm(part) in systems:
            return systems[_norm(part)]
    return None


# ---- Routen -------------------------------------------------------------------

@dataclass
class Route:
    commodity: str
    buy_terminal: str
    sell_terminal: str
    buy_system: str
    sell_system: str
    buy_price: float   # aUEC je SCU
    sell_price: float
    units: int         # SCU, die gekauft werden
    investment: float
    profit: float
    age_hours: float   # Alter der älteren der beiden Preisangaben
    near: int          # Nähe des Kaufterminals zum Spieler (siehe proximity)
    stock_known: bool  # Bestand am Kaufort bekannt
    demand_known: bool  # Nachfrage am Verkaufsort bekannt
    limited_by: str    # "Frachtraum", "Kapital", "Bestand" oder "Nachfrage"


def _sizes(value) -> set[int]:
    if isinstance(value, (int, float)):
        return {int(value)} if value else set()
    return {int(x) for x in re.findall(r"\d+", str(value or ""))}


def find_routes(market: dict, capital: float, scu: int, location: list[str] | None = None, system: str | None = None,
                ship_containers: set[int] | None = None, max_age_hours: float | None = 72,
                now: float | None = None, best_per_buy: bool = True) -> list[Route]:
    """Alle lohnenden Routen, beste zuerst (Gewinn, bei Gleichstand näherer Kaufort).

    system: nur Kauf- und Verkaufsorte in diesem Sternsystem (None = alle).
    ship_containers: Containergrößen des Schiffs; beide Terminals müssen mindestens eine davon annehmen.
    """
    now = time.time() if now is None else now
    location = location or []
    terminals = {t["id"]: t for t in market["terminals"] if t.get("type") in ("commodity", "commodity_raw")
                 and t.get("is_available_live", t.get("is_available", 1))}
    want_system = _norm(system) if system else None

    def usable(p: dict) -> dict | None:
        t = terminals.get(p.get("id_terminal"))
        if not t or (want_system and _norm(t.get("star_system_name")) != want_system):
            return None
        if ship_containers:
            sizes = _sizes(p.get("container_sizes")) or {s for s in (1, 2, 4, 8, 16, 24, 32) if s <= (t.get("max_container_size") or 0)}
            if sizes and not (sizes & ship_containers):
                return None
        return t

    def age(p: dict) -> float:
        return (now - int(p.get("date_modified") or 0)) / 3600

    buys, sells = {}, {}
    for p in market["commodities_prices_all"]:
        if max_age_hours is not None and age(p) > max_age_hours:
            continue
        t = usable(p)
        if t is None:
            continue
        if (p.get("price_buy") or 0) > 0:
            buys.setdefault(p["id_commodity"], []).append((p, t))
        if (p.get("price_sell") or 0) > 0:
            sells.setdefault(p["id_commodity"], []).append((p, t))

    routes: list[Route] = []
    for commodity, offers in buys.items():
        for bp, bt in offers:
            for sp, st in sells.get(commodity, []):
                if bt["id"] == st["id"] or sp["price_sell"] <= bp["price_buy"]:
                    continue
                limits = {"Frachtraum": scu, "Kapital": int(capital // bp["price_buy"])}
                if (bp.get("scu_buy") or 0) > 0:
                    limits["Bestand"] = int(bp["scu_buy"])
                if (sp.get("scu_sell") or 0) > 0:
                    limits["Nachfrage"] = int(sp["scu_sell"])
                limited_by = min(limits, key=limits.get)
                units = limits[limited_by]
                if units <= 0:
                    continue
                routes.append(Route(
                    commodity=bp.get("commodity_name", "?"),
                    buy_terminal=bt.get("nickname") or bt.get("name", "?"), sell_terminal=st.get("nickname") or st.get("name", "?"),
                    buy_system=bt.get("star_system_name", ""), sell_system=st.get("star_system_name", ""),
                    buy_price=bp["price_buy"], sell_price=sp["price_sell"], units=units,
                    investment=units * bp["price_buy"], profit=units * (sp["price_sell"] - bp["price_buy"]),
                    age_hours=max(age(bp), age(sp)), near=proximity(bt, location),
                    stock_known=(bp.get("scu_buy") or 0) > 0, demand_known=(sp.get("scu_sell") or 0) > 0,
                    limited_by=limited_by,
                ))
    routes.sort(key=lambda r: (-r.profit, -r.near, -r.demand_known, r.age_hours))
    if best_per_buy:  # je Ware und Kaufort nur der beste Verkaufsort, sonst wiederholt sich die Liste
        seen: set[tuple[str, str]] = set()
        routes = [r for r in routes if (k := (r.commodity, r.buy_terminal)) not in seen and not seen.add(k)]
    return routes


# ---- Vorschlag für Befehl und Panel ------------------------------------------

def context_from_frame(frame) -> dict:
    """Kontostand, Standort und Schiff aus einem Telemetrie-Frame (Protobuf)."""
    ctx: dict = {}
    if frame is None:
        return ctx
    if frame.HasField("actor"):
        st = frame.actor.state
        ctx["capital"] = st.uec_balance
        ctx["location"] = [l.display_name or l.id for l in st.location.hierarchy]
    if frame.HasField("vehicle") and frame.vehicle.state.name:
        ctx["ship"] = frame.vehicle.state.name
    return ctx


def suggest(market: dict, capital: float | None = None, scu: int | None = None, ship: str | None = None,
            location: list[str] | None = None, system: str | None = None, all_systems: bool = False,
            max_age_hours: float | None = 72, near_first: bool = False, ship_containers: bool = True,
            now: float | None = None) -> dict:
    """Routen samt den Angaben, aus denen sie berechnet wurden. "missing" nennt fehlende Angaben ("capital", "scu").

    scu: Frachtraum von Hand (z. B. teilweise beladen); sonst der des Schiffs. ship_containers: die Containergrößen
    des Schiffs beachten (nur sinnvoll, wenn der Frachtraum zum Schiff gehört).
    """
    location = location or []
    vehicle = find_vehicle(market["vehicles"], ship) if ship else None
    ship_scu = int(vehicle["scu"]) if vehicle and vehicle.get("scu") else None
    hold = scu if scu else ship_scu
    result = {"capital": capital, "scu": hold, "ship": ship, "ship_full": vehicle["name_full"] if vehicle else None,
              "ship_scu": ship_scu, "location": location, "system": None, "routes": [], "missing": []}
    if capital is None:
        result["missing"].append("capital")
    if not hold:
        result["missing"].append("scu")
    if result["missing"]:
        return result
    result["system"] = None if all_systems else (system or location_system(market["terminals"], location))
    containers = _sizes(vehicle.get("container_sizes")) if vehicle and ship_containers else None
    routes = find_routes(market, capital, hold, location, result["system"], containers, max_age_hours, now=now)
    if near_first:
        routes.sort(key=lambda r: (-r.near, -r.profit))
    result["routes"] = routes
    return result


# ---- Ausgabe ------------------------------------------------------------------

def _money(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def _age(hours: float) -> str:
    return f"{hours:.0f} h" if hours < 48 else f"{hours / 24:.0f} T"


def format_routes(routes: list[Route], limit: int = 10) -> str:
    if not routes:
        return "Keine lohnende Route gefunden (Filter lockern: --all-systems, --max-age, mehr Kapital oder Frachtraum)."
    rows = [("#", "Ware", "Kaufen", "Verkaufen", "SCU", "Einsatz", "Gewinn", "Preise", "Kaufort")]
    for i, r in enumerate(routes[:limit], 1):
        buy = r.buy_terminal + (f" ({r.buy_system})" if r.buy_system != r.sell_system else "")
        sell = r.sell_terminal + (f" ({r.sell_system})" if r.buy_system != r.sell_system else "")
        flags = ("" if r.stock_known else "?") + ("" if r.demand_known else "*")
        rows.append((str(i), r.commodity, buy, sell, f"{r.units}{flags}", _money(r.investment), _money(r.profit),
                     _age(r.age_hours), NEAR_LABELS[r.near]))
    widths = [max(len(row[c]) for row in rows) for c in range(len(rows[0]))]
    right = {0, 4, 5, 6, 7}
    lines = ["  ".join(cell.rjust(widths[c]) if c in right else cell.ljust(widths[c]) for c, cell in enumerate(row)).rstrip()
             for row in rows]
    lines.insert(1, "-" * len(lines[0]))
    lines.append("")
    lines.append("SCU: begrenzt durch Frachtraum, Kapital, Bestand oder Nachfrage; ? = Bestand unbekannt, "
                 "* = Nachfrage unbekannt (Menge evtl. nicht absetzbar). Preise: Alter der älteren Meldung.")
    return "\n".join(lines)
