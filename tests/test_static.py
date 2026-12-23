"""Prüfungen ohne laufende Server: Übersetzungen und Favoriten-Konfiguration."""
from __future__ import annotations

import re
from pathlib import Path

from verse_cockpit.panel.server import load_favorites

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/verse_cockpit/panel/static"
TABS = {"flight", "systems", "onfoot"}


def _i18n_blocks() -> dict[str, dict[str, str]]:
    """Liest die Sprachblöcke aus i18n.js: { de: {key: text}, en: {...} }."""
    src = (STATIC / "i18n.js").read_text(encoding="utf-8")
    blocks: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"^\s{2}(\w+): \{(.*?)^\s{2}\}", src, re.S | re.M):
        blocks[m.group(1)] = dict(re.findall(r'"([\w.]+)":\s*"((?:[^"\\]|\\.)*)"', m.group(2)))
    return blocks


def _used_keys() -> set[str]:
    keys: set[str] = set()
    for page in STATIC.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        keys |= set(re.findall(r'\bt\("([\w.]+)"', html))
        keys |= set(re.findall(r'data-i18n(?:-\w+)?="([\w.]+)"', html))
        keys |= set(re.findall(r'\["\w+", "(\w+\.[\w.]+)"\]', html))  # Tabellen wie POWER = [["engines", "sy.engines"], …]
    return {k for k in keys if not k.endswith(".")}  # "res." + status usw. werden zur Laufzeit zusammengesetzt


def test_languages_have_same_keys():
    blocks = _i18n_blocks()
    assert set(blocks) >= {"de", "en"}
    de, en = blocks["de"], blocks["en"]
    assert len(de) > 100, "i18n.js nicht erkannt"
    assert sorted(set(de) - set(en)) == []
    assert sorted(set(en) - set(de)) == []


def test_placeholders_match_between_languages():
    blocks = _i18n_blocks()
    wrong = [k for k, text in blocks["de"].items()
             if set(re.findall(r"\{(\w+)\}", text)) != set(re.findall(r"\{(\w+)\}", blocks["en"].get(k, "")))]
    assert wrong == []


def test_every_used_key_exists():
    de = _i18n_blocks()["de"]
    assert sorted(_used_keys() - set(de)) == []


def test_favorites_config_is_valid():
    favs = load_favorites(ROOT / "config/panel.toml")
    assert favs, "keine Favoriten geladen"
    for f in favs:
        assert re.fullmatch(r"[a-z][A-Za-z_]*", f["action"]), f  # z. B. v_lights, mobiglas, toggleEquipHelmet
        assert set(f["tabs"]) <= TABS, f
        label = f["label"]
        assert isinstance(label, str) or {"de", "en"} <= set(label), f
    keys = [f["key"] for f in favs if f["key"]]
    assert len(keys) == len(set(keys)), "doppelte Tasten in config/panel.toml"
    for tab in TABS:
        assert any(tab in f["tabs"] for f in favs), f"kein Favorit im Tab {tab}"


def test_tab_accepts_text_or_list(tmp_path):
    toml = tmp_path / "panel.toml"
    toml.write_text('[[favorite]]\naction = "v_a"\ntab = "flight"\n\n'
                    '[[favorite]]\naction = "v_b"\ntab = ["flight", "systems"]\n\n'
                    '[[favorite]]\naction = "v_c"\n\n'
                    '[[favorite]]\naction = "v_d"\ntab = ["flight", "quantum", "pilot"]\n', encoding="utf-8")
    # frühere Tab-Namen (bis 0.5.1) werden umgesetzt, doppelte entfallen
    assert [f["tabs"] for f in load_favorites(toml)] == [["flight"], ["flight", "systems"], [], ["flight", "onfoot"]]


def test_alarm_texts_and_config():
    from verse_cockpit.panel.server import ALARM_DEFAULTS, load_alarms
    blocks = _i18n_blocks()
    for lang in ("de", "en"):
        missing = [k for k in ALARM_DEFAULTS if f"alarm.{k}" not in blocks[lang]]
        assert missing == [], (lang, missing)
    assert load_alarms(ROOT / "config/panel.toml") == ALARM_DEFAULTS  # Beispielwerte = Defaults


def test_alarm_config_ignores_bad_values(tmp_path):
    from verse_cockpit.panel.server import ALARM_DEFAULTS, load_alarms
    toml = tmp_path / "panel.toml"
    toml.write_text('[alarms]\nhunger = 0\nthirst = "viel"\nmissile = false\nshields = -5\nunknown = 3\ncrimestat = 1\n',
                    encoding="utf-8")
    got = load_alarms(toml)
    assert (got["hunger"], got["missile"]) == (0, False)
    assert (got["thirst"], got["shields"], got["crimestat"]) == (ALARM_DEFAULTS["thirst"], ALARM_DEFAULTS["shields"], True)
    assert "unknown" not in got
    assert load_alarms(tmp_path / "missing.toml") == ALARM_DEFAULTS


def test_linux_launcher_starts_program_next_to_it_in_a_terminal():
    import configparser
    cp = configparser.ConfigParser(interpolation=None, strict=True)
    cp.optionxform = str
    cp.read(ROOT / "packaging" / "verse-cockpit.desktop", encoding="utf-8")
    entry = cp["Desktop Entry"]
    assert entry["Type"] == "Application" and entry["Terminal"] == "true"
    assert entry["Exec"].endswith("%k") and "exec ./verse-cockpit" in entry["Exec"]
