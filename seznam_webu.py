#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vygeneruje seznam webů podporovaných yt-dlp (weby.json) pro TV Downloader.
U každého webu: název, domény a zda podporuje přihlášení jménem a heslem.
Použití:  python3 seznam_webu.py [výstup.json]
"""
import json
import re
import sys

TLD = (r"(?:com|net|org|tv|cz|sk|de|fr|it|es|pl|ru|jp|uk|co|io|be|nl|at|ch|hu|se|no|dk|fi|br|ar|"
       r"mx|in|au|ca|us|me|fm|to|ly|gg|cc|info|eu|ro|bg|hr|si|rs|gr|pt|ie|kr|cn|tw|hk|ua|by|lt|lv|"
       r"ee|is|nz|za|il|tr|vn|th|ph|id|my|sg|video|live|media|news|app|pro|xyz|site|online|world|"
       r"one|cloud|ai|bz|la|ws|su|kz|az|ge|am|md|ba|mk|al|lu|li|mt|cy|ma|eg|ng|ke|pe|cl|ve|uy|py|"
       r"bo|ec|pk|bd|lk|np|ir|iq|sa|ae|qa)")
DOM = re.compile(r"((?:[a-z0-9-]+\.)+" + TLD + r")(?![a-z0-9.-]*[a-z0-9])")
SIMPLE = re.compile(r"\(\?:([a-z0-9\-|\\.]+)\)(\?)?")
ADULT = ("porn", "xxx", "sex", "hentai", "xhamster", "tube8", "youporn", "redtube", "spankbang",
         "eporner", "tnaflix", "xnxx", "xvideos", "beeg", "motherless", "cam4", "camsoda",
         "chaturbate", "stripchat", "bongacams", "erome", "nuvid", "drtuber", "4tube", "fux",
         "slutload", "thisvid", "vporn", "peekvids", "playvids", "manyvids", "onlyfans", "fansly",
         "rule34", "eroprofile", "iwara", "camtube", "myfreecams", "livejasmin", "txxx")


def _clean(p):
    p = p.lower()
    p = p.replace(r"\.[a-z]{2,3}", r"\.com").replace(r"\.[a-z]{2,}", r"\.com")
    p = re.sub(r"\(\?p<[a-z_0-9]+>", "(?:", p)
    p = re.sub(r"\(\?:\[\^/\]\+\\\.\)\?|\(\?:\[\^\./\]\+\\\.\)\?|\(\?:\[a-z0-9-]+\\\.\)\?", "", p)
    p = re.sub(r"\(\?:www\\\.\)\?|\(\?:www\\\.\|m\\\.\)\?|\(\?:m\\\.\)\?", "", p)
    return p


def _expand(p, limit=40):
    out = [p]
    for _ in range(6):
        nxt, changed = [], False
        for s in out:
            m = SIMPLE.search(s)
            if not m:
                nxt.append(s)
                continue
            changed = True
            alts = m.group(1).split("|") + ([""] if m.group(2) else [])
            nxt += [s[:m.start()] + a + s[m.end():] for a in alts]
        out = nxt[:limit]
        if not changed:
            break
    return out


def _domains(ie):
    pats = ie._VALID_URL if isinstance(ie._VALID_URL, (list, tuple)) else [ie._VALID_URL]
    doms = []
    for p in pats:
        for v in _expand(_clean(p)):
            v = v.replace("\\.", ".").replace("\\", "")
            for d in DOM.findall(v):
                d = re.sub(r"^(www|m|player|embed|api|static|cdn)\.", "", d)
                if len(d) >= 4 and not d.startswith("-") and d not in doms:
                    doms.append(d)
    return doms


def build():
    import yt_dlp
    from yt_dlp.extractor import gen_extractor_classes
    groups = {}
    for ie in gen_extractor_classes():
        if ie.IE_NAME == "generic" or not getattr(ie, "_VALID_URL", None) or not ie.working():
            continue
        try:
            ages = [t.get("info_dict", {}).get("age_limit", 0) or 0
                    for t in ie.get_testcases(include_onlymatching=False)]
            if ages and min(ages) >= 18:
                continue
        except Exception:
            pass
        doms = _domains(ie)
        if not doms:
            continue
        blob = (ie.IE_NAME + " " + " ".join(doms)).lower()
        if any(w in blob for w in ADULT):
            continue
        key = ie.IE_NAME.split(":")[0].lower()
        g = groups.setdefault(key, {"names": [], "domains": [], "login": False})
        g["names"].append(ie.IE_NAME.split(":")[0])
        g["domains"] += [d for d in doms if d not in g["domains"]]
        g["login"] |= bool(getattr(ie, "_NETRC_MACHINE", None))

    # sloučit pod-extraktory (YoutubeTab, TwitchVod…) s hlavní položkou
    for key in sorted(groups, key=len):
        if key not in groups:
            continue
        for other in [k for k in list(groups) if k != key and k.startswith(key)]:
            if set(groups[other]["domains"]) & set(groups[key]["domains"]):
                g = groups.pop(other)
                groups[key]["domains"] += [d for d in g["domains"] if d not in groups[key]["domains"]]
                groups[key]["login"] |= g["login"]

    sites = []
    for g in groups.values():
        name = min(g["names"], key=len)
        if name.islower():
            name = name[:1].upper() + name[1:]
        sites.append({"name": name, "domains": g["domains"][:6], "login": g["login"]})
    sites.sort(key=lambda s: s["name"].lower())
    return {"yt_dlp": yt_dlp.version.__version__, "sites": sites}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "weby.json"
    data = build()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(data['sites'])} webů ({sum(s['login'] for s in data['sites'])} s přihlášením), "
          f"yt-dlp {data['yt_dlp']} → {path}")


if __name__ == "__main__":
    main()
