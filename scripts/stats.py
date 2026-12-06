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
ANTON = TTFont(FONTS / "Anton-Regular.ttf")
INTER = TTFont(FONTS / "Inter-Medium.otf")
INTERB = TTFont(FONTS / "Inter-SemiBold.otf")
OR, TXT, MUT, PANEL, INK = "#E8641B", "#EDE6DC", "#A39D94", "#101013", "#0A0A0B"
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
 repositories(ownerAffiliation:OWNER,isFork:false,privacy:PUBLIC,first:100){totalCount nodes{languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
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
    W, H, M = 830, 250, 8
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W+M} {H+M}" role="img" aria-label="Atividade no GitHub: {s["total"]} contribuições públicas nos últimos 12 meses, {s["repos"]} repositórios públicos, sequência atual de {s["cur"]} dias, maior sequência de {s["longest"]} dias."><title>Atividade no GitHub</title>',
           f'<rect x="{M}" y="{M}" width="{W}" height="{H}" fill="{OR}"/><rect x="1" y="1" width="{W-2}" height="{H-2}" fill="{PANEL}" stroke="{TXT}" stroke-width="2"/>',
           f'<path d="{tpath(ANTON, "ÚLTIMOS 12 MESES", 22, 24, 40, 2)}" fill="{OR}"/>']
    cells = [(s["total"], "contribuições públicas"), (s["repos"], "repositórios públicos"),
             (s["cur"], "dias de sequência atual"), (s["longest"], "maior sequência, em dias")]
    for i, (num, lab) in enumerate(cells):
        cx, cy = 24 + (i % 2) * 190, 54 + (i // 2) * 82
        out.append(f'<path d="{tpath(ANTON, str(num), 48, cx, cy+48)}" fill="{TXT}"/>')
        out.append(f'<path d="{tpath(INTER, lab, 12.5, cx, cy+70)}" fill="{MUT}"/>')
    out.append(f'<rect x="418" y="24" width="2" height="{H-48}" fill="#2A2A30"/>')
    out.append(f'<path d="{tpath(ANTON, "LINGUAGENS", 22, 444, 40, 2)}" fill="{OR}"/>')
    if not s["langs"]:
        out.append(f'<path d="{tpath(INTER, "Ainda sem código público para contar.", 14, 444, 90)}" fill="{MUT}"/>')
    shades = [OR, "#F27B35", "#C95417", "#A64513", "#7E350F"]
    for i, (n, pct) in enumerate(s["langs"]):
        y = 66 + i * 32; bw = max(4, 220 * pct / 100)
        out.append(f'<path d="{tpath(INTERB, n, 13, 444, y+12)}" fill="{TXT}"/>')
        out.append(f'<rect x="548" y="{y}" width="220" height="14" fill="#1A1A1E"/><rect x="548" y="{y}" width="{fmt(bw)}" height="14" fill="{shades[i]}"/>')
        out.append(f'<path d="{tpath(INTER, "%.0f%%" % pct, 12, 548 + 228, y+12)}" fill="{MUT}"/>')
    date = datetime.date.today().strftime("%d/%m/%Y")
    out.append(f'<path d="{tpath(INTER, "Atualizado em " + date + ". Contagem só de atividade pública.", 11.5, 24, H-12)}" fill="#6E6E76"/>')
    out.append("</svg>")
    return "".join(out)

if __name__ == "__main__":
    if sys.argv[1] == "--mock": user = mock()
    else: user = fetch(sys.argv[1])
    Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[2]).write_text(render(compute(user)), encoding="utf-8")
    print("stats.svg gerado")
