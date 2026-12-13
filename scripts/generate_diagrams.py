"""Writes docs/diagrams/architecture.drawio (9 pages). Run: python scripts/generate_diagrams.py
Export: draw.io -x -f png -p <page> -o docs/diagrams/<n>.png docs/diagrams/architecture.drawio
"""

import pathlib
from xml.sax.saxutils import escape

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "diagrams" / "architecture.drawio"

# One color meaning on every page
OURS = "#D9480F"  # built in this repo
SAAS = "#1C7ED6"  # outside sources and services (OSM, Wikidata, websites, DNS)
DATA = "#2B8A3E"  # data stores and queues
INFRA = "#495057"  # hosting, CI, network
GREY = "#868E96"
FILL = {OURS: "#FFF4E6", SAAS: "#E7F5FF", DATA: "#EBFBEE", INFRA: "#F1F3F5"}


class Page:
    def __init__(self, key, name, w=1500, h=900):
        self.key, self.name, self.w, self.h = key, name, w, h
        self.cells, self.n = [], 1

    def id(self):
        self.n += 1
        return f"{self.key}{self.n}"

    def add(self, style, value="", x=0, y=0, w=120, h=60, parent="1", edge=False, src=None, tgt=None, points=None):
        cid = self.id()
        a = f'id="{cid}" value="{escape(value, {chr(34): "&quot;"})}" style="{style}" parent="{parent}"'
        if edge:
            a += ' edge="1"' + (f' source="{src}"' if src else "") + (f' target="{tgt}"' if tgt else "")
            pts = ""
            if points:
                pts = '<Array as="points">' + "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in points) + "</Array>"
            geo = f'<mxGeometry relative="1" as="geometry">{pts}</mxGeometry>'
        else:
            a += ' vertex="1"'
            geo = f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
        self.cells.append(f"<mxCell {a}>{geo}</mxCell>")
        return cid

    def title(self, text, sub=""):
        self.add("text;html=1;fontSize=20;fontStyle=1;align=left;verticalAlign=middle;", text, 40, 16, 900, 32)
        if sub:
            self.add(
                "text;html=1;fontSize=12;fontColor=#495057;align=left;verticalAlign=middle;", sub, 40, 46, 1100, 22
            )

    def icon(self, shape, label, x, y, color, w=54, h=54):
        return self.add(
            f"shape={shape};html=1;fillColor={color};strokeColor=none;verticalLabelPosition=bottom;"
            "verticalAlign=top;align=center;fontSize=11;whiteSpace=wrap;labelWidth=130;",
            label,
            x,
            y,
            w,
            h,
        )

    def box(self, label, x, y, w, h, color, bold=False, size=12):
        return self.add(
            f"rounded=1;arcSize=8;html=1;whiteSpace=wrap;fillColor={FILL.get(color, '#FFFFFF')};strokeColor={color};"
            f"strokeWidth=1.5;fontSize={size};{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def db(self, label, x, y, w=110, h=70, color=DATA):
        return self.add(
            f"shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=10;html=1;whiteSpace=wrap;fillColor={FILL[color]};"
            f"strokeColor={color};strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def queue(self, label, x, y, w=120, h=44):
        return self.add(
            f"shape=mxgraph.basic.layered_rect;dx=8;html=1;whiteSpace=wrap;fillColor={FILL[DATA]};strokeColor={DATA};"
            "strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def group(self, label, x, y, w, h, color, dashed=True):
        return self.add(
            f"rounded=1;arcSize=3;html=1;fillColor=none;{'dashed=1;' if dashed else ''}strokeColor={color};strokeWidth=2;"
            f"verticalAlign=top;align=left;spacingLeft=10;spacingTop=4;fontStyle=1;fontColor={color};fontSize=12;",
            label,
            x,
            y,
            w,
            h,
        )

    def person(self, label, x, y):
        return self.add(
            "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;outlineConnect=0;fontSize=12;"
            "strokeColor=#343A40;fillColor=#FFFFFF;",
            label,
            x,
            y,
            30,
            56,
        )

    def arrow(self, s, t, label="", color=GREY, dashed=False, points=None, both=False):
        return self.add(
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor={color};strokeWidth=1.5;"
            f"fontSize=10;labelBackgroundColor=#FFFFFF;{'dashed=1;' if dashed else ''}{'startArrow=block;startFill=1;' if both else ''}",
            label,
            edge=True,
            src=s,
            tgt=t,
            points=points,
        )

    def text(self, label, x, y, w=300, h=24, size=11, bold=False, color="#212529", align="left"):
        return self.add(
            f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=middle;fontSize={size};fontColor={color};"
            f"{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def legend(self, x, y):
        self.text("Legend", x, y, 120, 20, 12, True)
        for i, (c, t) in enumerate(
            [
                (OURS, "Built in this repo"),
                (SAAS, "Outside source / service"),
                (DATA, "Data store / queue"),
                (INFRA, "Hosting / CI"),
            ]
        ):
            self.add(
                f"rounded=1;html=1;fillColor={FILL[c]};strokeColor={c};strokeWidth=1.5;", "", x, y + 26 + i * 22, 16, 14
            )
            self.text(t, x + 24, y + 21 + i * 22, 170, 22, 11)

    def xml(self):
        body = '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(self.cells)
        return (
            f'<diagram id="{self.key}" name="{escape(self.name)}"><mxGraphModel dx="{self.w}" dy="{self.h}" grid="1" gridSize="10" '
            f'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{self.w}" '
            f'pageHeight="{self.h}" math="0" shadow="0"><root>{body}</root></mxGraphModel></diagram>'
        )


pages = []

# ---------- 1. System context ----------
p = Page("ctx", "1 System context", 1400, 760)
p.title("System context (C4 level 1)", "Who uses the lead list builder and which public sources it reads")
sales = p.person("Sales manager", 100, 200)
admin = p.person("Data admin", 100, 440)
subj = p.person("Contact who opts out", 1250, 470)
sys_ = p.box(
    "<b>Lead List Builder</b><br>collect, crawl, dedupe,<br>validate, score, export", 520, 300, 300, 110, OURS, size=13
)
osm = p.box("<b>OpenStreetMap</b><br>Overpass API, ODbL", 260, 580, 200, 60, SAAS)
wd = p.box("<b>Wikidata</b><br>SPARQL, CC0", 520, 580, 200, 60, SAAS)
web = p.box("<b>Company websites</b><br>robots.txt respected", 780, 580, 200, 60, SAAS)
dns = p.box("<b>DNS</b><br>MX records", 1040, 580, 160, 60, SAAS)
crm = p.box("<b>Excel / CRM</b><br>import of leads.xlsx", 980, 140, 200, 60, SAAS)
p.arrow(sales, sys_, "submits run, downloads Excel", points=[(400, 228), (400, 330)])
p.arrow(admin, sys_, "ICP config, opt-outs, dead letters", points=[(400, 468), (400, 380)])
p.arrow(sys_, osm, "HTTPS POST", points=[(560, 500), (360, 500)])
p.arrow(sys_, wd, "HTTPS POST")
p.arrow(sys_, web, "HTTPS GET, 1 req/s per host", points=[(780, 500), (880, 500)])
p.arrow(sys_, dns, "MX lookup", points=[(800, 470), (1120, 470)])
p.arrow(sys_, crm, "xlsx / csv", points=[(780, 170)])
p.arrow(subj, admin, "objection (GDPR Art. 21)", dashed=True, points=[(1265, 690), (115, 690)])
p.legend(1220, 110)
pages.append(p)

# ---------- 2. Containers ----------
p = Page("con", "2 Containers", 1500, 860)
p.title(
    "Containers (C4 level 2)",
    "Numbers: path of one run. API and worker share only the SQLite control store and the queue",
)
p.group("Lead List Builder (docker compose)", 260, 90, 860, 600, OURS)
api = p.box("<b>API</b><br>FastAPI, OpenAPI 3.1<br>X-API-Key, problem+json", 300, 140, 200, 80, OURS)
q = p.queue("Huey queue (SQLite)<br>3 retries, 60 s delay", 600, 150, 200, 60)
wk = p.box(
    "<b>Worker</b><br>pipeline: collect, crawl, dedupe,<br>merge, score, export<br>+ Chromium for JS sites",
    880,
    130,
    210,
    95,
    OURS,
)
ctl = p.db("<b>Control store</b><br>SQLite WAL<br>runs, suppression", 310, 400, 180, 90)
duck = p.db("<b>Run store</b><br>DuckDB per run<br>raw, crawl queue, cache, leads", 880, 400, 210, 100)
spl = p.box("<b>Splink</b><br>Fellegi-Sunter model<br>on DuckDB", 620, 300, 180, 70, DATA)
files = p.box("leads.xlsx, leads.csv<br>(/data volume)", 880, 580, 210, 50, DATA)
prom = p.box("<b>Prometheus</b><br>/metrics", 320, 580, 160, 50, INFRA)
srcs = p.box("<b>Overpass, Wikidata</b>", 1190, 140, 190, 50, SAAS)
sites = p.box("<b>Company websites</b>", 1190, 330, 190, 50, SAAS)
dns = p.box("<b>DNS</b><br>6. MX lookup :53", 1190, 480, 190, 50, SAAS)
caddy = p.box("<b>Caddy</b> TLS :443", 40, 155, 160, 50, INFRA)
p.arrow(caddy, api, "", INFRA)
p.arrow(api, q, "1. enqueue run", DATA)
p.arrow(q, wk, "2. consume", DATA)
p.arrow(api, ctl, "run status, opt-outs", DATA)
p.arrow(wk, ctl, "state per step", DATA, points=[(985, 260), (560, 260), (560, 445)])
p.arrow(wk, srcs, "3. HTTPS :443", SAAS)
p.arrow(wk, sites, "4. crawl :443", SAAS, points=[(1130, 200), (1130, 355)])
p.arrow(wk, duck, "upsert, queue, cache", DATA)
p.arrow(duck, spl, "5. records", DATA, points=[(850, 430), (850, 335)])
p.arrow(wk, dns, "", SAAS, points=[(1160, 210), (1160, 505)])
p.arrow(duck, files, "7. export", DATA)
p.arrow(prom, api, "scrape", INFRA, dashed=True, points=[(240, 605), (240, 200), (300, 200)])
p.legend(40, 690)
pages.append(p)

# ---------- 3. Deployment ----------
p = Page("dep", "3 Deployment", 1500, 820)
p.title(
    "Cloud / deployment", "Hetzner Cloud VM via Terraform (deploy/terraform). About 5 EUR a month. CI on GitHub Actions"
)
p.group("GitHub", 40, 100, 280, 320, INFRA)
gh = p.icon("mxgraph.azure.github_code", "Private repo", 80, 150, INFRA)
ci = p.icon(
    "mxgraph.azure.automation", "Actions: ruff, mypy, pytest,<br>F1 gate, Trivy,<br>terraform validate", 210, 150, INFRA
)
tf = p.icon("mxgraph.azure.code_file", "terraform apply", 80, 300, INFRA)
p.group("Hetzner Cloud, nbg1", 380, 100, 760, 600, INFRA)
fw = p.box("<b>Firewall</b><br>443 from allowed CIDRs<br>22 from admin /32", 410, 150, 190, 70, INFRA)
p.group("VM cx22: 2 vCPU, 4 GB, Ubuntu 24.04, backups on", 420, 260, 690, 410, INFRA, dashed=False)
cad = p.box("Caddy :443<br>auto TLS", 450, 310, 130, 50, INFRA)
apic = p.box("api :8000", 650, 300, 130, 40, OURS)
wkc = p.box("worker x2 threads<br>+ Chromium", 650, 380, 130, 50, OURS)
vol = p.db("/data volume<br>SQLite + DuckDB<br>exports", 860, 330, 150, 90)
promc = p.box("prometheus :9090", 650, 490, 140, 36, INFRA)
p.text("Only Caddy listens publicly. Outbound: HTTPS to sources and sites, DNS.", 450, 620, 620, 30, 11)
out = p.box("Overpass, Wikidata,<br>websites, DNS", 1210, 380, 190, 60, SAAS)
user = p.icon("mxgraph.azure.user", "Sales, CRM", 1250, 170, GREY, 40, 46)
p.arrow(gh, ci, "push / PR", INFRA)
p.arrow(tf, fw, "creates", INFRA, points=[(108, 450), (360, 450), (360, 185)])
p.arrow(user, fw, "HTTPS + X-API-Key", GREY, points=[(1270, 130), (505, 130)])
p.arrow(fw, cad, "", INFRA)
p.arrow(cad, apic, "", INFRA)
p.arrow(apic, vol, "", DATA)
p.arrow(wkc, vol, "", DATA)
p.arrow(promc, apic, "scrape", INFRA, dashed=True, points=[(620, 508), (620, 320)])
p.arrow(wkc, out, "HTTPS out", SAAS, points=[(820, 405), (820, 560), (1305, 560)])
p.legend(40, 700)
pages.append(p)

# ---------- 4. Data flow ----------
p = Page("flow", "4 Data flow", 1500, 820)
p.title("Data flow", "One run, left to right. Every store is keyed so a rerun upserts instead of duplicating")
src = p.box("<b>Sources</b><br>OSM, Wikidata, CSV", 40, 160, 160, 60, SAAS)
raw = p.db("raw_companies<br>PK source:source_id", 250, 150, 160, 80)
norm = p.box("<b>normalize</b><br>name, domain, E.164,<br>postcode, city", 460, 155, 170, 70, OURS)
cq = p.queue("crawl_tasks<br>pending / done / dead", 690, 160, 170, 60)
cache = p.db("page_cache<br>TTL 7 days", 920, 60, 150, 70)
sites = p.box("<b>Websites</b><br>robots.txt, 1 req/s/host", 1150, 160, 180, 60, SAAS)
facts = p.db("site_facts<br>emails, phones, socials", 920, 260, 170, 80)
dead = p.queue("dead letters<br>last error kept", 690, 300, 170, 50)
spl = p.box("<b>Splink dedupe</b><br>blocking: domain, phone,<br>name prefix", 460, 420, 190, 70, DATA)
clu = p.db("clusters<br>uid to cluster", 250, 420, 150, 70)
merge = p.box("<b>merge</b><br>survivorship + provenance", 250, 590, 180, 60, OURS)
val = p.box("<b>email check</b><br>syntax, MX, disposable,<br>suppression list", 500, 585, 190, 70, OURS)
dns = p.box("DNS MX<br>LRU cache", 500, 720, 190, 40, SAAS)
score = p.box("<b>score</b><br>ICP rules, reasons", 760, 590, 160, 60, OURS)
out = p.box("<b>leads.xlsx / csv</b><br>sources, GDPR sheets", 990, 590, 190, 60, DATA)
p.arrow(src, raw, "1. upsert", SAAS)
p.arrow(raw, norm, "2", OURS)
p.arrow(norm, cq, "3. task per domain", OURS)
p.arrow(cq, sites, "4. fetch", SAAS, points=[(890, 190), (890, 190)])
p.arrow(cq, cache, "hit: skip fetch", DATA, dashed=True, points=[(775, 95)])
p.arrow(sites, facts, "5. extract", SAAS, points=[(1240, 300)])
p.arrow(cq, dead, "fail x3, 403, challenge", "#C92A2A", dashed=True)
p.arrow(norm, spl, "6. companies", DATA)
p.arrow(spl, clu, "7", DATA)
p.arrow(clu, merge, "8", OURS)
p.arrow(facts, merge, "emails, phones", DATA, points=[(1005, 520), (340, 520)])
p.arrow(merge, val, "9", OURS)
p.arrow(val, dns, "", SAAS)
p.arrow(val, score, "10", OURS)
p.arrow(score, out, "11", OURS)
p.legend(1200, 680)
pages.append(p)

# ---------- 5. Sequence ----------
p = Page("seq", "5 Sequence: crawl one site", 1500, 960)
p.title(
    "Sequence: crawl one site, with failure paths",
    "Retries with backoff on 429/5xx; a bot challenge or 403 is skipped, never bypassed; repeated failure goes to dead letters",
)
names = [("Worker", OURS), ("Run store", DATA), ("Robots cache", OURS), ("Host limiter", OURS), ("Website", SAAS)]
for i, (n, c) in enumerate(names):
    p.add(
        f"shape=umlLifeline;perimeter=lifelinePerimeter;whiteSpace=wrap;html=1;container=1;collapsible=0;recursiveResize=0;"
        f"outlineConnect=0;size=40;fillColor={FILL[c]};strokeColor={c};fontStyle=1;fontSize=12;",
        n,
        90 + i * 270,
        80,
        160,
        840,
    )


def m(a, b, y, label, ret=False, color="#212529"):
    xa, xb = 170 + a * 270, 170 + b * 270
    style = (
        "html=1;verticalAlign=bottom;endArrow=open;dashed=1;fontSize=11;strokeColor=#868E96;"
        if ret
        else f"html=1;verticalAlign=bottom;endArrow=block;endFill=1;fontSize=11;strokeWidth=1.2;strokeColor={color};"
    )
    p.cells.append(
        f'<mxCell id="{p.id()}" value="{escape(label)}" style="{style}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
        f'<mxPoint x="{xa}" y="{y}" as="sourcePoint"/><mxPoint x="{xb}" y="{y}" as="targetPoint"/></mxGeometry></mxCell>'
    )


m(0, 1, 150, "1. next pending task (domain, attempts < 3)")
m(0, 1, 180, "2. page in cache (TTL 7 d)? no", ret=True)
m(0, 2, 215, "3. allowed(url)?")
m(2, 4, 245, "GET /robots.txt (once per host)")
m(4, 2, 275, "200: rules, Crawl-delay", ret=True)
m(0, 3, 310, "4. wait(host, max(1 s, Crawl-delay))")
m(0, 4, 345, "5. GET / (10 s timeout, 2 MB cap)")
p.add(
    "shape=umlFrame;whiteSpace=wrap;html=1;width=120;height=24;strokeColor=#C92A2A;fontStyle=1;fontColor=#C92A2A;",
    "retry path",
    70,
    365,
    1380,
    150,
)
m(4, 0, 395, "503", ret=True)
m(0, 3, 425, "6. backoff 1 s x 2^n + jitter, wait host slot", color="#C92A2A")
m(0, 4, 455, "7. GET / again (3 tries in total)", color="#C92A2A")
m(4, 0, 490, "200 html", ret=True)
p.add(
    "shape=umlFrame;whiteSpace=wrap;html=1;width=120;height=24;strokeColor=#C92A2A;fontStyle=1;fontColor=#C92A2A;",
    "blocked path",
    70,
    530,
    1380,
    110,
)
m(4, 0, 560, "403 or challenge page (captcha, cf-challenge)", ret=True)
m(0, 1, 595, "8b. status dead, last_error kept. No retry, no bypass", color="#C92A2A")
p.text(
    "After 3 failed attempts across runs: status dead. `leadlist dead-letters --requeue` puts it back.",
    760,
    610,
    680,
    24,
    11,
    color="#C92A2A",
)
p.text("JS app shell (empty #root)? render once in Chromium", 180, 655, 420, 24, 11)
m(0, 4, 700, "9. GET /kontakt, /impressum (same site, max 4 pages)")
m(0, 1, 735, "10. cache pages")
m(0, 1, 770, "11. site_facts (emails, phones, socials), status done")
pages.append(p)

# ---------- 6. Use cases ----------
p = Page("uc", "6 Use cases", 1400, 820)
p.title("Use cases", "Actors and what each can do")
p.group("Lead List Builder", 380, 80, 620, 700, OURS, dashed=False)
uc = lambda t, x, y: p.add(
    "ellipse;whiteSpace=wrap;html=1;fillColor=#FFF4E6;strokeColor=#D9480F;fontSize=11;", t, x, y, 220, 50
)
sm = p.person("Sales manager", 140, 170)
da = p.person("Data admin", 140, 520)
cl = p.person("Client (own list)", 1180, 200)
ds = p.person("Contact who opts out", 1180, 560)
u = {
    k: uc(t, x, y)
    for k, t, x, y in [
        ("run", "Submit a run (sources + ICP)", 420, 110),
        ("dl", "Download Excel / CSV", 420, 190),
        ("status", "Track run status", 420, 270),
        ("icp", "Set ICP scoring rules", 420, 430),
        ("dead", "Review and requeue dead letters", 420, 510),
        ("bench", "Check dedupe accuracy (bench)", 420, 590),
        ("supp", "Add opt-out to suppression list", 420, 670),
        ("clean", "Upload a list to clean and enrich", 720, 190),
        ("get", "Receive deduped, scored list", 720, 270),
        ("object", "Object to processing", 720, 600),
    ]
}
line = lambda a, b: p.add("endArrow=none;html=1;strokeColor=#868E96;strokeWidth=1.2;", "", edge=True, src=a, tgt=b)
for k in ("run", "dl", "status"):
    line(sm, u[k])
for k in ("icp", "dead", "bench", "supp"):
    line(da, u[k])
for k in ("clean", "get"):
    line(cl, u[k])
line(ds, u["object"])
p.add(
    "endArrow=open;dashed=1;html=1;strokeColor=#868E96;fontSize=10;",
    "leads to",
    edge=True,
    src=u["object"],
    tgt=u["supp"],
)
pages.append(p)

# ---------- 7. Modules ----------
p = Page("mod", "7 Modules", 1500, 860)
p.title(
    "Modules and classes (C4 level 4)",
    "Pure functions in the middle, I/O at the edges, one composition point (pipeline.Deps)",
)


def cls(title, members, x, y, color, w=230):
    h = 30 + 18 * len(members)
    c = p.add(
        f"swimlane;fontStyle=1;childLayout=stackLayout;horizontal=1;startSize=26;fillColor={FILL[color]};strokeColor={color};"
        "horizontalStack=0;resizeParent=1;collapsible=0;html=1;fontSize=12;",
        title,
        x,
        y,
        w,
        h,
    )
    p.add(
        "text;html=1;align=left;verticalAlign=top;spacingLeft=6;fontSize=10;whiteSpace=wrap;",
        "<br>".join(members),
        0,
        26,
        w,
        h - 26,
        parent=c,
    )
    return c


entry = p.group("entry points", 40, 90, 1420, 130, INFRA)
cls("api.create_app", ["POST /v1/runs, GET status, export", "X-API-Key, problem+json"], 60, 120, INFRA, 260)
cls("tasks (Huey)", ["run_pipeline: retries=3, 60 s"], 360, 120, INFRA, 240)
cls("cli (Typer)", ["run, suppress, dead-letters, bench"], 640, 120, INFRA, 260)
pipe = cls("pipeline.run(config, Deps)", ["run id = hash(config)", "steps: collect .. export"], 960, 120, OURS, 280)
core = p.group("pure (no I/O)", 40, 260, 900, 240, OURS)
cls(
    "normalize",
    ["normalize_name, name_key", "company_domain (offline PSL)", "normalize_phone (E.164)"],
    60,
    300,
    OURS,
    210,
)
cls(
    "emails.EmailValidator",
    ["check(email, company_domain)", "MxLookup protocol (DnsMx)", "role / personal / unknown"],
    290,
    300,
    OURS,
    210,
)
cls("extract", ["extract_page(html)", "pick_follow_links", "merge_facts"], 520, 300, OURS, 190)
cls("merge + scoring", ["build_leads (survivorship)", "score_lead -> (score, reasons)"], 730, 300, OURS, 190)
cls("models (pydantic DTOs)", ["RawCompany, Company, PageFacts", "EmailCheck, Lead, RunConfig"], 60, 410, OURS, 300)
io = p.group("I/O adapters", 40, 540, 1420, 270, DATA)
cls(
    "sources.SourceClient",
    ["overpass(area, tags)", "wikidata(country, industries)", "retry 429/5xx only"],
    60,
    580,
    DATA,
    230,
)
cls(
    "crawl.Crawler",
    ["RobotsCache, HostLimiter", "Fetcher protocol: HttpFetcher", "retry, cache, dead letters"],
    320,
    580,
    DATA,
    230,
)
cls("browser.BrowserFetcher", ["Playwright Chromium", "JS shells only"], 580, 580, DATA, 210)
cls(
    "dedupe",
    ["find_duplicates -> MatchResult", "splink_clusters (DuckDB)", "rules below 200 rows"],
    820,
    580,
    DATA,
    230,
)
cls("store", ["DataStore (DuckDB per run)", "ControlStore (SQLite WAL)"], 1080, 580, DATA, 230)
cls("export", ["write_xlsx (6 sheets)", "write_csv (UTF-8 BOM)"], 1080, 700, DATA, 230)
p.arrow(pipe, core, "calls", GREY, points=[(1100, 380)])
p.arrow(pipe, io, "uses via Deps", GREY, points=[(1380, 170), (1380, 540)])
pages.append(p)

# ---------- 8. ERD ----------
p = Page("erd", "8 ERD", 1500, 900)
p.title("ERD", "Run store (DuckDB, one file per run) and control store (SQLite, shared)")


def table(title, fields, x, y, color, w=270):
    rh = 22
    t = p.add(
        f"shape=table;startSize=28;container=1;collapsible=0;childLayout=tableLayout;fixedRows=1;rowLines=1;fontStyle=1;align=center;"
        f"resizeLast=1;html=1;strokeColor={color};fillColor={color};fontColor=#FFFFFF;fontSize=12;",
        title,
        x,
        y,
        w,
        28 + rh * len(fields),
    )
    for i, (k, v) in enumerate(fields):
        r = p.add(
            "shape=tableRow;horizontal=0;startSize=0;swimlaneHead=0;swimlaneBody=0;fillColor=#FFFFFF;collapsible=0;dropTarget=0;"
            "points=[[0,0.5],[1,0.5]];portConstraint=eastwest;top=0;left=0;right=0;bottom=0;html=1;",
            "",
            0,
            28 + i * rh,
            w,
            rh,
            parent=t,
        )
        p.add(
            "shape=partialRectangle;connectable=0;fillColor=none;top=0;left=0;bottom=0;right=0;align=left;spacingLeft=6;html=1;fontSize=10;",
            k,
            0,
            0,
            w * 0.45,
            rh,
            parent=r,
        )
        p.add(
            "shape=partialRectangle;connectable=0;fillColor=none;top=0;left=0;bottom=0;right=0;align=left;spacingLeft=6;html=1;fontSize=10;fontColor=#868E96;",
            v,
            w * 0.45,
            0,
            w * 0.55,
            rh,
            parent=r,
        )
    return t


p.group("Run store: data/{run_id}.duckdb", 30, 80, 1000, 790, DATA)
raw = table(
    "raw_companies",
    [
        ("uid", "PK source:source_id"),
        ("source", "osm, wikidata, csv:file"),
        ("source_id", "text"),
        ("payload", "JSON RawCompany"),
        ("license", "ODbL-1.0, CC0-1.0, ..."),
        ("fetched_at", "timestamp"),
    ],
    60,
    130,
    DATA,
)
clu = table("clusters", [("uid", "PK, FK raw_companies"), ("cluster_id", "text")], 60, 400, DATA)
leads = table("leads", [("lead_id", "PK sha1(domain)"), ("payload", "JSON Lead + provenance")], 60, 560, DATA)
ct = table(
    "crawl_tasks",
    [
        ("domain", "PK"),
        ("url", "text"),
        ("status", "pending, done, dead"),
        ("attempts", "int"),
        ("last_error", "text"),
        ("updated_at", "timestamp"),
    ],
    420,
    130,
    DATA,
)
pc = table(
    "page_cache",
    [("url", "PK"), ("status", "int"), ("body", "text"), ("fetched_at", "timestamp, TTL 7 d")],
    420,
    400,
    DATA,
)
sf = table("site_facts", [("domain", "PK, FK crawl_tasks"), ("facts", "JSON PageFacts")], 720, 400, DATA, 280)
p.group("Control store: data/control.sqlite", 1060, 80, 410, 790, INFRA)
table(
    "runs",
    [
        ("run_id", "PK sha256(config)[:12]"),
        ("name", "text"),
        ("state", "queued .. failed"),
        ("step", "text"),
        ("counts", "JSON"),
        ("error", "text"),
        ("config", "JSON RunConfig"),
        ("updated_at", "text"),
    ],
    1090,
    130,
    INFRA,
    350,
)
table("suppression", [("value", "PK email or domain"), ("reason", "text"), ("added_at", "text")], 1090, 400, INFRA, 350)
er = "edgeStyle=entityRelationEdgeStyle;html=1;strokeColor=#495057;strokeWidth=1.2;"
p.add(er + "startArrow=ERmandOne;endArrow=ERzeroToOne;", "", edge=True, src=raw, tgt=clu)
p.add(er + "startArrow=ERmandOne;endArrow=ERzeroToOne;", "", edge=True, src=ct, tgt=sf)
p.add(er + "startArrow=ERoneToMany;endArrow=ERmandOne;", "", edge=True, src=clu, tgt=leads)
p.text("raw_companies.payload.website -> crawl_tasks.domain (registrable domain)", 420, 640, 560, 24, 11)
pages.append(p)

# ---------- 9. States ----------
p = Page("st", "9 States", 1400, 760)
p.title(
    "State machines: run and crawl task",
    "Run: resubmitting a failed config resumes it. Crawl task: dead letters keep their error until requeued",
)
S = lambda t, x, y, final=False: p.add(
    f"rounded=1;arcSize=40;html=1;whiteSpace=wrap;fillColor={'#F1F3F5' if final else '#FFF4E6'};"
    f"strokeColor={'#495057' if final else '#D9480F'};strokeWidth={3 if final else 1.5};fontSize=12;fontStyle=1;",
    t,
    x,
    y,
    130,
    46,
)
p.text("Run", 60, 90, 200, 24, 14, True)
s0 = p.add("ellipse;html=1;fillColor=#212529;strokeColor=none;", "", 60, 192, 22, 22)
rq = S("queued", 130, 180)
rr = S("running<br>(step: collect..export)", 360, 180)
rd = S("done", 640, 110, True)
rf = S("failed", 640, 250)
t = lambda a, b, l, pts=None: p.arrow(a, b, l, "#495057", points=pts)
t(s0, rq, "")
t(rq, rr, "worker picks up")
t(rr, rd, "export written", [(560, 203), (560, 133)])
t(rr, rf, "error (kept)", [(560, 203), (560, 273)])
t(rf, rq, "same config resubmitted<br>or Huey retry (3x)", [(705, 340), (195, 340)])
p.text("Crawl task", 60, 420, 200, 24, 14, True)
s1 = p.add("ellipse;html=1;fillColor=#212529;strokeColor=none;", "", 60, 522, 22, 22)
cp = S("pending<br>attempts n", 130, 510)
cd = S("done", 640, 440, True)
cx = S("dead<br>last_error", 640, 580)
t(s1, cp, "")
t(cp, cd, "site crawled", [(400, 533), (400, 463)])
t(cp, cp, "failure, n+1 < 3", [(195, 480), (260, 480)])
t(cp, cx, "n+1 = 3, or 403 / challenge", [(400, 533), (400, 603)])
t(cx, cp, "dead-letters --requeue", [(705, 680), (195, 680)])
pages.append(p)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(
    '<mxfile host="drawio" type="device">' + "".join(pg.xml() for pg in pages) + "</mxfile>", encoding="utf-8"
)
print("wrote", OUT, len(pages), "pages")
