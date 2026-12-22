"""Calcule, pour chaque entrée, les jeux où le Pokémon existe (e) et ceux où on peut l'y obtenir (a).

e : le jeu contient des données d'attaques pour cette forme (PokeAPI).
a : rencontre ou cadeau dans le jeu pour un membre de la famille (œuf, évolution),
    ou Pokédex régional pour les jeux sans données de rencontre (gen 8 et 9, sauf Épée / Bouclier).
Les deux sont des masques de bits, dans l'ordre de la liste « meta ». nb = 1 : pas d'œuf possible.
"""
import json, re

PARENT = {"the-isle-of-armor": "sword-shield", "the-crown-tundra": "sword-shield", "the-teal-mask": "scarlet-violet",
          "the-indigo-disk": "scarlet-violet", "mega-dimension": "legends-za"}
NO_ENC = {"brilliant-diamond-shining-pearl", "legends-arceus", "scarlet-violet", "legends-za"}
MEGA = {"x-y", "omega-ruby-alpha-sapphire", "sun-moon", "ultra-sun-ultra-moon", "lets-go-pikachu-lets-go-eevee", "legends-za"}
NATIVE = {"alola": {"sun-moon", "ultra-sun-ultra-moon"}, "galar": {"sword-shield"}, "paldea": {"scarlet-violet"}}
REGIONS = ("alola", "galar", "hisui", "paldea")

def num(url): return int(url.strip("/").split("/")[-1])

def compute(data, get):
    S, meta = data["species"], data["meta"]
    keys = [m["k"] for m in meta]; dex = {m["k"]: set(m["d"]) for m in meta}; order = {m["k"]: m["o"] for m in meta}
    ver = {}
    for r in get("version")["results"]:
        v = get("version/%d" % num(r["url"])); g = v["version_group"]["name"]; ver[v["name"]] = PARENT.get(g, g)
    base = {v["b"]: v for v in S.values() if v["id"] == v["b"]}
    sp = {b: get("pokemon-species/%d" % b) for b in base}
    parent = {b: num(s["evolves_from_species"]["url"]) if s["evolves_from_species"] else None for b, s in sp.items()}
    def root(b):
        while parent.get(b): b = parent[b]
        return b
    fam = {}
    for b in base: fam.setdefault(root(b), []).append(b)
    eggs = {r: any(e["name"] not in ("no-eggs", "ditto") for b in l for e in sp[b]["egg_groups"]) for r, l in fam.items()}
    regional = {}                                  # espèce -> régions pour lesquelles elle a une forme
    for v in S.values():
        if v["f"] in REGIONS: regional.setdefault(v["b"], set()).add(v["f"])
    real = [v for v in S.values() if v["id"] < 2000000]
    exist, enc = {}, {}
    for v in real:
        p = get("pokemon/%d" % v["id"])
        ex = {PARENT.get(d["version_group"]["name"], d["version_group"]["name"]) for m in p["moves"] for d in m["version_group_details"]}
        if v["f"] and v["f"] != "female":
            g = get("pokemon-form/%d" % num(p["forms"][0]["url"]))["version_group"]["name"]; g = PARENT.get(g, g)
            since = order.get(g, 0) if g in order else 0
            if v["f"] == "mega": ex = {k for k in MEGA if order[k] >= since and k in exist_base(v, get)}
            elif v["f"] == "gmax": ex = {"sword-shield"}
            else: ex = {k for k in (ex or exist_base(v, get)) if order.get(k, 0) >= since}
        exist[v["id"]] = ex & set(keys)
        s = set()
        for a in get("pokemon/%d/encounters" % v["id"]):
            for d in a["version_details"]:
                if any(e["method"]["name"] != "npc-trade" for e in d["encounter_details"]): s.add(ver.get(d["version"]["name"]))
        enc[v["id"]] = s
    region = lambda v: v["f"] if v["f"] in REGIONS else ""
    famenc = {}                                    # (famille, région) -> jeux avec rencontre
    for v in real: famenc.setdefault((root(v["b"]), region(v)), set()).update(enc[v["id"]])
    for v in real:
        got = set()
        for k in exist[v["id"]]:
            fe = famenc.get((root(v["b"]), region(v)), set())
            if v["f"] == "gmax": ok = True
            elif k == "omega-ruby-alpha-sapphire": ok = k in fe or v["b"] in dex[k]   # données de rencontre incomplètes
            elif k == "brilliant-diamond-shining-pearl": ok = v["b"] in dex[k] or "diamond-pearl" in fe
            elif k in NO_ENC: ok = v["b"] in dex[k] and not (v["s"].startswith("tauros") and not region(v) and k == "scarlet-violet")
            else:
                ok = k in fe
                native = region(v) and k in NATIVE.get(region(v), ())
                if native and v["b"] in dex[k]: ok = True
                if not region(v) and any(k in NATIVE.get(r, ()) for r in regional.get(v["b"], ())): ok = k in enc[v["id"]]
            if ok: got.add(k)
        exbits = sum(1 << i for i, k in enumerate(keys) if k in exist[v["id"]])
        v["e"] = exbits; v["a"] = sum(1 << i for i, k in enumerate(keys) if k in got)
        if not eggs[root(v["b"])]: v["nb"] = 1
        else: v.pop("nb", None)
    for v in S.values():
        if v["id"] >= 2000000:
            o = S[str(v["b"])]
            for q in ("e", "a", "nb"):
                if q in o: v[q] = o[q]

_eb = {}
def exist_base(v, get):
    if v["b"] not in _eb:
        p = get("pokemon/%d" % v["b"])
        _eb[v["b"]] = {PARENT.get(d["version_group"]["name"], d["version_group"]["name"]) for m in p["moves"] for d in m["version_group_details"]}
    return _eb[v["b"]]
