"""Handelsrouten mit künstlichen Marktdaten (kein Netz, keine echten UEX-Daten)."""
from __future__ import annotations

import asyncio
import json
import urllib.error
import zlib

import pytest

from verse_cockpit import cli, trade

NOW = 2_000_000_000.0
HOUR = 3600

LOC = ["Stanton System", "Stanton", "microTech", "Port Tressler"]  # Form wie in der Telemetrie


def terminal(id, name, system="Stanton", planet="microTech", moon=None, station=None, city=None, max_c=32):
    return {"id": id, "name": name, "nickname": name, "type": "commodity", "star_system_name": system,
            "planet_name": planet, "orbit_name": planet, "moon_name": moon, "space_station_name": station,
            "city_name": city, "outpost_name": None, "max_container_size": max_c, "is_available_live": 1}


def price(terminal_id, commodity, buy=0, sell=0, scu_buy=0, scu_sell=0, age_h=1, sizes="1,2,4,8,16,24,32", cid=None):
    return {"id_terminal": terminal_id, "id_commodity": cid or zlib.crc32(commodity.encode()), "commodity_name": commodity,
            "price_buy": buy, "price_sell": sell, "scu_buy": scu_buy, "scu_sell": scu_sell,
            "container_sizes": sizes, "date_modified": NOW - age_h * HOUR}


def market(prices, terminals=None):
    terminals = terminals or [
        terminal(1, "Port Tressler", station="Port Tressler"),
        terminal(2, "New Babbage", city="New Babbage"),
        terminal(3, "Shubin Calliope", moon="Calliope"),
        terminal(4, "Area 18", planet="ArcCorp", city="Area18"),
        terminal(5, "Ruin Station", system="Pyro", planet="Pyro VI", station="Ruin Station"),
    ]
    return {"commodities_prices_all": prices, "terminals": terminals,
            "vehicles": [{"name": "Cutlass Black", "name_full": "Drake Cutlass Black", "slug": "drak-cutlass-black",
                          "scu": 46, "container_sizes": "1,2,4,8,16"},
                         {"name": "Aurora Mk I MR", "name_full": "RSI Aurora Mk I MR", "slug": "rsi-aurora-mk-i-mr",
                          "scu": 3, "container_sizes": "1"},
                         {"name": "Aurora Mk I CL", "name_full": "RSI Aurora Mk I CL", "slug": "rsi-aurora-mk-i-cl",
                          "scu": 6, "container_sizes": "1"}],
            "stale": [], "fetched_at": {"commodities_prices_all": NOW}}


def routes(m, capital=1_000_000, scu=100, **kw):
    kw.setdefault("now", NOW)
    return trade.find_routes(m, capital, scu, kw.pop("location", LOC), **kw)


# ---- Namen ----------------------------------------------------------------------

def test_find_vehicle_by_telemetry_name_or_short_name():
    v = market([])["vehicles"]
    assert trade.find_vehicle(v, "RSI Aurora Mk I MR")["scu"] == 3  # so meldet es das Spiel
    assert trade.find_vehicle(v, "cutlass black")["scu"] == 46
    assert trade.find_vehicle(v, "Cutlass")["scu"] == 46  # eindeutiger Teil des Namens
    assert trade.find_vehicle(v, "Aurora") is None  # mehrdeutig
    assert trade.find_vehicle(v, "") is None


def test_proximity_and_system_from_telemetry_location():
    m = market([])
    t = {x["id"]: x for x in m["terminals"]}
    assert trade.proximity(t[1], LOC) == 4  # gleiche Station
    assert trade.proximity(t[2], LOC) == 2  # gleicher Planet
    assert trade.proximity(t[3], ["Stanton System", "Stanton", "microTech", "Calliope"]) == 3
    assert trade.proximity(t[4], LOC) == 1  # gleiches System
    assert trade.proximity(t[5], LOC) == 0
    assert trade.proximity(t[1], []) == 0
    assert trade.location_system(m["terminals"], LOC) == "Stanton"


# ---- Routen ---------------------------------------------------------------------

def test_units_limited_by_hold_capital_and_stock():
    m = market([price(2, "Gold", buy=1000, scu_buy=500), price(4, "Gold", sell=1500, scu_sell=900)])
    assert routes(m, capital=10_000_000, scu=46)[0].units == 46
    r = routes(m, capital=20_500, scu=46)[0]
    assert (r.units, r.limited_by, r.investment, r.profit) == (20, "Kapital", 20_000, 10_000)
    m = market([price(2, "Gold", buy=1000, scu_buy=12), price(4, "Gold", sell=1500, scu_sell=900)])
    assert routes(m, scu=46)[0].limited_by == "Bestand"
    m = market([price(2, "Gold", buy=1000, scu_buy=500), price(4, "Gold", sell=1500, scu_sell=7)])
    assert routes(m, scu=46)[0].limited_by == "Nachfrage"


def test_unknown_stock_and_demand_do_not_limit_but_are_flagged():
    m = market([price(2, "Gold", buy=1000), price(4, "Gold", sell=1500)])
    r = routes(m, scu=46)[0]
    assert r.units == 46 and not r.stock_known and not r.demand_known
    assert "46?*" in trade.format_routes([r])


def test_filters_system_age_containers_and_unprofitable():
    m = market([
        price(1, "Gold", buy=1000, scu_buy=100), price(5, "Gold", sell=3000),          # nach Pyro
        price(1, "Tin", buy=100, scu_buy=100), price(4, "Tin", sell=200, age_h=100),   # Verkaufspreis zu alt
        price(1, "Ore", buy=100, scu_buy=100, sizes="32"), price(4, "Ore", sell=300),  # nur 32er-Container
        price(1, "Iron", buy=500, scu_buy=100), price(4, "Iron", sell=400),            # Verlust
        price(2, "Wine", buy=10, scu_buy=100), price(2, "Wine", sell=20),              # gleiches Terminal
    ])
    names = lambda rs: {r.commodity for r in rs}
    assert names(routes(m, system=None)) == {"Gold", "Ore"}
    assert names(routes(m, system="Stanton")) == {"Ore"}
    assert names(routes(m, system="Stanton", ship_containers={1, 2, 4, 8, 16})) == set()
    assert names(routes(m, system="Stanton", max_age_hours=None)) == {"Ore", "Tin"}


def test_best_sell_per_commodity_and_buy_terminal_and_order():
    m = market([
        price(1, "Gold", buy=1000, scu_buy=100, cid=1), price(4, "Gold", sell=1500, cid=1),
        price(3, "Gold", sell=1500, scu_sell=100, cid=1),                    # gleich viel, Nachfrage bekannt
        price(2, "Gold", buy=1000, scu_buy=100, cid=1),                       # zweiter Kaufort, weiter weg
        price(1, "Tin", buy=10, scu_buy=100, cid=2), price(4, "Tin", sell=12, cid=2),
    ])
    rs = routes(m, scu=10)
    assert [(r.commodity, r.buy_terminal, r.sell_terminal) for r in rs] == [
        ("Gold", "Port Tressler", "Shubin Calliope"),  # Nachfrage bekannt schlägt unbekannt
        ("Gold", "New Babbage", "Shubin Calliope"),     # gleicher Gewinn, Kaufort weiter weg
        ("Tin", "Port Tressler", "Area 18"),
    ]
    assert len(routes(m, scu=10, best_per_buy=False)) == 5
    assert "Keine lohnende Route" in trade.format_routes([])


# ---- UEX-Zwischenspeicher -------------------------------------------------------

def test_market_cache_ttl_refresh_and_offline_fallback(tmp_path):
    calls = []

    def fetch(name):
        calls.append(name)
        return [{"name": name, "n": len(calls)}]

    m = trade.load_market(tmp_path, fetch=fetch, now=NOW)
    assert len(calls) == 3 and not m["stale"]
    trade.load_market(tmp_path, fetch=fetch, now=NOW + 10 * 60)
    assert len(calls) == 3  # Zwischenspeicher noch frisch
    trade.load_market(tmp_path, fetch=fetch, now=NOW + 10 * 60, refresh=True)
    assert len(calls) == 6

    def down(name):
        raise urllib.error.URLError("offline")

    m = trade.load_market(tmp_path, fetch=down, now=NOW + 5 * HOUR)
    assert m["stale"] == list(trade.ENDPOINTS) and m["vehicles"][0]["n"] == 6
    with pytest.raises(trade.MarketError):
        trade.load_market(tmp_path / "empty", fetch=down, now=NOW)


# ---- Befehl ---------------------------------------------------------------------

class Args:
    def __init__(self, **kw):
        self.__dict__.update(dict(capital=None, scu=None, ship=None, at=None, system=None, all_systems=False,
                                  max_age=0, near_first=False, limit=10, refresh=False, offline=True, addr=None), **kw)


def test_trade_command_with_ship_and_location(monkeypatch, capsys):
    m = market([price(1, "Gold", buy=1000, scu_buy=500), price(4, "Gold", sell=1500, scu_sell=900),
                price(1, "Spice", buy=1000, scu_buy=500), price(5, "Spice", sell=9000)])
    monkeypatch.setattr(trade, "load_market", lambda *a, **k: m)
    code = asyncio.run(cli.cmd_trade(Args(capital=100_000, ship="Cutlass Black",
                                          at="Stanton System > Stanton > microTech > Port Tressler")))
    out = capsys.readouterr().out
    assert code == 0
    assert "46 SCU (Drake Cutlass Black)" in out and "System Stanton" in out
    assert "Gold" in out and "Spice" not in out  # Pyro nur mit --all-systems
    assert "UEX Corp" in out and "Ohne Gewähr" in out
    asyncio.run(cli.cmd_trade(Args(capital=100_000, ship="Cutlass Black", all_systems=True,
                                   at="Stanton System › Stanton › microTech › Port Tressler")))
    assert "Spice" in capsys.readouterr().out


def test_trade_command_reports_missing_inputs(monkeypatch, capsys):
    monkeypatch.setattr(trade, "load_market", lambda *a, **k: market([]))
    assert asyncio.run(cli.cmd_trade(Args(capital=1000, ship="Unknown Ship 9000"))) == 1
    out = capsys.readouterr().out
    assert "Frachtraum" in out and "Unknown Ship 9000" in out
    assert asyncio.run(cli.cmd_trade(Args(scu=10))) == 1
    assert "Kapital" in capsys.readouterr().out


def test_ssl_context_falls_back_to_distribution_bundle(monkeypatch, tmp_path):
    import ssl
    from pathlib import Path
    real = next((p for p in trade.CA_BUNDLES if Path(p).is_file()), None)
    if real is None:
        pytest.skip("keine Zertifikatsdatei einer Linux-Distribution vorhanden")
    # wie im gepackten Programm auf Arch/Fedora: OpenSSL findet am eingebauten Ort keine Stammzertifikate
    monkeypatch.setattr(trade.ssl, "create_default_context", lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    ctx = trade._ssl_context(bundles=(str(tmp_path / "missing.crt"), real))
    assert ctx.cert_store_stats()["x509_ca"] > 0
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
