"""Pilnais treniņš: visi eksperimenti ar visiem treniņa datiem.

    python signs/artur_litvinov/train.py

Katrs eksperiments pievieno vienu izmaiņu iepriekšējam. Modeli un epohu izvēlas TIKAI pēc validācijas kopas
(split_train_val dala pa sērijām, seed=42); testa kopa šeit netiek ielādēta.

Saglabā:
    model.pt                         labākā eksperimenta svari (repozitorijā neliek)
    report/training.json             visu eksperimentu līknes un validācijas rezultāti
    report/training_curves.png       treniņa līknes, pārzīmē katras epohas beigās
"""
import argparse
import json
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import torch  # noqa: E402

from common import (REPORT_DIR, SEED, TRAINING_JSON, WEIGHTS, get_gtsrb_data, load_images,  # noqa: E402
                    overfit_epoch, save_json, split_train_val, to_tensor, train)

EPOCHS = 15
BASE = dict(size=32, roi=False, blocks=2, double=False, batchnorm=False, dropout=0.0,
            augment=False, class_weights=False)

# (id, apraksts, izmaiņas pret iepriekšējo eksperimentu)
EXPERIMENTS = [
    ("E1", "Bāzes CNN: 2 Conv2D (32, 64), 32×32", {}),
    ("E2", "+ Roi izgriešana (zīme bez fona)", dict(roi=True)),
    ("E3", "+ BatchNorm", dict(batchnorm=True)),
    ("E4", "+ Dropout (0,2 pēc konvolūcijām, 0,4 pirms izejas)", dict(dropout=0.4)),
    ("E5", "+ augmentācija (pagrieziens, mērogs, nobīde, slīpums, spilgtums; bez spoguļošanas)", dict(augment=True)),
    ("E6", "+ dziļāks tīkls: 3 Conv2D slāņi (32, 64, 128)", dict(blocks=3)),
    ("E7", "+ klašu svari zaudējumu funkcijā", dict(class_weights=True)),
]


def plot_curves(results, path, title_suffix=""):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    colors = plt.cm.tab10.colors
    for i, r in enumerate(results):
        h, c = r["history"], colors[i % 10]
        epochs = range(1, len(h["val_loss"]) + 1)
        for ax, key in zip(axes, ("loss", "acc")):
            ax.plot(epochs, h[f"train_{key}"], "--", color=c, alpha=0.6, lw=1)
            ax.plot(epochs, h[f"val_{key}"], "-", color=c, lw=1.8, label=r["id"])
        of = overfit_epoch(h)
        if of:
            axes[0].axvline(of, color=c, ls=":", lw=1)
            axes[0].annotate(f"{r['id']}: pārmācīšanās\nno {of}. epohas", (of, h["val_loss"][of - 1]),
                             xytext=(6, 18), textcoords="offset points", fontsize=8, color=c,
                             arrowprops=dict(arrowstyle="->", color=c))
    axes[0].set(title="Loss (raustīta — treniņš, pilna — validācija)", xlabel="epoha", yscale="log")
    axes[1].set(title="Precizitāte (raustīta — treniņš, pilna — validācija)", xlabel="epoha", ylim=(0.8, 1.0))
    axes[1].legend(loc="lower right", fontsize=8, ncol=2)
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.suptitle("Treniņa līknes" + title_suffix)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=EPOCHS)
    parser.add_argument("--resume", action="store_true",
                        help="neatkārtot eksperimentus, kas jau pabeigti report/training.json (pēc pārtraukuma)")
    args = parser.parse_args()
    done = {}
    if args.resume and TRAINING_JSON.exists() and WEIGHTS.exists():
        old = json.loads(TRAINING_JSON.read_text(encoding="utf-8"))
        if old.get("epochs") == args.epochs:
            done = {r["id"]: r for r in old["experiments"] if "val_acc" in r}

    torch.set_num_threads(max(1, torch.get_num_threads()))
    train_df, _ = get_gtsrb_data()           # testa kopu šeit neizmanto
    train_df, val_df = split_train_val(train_df, seed=SEED)
    print(f"Treniņam: {len(train_df)}, validācijai: {len(val_df)} attēli")
    y_train = torch.tensor(train_df["ClassId"].values)
    y_val = torch.tensor(val_df["ClassId"].values)

    cfg, results, best = dict(BASE), [], None
    for exp_id, description, change in EXPERIMENTS:
        cfg = {**cfg, **change}
        if exp_id in done and done[exp_id]["config"] == cfg:
            record = done[exp_id]
            results.append(record)
            print(f"{exp_id}: jau pabeigts, val. precizitāte {record['val_acc']:.4f}")
            if best is None or record["val_acc"] > best["val_acc"]:
                best = record
            continue
        x_train = to_tensor(load_images(train_df, cfg["size"], cfg["roi"]))
        x_val = to_tensor(load_images(val_df, cfg["size"], cfg["roi"]))
        record = dict(id=exp_id, description=description, config=dict(cfg), history={})
        results.append(record)
        start = time.time()
        print(f"\n{exp_id}: {description}")

        def on_epoch(epoch, history, model):
            record["history"] = {k: list(v) for k, v in history.items()}
            print(f"  epoha {epoch:2d}: train loss {history['train_loss'][-1]:.4f} acc {history['train_acc'][-1]:.4f}"
                  f" | val loss {history['val_loss'][-1]:.4f} acc {history['val_acc'][-1]:.4f}"
                  f"  ({time.time() - start:.0f} s)", flush=True)
            plot_curves(results, REPORT_DIR / "training_curves.png", f" — {exp_id}, {epoch}. epoha")
            save_json(dict(epochs=args.epochs, seed=SEED, experiments=results), TRAINING_JSON)

        model, history, mean, std = train(cfg, x_train, y_train, x_val, y_val, args.epochs, on_epoch=on_epoch)
        val_acc = max(history["val_acc"])
        record.update(best_epoch=history["val_acc"].index(val_acc) + 1, val_acc=val_acc,
                      overfit_epoch=overfit_epoch(history), seconds=round(time.time() - start),
                      params=sum(p.numel() for p in model.parameters()))
        print(f"  → labākā validācijas precizitāte {val_acc:.4f} ({record['best_epoch']}. epohā)")
        if best is None or val_acc > best["val_acc"]:
            best = record
            torch.save(dict(config=cfg, mean=mean, std=std, experiment=exp_id, state=model.state_dict()), WEIGHTS)

    for r in results:
        r["selected"] = r is best
    save_json(dict(epochs=args.epochs, seed=SEED, selected=best["id"], experiments=results), TRAINING_JSON)
    plot_curves(results, REPORT_DIR / "training_curves.png")

    print("\n| | Eksperiments | Labākā epoha | Pārmācīšanās no | Val. precizitāte |")
    print("|---|---|---:|---:|---:|")
    for r in results:
        mark = " **← izvēlēts**" if r is best else ""
        print(f"| {r['id']} | {r['description']}{mark} | {r['best_epoch']} | {r['overfit_epoch'] or '—'} "
              f"| {r['val_acc'] * 100:.2f} % |")
    print(f"\nSvari: {WEIGHTS}\nTālāk: python evaluate.py")


if __name__ == "__main__":
    main()
