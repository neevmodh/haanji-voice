"""The website: every page shares one look, its 3D objects and their still pictures exist, what it says about the ten
specialists is what the code does, and nothing on it depends on motion or on WebGL."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from html import unescape
from pathlib import Path
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from haanji.api import app
from haanji.dialogue import playbooks
from haanji.dialogue.specialists import ABOUT, SPECIALISTS

ROOT = Path(__file__).resolve().parents[1]
PAGES = {"/": "site/index.html", "/specialists": "site/specialists.html", "/how": "site/how.html", "/trust": "site/trust.html",
         "/attack": "site/attack.html", "/insights": "site/insights.html", "/call": "frontend/index.html", "/calls": "frontend/calls.html",
         "/desk": "frontend/desk.html", "/dashboard": "frontend/dashboard.html", "/staff": "frontend/staff.html",
         "/engineer": "frontend/engineer.html", "/knowledge": "frontend/knowledge.html"}
TEXT = {route: (ROOT / file).read_text(encoding="utf-8") for route, file in PAGES.items()}
CSS = (ROOT / "site/assets/site.css").read_text()
node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def engine(*args) -> dict:
    out = subprocess.run(["node", "tests/js/stage.mjs", *args], cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.mark.parametrize("route", PAGES)
def test_every_page_and_every_file_it_uses_is_served(client, route):
    assert client.get(route).status_code == 200
    for link in set(re.findall(r'(?:src|href)="(/(?:assets|static)/[^"?#$]+)"', TEXT[route])) | set(re.findall(r"url\((/assets/[^)]+)\)", TEXT[route])):
        assert client.get(link).status_code == 200, link


@pytest.mark.parametrize("route", PAGES)
def test_every_page_links_to_real_pages_and_real_places(route):
    ids = {r: set(re.findall(r'\bid="([\w-]+)"', t)) for r, t in TEXT.items()}
    for link in re.findall(r'<a [^>]*href="([^"]+)"', TEXT[route]):
        if link.startswith("http"):
            continue
        path, _, anchor = link.partition("#")
        path = path.split("?")[0] or route
        assert path in PAGES, link
        assert not anchor or anchor in ids[path] or anchor.startswith("${"), link


@node
@pytest.mark.parametrize("route", PAGES)
def test_every_page_has_a_3d_object_with_a_still_picture_behind_it(route):
    shapes, page = engine()["shapes"], TEXT[route]
    used = set(re.findall(r'data-(?:stage|shape)="(\w+)"', page))
    if route != "/insights":              # this page draws its 142 calls instead
        assert used and "/assets/stage.js" in page
    assert used <= set(shapes)
    assert all((ROOT / f"site/assets/obj/{s}.webp").is_file() for s in shapes)
    for tag in re.findall(r'<div class="stage[^>]*>\s*(<img[^>]*>)', page):
        assert re.search(r'alt="[^"]{10,}"', tag)


@node
def test_without_webgl_the_picture_stays_and_nothing_breaks():
    r = engine("nogl")
    assert not r["drawn"] and r["shape"] == "safety"


@node
def test_one_object_melts_into_the_next_and_an_unknown_name_is_ignored():
    r = engine()
    assert r["started"] and r["drawn"] and r["shape"] == "safety" and r["shaders"] == 2 and r["mixes"]


def test_the_specialists_page_says_what_the_code_does():
    page = unescape(TEXT["/specialists"])
    parts = dict(re.findall(r'<section class="beat" id="(\w+)"(.*?)</section>', page, re.S))
    assert list(parts) == list(SPECIALISTS)
    may = {"block_card": "block a card", "unblock_card": "unblock a card", "set_card_channel": "switch online, shop or ATM use on or off",
           "create_lead": "note a request for a call, after a clear yes"}
    for sid, s in SPECIALISTS.items():
        handles, question = ABOUT[sid]
        assert f">{s.name}</h2>" in parts[sid] and handles in parts[sid], sid
        assert unquote(re.search(r'href="/call\?ask=([^"]+)"', parts[sid])[1]) == question
        assert re.search(r"The gate lets it</dt><dd>([^<]+)", parts[sid])[1] == (", ".join(may[a] for a in sorted(s.actions)) or "answer only, no actions")
        assert ("<dt>Asks</dt>" in parts[sid]) == (sid in playbooks.PLAYBOOKS)
        assert f'data-shape="{sid}"' in parts[sid]


def test_the_page_is_whole_without_motion():
    calm = CSS[CSS.index("@media (prefers-reduced-motion: reduce)"):]
    assert "animation: none !important" in calm and "transition: none !important" in calm and "opacity: 1" in calm
    hidden = re.findall(r"^\s*([^{}@]*):not\(\.(?:in|now)\)[^{]*\{[^}]*opacity: (?:0|\.\d+)", CSS, re.M)
    assert hidden and all(".js " in h for h in hidden)      # nothing is hidden unless the script that shows it has started


def test_the_3d_scene_of_the_live_call_only_watches():
    js = (ROOT / "frontend/call-scene.js").read_text()
    assert not re.search(r"fetch\(|getUserMedia|AudioContext|ServerVoice|StreamVoice|\.submit\(|\.click\(", js)
    page = TEXT["/call"]
    assert page.index("/static/app.js") < page.index("/static/call-scene.js") and page.index("/assets/stage.js") < page.index("/static/call-scene.js")


def test_the_142_calls_add_up():
    counts = [int(n) for n in re.findall(r'data-n="(\d+)"', TEXT["/insights"])]
    assert sum(counts) == 142 and len(counts) == 5
