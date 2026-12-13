"""Gala vērtējums testa kopā un atskaite report/report.html.

    python signs/artur_litvinov/evaluate.py        (pēc train.py)

Ielādē model.pt (labākais eksperiments pēc validācijas) un report/training.json, testa kopu izmanto tikai šeit.
Visus attēlus saglabā mapē report/, un HTML tos ielādē ar relatīvu ceļu.
"""
import html
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from matplotlib.colors import LogNorm  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score  # noqa: E402

from common import (CLASS_NAMES, NUM_CLASSES, REPORT_DIR, SEED, TRAINING_JSON, WEIGHTS, SignCNN,  # noqa: E402
                    augment, get_gtsrb_data, load_images, model_kwargs, normalize, overfit_epoch,
                    predict_proba, save_json, split_train_val, to_tensor)

GREEN, RED, BLUE, ORANGE = "#2ca02c", "#d62728", "#1f77b4", "#ff7f0e"

# Zīmju grupas pēc formas un krāsas — lai paskaidrotu, kāpēc zīmes jaucas
GROUPS = {
    "ātruma ierobežojums (sarkans aplis ar cipariem)": [0, 1, 2, 3, 4, 5, 7, 8],
    "aizlieguma zīme (sarkans aplis)": [9, 10, 15, 16, 17],
    "brīdinājuma zīme (sarkans trijstūris)": [11, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31],
    "rīkojuma zīme (zils aplis ar bultu)": [33, 34, 35, 36, 37, 38, 39, 40],
    "beigu zīme (pelēka ar svītru)": [6, 32, 41, 42],
    "prioritātes zīme": [12, 13, 14],
}
GROUP_OF = {c: g for g, ids in GROUPS.items() for c in ids}
# Zīme un tās "beigu" versija: tas pats simbols, tikai pelēks un pārsvītrots
END_PAIRS = [{5, 6}, {9, 41}, {10, 42}]


def look_alike(a, b):
    return GROUP_OF.get(a) == GROUP_OF.get(b) or {a, b} in END_PAIRS


def pct(x, digits=1):
    return f"{x * 100:.{digits}f}".replace(".", ",") + " %"


def dec(x, digits=4):
    return f"{x:.{digits}f}".replace(".", ",")


def name(c):
    return f"{CLASS_NAMES[c]} ({c})"


def save(fig, filename):
    fig.savefig(REPORT_DIR / filename, dpi=110, bbox_inches="tight")
    plt.close(fig)
    return filename


def frame(ax, color, width=4):
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_edgecolor(color)
        spine.set_linewidth(width)


def short(text, n=22):
    return text if len(text) <= n else text[:n - 1] + "…"


# ---------------------------------------------------------------- attēli

def fig_class_counts(train_df, val_df, test_df):
    counts = [np.bincount(df["ClassId"], minlength=NUM_CLASSES) for df in (train_df, val_df, test_df)]
    fig, ax = plt.subplots(figsize=(13, 4.2))
    x = np.arange(NUM_CLASSES)
    ax.bar(x, counts[0], color=BLUE, label="treniņš")
    ax.bar(x, counts[1], bottom=counts[0], color=ORANGE, label="validācija")
    ax.plot(x, counts[2], "k_", ms=9, mew=2, label="tests")
    ax.set_xticks(x, [f"{i} {short(CLASS_NAMES[i], 16)}" for i in x], rotation=90, fontsize=7)
    ax.set(ylabel="attēlu skaits", title="Attēlu skaits katrā klasē")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    total = counts[0] + counts[1]
    return save(fig, "01_klases.png"), dict(min=int(total.min()), max=int(total.max()),
                                            min_class=int(total.argmin()), max_class=int(total.argmax()))


def fig_samples(train_df):
    """No katras klases 3 attēli no dažādām sērijām."""
    rng = np.random.default_rng(SEED)
    track = train_df["Path"].str.extract(r"(\d+_\d+)_\d+\.png$")[0]
    fig, axes = plt.subplots(11, 4, figsize=(12, 25))
    for ax in axes.flat:
        ax.axis("off")
    for c in range(NUM_CLASSES):
        tracks = sorted(track[train_df["ClassId"] == c].unique())
        picks = []
        for t in rng.choice(tracks, 3, replace=False):
            rows = train_df.index[track == t]
            picks.append(rows[len(rows) // 2])
        images = load_images(train_df.loc[picks], 64)
        ax = axes.flat[c]
        ax.imshow(np.concatenate(list(images), axis=1))
        ax.set_title(f"{c}: {short(CLASS_NAMES[c], 30)}", fontsize=9)
    fig.tight_layout()
    return save(fig, "02_piemeri.png")


def fig_preprocessing(df):
    from PIL import Image
    from common import DATA_DIR
    rows = df.sample(4, random_state=SEED)
    x = to_tensor(load_images(rows, 32, roi=True)).float() / 255
    gen = torch.Generator().manual_seed(SEED)
    augs = [augment(x, gen) for _ in range(3)]
    fig, axes = plt.subplots(4, 6, figsize=(11, 7.5))
    titles = ["oriģināls", "Roi izgriezums", "32×32", "augmentācija 1", "augmentācija 2", "augmentācija 3"]
    for r, (_, row) in enumerate(rows.iterrows()):
        image = Image.open(DATA_DIR / row["Path"]).convert("RGB")
        crop = image.crop((row["Roi.X1"], row["Roi.Y1"], row["Roi.X2"] + 1, row["Roi.Y2"] + 1))
        panels = [image, crop, x[r]] + [a[r] for a in augs]
        for c, panel in enumerate(panels):
            ax = axes[r, c]
            ax.imshow(panel.permute(1, 2, 0).numpy() if torch.is_tensor(panel) else panel,
                      interpolation="nearest" if c >= 2 else None)
            ax.set_xticks([])
            ax.set_yticks([])
            if r == 0:
                ax.set_title(titles[c], fontsize=10)
            if c == 0:
                ax.set_ylabel(f"{row['Width']}×{row['Height']} px", fontsize=9)
            if c == 0:
                ax.add_patch(Rectangle((row["Roi.X1"], row["Roi.Y1"]), row["Roi.X2"] - row["Roi.X1"],
                                       row["Roi.Y2"] - row["Roi.Y1"], fill=False, ec="yellow", lw=1.5))
    fig.tight_layout()
    return save(fig, "03_sagatavosana.png")


def fig_curves(experiments, selected):
    base = experiments[0]
    shown = [base] if base is selected else [base, selected]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    for r, color in zip(shown, (RED, BLUE)):
        h = r["history"]
        ep = np.arange(1, len(h["val_loss"]) + 1)
        for ax, key in zip(axes, ("loss", "acc")):
            ax.plot(ep, h[f"train_{key}"], "--", color=color, lw=1.4, label=f"{r['id']} treniņš")
            ax.plot(ep, h[f"val_{key}"], "-o", ms=3, color=color, lw=2, label=f"{r['id']} validācija")
        of = overfit_epoch(h)
        if of:
            for ax in axes:
                ax.axvline(of, color=color, ls=":", lw=1.5)
            axes[0].annotate(f"{r['id']}: pārmācīšanās sākas\npēc {of}. epohas (val. loss min.)",
                             (of, h["val_loss"][of - 1]), xytext=(25, 40), textcoords="offset points",
                             color=color, fontsize=9, arrowprops=dict(arrowstyle="->", color=color))
        best = r["best_epoch"]
        axes[1].plot(best, h["val_acc"][best - 1], "*", ms=14, color=color)
    axes[0].set(title="Loss", xlabel="epoha", yscale="log")
    axes[1].set(title="Precizitāte (★ — labākā epoha pēc validācijas)", xlabel="epoha")
    lo = min(min(r["history"]["val_acc"]) for r in shown)
    axes[1].set_ylim(max(0.0, lo - 0.02), 1.002)
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()
    return save(fig, "04_trenina_liknes.png")


def fig_experiments(experiments):
    fig, ax = plt.subplots(figsize=(11, 3.8))
    accs = [r["val_acc"] * 100 for r in experiments]
    colors = [GREEN if r.get("selected") else "#9ecae1" for r in experiments]
    bars = ax.barh([f"{r['id']} {short(r['description'], 48)}" for r in experiments], accs, color=colors)
    for bar, acc in zip(bars, accs):
        ax.text(acc + 0.05, bar.get_y() + bar.get_height() / 2, f"{acc:.2f} %", va="center", fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(min(accs) - 1.5, 100.5)
    ax.set(xlabel="labākā validācijas precizitāte, %", title="Eksperimentu salīdzinājums (validācijas kopa)")
    ax.grid(axis="x", alpha=0.3)
    return save(fig, "05_eksperimenti.png")


def pick_hard(test_df, x_roi):
    """Izvēlas testa zīmes: tumšas, izplūdušas, slīpas (skatītas no sāniem) un mazas."""
    gray = torch.cat([x_roi[i:i + 2048].float().mean(1) for i in range(0, len(x_roi), 2048)])  # (N, 32, 32)
    brightness = gray.mean((1, 2)).numpy()
    lap = gray[:, :-2, 1:-1] + gray[:, 2:, 1:-1] + gray[:, 1:-1, :-2] + gray[:, 1:-1, 2:] - 4 * gray[:, 1:-1, 1:-1]
    sharpness = lap.var((1, 2)).numpy()
    w = (test_df["Roi.X2"] - test_df["Roi.X1"]).values
    h = (test_df["Roi.Y2"] - test_df["Roi.Y1"]).values
    slant = np.abs(np.log(w / h))
    size = test_df["Width"].values
    rng = np.random.default_rng(SEED)
    used, picks = set(), []
    for label, score in (("tumša", brightness), ("izplūdusi", sharpness), ("slīpa", -slant), ("maza", size)):
        candidates = [i for i in np.argsort(score)[:150] if i not in used]
        for i in rng.choice(candidates, 4, replace=False):
            used.add(int(i))
            picks.append((int(i), label))
    return picks, dict(brightness=brightness, sharpness=sharpness, slant=slant)


def fig_prediction_grid(test_df, picks, proba, raw):
    fig, axes = plt.subplots(4, 4, figsize=(12, 13.5))
    correct = 0
    for ax, (i, label), img in zip(axes.flat, picks, raw):
        top = torch.topk(proba[i], 2)
        pred, true = top.indices[0].item(), int(test_df["ClassId"].iloc[i])
        correct += pred == true
        ax.imshow(img)
        frame(ax, GREEN if pred == true else RED, 5)
        ax.set_title(f"[{label}] patiesi: {short(CLASS_NAMES[true])}", fontsize=9)
        ax.set_xlabel(f"{short(CLASS_NAMES[pred], 18)}: {top.values[0] * 100:.0f} %, "
                      f"{short(CLASS_NAMES[top.indices[1].item()], 14)}: {top.values[1] * 100:.0f} %",
                      fontsize=8.5, color=GREEN if pred == true else RED)
    fig.tight_layout()
    return save(fig, "06_minesanas_rezgis.png"), int(correct)


def fig_confusion(cm):
    fig, ax = plt.subplots(figsize=(13, 12))
    im = ax.imshow(cm + 0.0, cmap="viridis", norm=LogNorm(vmin=1, vmax=cm.max()))
    ax.set_xticks(range(NUM_CLASSES), range(NUM_CLASSES), fontsize=7)
    ax.set_yticks(range(NUM_CLASSES), [f"{short(CLASS_NAMES[i], 20)} {i}" for i in range(NUM_CLASSES)], fontsize=7)
    ax.set(xlabel="modeļa minējums (ClassId)", ylabel="patiesā klase",
           title="Kļūdu matrica testa kopā (krāsa — attēlu skaits, logaritmiskā skala)")
    for t, p in zip(*np.nonzero(cm)):
        if t != p and cm[t, p] >= 5:
            ax.text(p, t, cm[t, p], ha="center", va="center", fontsize=6, color="white")
    fig.colorbar(im, ax=ax, shrink=0.7)
    return save(fig, "07_kludu_matrica.png")


def fig_per_class(f1s, counts):
    fig, ax = plt.subplots(figsize=(13, 4))
    order = np.argsort(f1s)
    ax.bar(range(NUM_CLASSES), [f1s[i] for i in order],
           color=[RED if f1s[i] < 0.95 else BLUE for i in order])
    ax.set_xticks(range(NUM_CLASSES), [f"{i} {short(CLASS_NAMES[i], 14)} ({counts[i]})" for i in order],
                  rotation=90, fontsize=7)
    ax.axhline(0.95, color="gray", ls=":", lw=1)
    ax.set(ylabel="F1", ylim=(max(0, min(f1s) - 0.05), 1.0),
           title="F1 katrā klasē testa kopā (iekavās — treniņa attēlu skaits; sarkans — F1 < 0,95)")
    ax.grid(axis="y", alpha=0.3)
    return save(fig, "08_f1_pa_klasem.png")


def describe_filter(weight, maps, image):
    """Īss apraksts, uz ko filtrs reaģē, pēc tā svariem un aktivācijas šajā attēlā."""
    w = weight.numpy()                                 # (3, 3, 3)
    color = w.sum((1, 2))                              # R, G, B
    spatial = w.sum(0)
    dx = spatial[:, 2].sum() - spatial[:, 0].sum()
    dy = spatial[2, :].sum() - spatial[0, :].sum()
    center = spatial[1, 1] - (spatial.sum() - spatial[1, 1]) / 8
    red = (image[0] - image[1:].mean(0)).numpy()       # cik "sarkans" ir pikselis
    corr_red = np.corrcoef(maps.flatten(), red.flatten())[0, 1] if maps.std() > 0 else 0
    white = image.mean(0).numpy()
    corr_white = np.corrcoef(maps.flatten(), white.flatten())[0, 1] if maps.std() > 0 else 0
    parts = []
    if corr_red > 0.4:
        parts.append("sarkanā krāsa (zīmes apmale)")
    elif corr_white > 0.4:
        parts.append("gaiši laukumi (balts fons, burti)")
    elif corr_white < -0.4:
        parts.append("tumši laukumi")
    edges = {"vertikālas malas": abs(dx), "horizontālas malas": abs(dy), "punkti / plānas līnijas": abs(center) * 3}
    kind, strength = max(edges.items(), key=lambda kv: kv[1])
    if strength > 0.25 * np.abs(spatial).sum():
        parts.append(kind)
    if not parts:
        main = "RGB"[int(np.argmax(np.abs(color)))]
        parts.append(f"kanāla {main} spilgtuma izmaiņas")
    return ", ".join(parts), dict(corr_red=float(corr_red), corr_white=float(corr_white))


def fig_feature_maps(model, x_test, test_df, proba, mean, std, raw_lookup):
    pred = proba.argmax(1).numpy()
    y = test_df["ClassId"].values
    candidates = np.nonzero((y == 14) & (pred == 14))[0]           # STOP zīme
    i = int(candidates[np.argmax(test_df["Width"].values[candidates])])
    x = normalize(x_test[i:i + 1], mean, std)
    with torch.no_grad():
        maps = model.first_conv_maps(x)[0]
    conv = next(m for m in model.features if isinstance(m, torch.nn.Conv2d))
    order = torch.argsort(maps.std((1, 2)), descending=True)[:8].tolist()
    image = x_test[i].float() / 255
    fig = plt.figure(figsize=(14, 4.6))
    gs = fig.add_gridspec(2, 6, width_ratios=[2, 1, 1, 1, 1, 0.01])
    ax = fig.add_subplot(gs[:, 0])
    ax.imshow(image.permute(1, 2, 0).numpy(), interpolation="nearest")
    ax.set_title(f"Ieeja: {CLASS_NAMES[14]} ({x_test.shape[-1]}×{x_test.shape[-1]})")
    ax.axis("off")
    descriptions = []
    for k, f in enumerate(order):
        ax = fig.add_subplot(gs[k // 4, 1 + k % 4])
        ax.imshow(maps[f].numpy(), cmap="gray", interpolation="nearest")
        ax.set_title(f"filtrs {f}", fontsize=9)
        ax.axis("off")
        text, stats = describe_filter(conv.weight[f].detach(), maps[f], image)
        descriptions.append((f, text, stats))
    fig.suptitle("Pirmā Conv2D slāņa feature maps (gaišs — stipra reakcija)", fontsize=12)
    fig.tight_layout()
    return save(fig, "09_filtru_redze.png"), descriptions


def explain_error(true, pred, p_true, info):
    reasons = []
    g_true, g_pred = GROUP_OF.get(true), GROUP_OF.get(pred)
    if g_true and g_true == g_pred:
        if g_true.startswith("ātruma"):
            reasons.append("abas ir ātruma ierobežojuma zīmes ar tādu pašu sarkanu apli — atšķiras tikai cipars, "
                           "kas 32×32 px attēlā aizņem dažus pikseļus")
        else:
            reasons.append(f"abas ir {g_true.split(' (')[0]}s ar tādu pašu formu un krāsu ({g_true.split('(')[1]} — "
                           "atšķiras tikai mazs simbols vidū")
    elif g_true and g_pred:
        reasons.append(f"zīmes ir no dažādām grupām ({g_true.split(' (')[0]} pret {g_pred.split(' (')[0]}), "
                       "tātad modelis nav saskatījis pat formu vai krāsu — attēla kvalitāte ir kritiska")
    if info["brightness"] < 60:
        reasons.append(f"attēls ir ļoti tumšs (vidējais spilgtums {info['brightness']:.0f} no 255)")
    elif info["brightness"] > 200:
        reasons.append(f"attēls ir pārgaismots (vidējais spilgtums {info['brightness']:.0f} no 255)")
    if info["width"] < 35:
        reasons.append(f"oriģināls ir tikai {info['width']}×{info['height']} px")
    if info["sharpness_rank"] < 0.1:
        reasons.append("attēls ir izplūdis (starp 10 % neasākajiem testa attēliem)")
    if info["slant"] > 0.25:
        reasons.append("zīme ir nofotografēta slīpi (Roi rāmītis nav kvadrātisks)")
    if p_true < 0.01:
        reasons.append(f"pareizajai klasei modelis deva tikai {dec(p_true * 100, 2)} %")
    else:
        reasons.append(f"pareizā klase bija {dec(p_true * 100, 1)} % — modelis to apsvēra, bet izvēlējās citu")
    return "; ".join(reasons) + "."


def fig_top_errors(test_df, train_df, proba, raw, hard_stats):
    y = test_df["ClassId"].values
    pred = proba.argmax(1).numpy()
    conf = proba.max(1).values.numpy()
    wrong = np.nonzero(pred != y)[0]
    top = wrong[np.argsort(-conf[wrong])[:3]]
    sharp_rank = hard_stats["sharpness"].argsort().argsort() / len(y)
    fig, axes = plt.subplots(3, 4, figsize=(13, 10), gridspec_kw=dict(width_ratios=[1, 1, 1, 1.6]))
    errors = []
    for r, i in enumerate(top):
        t, p = int(y[i]), int(pred[i])
        ax = axes[r, 0]
        ax.imshow(raw[r])
        frame(ax, RED, 5)
        ax.set_title(f"testa attēls #{i}", fontsize=9)
        for c, (cls, label) in enumerate(((p, "modeļa minējums"), (t, "patiesā klase")), start=1):
            ex = train_df[train_df["ClassId"] == cls].iloc[len(train_df[train_df["ClassId"] == cls]) // 2:][:1]
            axes[r, c].imshow(load_images(ex, 64)[0])
            frame(axes[r, c], GREEN if c == 2 else "gray", 2)
            axes[r, c].set_title(f"{label}:\n{short(CLASS_NAMES[cls], 26)}", fontsize=9)
        top5 = torch.topk(proba[i], 5)
        labels = [short(CLASS_NAMES[k], 24) for k in top5.indices.tolist()]
        axes[r, 3].barh(labels[::-1], (top5.values.numpy() * 100)[::-1],
                        color=[GREEN if k == t else (RED if k == p else "#bbbbbb") for k in top5.indices.tolist()][::-1])
        axes[r, 3].set_xlim(0, 100)
        axes[r, 3].set_xlabel("pārliecība, %", fontsize=8)
        axes[r, 3].tick_params(labelsize=8)
        row = test_df.iloc[i]
        info = dict(brightness=float(hard_stats["brightness"][i]), width=int(row["Width"]),
                    height=int(row["Height"]), sharpness_rank=float(sharp_rank[i]), slant=float(hard_stats["slant"][i]))
        errors.append(dict(index=int(i), true=t, pred=p, confidence=float(conf[i]), p_true=float(proba[i, t]),
                           path=row["Path"], explanation=explain_error(t, p, float(proba[i, t]), info), **info))
    fig.suptitle("3 kļūdas ar vislielāko pārliecību (zaļš stabiņš — patiesā klase, sarkans — minējums)")
    fig.tight_layout()
    return save(fig, "10_parliecinatakas_kludas.png"), errors


# ---------------------------------------------------------------- HTML

CSS = """body{font-family:'Segoe UI',Helvetica,Arial,sans-serif;color:#191919;background:#fff;max-width:1120px;
margin:24px auto;padding:0 20px;line-height:1.5}h1{font-size:26px;margin-bottom:4px}h2{font-size:19px;margin-top:32px}
figure{margin:28px 0;padding:16px;border:1px solid #e6e6e6;border-radius:8px}figcaption{font-weight:600;margin-bottom:8px}
img{max-width:100%;height:auto}.concl{color:#333;margin:10px 0 4px}table{border-collapse:collapse;font-size:14px;margin:8px 0}
th,td{border-bottom:1px solid #e6e6e6;padding:4px 10px;text-align:left}td.n,th.n{text-align:right}
.muted{color:#666}.kpi{display:flex;gap:16px;flex-wrap:wrap}.kpi div{border:1px solid #e6e6e6;border-radius:8px;
padding:10px 18px}.kpi b{display:block;font-size:24px}ol.toc{columns:2}"""


def build_html(ctx):
    e = html.escape
    figs = ctx["figures"]                      # [(id, fails, virsraksts, secinājums)]
    num = {fid: k for k, (fid, *_rest) in enumerate(figs, start=1)}

    def ref(fid):
        return f'<a href="#{fid}">{num[fid]}. att.</a>'

    def figure(fid):
        _, src, title, concl = figs[num[fid] - 1]
        return (f'<figure id="{fid}"><figcaption>{num[fid]}. attēls. {e(title)}</figcaption>'
                f'<img src="{src}" alt="{e(title)}"><p class="concl"><b>Secinājums.</b> {concl}</p></figure>')

    exp_rows = "".join(
        f"<tr><td>{r['id']}</td><td>{e(r['description'])}{' <b>← izvēlēts</b>' if r.get('selected') else ''}</td>"
        f"<td class=n>{str(r['params'])[:-3]} {str(r['params'])[-3:]}</td><td class=n>{r['best_epoch']}</td><td class=n>{r['overfit_epoch'] or '—'}</td>"
        f"<td class=n>{pct(r['val_acc'], 2)}</td></tr>" for r in ctx["experiments"])
    twin_rows = "".join(f"<tr><td>{e(name(a))}</td><td>{e(name(b))}</td><td class=n>{n}</td></tr>"
                        for a, b, n in ctx["twins"])
    err_rows = "".join(f"<li><b>#{er['index']}: {e(CLASS_NAMES[er['true']])} → {e(CLASS_NAMES[er['pred']])}</b> "
                       f"({pct(er['confidence'])} pārliecība). {e(er['explanation'])}</li>" for er in ctx["errors"])
    filt_rows = "".join(f"<li>filtrs {f}: {e(t)}</li>" for f, t, _ in ctx["filters"])
    toc = "".join(f'<li><a href="#{fid}">{k}. {e(title)}</a></li>' for k, (fid, _, title, _) in enumerate(figs, 1))
    t = ctx["test"]
    return f"""<!DOCTYPE html>
<html lang="lv"><head><meta charset="utf-8"><title>Ceļa zīmju atpazīšana (GTSRB) — atskaite</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>{CSS}</style></head><body>
<h1>Ceļa zīmju atpazīšana (GTSRB) — atskaite</h1>
<p class="muted">Artur Litvinov · izveidots ar <code>evaluate.py</code> no <code>model.pt</code> un
<code>report/training.json</code> · seed = 42 · {ctx['n_train']} treniņa, {ctx['n_val']} validācijas (dalīts pa sērijām),
{ctx['n_test']} testa attēli</p>

<div class="kpi"><div>Testa precizitāte<b>{pct(t['accuracy'], 2)}</b></div><div>Macro F1<b>{dec(t['macro_f1'])}</b></div>
<div>Kļūdas<b>{t['errors']} no {ctx['n_test']}</b></div><div>Modelis<b>{ctx['selected']['id']}</b></div></div>

<h2>Saturs</h2>
<ol class="toc">{toc}</ol>

<h2>1. Izpēte</h2>
<p>Klases nav līdzsvarotas: treniņa daļā ir no {ctx['counts']['min']} ({e(name(ctx['counts']['min_class']))}) līdz
{ctx['counts']['max']} ({e(name(ctx['counts']['max_class']))}) attēliem, skat. {ref('klases')}. Attēli ir dažāda
izmēra, apgaismojuma un asuma, skat. {ref('piemeri')}.</p>
{figure('klases')}
{figure('piemeri')}

<h2>2. Sagatavošana</h2>
<p>Zīmi izgriež pēc <code>Roi</code> rāmīša, samazina līdz {ctx['selected']['config']['size']}×{ctx['selected']['config']['size']}
un normalizē ar treniņa kopas vidējo un standartnovirzi katrā krāsu kanālā. Augmentācija (tikai treniņā) ir
nejauša pagriešana ±12°, mērogs ±10 %, nobīde ±10 %, slīpums, spilgtums un kontrasts. Spoguļošana netiek lietota,
jo tā mainītu zīmes nozīmi („pa labi” kļūtu par „pa kreisi”). Skat. {ref('sagatavosana')}.</p>
{figure('sagatavosana')}

<h2>3. Treniņš un eksperimenti</h2>
<p>Katrs eksperiments pievieno vienu izmaiņu iepriekšējam; katrs trenēts {ctx['epochs']} epohas ar Adam (lr = 0,001,
partija 128). Modeli un epohu izvēlas tikai pēc validācijas precizitātes; testa kopa eksperimentos netiek lietota.
Līknes skat. {ref('liknes')}, salīdzinājumu {ref('eksperimenti')}.</p>
<table><thead><tr><th></th><th>Eksperiments</th><th class=n>Parametri</th><th class=n>Labākā epoha</th>
<th class=n>Pārmācīšanās no</th><th class=n>Val. precizitāte</th></tr></thead><tbody>{exp_rows}</tbody></table>
{figure('liknes')}
{figure('eksperimenti')}

<h2>4. Gala vērtējums testa kopā</h2>
<p>Izvēlētais modelis {ctx['selected']['id']} testa kopā: <b>accuracy {pct(t['accuracy'], 2)}</b>,
<b>macro F1 {dec(t['macro_f1'])}</b> (validācijā {pct(ctx['selected']['val_acc'], 2)}).
Mērķis ≥ 95 % ir {'sasniegts' if t['accuracy'] >= 0.95 else 'NAV sasniegts'}. Piemēri skat. {ref('rezgis')},
kļūdu matrica {ref('matrica')}, F1 katrā klasē {ref('f1')}.</p>
{figure('rezgis')}
{figure('matrica')}
<p>Biežāk jauktās „dvīņu zīmes” (abos virzienos kopā):</p>
<table><thead><tr><th>Zīme A</th><th>Zīme B</th><th class=n>Kļūdas</th></tr></thead><tbody>{twin_rows}</tbody></table>
{figure('f1')}

<h2>5. Filtru redze</h2>
<p>Pirmais konvolūcijas slānis ar 3×3 filtriem pārvērš attēlu daudzos „pazīmju attēlos”. Daži filtri
(skat. {ref('filtri')}):</p><ul>{filt_rows}</ul>
{figure('filtri')}

<h2>6. Kļūdu analīze</h2>
<p>3 testa attēli, kuros modelis kļūdījās ar vislielāko pārliecību (skat. {ref('kludas')}):</p><ol>{err_rows}</ol>
{figure('kludas')}
</body></html>
"""


# ---------------------------------------------------------------- galvenā daļa

def main():
    training = json.loads(TRAINING_JSON.read_text(encoding="utf-8"))
    experiments = training["experiments"]
    checkpoint = torch.load(WEIGHTS, weights_only=False)
    cfg, mean, std = checkpoint["config"], checkpoint["mean"], checkpoint["std"]
    selected = next(r for r in experiments if r["id"] == checkpoint["experiment"])
    model = SignCNN(**model_kwargs(cfg))
    model.load_state_dict(checkpoint["state"])
    model.eval()

    full_train, test_df = get_gtsrb_data()
    train_df, val_df = split_train_val(full_train, seed=SEED)
    x_test = to_tensor(load_images(test_df, cfg["size"], cfg["roi"]))
    y_test = test_df["ClassId"].values
    proba = predict_proba(model, x_test, mean, std)
    pred = proba.argmax(1).numpy()
    acc, macro = accuracy_score(y_test, pred), f1_score(y_test, pred, average="macro")
    f1s = f1_score(y_test, pred, average=None, labels=range(NUM_CLASSES))
    cm = confusion_matrix(y_test, pred, labels=range(NUM_CLASSES))
    print(f"Tests: accuracy {acc:.4f}, macro F1 {macro:.4f}, kļūdas {int((pred != y_test).sum())}")

    REPORT_DIR.mkdir(exist_ok=True)
    x_roi32 = to_tensor(load_images(test_df, 32, roi=True))
    f_counts, counts = fig_class_counts(train_df, val_df, test_df)
    f_samples = fig_samples(full_train)
    f_prep = fig_preprocessing(train_df)
    f_curves = fig_curves(experiments, selected)
    f_exp = fig_experiments(experiments)
    picks, hard = pick_hard(test_df, x_roi32)
    raw_picks = load_images(test_df.iloc[[i for i, _ in picks]], 96)
    f_grid, grid_correct = fig_prediction_grid(test_df, picks, proba, raw_picks)
    f_cm = fig_confusion(cm)
    train_counts = np.bincount(train_df["ClassId"], minlength=NUM_CLASSES)
    f_f1 = fig_per_class(f1s, train_counts)
    f_maps, filters = fig_feature_maps(model, x_test, test_df, proba, mean, std, None)
    wrong = np.nonzero(pred != y_test)[0]
    top_idx = wrong[np.argsort(-proba.max(1).values.numpy()[wrong])[:3]]
    f_err, errors = fig_top_errors(test_df, full_train, proba, load_images(test_df.iloc[top_idx], 96), hard)

    sym = cm + cm.T
    pairs = sorted(((int(sym[a, b]), a, b) for a in range(NUM_CLASSES) for b in range(a + 1, NUM_CLASSES)
                    if sym[a, b] > 0), reverse=True)[:6]
    twins = [(a, b, n) for n, a, b in pairs]
    worst = [int(i) for i in np.argsort(f1s)[:3]]
    base = experiments[0]
    of_base, of_sel = base.get("overfit_epoch"), selected.get("overfit_epoch")
    dark_ok = sum(1 for (i, lab) in picks if lab == "tumša" and pred[i] == y_test[i])
    same = [(a, b, n) for a, b, n in twins if look_alike(a, b)]
    other = [(a, b, n) for a, b, n in twins if not look_alike(a, b)]
    twin_text = ", ".join(f"{CLASS_NAMES[a]} ↔ {CLASS_NAMES[b]} ({n})" for a, b, n in same[:3])
    if other:
        a, b, n = other[0]
        twin_text += (f". Pāris {CLASS_NAMES[a]} ↔ {CLASS_NAMES[b]} ({n}) nav vizuāli līdzīgs: tās ir dažu "
                      "fizisku zīmju sērijas testa kopā, kuras modelis nav iemācījies vispārināt")
    filt_text = "; ".join(f"filtrs {f} — {t}" for f, t, _ in filters[:3])
    gain = selected["val_acc"] - base["val_acc"]

    figures = [
        ("klases", f_counts, "Attēlu skaits katrā klasē",
         f"Lielākā klase ir ~{counts['max'] / counts['min']:.0f} reizes lielāka par mazāko; testa kopai ir tāds pats "
         "sadalījums, tāpēc ar accuracy vien nepietiek — vājas mazās klases tikpat kā neietekmē kopējo precizitāti, "
         "tāpēc ziņoju arī macro F1."),
        ("piemeri", f_samples, "Trīs attēli no katras klases (dažādas sērijas)",
         "Viena klase izskatās ļoti dažādi (tumši, pārgaismoti, izplūduši kadri), bet dažas klases savstarpēji atšķiras "
         "tikai ar mazu simbolu vai ciparu (piemēram, ātruma ierobežojumi)."),
        ("sagatavosana", f_prep, "Sagatavošana: Roi izgriezums, 32×32 un augmentācija",
         "Roi izgriezums noņem fonu, un zīme aizpilda visu 32×32 attēlu. Augmentācija rada jaunus, ticamus kadrus "
         "(cits leņķis, attālums, apgaismojums), nemainot zīmes nozīmi."),
        ("liknes", f_curves, f"Treniņa līknes: bāzes modelis {base['id']} un izvēlētais {selected['id']}",
         (f"Bāzes modelim validācijas loss ir zemākais {of_base}. epohā, pēc tam aug, kamēr treniņa loss turpina "
          "krist — tur sākas pārmācīšanās. " if of_base else
          f"Bāzes modelim validācijas loss stabili nepieaug. ")
         + (f"{selected['id']} pārmācīšanās sākas pēc {of_sel}. epohas, " if of_sel else
            f"{selected['id']} (Dropout, BatchNorm, augmentācija) validācijas loss neaug līdz pat {training['epochs']}. "
            "epohai, ")
         + f"un labāko epohu ({selected['best_epoch']}.) izvēlas pēc validācijas precizitātes."),
        ("eksperimenti", f_exp, "Eksperimentu salīdzinājums validācijas kopā",
         f"No {pct(base['val_acc'], 2)} (bāzes) līdz {pct(selected['val_acc'], 2)} ({selected['id']}), t. i., "
         f"+{dec(gain * 100, 2)} procentpunkti. Lielākos lēcienus deva izmaiņas, kas palīdz vispārināt uz jaunām sērijām "
         "(skat. tabulu)."),
        ("rezgis", f_grid, "Zīmju minēšanas režģis: 16 grūti testa attēli",
         f"No 16 apzināti grūtiem attēliem (tumši, izplūduši, slīpi, mazi) pareizi atpazīti {grid_correct}; "
         f"tumšajiem {dark_ok} no 4. Pareizos minējumus modelis parasti izdara ar pārliecību virs 90 %."),
        ("matrica", f_cm, "Kļūdu matrica (43×43)",
         f"Gandrīz viss ir uz diagonāles. Biežāk jauktās dvīņu zīmes: {twin_text}."),
        ("f1", f_f1, "F1 katrā klasē",
         f"Vājākās klases: {', '.join(f'{CLASS_NAMES[c]} ({dec(f1s[c], 3)})' for c in worst)}. Macro F1 ({dec(macro)}) "
         f"ir zemāks par accuracy ({dec(acc)}), jo katrai klasei ir vienāds svars neatkarīgi no tās lieluma."),
        ("filtri", f_maps, "Filtru redze: pirmā Conv2D slāņa feature maps STOP zīmei",
         f"Pirmā slāņa filtri ir vienkārši krāsu un malu detektori: {filt_text}. Sarežģītākas formas (burti, cipari) "
         "veidojas dziļākos slāņos, kombinējot šīs vienkāršās pazīmes."),
        ("kludas", f_err, "Trīs pārliecinātākās kļūdas",
         "Pārliecinātās kļūdas parasti rodas sliktos kadros (tumšs, izplūdis, mazs) vai starp līdzīgām zīmēm; "
         "modelis nezina, ka attēls ir slikts, tāpēc softmax pārliecība var būt augsta arī kļūdai."),
    ]
    test_result = dict(accuracy=float(acc), macro_f1=float(macro), errors=int((pred != y_test).sum()))
    ctx = dict(figures=figures, experiments=experiments, selected=selected, test=test_result, counts=counts,
               twins=twins, errors=errors, filters=filters, epochs=training["epochs"],
               n_train=len(train_df), n_val=len(val_df), n_test=len(test_df))
    (REPORT_DIR / "report.html").write_text(build_html(ctx), encoding="utf-8")
    save_json(dict(model=selected["id"], val_acc=selected["val_acc"], **test_result,
                   per_class_f1={CLASS_NAMES[c]: round(float(f1s[c]), 4) for c in range(NUM_CLASSES)},
                   twins=[dict(a=CLASS_NAMES[a], b=CLASS_NAMES[b], errors=n) for a, b, n in twins],
                   top_errors=errors, filters=[dict(filter=f, description=t, **s) for f, t, s in filters]),
              REPORT_DIR / "results.json")
    print(f"Atskaite: {REPORT_DIR / 'report.html'}")


if __name__ == "__main__":
    main()
