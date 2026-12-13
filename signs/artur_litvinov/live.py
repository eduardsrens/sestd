"""Grafiskā vide: palaid `python signs/artur_litvinov/live.py` un skaties, kā CNN mācās.

Logā (atjaunojas treniņa laikā):
  * loss līkne (katra partija + validācijas loss katras epohas beigās);
  * validācijas precizitātes līkne un epohas numurs;
  * 9 validācijas zīmes ar modeļa minējumu un pārliecību (zaļš rāmītis — pareizi, sarkans — kļūda).

Ātrs paraugs (~1 min): katrs 8. treniņa attēls (train_df.iloc[::8]) un dažas epohas.
Testa kopa šeit netiek lietota, un šie skaitļi eksperimentu tabulā nenonāk.
"""
import time

import matplotlib.pyplot as plt
import numpy as np
import torch

from common import (CLASS_NAMES, SEED, channel_stats, get_gtsrb_data, load_images, predict_proba, split_train_val,
                    to_tensor, train)

EPOCHS = 8
CFG = dict(size=32, roi=True, blocks=2, double=False, batchnorm=True, dropout=0.3, augment=False)
GREEN, RED = "#2ca02c", "#d62728"


def short(name, n=18):
    return name if len(name) <= n else name[:n - 1] + "…"


def main():
    train_df, _ = get_gtsrb_data()                     # testa kopu neizmanto
    train_df, val_df = split_train_val(train_df, seed=SEED)
    train_df = train_df.iloc[::8].reset_index(drop=True)   # katrs 8. — dati ir sakārtoti pa klasēm
    x_train = to_tensor(load_images(train_df, CFG["size"], CFG["roi"]))
    x_val = to_tensor(load_images(val_df, CFG["size"], CFG["roi"]))
    y_train = torch.tensor(train_df["ClassId"].values)
    y_val = torch.tensor(val_df["ClassId"].values)
    shown = np.random.default_rng(SEED).choice(len(val_df), 9, replace=False)
    raw_val = load_images(val_df.iloc[shown], 64, roi=False)   # rādīšanai — lielāks attēls ar fonu

    plt.ion()
    fig = plt.figure(figsize=(14, 7.2))
    fig.canvas.manager.set_window_title("Ceļa zīmes — CNN mācās (GTSRB)")
    grid = fig.add_gridspec(3, 5, width_ratios=[1.6, 1.6, 1, 1, 1], hspace=0.55, wspace=0.35)
    ax_loss = fig.add_subplot(grid[0:2, 0:2])
    ax_acc = fig.add_subplot(grid[2, 0:2])
    sign_axes = [fig.add_subplot(grid[r, 2 + c]) for r in range(3) for c in range(3)]
    header = fig.suptitle("", fontsize=13)
    state = dict(steps=[], losses=[], epoch=0, start=time.time())
    steps_per_epoch = -(-len(y_train) // 128)

    def draw_curves(history=None):
        ax_loss.clear()
        ax_loss.plot(state["steps"], state["losses"], color="#9ecae1", lw=0.8, label="treniņa loss (partija)")
        if len(state["losses"]) >= 10:
            smooth = np.convolve(state["losses"], np.ones(10) / 10, mode="valid")
            ax_loss.plot(state["steps"][9:], smooth, color="#1f77b4", lw=1.8, label="treniņa loss (vidējais)")
        if history:
            xs = [(e + 1) * steps_per_epoch for e in range(len(history["val_loss"]))]
            ax_loss.plot(xs, history["val_loss"], "o-", color="#ff7f0e", lw=2, label="validācijas loss")
        ax_loss.set(title="Loss", xlabel="partija", yscale="log")
        ax_loss.grid(alpha=0.3)
        ax_loss.legend(fontsize=8, loc="upper right")
        ax_acc.clear()
        if history:
            ax_acc.plot(range(1, len(history["val_acc"]) + 1), [a * 100 for a in history["val_acc"]],
                        "o-", color="#2ca02c", lw=2)
            ax_acc.annotate(f"{history['val_acc'][-1] * 100:.1f} %",
                            (len(history["val_acc"]), history["val_acc"][-1] * 100),
                            xytext=(-30, -14), textcoords="offset points", fontsize=9)
        ax_acc.set(title="Validācijas precizitāte, %", xlabel="epoha", xlim=(0.5, EPOCHS + 0.5), ylim=(0, 100))
        ax_acc.set_xticks(range(1, EPOCHS + 1))
        ax_acc.grid(alpha=0.3)

    def draw_signs(model, mean, std):
        proba = predict_proba(model, x_val[shown], mean, std)
        for ax, i, img, p in zip(sign_axes, shown, raw_val, proba):
            ax.clear()
            ax.imshow(img)
            ax.set_xticks([])
            ax.set_yticks([])
            top = torch.topk(p, 2)
            pred, true = top.indices[0].item(), int(val_df["ClassId"].iloc[i])
            color = GREEN if pred == true else RED
            for spine in ax.spines.values():
                spine.set_edgecolor(color)
                spine.set_linewidth(4)
            ax.set_title(f"{short(CLASS_NAMES[pred])}: {top.values[0] * 100:.0f} %", fontsize=8, color=color)
            ax.set_xlabel(f"patiesi: {short(CLASS_NAMES[true])}", fontsize=7)

    def refresh(text):
        header.set_text(text)
        fig.canvas.draw_idle()
        plt.pause(0.001)
        if not plt.fignum_exists(fig.number):
            raise KeyboardInterrupt  # logs aizvērts — beidz treniņu

    def on_batch(step, loss):
        state["steps"].append(step)
        state["losses"].append(loss)
        if step % 5 == 0:
            draw_curves(state.get("history"))
            refresh(f"Epoha {state['epoch'] + 1}/{EPOCHS} · partija {step}/{steps_per_epoch * EPOCHS} · "
                    f"{len(y_train)} treniņa attēli · {time.time() - state['start']:.0f} s")

    def on_epoch(epoch, history, model):
        state["epoch"], state["history"] = epoch, history
        draw_curves(history)
        draw_signs(model, mean_std[0], mean_std[1])
        refresh(f"Epoha {epoch}/{EPOCHS} · validācijas precizitāte {history['val_acc'][-1] * 100:.1f} % · "
                f"{time.time() - state['start']:.0f} s")

    mean_std = channel_stats(x_train)   # tie paši, ko train() aprēķina iekšā
    draw_curves()
    refresh("Sāk treniņu ...")
    try:
        _, history, _, _ = train(CFG, x_train, y_train, x_val, y_val, EPOCHS, on_epoch=on_epoch, on_batch=on_batch)
    except KeyboardInterrupt:
        return
    best = max(history["val_acc"])
    refresh(f"Gatavs: {EPOCHS} epohas, {time.time() - state['start']:.0f} s · labākā validācijas precizitāte "
            f"{best * 100:.1f} % (ātrs paraugs, nav gala rezultāts)")
    plt.ioff()
    plt.show()


if __name__ == "__main__":
    main()
