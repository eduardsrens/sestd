"""Vizuālā atskaite: nolasa report/results.json (no train.py) un izveido report/report.html ar SVG attēliem.

    python report.py

Tikai standarta bibliotēka: grafiki ir SVG faili, "pirms un pēc" — animēti SVG.
"""
import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from qlearn import QLearner, make_env, play_game  # noqa: E402

OUT = HERE / "report"
FONT = "font-family='Segoe UI, Helvetica, Arial, sans-serif'"
INK, MUTED, GRID, SURFACE, WALL = "#191919", "#666666", "#e6e6e6", "#ffffff", "#3d3d3d"
AGENT_COLORS = {"R": "#257de0", "base": "#f47230", "best": "#00b894"}           # kategoriskie sloti 1–3
REASON_COLORS = {"riņķošana": "#008a17", "ķermenis": "#6a4ce2", "siena": "#ec4647"}  # sloti 6–8
OTHER = "#bdbdbd"
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]  # zilā secīgā skala
LIVE_EXP = "#257de0"
CHECKPOINT = "#f47230"


def esc(text):
    return html.escape(str(text), quote=True)


def svg(width, height, body, label):
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
            f"viewBox='0 0 {width} {height}' role='img' aria-label='{esc(label)}' {FONT}>"
            f"<rect width='100%' height='100%' fill='{SURFACE}'/>{body}</svg>")


def save(name, content):
    (OUT / name).write_text(content, encoding="utf-8")
    return name


def nice_max(value):
    for step in (5, 10, 20, 25, 50, 100):
        if value <= step * 5:
            return max(step, -(-value // step) * step), step
    return -(-value // 100) * 100, 100


def moving_average(values, window):
    out, total = [], 0.0
    for i, v in enumerate(values):
        total += v
        if i >= window:
            total -= values[i - window]
        out.append(total / min(i + 1, window))
    return out


# --- 1. Mācīšanās līknes --------------------------------------------------------------
def learning_curves(results):
    exps = results["experiments"]
    window = 100
    cols, pw, ph = 4, 250, 170
    rows = -(-len(exps) // cols)
    left, top, gap = 40, 34, 26
    width = left + cols * (pw + gap)
    height = top + rows * (ph + 60) + 10
    avgs = {e["id"]: moving_average(e["scores"], window) for e in exps}
    peak = max(max(max(a) for a in avgs.values()), max(v for e in exps for _, v in e.get("validation", [[0, 0]])))
    ymax, ystep = nice_max(peak)
    n = results["games"]
    parts = [f"<text x='{left}' y='18' font-size='12' fill='{MUTED}'>Slīdošais vidējais ({window} spēles), "
             f"āboli spēlē · <tspan fill='{CHECKPOINT}'>●</tspan> validācija ik pēc 250 spēlēm, "
             f"▲ izvēlētais kontrolpunkts</text>"]
    for i, e in enumerate(exps):
        x0 = left + (i % cols) * (pw + gap)
        y0 = top + (i // cols) * (ph + 60) + 22
        sx = lambda g: x0 + pw * g / n  # noqa: E731
        sy = lambda v: y0 + ph - ph * v / ymax  # noqa: E731
        parts.append(f"<text x='{x0}' y='{y0 - 8}' font-size='12' font-weight='600' fill='{INK}'>"
                     f"{esc(e['id'])} {esc(e['name'][:40])}</text>")
        for k in range(0, int(ymax) + 1, int(ystep)):
            parts.append(f"<line x1='{x0}' x2='{x0 + pw}' y1='{sy(k):.1f}' y2='{sy(k):.1f}' stroke='{GRID}'/>")
            if i % cols == 0:
                parts.append(f"<text x='{x0 - 6}' y='{sy(k) + 4:.1f}' font-size='10' fill='{MUTED}' "
                             f"text-anchor='end'>{k}</text>")
        for g in range(0, n + 1, n // 3):
            parts.append(f"<text x='{sx(g):.1f}' y='{y0 + ph + 14}' font-size='10' fill='{MUTED}' "
                         f"text-anchor='middle'>{g}</text>")
        step = max(1, n // 300)
        pts = " ".join(f"{sx(g):.1f},{sy(v):.1f}" for g, v in enumerate(avgs[e["id"]]) if g % step == 0)
        parts.append(f"<polyline points='{pts}' fill='none' stroke='{LIVE_EXP}' stroke-width='2' "
                     f"stroke-linejoin='round'/>")
        for g, v in e.get("validation", []):
            parts.append(f"<circle cx='{sx(g):.1f}' cy='{sy(min(v, ymax)):.1f}' r='2.5' fill='{CHECKPOINT}'/>")
        if e.get("validation"):
            g, v = max(e["validation"], key=lambda gv: gv[1])
            x, y = sx(g), sy(min(v, ymax))
            parts.append(f"<path d='M{x:.1f} {y - 6:.1f} l-5 -8 h10 z' fill='{INK}'/>")
    parts.append(f"<text x='{width / 2}' y='{height - 4}' font-size='11' fill='{MUTED}' text-anchor='middle'>"
                 f"treniņa spēle</text>")
    return save("fig1_learning.svg", svg(width, height, "".join(parts), "Mācīšanās līknes katram eksperimentam"))


# --- 2. Pirms un pēc (animēti SVG) ------------------------------------------------------
def animation(table, label, map_name="karte_1", seed=42, max_frames=500, cell=14):
    learner = QLearner(mode=table["mode"])
    learner.q = table["q"]
    frames = []
    result = play_game(learner, map_name, seed, train=False, frames=frames)
    frames = frames[:max_frames]
    env = make_env(map_name, seed)
    w, h = env.width * cell, env.height * cell
    sq = lambda r, c, pad=1: f"M{c * cell + pad} {r * cell + pad}h{cell - 2 * pad}v{cell - 2 * pad}h-{cell - 2 * pad}z"  # noqa: E731,E501
    walls = "".join(sq(r, c, 0) for r, c in env.walls)
    bodies = ";".join("".join(sq(r, c) for r, c in snake[1:]) or "M0 0" for snake, _ in frames)
    heads = ";".join(sq(*snake[0]) for snake, _ in frames)
    foods = ";".join(sq(*food, 3) if food else "M0 0" for _, food in frames)
    dur = f"{len(frames) * 0.07:.2f}s"
    anim = lambda vals: (f"<animate attributeName='d' values='{vals}' dur='{dur}' calcMode='discrete' "  # noqa: E731
                         f"repeatCount='indefinite'/>")
    first_body = bodies.split(";")[0]
    body = (f"<path d='{walls}' fill='{WALL}'/>"
            f"<path d='{foods.split(';')[0]}' fill='#ec4647'>{anim(foods)}</path>"
            f"<path d='{first_body}' fill='#257de0'>{anim(bodies)}</path>"
            f"<path d='{heads.split(';')[0]}' fill='#0e3d7e'>{anim(heads)}</path>"
            f"<text x='4' y='{h + 16}' font-size='12' fill='{INK}'>{esc(label)}: {result['score']} āboli, "
            f"{esc(result['reason'])}</text>")
    return body, w, h + 22, result


def before_after(results):
    best = next(e for e in results["experiments"] if e["id"] == results["best"])
    names, outcomes = [], []
    stages = [(f"pēc {g} spēlēm", best["snapshots"][str(g)]) for g in (10, 100, 1000)]
    stages.append((f"gala aģents ({best['best_checkpoint']} sp.)", best["table"]))
    for i, (label, table) in enumerate(stages):
        body, w, h, result = animation(table, label)
        names.append(save(f"fig2_snake_{i + 1}.svg", svg(w, h, body, f"Čūska {label}")))
        outcomes.append((label, result))
    return names, outcomes


# --- 3. Salīdzinājums -------------------------------------------------------------------
def agents(results):
    exps = {e["id"]: e for e in results["experiments"]}
    return [("R", "Nejaušais", results["random"]),
            ("base", f"Bāzes ({results['base']})", exps[results["base"]]),
            ("best", f"Labākais ({results['best']})", exps[results["best"]])]


def comparison(results):
    maps = results["maps"]
    group = agents(results)
    left, top, ph, bw, inner, outer = 44, 40, 260, 26, 2, 34
    gw = len(group) * (bw + inner)
    width = left + len(maps) * (gw + outer) + 10
    height = top + ph + 50
    ymax, ystep = nice_max(max(a[2]["eval"][m] for a in group for m in maps))
    sy = lambda v: top + ph - ph * v / ymax  # noqa: E731
    parts = []
    for i, (key, name, _) in enumerate(group):   # leģenda
        x = left + i * 150
        parts.append(f"<rect x='{x}' y='10' width='12' height='12' rx='2' fill='{AGENT_COLORS[key]}'/>"
                     f"<text x='{x + 18}' y='20' font-size='12' fill='{INK}'>{esc(name)}</text>")
    for k in range(0, int(ymax) + 1, int(ystep)):
        parts.append(f"<line x1='{left}' x2='{width - 10}' y1='{sy(k):.1f}' y2='{sy(k):.1f}' stroke='{GRID}'/>"
                     f"<text x='{left - 6}' y='{sy(k) + 4:.1f}' font-size='10' fill='{MUTED}' "
                     f"text-anchor='end'>{k}</text>")
    for j, m in enumerate(maps):
        gx = left + outer / 2 + j * (gw + outer)
        for i, (key, name, data) in enumerate(group):
            v = data["eval"][m]
            x, y = gx + i * (bw + inner), sy(v)
            hgt = top + ph - y
            r = min(4, hgt)
            parts.append(f"<path d='M{x} {top + ph} V{y + r:.1f} q0 -{r:.1f} {r:.1f} -{r:.1f} h{bw - 2 * r} "
                         f"q{r:.1f} 0 {r:.1f} {r:.1f} V{top + ph} z' fill='{AGENT_COLORS[key]}'>"
                         f"<title>{esc(name)}, {esc(m)}: {v:.1f}</title></path>"
                         f"<text x='{x + bw / 2}' y='{y - 4:.1f}' font-size='10' fill='{INK}' "
                         f"text-anchor='middle'>{v:.1f}</text>")
        parts.append(f"<text x='{gx + gw / 2}' y='{top + ph + 18}' font-size='12' fill='{INK}' "
                     f"text-anchor='middle'>{esc(m)}</text>")
    parts.append(f"<line x1='{left}' x2='{width - 10}' y1='{top + ph}' y2='{top + ph}' stroke='{MUTED}'/>")
    parts.append(f"<text x='{left}' y='{height - 6}' font-size='11' fill='{MUTED}'>Vidējie āboli 20 spēlēs "
                 f"(sēklas 42–61, kā turnīrā). „karte (sava)” treniņā netika izmantota.</text>")
    return save("fig3_comparison.svg", svg(width, height, "".join(parts), "Aģentu salīdzinājums visās kartēs"))


# --- 4. Nāves iemesli -------------------------------------------------------------------
def reason_shares(deaths):
    reasons = deaths["reasons"]
    total = sum(reasons.values())
    shares = {k: reasons.get(k, 0) / total for k in REASON_COLORS}
    shares["cits"] = 1 - sum(shares.values())
    return shares


def death_reasons(results):
    maps, group = results["maps"], agents(results)
    left, top, bar, gap, mgap, pw = 170, 40, 18, 4, 18, 460
    height = top + len(maps) * (len(group) * (bar + gap) + mgap) + 30
    width = left + pw + 20
    parts = []
    legend = list(REASON_COLORS.items()) + [("cits (uzvara / laiks)", OTHER)]
    for i, (name, color) in enumerate(legend):
        x = left + i * 120
        parts.append(f"<rect x='{x}' y='10' width='12' height='12' rx='2' fill='{color}'/>"
                     f"<text x='{x + 18}' y='20' font-size='12' fill='{INK}'>{esc(name)}</text>")
    y = top
    for m in maps:
        parts.append(f"<text x='8' y='{y + 12}' font-size='12' font-weight='600' fill='{INK}'>{esc(m)}</text>")
        for key, name, data in group:
            parts.append(f"<text x='{left - 8}' y='{y + 13}' font-size='11' fill='{MUTED}' "
                         f"text-anchor='end'>{esc(name)}</text>")
            x = left
            for reason, share in reason_shares(data["deaths"][m]).items():
                if share <= 0:
                    continue
                w = pw * share
                color = REASON_COLORS.get(reason, OTHER)
                parts.append(f"<rect x='{x:.1f}' y='{y}' width='{max(w - 2, 0.5):.1f}' height='{bar}' rx='2' "
                             f"fill='{color}'><title>{esc(name)}, {esc(m)}: {esc(reason)} {share:.0%}</title></rect>")
                if w > 34:
                    parts.append(f"<text x='{x + w / 2 - 1:.1f}' y='{y + 13}' font-size='10' fill='#ffffff' "
                                 f"text-anchor='middle'>{share:.0%}</text>")
                x += w
            y += bar + gap
        y += mgap
    parts.append(f"<text x='{left}' y='{height - 8}' font-size='11' fill='{MUTED}'>100 spēles katrā kartē "
                 f"(sēklas 5000–5099)</text>")
    return save("fig4_deaths.svg", svg(width, height, "".join(parts), "Nāves iemesli pa kartēm"))


# --- 5. Siltumkarte ---------------------------------------------------------------------
def heatmaps(results):
    maps, group = results["maps"], agents(results)
    cell, gap = 12, 22
    env = make_env(maps[0], 42)
    mw, mh = env.width * cell, env.height * cell
    left, top = 110, 30
    width = left + len(maps) * (mw + gap)
    height = top + len(group) * (mh + gap) + 40
    peak = max(max(d["deaths"][m]["cells"].values(), default=1) for _, _, d in group for m in maps)
    parts = []
    for j, m in enumerate(maps):
        parts.append(f"<text x='{left + j * (mw + gap) + mw / 2}' y='{top - 10}' font-size='12' fill='{INK}' "
                     f"text-anchor='middle'>{esc(m)}</text>")
    for i, (key, name, data) in enumerate(group):
        y0 = top + i * (mh + gap)
        parts.append(f"<text x='{left - 10}' y='{y0 + mh / 2}' font-size='12' fill='{INK}' "
                     f"text-anchor='end'>{esc(name)}</text>")
        for j, m in enumerate(maps):
            x0 = left + j * (mw + gap)
            walls = make_env(m, 42).walls
            cells = data["deaths"][m]["cells"]
            for r in range(env.height):
                for c in range(env.width):
                    n = cells.get(f"{r},{c}", 0)
                    if n:
                        color = SEQ[min(len(SEQ) - 1, int(len(SEQ) * n / (peak + 1)))]
                    else:
                        color = "#555555" if (r, c) in walls else "#f7f7f7"
                    tip = f"<title>{esc(name)}, {esc(m)}, ({r},{c}): {n} nāves</title>" if n else ""
                    parts.append(f"<rect x='{x0 + c * cell}' y='{y0 + r * cell}' width='{cell - 1}' "
                                 f"height='{cell - 1}' fill='{color}'>{tip}</rect>")
    ly = height - 22
    parts.append(f"<text x='{left}' y='{ly + 10}' font-size='11' fill='{MUTED}'>maz nāvju</text>")
    for k, color in enumerate(SEQ):
        parts.append(f"<rect x='{left + 70 + k * 18}' y='{ly}' width='16' height='12' fill='{color}'/>")
    parts.append(f"<text x='{left + 76 + len(SEQ) * 18}' y='{ly + 10}' font-size='11' fill='{MUTED}'>"
                 f"daudz (maks. {peak}) · tumši pelēks — siena</text>")
    return save("fig5_heatmap.svg", svg(width, height, "".join(parts), "Nāves vietu siltumkarte"))


# --- HTML -------------------------------------------------------------------------------
def table_html(headers, rows):
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def figure(num, title, img_html, conclusion, table=""):
    details = f"<details><summary>Tabula</summary>{table}</details>" if table else ""
    return (f"<figure id='att{num}'><figcaption><b>{num}. attēls.</b> {esc(title)}</figcaption>"
            f"{img_html}<p class='concl'>{conclusion}</p>{details}</figure>")


def build_html(results, names, outcomes):
    maps, trained = results["maps"], results["trained_maps"]
    exps = {e["id"]: e for e in results["experiments"]}
    best, base, rnd = exps[results["best"]], exps[results["base"]], results["random"]
    avg = lambda e, ms=trained: sum(e["eval"][m] for m in ms) / len(ms)  # noqa: E731
    own = maps[-1]

    exp_rows = [["R", "Nejaušais aģents", "—", "—"] + [f"{rnd['eval'][m]:.1f}" for m in maps]
                + [f"<b>{avg(rnd):.1f}</b>"]]
    for e in results["experiments"]:
        exp_rows.append([e["id"], esc(e["name"]), e["states"], e["best_checkpoint"]]
                        + [f"{e['eval'][m]:.1f}" for m in maps] + [f"<b>{avg(e):.1f}</b>"])
    exp_table = table_html(["", "Eksperiments", "Stāvokļi", "Kontrolpunkts"] + maps + ["Vid. 3 kartēs"], exp_rows)

    group = agents(results)
    cmp_table = table_html(["Aģents"] + maps, [[esc(n)] + [f"{d['eval'][m]:.1f}" for m in maps] for _, n, d in group])
    death_rows = []
    for m in maps:
        for _, n, d in group:
            s = reason_shares(d["deaths"][m])
            death_rows.append([esc(m), esc(n)] + [f"{s[k]:.0%}" for k in list(REASON_COLORS) + ["cits"]])
    death_table = table_html(["Karte", "Aģents"] + list(REASON_COLORS) + ["cits"], death_rows)
    learn_rows = [[e["id"], f"{sum(e['scores'][:500]) / 500:.1f}", f"{sum(e['scores'][-500:]) / 500:.1f}",
                   e["best_checkpoint"], f"{max(v for _, v in e['validation']):.1f}"]
                  for e in results["experiments"]]
    learn_table = table_html(["", "Pirmās 500 spēles", "Pēdējās 500 spēles", "Kontrolpunkts",
                              "Validācija kontrolpunktā"], learn_rows)
    ba_rows = [[esc(label), r["score"], esc(r["reason"])] for label, r in outcomes]
    ba_table = table_html(["Posms", "Āboli", "Beigas"], ba_rows)

    base_walls = (base["eval"]["karte_2"] + base["eval"]["karte_3"]) / 2
    best_deaths = best["deaths"]
    loop_share = sum(reason_shares(best_deaths[m])["riņķošana"] for m in maps) / len(maps)
    loop_base = sum(reason_shares(base["deaths"][m])["riņķošana"] for m in trained[1:]) / 2
    loop_base_k1 = reason_shares(base["deaths"][trained[0]])["riņķošana"]
    body_best = sum(reason_shares(best_deaths[m])["ķermenis"] for m in trained) / len(trained)
    wall_best = sum(reason_shares(best_deaths[m])["siena"] for m in trained) / len(trained)

    figs = [
        figure(1, "Mācīšanās līknes: āboli pa spēlēm ar slīdošo vidējo katram eksperimentam",
               f"<img src='{names['fig1']}' alt='Mācīšanās līknes'>",
               f"Visi aģenti sāk ar ~0 āboliem un mācās pirmo 1000 spēļu laikā. "
               f"Pēc pārejas uz {esc(best['id'])} pazīmēm līkne kāpj daudz augstāk nekā bāzes aģentam "
               f"({esc(base['id'])}), bet treniņš nav monotons, tāpēc gala tabulu izvēlas pēc validācijas (▲).",
               learn_table),
        figure(2, "Pirms un pēc: labākā aģenta (" + best["id"] + ") spēle kartē karte_1 pēc 10, 100 un 1000 "
               "treniņa spēlēm un gala aģents (animācija, līdz 500 soļiem)",
               "<div class='grid4'>" + "".join(f"<img src='{n}' alt='Čūska {esc(l)}'>"
                                                for n, (l, _) in zip(names["fig2"], outcomes)) + "</div>",
               "Vienā un tajā pašā spēlē: " + "; ".join(f"{esc(l)} — {r['score']} āboli ({esc(r['reason'])})"
                                                         for l, r in outcomes)
               + ". Agrīnā tabula vēl nezina, ko darīt, un ietriecas sienā vai riņķo; pēc 1000 spēlēm čūska jau "
               "mērķtiecīgi ēd ābolus un mirst tikai tad, kad garais ķermenis to ieslēdz.", ba_table),
        figure(3, "Salīdzinājums: nejaušais, bāzes un labākais aģents visās kartēs",
               f"<img src='{names['fig3']}' alt='Salīdzinājums'>",
               f"Labākais aģents trīs turnīra kartēs vidēji apēd {avg(best):.1f} ābolus (bāzes — {avg(base):.1f}, "
               f"nejaušais — {avg(rnd):.1f}). Savā kartē, kurā tas netika trenēts, — {best['eval'][own]:.1f}: "
               f"pazīmes ir lokālas, tāpēc zināšanas pārnesas.", cmp_table),
        figure(4, "Nāves iemesli: siena, ķermenis vai riņķošana, katrai kartei",
               f"<img src='{names['fig4']}' alt='Nāves iemesli'>",
               f"Nejaušais aģents gandrīz vienmēr ietriecas sienā. Bāzes aģents kartē karte_1 riņķo "
               f"{loop_base_k1:.0%} spēļu, bet kartēs ar sienām — {loop_base:.0%}: tas iesprūst aiz sienas, jo "
               f"ābola virziens to velk sienā. Labākais aģents trīs kartēs {body_best:.0%} gadījumu mirst savā "
               f"garajā ķermenī, sienā — {wall_best:.0%}, riņķojot (visās 4 kartēs) — {loop_share:.0%}.",
               death_table),
        figure(5, "Siltumkarte: kur čūska visbiežāk iet bojā",
               f"<img src='{names['fig5']}' alt='Siltumkarte'>",
               "Nejaušais aģents mirst pāris soļu attālumā no starta, augšējā malā. Bāzes un labākā aģenta nāves ir "
               "izkliedētas pa visu lauku, jo tās notiek vēlāk: bāzes aģents riņķo vai sapinas, labākais "
               "aģents sapinas savā garajā ķermenī. Krāsainās sienas šūnas rāda, kur galva ietriecās sienā.", ""),
    ]
    style = """
body{font-family:'Segoe UI',Helvetica,Arial,sans-serif;color:#191919;background:#fff;max-width:1120px;margin:24px auto;
padding:0 20px;line-height:1.5}h1{font-size:26px;margin-bottom:4px}h2{font-size:19px;margin-top:32px}
figure{margin:28px 0;padding:16px;border:1px solid #e6e6e6;border-radius:8px}figcaption{margin-bottom:10px}
img{max-width:100%;height:auto}.grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.concl{color:#333;margin:10px 0 4px}table{border-collapse:collapse;font-size:13px;margin:8px 0}
th,td{border-bottom:1px solid #e6e6e6;padding:4px 10px;text-align:right}th:nth-child(-n+2),td:nth-child(-n+2){text-align:left}
summary{cursor:pointer;color:#666;font-size:13px}.muted{color:#666}"""
    text = f"""<!DOCTYPE html>
<html lang="lv"><head><meta charset="utf-8"><title>Čūska, kas mācās — atskaite</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>{style}</style></head><body>
<h1>Čūska, kas mācās (Q-learning) — atskaite</h1>
<p class="muted">Izveidots ar <code>report.py</code> no <code>report/results.json</code> ({results['games']} treniņa spēles
katram eksperimentam, seed = 42).</p>

<h2>Eksperimenti</h2>
<p>Katrs eksperiments pievieno vienu izmaiņu iepriekšējam. Novērtējums — 20 spēles katrā kartē ar sēklām 42–61
(tās pašas, ko turnīrā; treniņā tās netiek lietotas). Mācīšanās gaita redzama <a href="#att1">1. attēlā</a>.</p>
{exp_table}

<h2>Secinājumi</h2>
<ul>
<li>Nejaušais aģents apēd vidēji {avg(rnd):.1f} ābolus, bāzes Q tabula kartē karte_1 — {base['eval']['karte_1']:.1f}
(<a href="#att3">3. attēls</a>).</li>
<li>Kartēs ar sienām bāzes aģents krīt līdz {base_walls:.1f}: 11 bitu stāvoklis neredz sienu, kamēr
tā nav tieši blakus, un ābola virziens velk čūsku pret sienu. Tā iesprūst aiz sienas un riņķo, līdz mirst badā
({loop_base:.0%} nāvju, <a href="#att4">4. attēls</a>). Treniņš tikai kartē karte_1 nekad neparādīja, kā sienu apiet.</li>
<li>Relatīvās pazīmes samazina stāvokļu skaitu un ļauj vienu pieredzi lietot visos virzienos; strupceļa pazīmes
(vai pēc gājiena pietiek vietas) samazina nāvi savā ķermenī; treniņš visās kartēs iemāca apiet sienas;
γ = 0,95 liek vairāk domāt uz priekšu. Atalgojuma veidošana (E7) šeit nepalīdzēja (<a href="#att1">1. attēls</a>).</li>
<li>Pārnese: savā kartē, kas treniņā netika izmantota, labākais aģents apēd {best['eval'][own]:.1f} ābolus
(<a href="#att3">3. attēls</a>).</li>
</ul>
{''.join(figs)}
</body></html>"""
    (OUT / "report.html").write_text(text, encoding="utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    results = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    fig2, outcomes = before_after(results)
    names = {"fig1": learning_curves(results), "fig2": fig2, "fig3": comparison(results),
             "fig4": death_reasons(results), "fig5": heatmaps(results)}
    build_html(results, names, outcomes)
    print(f"Atskaite: {OUT / 'report.html'}")


if __name__ == "__main__":
    main()
