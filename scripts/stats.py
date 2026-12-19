"""Gera dist/stats.svg com dados reais da API do GitHub (sem servicos de terceiros).

Uso no workflow: python scripts/stats.py <usuario> dist/stats.svg
Teste local sem rede: python scripts/stats.py --mock dist/stats.svg
"""
import sys, os, json, datetime, urllib.request
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

FONTS = Path(__file__).parent / "fonts"
INTER = TTFont(FONTS / "Inter-Medium.otf")
OR, TXT, MUT, PANEL = "#E8641B", "#F3EDE4", "#A79E93", "#0C0B0B"
fmt = lambda v: ("%.1f" % v).rstrip("0").rstrip(".")

def width(f, text, size, ls=0):
    cm, hm, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return sum(hm[cm.get(ord(c), cm[ord("?")])][0] for c in text) * size / upm + ls * len(text)

def tpath(f, text, size, x, y, ls=0):
    cm, gs, hm, upm = f.getBestCmap(), f.getGlyphSet(), f["hmtx"], f["head"].unitsPerEm
    s, cx, out = size / upm, x, []
    for c in text:
        g = cm.get(ord(c), cm[ord("?")]); pen = SVGPathPen(gs, ntos=fmt)
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, cx, y)))
        out.append(pen.getCommands()); cx += hm[g][0] * s + ls
    return " ".join(out)

QUERY = """query($login:String!){user(login:$login){
 repositories(ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,first:100){totalCount nodes{languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
 contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""

def fetch(login):
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": "bearer " + os.environ["GH_TOKEN"], "User-Agent": "profile-stats"})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    if "errors" in data: raise RuntimeError(data["errors"])
    return data["data"]["user"]

def mock():
    days = [{"date": (datetime.date.today() - datetime.timedelta(days=i)).isoformat(), "count": 0} for i in range(364, -1, -1)]
    for i in range(len(days)):
        if i % 3 != 0 and i > 200: days[i]["count"] = 2
    return {"repositories": {"totalCount": 9, "nodes": [{"languages": {"edges": [
        {"size": 5200, "node": {"name": "JavaScript"}}, {"size": 3100, "node": {"name": "HTML"}},
        {"size": 1800, "node": {"name": "CSS"}}, {"size": 600, "node": {"name": "TypeScript"}}]}}]},
        "contributionsCollection": {"contributionCalendar": {"totalContributions": 143,
        "weeks": [{"contributionDays": [{"date": d["date"], "contributionCount": d["count"]} for d in days]}]}}}

def compute(u):
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = sorted((d for w in cal["weeks"] for d in w["contributionDays"]), key=lambda d: d["date"])
    today = datetime.date.today().isoformat()
    days = [d for d in days if d["date"] <= today]
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] > 0 else 0
        longest = max(longest, run)
    cur, seq = 0, list(reversed(days))
    if seq and seq[0]["contributionCount"] == 0: seq = seq[1:]  # hoje ainda pode estar vazio
    for d in seq:
        if d["contributionCount"] > 0: cur += 1
        else: break
    langs = {}
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    tot = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:5]
    return dict(total=cal["totalContributions"], repos=u["repositories"]["totalCount"], cur=cur, longest=longest,
                langs=[(n, s / tot * 100) for n, s in top])

def render(s):
    W, H, M = 846, 236, 36
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="Atividade no GitHub: {s["total"]} contribuições públicas nos últimos 12 meses, {s["repos"]} repositórios públicos, sequência atual de {s["cur"]} dias, maior sequência de {s["longest"]} dias."><title>Atividade no GitHub</title>',
           f'<rect width="{W}" height="{H}" fill="{PANEL}"/>']
    cells = [(s["total"], "contribuições em 12 meses"), (s["repos"], "repositórios públicos"),
             (s["cur"], "dias seguidos agora"), (s["longest"], "dias na maior sequência")]
    for i, (num, lab) in enumerate(cells):
        x = M + i * 200
        out.append(f'<path d="{tpath(INTER, str(num), 46, x, 78, -1.5)}" fill="{TXT}"/>')
        out.append(f'<path d="{tpath(INTER, lab, 13, x, 104)}" fill="{MUT}"/>')
    # Barra unica com a proporcao de cada linguagem e a legenda logo abaixo.
    shades = [OR, "#F4A56F", "#A64513", "#EDE6DC", "#6E6E76"]
    total = sum(p for _, p in s["langs"]) or 1
    x, lx = M, M
    for i, (n, pct) in enumerate(s["langs"]):
        bw = (W - 2 * M) * pct / total
        out.append(f'<rect x="{fmt(x)}" y="146" width="{fmt(max(bw - 2, 1))}" height="8" fill="{shades[i]}"/>')
        x += bw
        label = "%s %s" % (n, "<1%" if pct < 1 else "%.0f%%" % pct)
        out.append(f'<rect x="{fmt(lx)}" y="178" width="10" height="10" fill="{shades[i]}"/>')
        out.append(f'<path d="{tpath(INTER, label, 13, lx + 18, 188)}" fill="{TXT}"/>')
        lx += width(INTER, label, 13) + 44
    if not s["langs"]:
        out.append(f'<path d="{tpath(INTER, "Ainda sem código público para contar.", 13, M, 160)}" fill="{MUT}"/>')
    out.append("</svg>")
    return "".join(out)

if __name__ == "__main__":
    if sys.argv[1] == "--mock": user = mock()
    else: user = fetch(sys.argv[1])
    Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[2]).write_text(render(compute(user)), encoding="utf-8")
    print("stats.svg gerado")
