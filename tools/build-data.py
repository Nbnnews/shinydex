"""Régénère data.json (espèces + jeux) avec le code même de index.html.

Usage : pip install playwright && python tools/build-data.py [dossier_cache]
La page est ouverte dans Chrome sans data.json ; ses requêtes PokeAPI sont servies
depuis le miroir GitHub PokeAPI/api-data. Ensuite, changer DATA_V dans index.html.
"""
import asyncio, json, pathlib, re, sys, tempfile, urllib.request
from concurrent.futures import ThreadPoolExecutor
from playwright.async_api import async_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import availability

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
SRC = "https://raw.githubusercontent.com/PokeAPI/api-data/master/data/api/v2/"
pool = ThreadPoolExecutor(16)

def load(path):
    f = CACHE / path / "index.json"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(urllib.request.urlopen(SRC + path + "/index.json", timeout=60).read())
    return f.read_text(encoding="utf-8")

async def main():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome")
        pg = await (await b.new_context(bypass_csp=True)).new_page()
        async def route(r):
            u = r.request.url
            m = re.search(r"/api/v2/([^?]+?)/?(\?|$)", u)
            if m:
                body = await asyncio.get_running_loop().run_in_executor(pool, load, m.group(1))
                await r.fulfill(body=body, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"})
            elif u == "https://build.test/":
                await r.fulfill(body=html, content_type="text/html; charset=utf-8")
            elif u.startswith("https://build.test/"):
                await r.fulfill(status=404, body="")
            else:
                await r.abort()
        await pg.route("**/*", route)
        await pg.goto("https://build.test/")
        await pg.wait_for_function("(() => { try { const c = JSON.parse(localStorage.getItem('pokedex-shiny.cache.v3')); return c && c.complete && c.meta; } catch (e) { return false; } })()", timeout=300000)
        c = json.loads(await pg.evaluate("localStorage.getItem('pokedex-shiny.cache.v3')"))
        await b.close()
    out = {"total": c["total"], "ex": c["ex"], "species": c["species"], "meta": c["meta"]}
    get = lambda path: json.loads(load(path))
    paths = [q for v in out["species"].values() if v["id"] < 2000000 for q in ("pokemon/%d" % v["id"], "pokemon/%d/encounters" % v["id"])]
    list(pool.map(load, paths))
    availability.compute(out, get)
    (ROOT / "data.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(c["total"], "espèces,", len(c["species"]), "entrées,", len(c["meta"]), "groupes de jeux :", [m["k"] for m in c["meta"]])

asyncio.run(main())
