"""Genera el cronograma mensual de la residencia a partir de Notion.

Lee la base "Actividades" y la base "Residentes" con la API de Notion y escribe
una página HTML por mes (actual y siguiente) más index.html.

Uso:
  NOTION_TOKEN=secret_xxx python build.py            # lee Notion
  python build.py --fixture datos.json               # prueba sin conexión
"""
import json, os, sys, html, calendar, urllib.request
from datetime import datetime, date, timedelta, timezone

ACTIVIDADES_DB = "34cce551555e801a89f5eddb66b38c5e"
RESIDENTES_DB = "34cce551555e80a1bc94f304e0c4c8c8"
TZ = timezone(timedelta(hours=-3))  # Buenos Aires
OUT = os.path.dirname(os.path.abspath(__file__))

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes"]
DIAS_C = ["Lun", "Mar", "Mié", "Jue", "Vie"]

# Colores de cada residente (fondo, texto). Si entra alguien nuevo, toma uno de reserva.
COLORES = {
    "Valen":   ("#dbeddb", "#1c3829"),
    "Martina": ("#e8f3d6", "#34481a"),
    "Marti":   ("#e8f3d6", "#34481a"),
    "Vero":    ("#fadec9", "#49290e"),
    "Cata":    ("#fbf0c8", "#4a3a0a"),
    "Fran":    ("#f9dde6", "#4c1f30"),
    "Angie":   ("#e8deee", "#412454"),
    "Edu":     ("#d3e5ef", "#183347"),
    "Cami":    ("#d2ecec", "#173d3d"),
}
RESERVA = [("#eeeae4", "#3d3a35"), ("#e6e6f5", "#2c2c52"), ("#f5e6e6", "#523030"), ("#e4efe9", "#24402f")]
OTROS = ("#efefed", "#5a5853")

ACADEMICAS = {"Ateneo interno", "Comité de tumores", "Clase interna", "Clase facultad",
              "Club de pato", "Club de lectura", "Curso obligatorio", "Reunión",
              "Jornada/Congreso", "Correlación Macro-Micro", "Clase con onco"}
AUSENCIAS = {"Vacaciones", "Rotación externa"}


# ---------------------------------------------------------------- Notion
def notion_query(db, body, token):
    out, cursor = [], None
    while True:
        b = dict(body)
        if cursor:
            b["start_cursor"] = cursor
        req = urllib.request.Request(
            f"https://api.notion.com/v1/databases/{db}/query",
            data=json.dumps(b).encode(), method="POST",
            headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
        out += data["results"]
        if not data.get("has_more"):
            return out
        cursor = data["next_cursor"]


def plain(prop):
    if not prop:
        return ""
    t = prop.get("type")
    if t in ("title", "rich_text"):
        return "".join(x.get("plain_text", "") for x in prop[t])
    if t == "select":
        return (prop["select"] or {}).get("name", "")
    return ""


def fetch(token, desde, hasta):
    people = {}
    for p in notion_query(RESIDENTES_DB, {}, token):
        pr = p["properties"]
        people[p["id"].replace("-", "")] = {"titulo": plain(pr.get("Residente")),
                                            "anio": plain(pr.get("Año de residencia"))}
    body = {"filter": {"and": [
        {"property": "Fecha", "date": {"on_or_before": hasta.isoformat()}},
        {"property": "Fecha", "date": {"on_or_after": (desde - timedelta(days=60)).isoformat()}},
    ]}}
    items = []
    for p in notion_query(ACTIVIDADES_DB, body, token):
        pr = p["properties"]
        f = (pr.get("Fecha") or {}).get("date") or {}
        items.append({
            "actividad": plain(pr.get("Actividad")),
            "clase": plain(pr.get("Clase")),
            "start": f.get("start"), "end": f.get("end"),
            "resp": [r["id"].replace("-", "") for r in (pr.get("Responsable") or {}).get("relation", [])],
            "status": ((pr.get("Status") or {}).get("status") or {}).get("name", ""),
        })
    return people, items


# ---------------------------------------------------------------- datos
def parse(s):
    """Devuelve (fecha local, hora local o None)."""
    if not s:
        return None, None
    if len(s) == 10:
        return date.fromisoformat(s), None
    dt = datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TZ)
    return dt.date(), dt


def nombre(pid, people):
    p = people.get(pid)
    if not p:
        return None
    t = p["titulo"].strip()
    parts = t.split(" ", 1)
    if len(parts) == 2 and parts[0][:1] == "R" and parts[0][1:].isdigit():
        return parts[1], parts[0]
    return t, p.get("anio") or ""


class Mes:
    def __init__(self, year, month, people, items):
        self.y, self.m = year, month
        self.people = people
        first = date(year, month, 1)
        last = date(year, month, calendar.monthrange(year, month)[1])
        self.first, self.last = first, last
        # semanas lunes-viernes que tocan el mes
        start = first - timedelta(days=first.weekday())
        self.weeks = []
        d = start
        while d <= last:
            days = [d + timedelta(days=i) for i in range(5)]
            if any(first <= x <= last for x in days):
                self.weeks.append(days)
            d += timedelta(days=7)
        self.items = []
        for it in items:
            if it.get("status") == "Cancelado":
                continue
            sd, st = parse(it["start"])
            ed, et = parse(it["end"])
            if not sd:
                continue
            ed = ed or sd
            if ed < self.weeks[0][0] or sd > self.weeks[-1][-1]:
                continue
            names = [nombre(r, people) for r in it["resp"]]
            self.items.append(dict(it, sd=sd, st=st, ed=ed, et=et, names=[n for n in names if n]))
        self.weeks = [w for w in self.weeks
                      if any(first <= d <= last and not self.es_feriado(d) for d in w)] or self.weeks

    def es_feriado(self, d):
        return d.weekday() >= 5 or any(i["actividad"] == "Feriado" and i["sd"] <= d <= i["ed"] for i in self.items)

    # residentes que aparecen este mes, ordenados por año
    def residentes(self):
        seen = {}
        for p in self.people.values():
            t = p["titulo"].split(" ", 1)
            if len(t) == 2 and t[0][:1] == "R" and t[0][1:].isdigit():
                seen[t[1]] = t[0]
        return sorted(seen.items(), key=lambda x: (x[1], list(COLORES).index(x[0]) if x[0] in COLORES else 99, x[0]))

    def on(self, d, pred):
        return [i for i in self.items if i["sd"] <= d <= i["ed"] and pred(i)]


def color(n, residentes):
    if n in COLORES:
        return COLORES[n]
    extra = [r for r, _ in residentes if r not in COLORES]
    if n in extra:
        return RESERVA[extra.index(n) % len(RESERVA)]
    return OTROS


def tag(n, res):
    bg, fg = color(n, res)
    return f'<span class="tag" data-n="{html.escape(n)}" style="background:{bg};color:{fg}">{html.escape(n)}</span>'


def tags(names, res):
    return "".join(tag(n, res) for n, _ in names)


def hhmm(dt):
    return f"{dt.hour}:{dt.minute:02d}" if dt else ""


def slot_macro(i):
    c = i["clase"].lower()
    if "mediod" in c:
        return "MD"
    if "mañana" in c or "manana" in c:
        return "MM"
    if "tarde" in c:
        return "MT"
    h = i["st"].hour if i["st"] else 8
    return "MM" if h < 11 else ("MD" if h < 15 else "MT")


def rango(a, b):
    if a == b:
        return f"{DIAS_C[a.weekday()].lower()} {a.day}" if a.weekday() < 5 else f"{a.day}"
    return f"{a.day} al {b.day}" if a.month == b.month else f"{a.day}/{a.month} al {b.day}/{b.month}"


def ausencias(mes, lo, hi):
    """Agrupa vacaciones, rotaciones y otras ausencias de varios días entre lo y hi."""
    grupos = {}
    res = dict(mes.residentes())
    for i in sorted(mes.items, key=lambda i: i["sd"]):
        if i["sd"] > hi or i["ed"] < lo:
            continue
        a = i["actividad"]
        if not (a in AUSENCIAS or (a == "Otro" and i["st"] is None and (i["ed"] - i["sd"]).days >= 1)):
            continue
        quien = [n for n, _ in i["names"] if n in res]
        if not quien:
            continue
        a0, b0 = max(i["sd"], lo), min(i["ed"], hi)
        clave = (a if a in AUSENCIAS else i["clase"], a0, b0)
        grupos.setdefault(clave, [])
        for q in quien:
            if q not in grupos[clave]:
                grupos[clave].append(q)
    return grupos


def y_lista(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


def avisos_semana(mes, days):
    lo, hi = days[0], days[-1]
    out = []
    for (tipo, a0, b0), quien in ausencias(mes, lo, hi).items():
        cuando = f" ({rango(a0, b0)})" if (a0, b0) != (lo, hi) else ""
        if tipo == "Vacaciones":
            out.append(f"{y_lista(quien)} de vacaciones{cuando}")
        elif tipo == "Rotación externa":
            out.append(f"{y_lista(quien)} en rotación externa{cuando}")
        else:
            out.append(f"{tipo}{cuando}")
    return out


def feriado(mes, d):
    return mes.es_feriado(d)


# ---------------------------------------------------------------- HTML
CSS = """
:root{--text:#37352f;--muted:rgba(55,53,47,.65);--faint:rgba(55,53,47,.45);--line:rgba(55,53,47,.09);--hover:rgba(55,53,47,.03);--bg2:#f7f6f3}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;color:var(--text);background:#fff;font-family:ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif;font-size:15px;line-height:1.5}
main{max-width:1180px;margin:0 auto;padding:56px 48px 80px}
h1{font-size:38px;font-weight:700;line-height:1.2;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 20px}
h2{font-size:24px;font-weight:600;margin:40px 0 6px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:17px;font-weight:600;margin:26px 0 8px}
.muted{color:var(--muted);font-weight:400}.sm{font-size:12px}
.props{display:grid;grid-template-columns:150px 1fr;row-gap:6px;font-size:14px;margin:0 0 18px}
.props .k{color:var(--muted)}
.lg{display:inline-flex;align-items:center;gap:4px;margin:0 14px 4px 0}
.callout{background:var(--bg2);border-radius:4px;padding:14px 16px;font-size:14px;margin:8px 0 4px}
.callout ul{margin:0;padding-left:18px}
.tag{display:inline-block;font-size:13.5px;line-height:20px;padding:0 6px;border-radius:3px;margin:2px 4px 2px 0;white-space:nowrap}
nav{font-size:14px;margin:6px 0}
nav a{color:var(--muted);text-decoration:none;border-bottom:1px solid var(--line);margin-right:14px}
nav a:hover{color:var(--text)}
.months{float:right;font-size:14px}
.months a{color:var(--muted);text-decoration:none;margin-left:12px}
.months a.on{color:var(--text);font-weight:600}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;min-width:860px;font-size:14px;table-layout:fixed}
th{font-weight:500;color:var(--muted);text-align:left;padding:7px 10px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
td{padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th+th,td+td{border-left:1px solid var(--line)}
table.db th.lab,table.db td.lab{width:170px;position:sticky;left:0;z-index:1}
td.lab{display:flex;gap:9px;align-items:stretch;font-weight:500}
td.lab .bar{width:3px;border-radius:2px;flex:none}
tr.q .bar{background:#9bbbe0} tr.m .bar{background:#e3a3b8} tr.r .bar{background:#e8c96f}
tr.q td{background:#f1f7fd} tr.m td{background:#fdf3f6} tr.r td{background:#fffaea}
table.db th.lab{background:#fff}
tr.gap td{border-top:1px solid rgba(55,53,47,.16)}
td.na{color:var(--faint);font-size:13px}
tr:hover td:not(.lab):not(.na){filter:brightness(.985)}
table.cal td{height:112px}
tr.wk td{background:var(--bg2);font-weight:600;font-size:13.5px;padding:6px 10px;height:auto}
.dn{font-size:13px;color:var(--muted);margin-bottom:4px}
.out{color:var(--faint)}
.ev{border-left:3px solid #d3d1cb;padding:3px 0 3px 8px;margin:0 0 8px}
.evt{font-weight:500;font-size:13.5px}
.evs{font-size:13px;color:var(--muted)}
.ev.at{border-color:#7fb592}.ev.ct{border-color:#e08b8b}.ev.cl{border-color:#b39bd0}.ev.ot{border-color:#c9b48a}
.ev.off .evt{color:var(--muted)}
footer{margin-top:40px;color:var(--faint);font-size:12.5px}
.only-m{display:none}
.card{border:1px solid var(--line);border-radius:6px;margin:0 0 10px;overflow:hidden;scroll-margin-top:12px}
.dh-m{display:flex;justify-content:space-between;align-items:center;font-weight:600;font-size:15px;padding:9px 12px;border-bottom:1px solid var(--line)}
.hoy{display:none;font-size:11.5px;font-weight:600;background:#37352f;color:#fff;border-radius:3px;padding:1px 6px}
.card.today{border-color:#37352f}.card.today .hoy{display:inline-block}
.fer{padding:10px 12px;color:var(--muted);font-size:14px}
.evm{padding:8px 12px 2px;border-bottom:1px solid var(--line)}
.fm{display:flex;align-items:flex-start;gap:10px;padding:6px 12px;border-bottom:1px solid var(--line)}
.fm:last-child{border-bottom:0}
.fm.q{background:#f1f7fd}.fm.m{background:#fdf3f6}.fm.r{background:#fffaea}
.fl{width:136px;flex:none;font-size:13.5px;font-weight:500;line-height:1.3;padding-top:2px}
.fl span{display:block;font-size:11.5px;font-weight:400;color:var(--muted)}
.ft{flex:1}
.vac{color:var(--faint)}
.wkm{margin:22px 0 6px}
.avm{font-size:13px;color:var(--muted);margin:-2px 0 10px}
.filtro{display:none;font-size:13px;color:var(--muted);margin:4px 0 0}
.filtro button{font:inherit;color:var(--muted);background:none;border:0;border-bottom:1px solid var(--line);padding:0;margin-left:8px;cursor:pointer}
body.fil .filtro{display:block}
.lg .tag{cursor:pointer}
body.fil .tag{opacity:.28}
body.fil .tag.sel{opacity:1;box-shadow:0 0 0 1.5px currentColor}
@media (max-width:700px){
  .only-d{display:none}.only-m{display:block}
  main{padding:22px 14px 60px}
  h1{font-size:26px}
  .months{float:none;display:flex;gap:6px;margin:0 0 12px}
  .months a{margin:0;padding:4px 10px;border:1px solid var(--line);border-radius:999px}
  .months a.on{background:#37352f;color:#fff;border-color:#37352f}
  .props{grid-template-columns:1fr;row-gap:2px}
  .props .k{margin-top:6px}
  .callout{padding:10px 12px}
  .tag{font-size:14px;line-height:22px;padding:0 7px}
  .lg{margin:0 10px 2px 0}
  footer{margin-top:24px}
}
@media print{main{padding:0;max-width:none}nav,.months{display:none}h2{break-before:page}h2:first-of-type{break-before:auto}.scroll{overflow:visible}table{min-width:0;break-inside:avoid}h3{break-after:avoid}}
"""

FILAS = [
    ("QM", "Quirófano mañana", "8–13 h · jue 8–14 h", "q"),
    ("QT", "Quirófano tarde", "13–18 h · jue 14–18 h", "q"),
    ("MM", "Macro mañana", "8–11 h", "m"),
    ("MD", "Macro mediodía", "11–15 h", "m"),
    ("MT", "Macro tarde", "15–18 h", "m"),
    ("RE", "Reserva", "", "r"),
]


def titulo_semana(days, mes):
    vis = [d for d in days if mes.first <= d <= mes.last]
    a, b = vis[0], vis[-1]
    return f"Semana del {a.day} al {b.day}"


def eventos_dia(mes, d, res):
    evs = ""
    residentes = dict(res)
    for i in sorted(mes.on(d, lambda i: i["actividad"] in ACADEMICAS), key=lambda i: (i["st"] or datetime.min.replace(tzinfo=TZ))):
        a, c = i["actividad"], i["clase"]
        off = "vacaciones" in c.lower()
        cls = "off" if off else {"Ateneo interno": "at", "Comité de tumores": "ct", "Clase interna": "cl"}.get(a, "ot")
        hora = f" · {hhmm(i['st'])}" if i["st"] else ""
        if off:
            evs += f'<div class="ev off"><div class="evt">{html.escape(a)}</div><div class="evs">Sin {a.split()[0].lower()} (vacaciones)</div></div>'
            continue
        detalle = c if a in ("Clase interna", "Clase facultad", "Jornada/Congreso", "Curso obligatorio", "Reunión", "Club de pato", "Club de lectura", "Correlación Macro-Micro", "Clase con onco") else ""
        quien = [n for n in i["names"] if n[0] in residentes]
        otros = [n[0] for n in i["names"] if n[0] not in residentes and n[0] not in ("Otro",)]
        if otros:
            detalle = (detalle + " · " if detalle else "") + ", ".join(otros)
        evs += (f'<div class="ev {cls}"><div class="evt">{html.escape(a + hora)}</div>'
                + (f'<div class="evs">{html.escape(detalle)}</div>' if detalle else "")
                + (f"<div>{tags(quien, res)}</div>" if quien else "") + "</div>")
    return evs


def grid_semana(mes, days, res):
    residentes = dict(res)
    grid = {k: [[] for _ in range(5)] for k, *_ in FILAS}
    horas_res = set()
    for di, d in enumerate(days):
        for i in mes.on(d, lambda i: True):
            a = i["actividad"]
            key = {"Quirófano Mañana": "QM", "Quirófano Tarde": "QT", "Reserva": "RE"}.get(a)
            if a == "Macro":
                key = slot_macro(i)
            if not key:
                continue
            if key == "RE" and i["st"]:
                horas_res.add(hhmm(i["st"]))
            for n in i["names"]:
                if n[0] in residentes and n not in grid[key][di]:
                    grid[key][di].append(n)
    return grid, horas_res


def bloque_academico(mes, res):
    head = "<tr>" + "".join(f"<th>{d}</th>" for d in DIAS) + "</tr>"
    body = []
    for days in mes.weeks:
        av = avisos_semana(mes, days)
        body.append(f'<tr class="wk"><td colspan="5">{titulo_semana(days, mes)}'
                    + (f' <span class="muted">· {html.escape(" · ".join(av))}</span>' if av else "") + "</td></tr>")
        cells = []
        for d in days:
            fuera = not (mes.first <= d <= mes.last)
            evs = ""
            if feriado(mes, d) and not fuera:
                evs += '<div class="ev off"><div class="evt">Feriado</div></div>'
            if not fuera:
                evs += eventos_dia(mes, d, res)
            cells.append(f'<td><div class="dn{" out" if fuera else ""}">{d.day}</div>{evs}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<div class="scroll"><table class="cal">{head}{"".join(body)}</table></div>'


def bloque_turnos(mes, res):
    out = []
    residentes = dict(res)
    for days in mes.weeks:
        grid, horas_res = grid_semana(mes, days, res)
        th = '<tr><th class="lab">Turno</th>' + "".join(
            f"<th>{DIAS_C[i]} {d.day}</th>" for i, d in enumerate(days)) + "</tr>"
        rows = []
        for key, label, h, cls in FILAS:
            if key == "RE":
                h = (" / ".join(sorted(horas_res)) + " h") if horas_res else ""
            cells = []
            for di, d in enumerate(days):
                fuera = not (mes.first <= d <= mes.last)
                if fuera:
                    cells.append('<td class="na"></td>')
                elif feriado(mes, d):
                    cells.append('<td class="na">Feriado</td>')
                elif key in ("QM", "QT") and d.weekday() == 4 and not grid[key][di]:
                    cells.append('<td class="na">Sin quirófano</td>')
                else:
                    cells.append(f"<td>{tags(grid[key][di], res)}</td>")
            gap = " gap" if key in ("MM", "RE") else ""
            rows.append(f'<tr class="{cls}{gap}"><td class="lab"><span class="bar"></span><div><div>{label}</div>'
                        f'<div class="muted sm">{h}</div></div></td>{"".join(cells)}</tr>')
        av = avisos_semana(mes, days)
        out.append(f'<h3>{titulo_semana(days, mes)}' + (f' <span class="muted">· {html.escape(" · ".join(av))}</span>' if av else "")
                   + f'</h3><div class="scroll"><table class="db">{th}{"".join(rows)}</table></div>')
    return "".join(out)


def bloque_movil(mes, res):
    out = []
    for days in mes.weeks:
        grid, horas_res = grid_semana(mes, days, res)
        av = avisos_semana(mes, days)
        out.append(f'<h3 class="wkm">{titulo_semana(days, mes)}</h3>'
                   + (f'<div class="avm">{html.escape(" · ".join(av))}</div>' if av else ""))
        for di, d in enumerate(days):
            if not (mes.first <= d <= mes.last):
                continue
            cab = f'<div class="dh-m"><span>{DIAS[d.weekday()]} {d.day}</span><span class="hoy">Hoy</span></div>'
            if feriado(mes, d):
                out.append(f'<div class="card" data-d="{d.isoformat()}">{cab}<div class="fer">Feriado</div></div>')
                continue
            filas = ""
            for key, label, h, cls in FILAS:
                v = grid[key][di]
                if key in ("QM", "QT"):
                    if d.weekday() == 4 and not v:
                        continue
                    h = ("8–14 h" if key == "QM" else "14–18 h") if d.weekday() == 3 else ("8–13 h" if key == "QM" else "13–18 h")
                if key == "RE":
                    if not v:
                        continue
                    h = (" / ".join(sorted(horas_res)) + " h") if horas_res else ""
                filas += (f'<div class="fm {cls}"><div class="fl">{label}<span>{h}</span></div>'
                          f'<div class="ft">{tags(v, res) if v else "<span class=vac>—</span>"}</div></div>')
            evs = eventos_dia(mes, d, res)
            out.append(f'<div class="card" data-d="{d.isoformat()}">{cab}'
                       + (f'<div class="evm">{evs}</div>' if evs else "") + filas + "</div>")
    return "".join(out)


def avisos_mes(mes):
    out = []
    for i in sorted(mes.items, key=lambda i: i["sd"]):
        if i["actividad"] == "Feriado" and mes.first <= i["sd"] <= mes.last and i["sd"].weekday() < 5:
            out.append(f"El {DIAS[i['sd'].weekday()].lower()} {i['sd'].day} es feriado.")
    for (tipo, a0, b0), quien in ausencias(mes, mes.first, mes.last).items():
        n = "n" if len(quien) > 1 else ""
        if tipo == "Vacaciones":
            out.append(f"{y_lista(quien)} está{n} de vacaciones del {rango(a0, b0)}.")
        elif tipo == "Rotación externa":
            out.append(f"{y_lista(quien)} está{n} en rotación externa del {rango(a0, b0)}.")
        else:
            out.append(f"{tipo}: del {rango(a0, b0)}.")
    out.append("Los viernes no hay quirófano para residentes.")
    return out


def archivo(y, m):
    return f"{MESES[m-1]}-{y}.html"


def pagina(mes, meses_links, ahora):
    res = mes.residentes()
    legend = "".join(
        f'<span class="lg"><span class="muted sm">{yr}</span>' + "".join(tag(n, res) for n, a in res if a == yr) + "</span>"
        for yr in sorted({a for _, a in res}))
    nombre_mes = f"{MESES[mes.m-1].capitalize()} {mes.y}"
    links = "".join(f'<a href="{archivo(y, m)}"{" class=on" if (y, m) == (mes.y, mes.m) else ""}>{MESES[m-1].capitalize()} {y}</a>'
                    for y, m in meses_links)
    dias_hab = [d for w in mes.weeks for d in w if mes.first <= d <= mes.last]
    periodo = f"{DIAS[dias_hab[0].weekday()]} {dias_hab[0].day} al {DIAS[dias_hab[-1].weekday()].lower()} {dias_hab[-1].day} de {MESES[mes.m-1]}" if dias_hab else ""
    avisos = "".join(f"<li>{html.escape(a)}</li>" for a in avisos_mes(mes))
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cronograma · {nombre_mes} · Residencia AP</title>
<style>{CSS}</style>
</head>
<body>
<main>
<div class="months">{links}</div>
<h1>Cronograma · {nombre_mes}</h1>
<p class="sub">Residencia de Anatomía Patológica</p>
<div class="props">
  <div class="k">Período</div><div>{periodo}</div>
  <div class="k">Residentes</div><div>{legend}</div>
</div>
<div class="filtro">Mostrando solo a <b id="fn"></b> <button type="button" id="fx">Ver a todos</button></div>
<div class="callout"><ul>{avisos}</ul></div>
<div class="only-d">
<nav><a href="#academico">Académico</a><a href="#turnos">Quirófano, macro y reserva</a></nav>
<h2 id="academico">Académico</h2>
{bloque_academico(mes, res)}
<h2 id="turnos">Quirófano, macro y reserva</h2>
<p class="muted sm" style="margin:0">Quirófano: mañana 8–13 h y tarde 13–18 h (los jueves, 8–14 h y 14–18 h). Macro: mañana 8–11 h, mediodía 11–15 h y tarde 15–18 h.</p>
{bloque_turnos(mes, res)}
</div>
<div class="only-m">
<p class="muted sm" style="margin:10px 0 0">Tocá tu nombre arriba para ver solo tus turnos.</p>
{bloque_movil(mes, res)}
</div>
<footer>Se actualiza solo desde Notion. Última actualización: {ahora.day} de {MESES[ahora.month-1]} de {ahora.year}, {ahora.hour}:{ahora.minute:02d} h.</footer>
<script>
(function(){{
  var hoy=new Date(), p=function(n){{return (n<10?"0":"")+n}};
  var k=hoy.getFullYear()+"-"+p(hoy.getMonth()+1)+"-"+p(hoy.getDate());
  var c=document.querySelector('.card[data-d="'+k+'"]');
  if(c){{c.classList.add("today"); if(window.matchMedia("(max-width:700px)").matches && !location.hash){{c.scrollIntoView();}}}}
  function set(n){{
    try{{n?localStorage.setItem("res",n):localStorage.removeItem("res")}}catch(e){{}}
    document.body.classList.toggle("fil",!!n);
    document.querySelectorAll(".tag").forEach(function(t){{t.classList.toggle("sel",t.dataset.n===n)}});
    document.getElementById("fn").textContent=n||"";
  }}
  document.querySelectorAll(".lg .tag").forEach(function(t){{
    t.addEventListener("click",function(){{set(document.body.classList.contains("fil")&&t.classList.contains("sel")?null:t.dataset.n)}});
  }});
  document.getElementById("fx").addEventListener("click",function(){{set(null)}});
  var g=null; try{{g=localStorage.getItem("res")}}catch(e){{}}
  if(g && document.querySelector('.lg .tag[data-n="'+g+'"]')) set(g);
}})();
</script>
</main>
</body>
</html>
"""


def main():
    ahora = datetime.now(TZ)
    hoy = ahora.date()
    # mes actual y siguiente; desde el día 20 la portada muestra el mes siguiente
    actual = (hoy.year, hoy.month)
    sig = (hoy.year + (hoy.month == 12), hoy.month % 12 + 1)
    if "--mes" in sys.argv:  # p. ej. --mes 2027-01
        y, m = map(int, sys.argv[sys.argv.index("--mes") + 1].split("-"))
        actual = (y, m); sig = (y + (m == 12), m % 12 + 1)
    meses = [actual, sig]
    desde = date(*actual, 1)
    hasta = date(sig[0], sig[1], calendar.monthrange(*sig)[1]) + timedelta(days=7)

    if "--fixture" in sys.argv:
        data = json.load(open(sys.argv[sys.argv.index("--fixture") + 1]))
        people, items = data["people"], data["items"]
    else:
        token = os.environ.get("NOTION_TOKEN")
        if not token:
            sys.exit("Falta NOTION_TOKEN")
        people, items = fetch(token, desde, hasta)

    for y, m in meses:
        html_txt = pagina(Mes(y, m, people, items), meses, ahora)
        open(os.path.join(OUT, archivo(y, m)), "w", encoding="utf-8").write(html_txt)
    portada = sig if (hoy.day >= 20 and "--mes" not in sys.argv) else actual
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(
        open(os.path.join(OUT, archivo(*portada)), encoding="utf-8").read())
    print("Listo:", ", ".join(archivo(*x) for x in meses), "· portada:", archivo(*portada))


if __name__ == "__main__":
    main()
