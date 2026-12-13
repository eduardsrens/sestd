"""Kopīgais kods: datu sagatavošana, augmentācija, CNN modelis un treniņa cikls.

Lieto `live.py`, `train.py` un `evaluate.py`.
"""
import hashlib
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from load_data import CLASS_NAMES, DATA_DIR, NUM_CLASSES, get_gtsrb_data, split_train_val  # noqa: E402,F401

SEED = 42
REPORT_DIR = HERE / "report"
CACHE_DIR = DATA_DIR / "_cache"          # data/ ir .gitignore failā
WEIGHTS = HERE / "model.pt"              # *.pt ir .gitignore failā
TRAINING_JSON = REPORT_DIR / "training.json"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")  # vecāka Windows konsole var nemācēt ā, ē, ķ


def set_seed(seed=SEED):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


# ---------------------------------------------------------------- dati

def _load_one(args):
    path, box, size = args
    with Image.open(DATA_DIR / path) as image:
        image = image.convert("RGB")
        if box is not None:
            image = image.crop(box)
        return np.asarray(image.resize((size, size), Image.Resampling.BILINEAR), dtype=np.uint8)


def load_images(df, size=32, roi=False):
    """Atgriež uint8 masīvu (N, size, size, 3). Rezultātu kešo mapē data/gtsrb/_cache."""
    key = hashlib.sha1(("|".join(df["Path"]) + f"|{size}|{roi}").encode()).hexdigest()[:16]
    cache = CACHE_DIR / f"{key}.npy"
    small = len(df) < 1000                 # dažus attēlus kešot nav jēgas
    if not small and cache.exists():
        return np.load(cache)
    boxes = [None] * len(df)
    if roi:  # Roi.X2/Y2 ir ieskaitot, PIL crop — neieskaitot
        boxes = list(zip(df["Roi.X1"], df["Roi.Y1"], df["Roi.X2"] + 1, df["Roi.Y2"] + 1))
    if not small:
        print(f"Ielādē {len(df)} attēlus ({size}×{size}{', Roi' if roi else ''}) ...", flush=True)
    images = np.empty((len(df), size, size, 3), dtype=np.uint8)
    with ThreadPoolExecutor(4) as pool:
        for i, image in enumerate(pool.map(_load_one, zip(df["Path"], boxes, [size] * len(df)))):
            images[i] = image
    if not small:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        np.save(cache, images)
    return images


def to_tensor(images):
    """uint8 (N, H, W, 3) -> uint8 tensors (N, 3, H, W). Uz float pārvērš tikai pa partijām."""
    return torch.from_numpy(images).permute(0, 3, 1, 2).contiguous()


def channel_stats(x_uint8, chunk=4096):
    """Vidējais un standartnovirze katrā krāsu kanālā (pa daļām, lai netērētu atmiņu)."""
    total, total_sq, n = torch.zeros(3, dtype=torch.float64), torch.zeros(3, dtype=torch.float64), 0
    for i in range(0, len(x_uint8), chunk):
        x = x_uint8[i:i + chunk].double() / 255
        total += x.sum(dim=(0, 2, 3))
        total_sq += (x ** 2).sum(dim=(0, 2, 3))
        n += x.numel() // 3
    mean = total / n
    return mean.tolist(), (total_sq / n - mean ** 2).sqrt().tolist()


def normalize(x_uint8, mean, std):
    x = x_uint8.float() / 255
    return (x - torch.tensor(mean).view(1, 3, 1, 1)) / torch.tensor(std).view(1, 3, 1, 1)


def augment(x, generator):
    """Nejauša pagriešana, mērogs, nobīde, slīpums, spilgtums un kontrasts. x: float [0, 1], (N, 3, H, W).

    Spoguļošanas NAV: "pa labi" kļūtu par "pa kreisi", un 20/50/80 km/h cipari būtu spoguļoti.
    """
    n = x.shape[0]

    def uniform(lo, hi):
        return torch.rand(n, generator=generator) * (hi - lo) + lo

    angle = uniform(-12, 12) * torch.pi / 180
    scale = uniform(0.9, 1.1)
    shear = uniform(-0.15, 0.15)
    tx, ty = uniform(-0.1, 0.1), uniform(-0.1, 0.1)
    cos, sin = torch.cos(angle) / scale, torch.sin(angle) / scale
    theta = torch.stack([torch.stack([cos, -sin + shear, tx], 1),
                         torch.stack([sin, cos, ty], 1)], 1)
    grid = F.affine_grid(theta, x.shape, align_corners=False)
    x = F.grid_sample(x, grid, padding_mode="border", align_corners=False)
    brightness = uniform(0.6, 1.4).view(n, 1, 1, 1)
    contrast = uniform(0.7, 1.3).view(n, 1, 1, 1)
    mean = x.mean(dim=(1, 2, 3), keepdim=True)
    return ((x - mean) * contrast + mean * brightness).clamp(0, 1)


# ---------------------------------------------------------------- modelis

class SignCNN(nn.Module):
    """Konfigurējams CNN.

    blocks=2, double=False: bāzes modelis — Conv(32) → pool → Conv(64) → pool → FC(128) → 43.
    double=True: katrā blokā divi Conv2D slāņi; blocks=3 pievieno trešo bloku (128 filtri).
    """

    def __init__(self, size=32, blocks=2, double=False, batchnorm=False, dropout=0.0, fc=128):
        super().__init__()
        layers, c_in = [], 3
        for i in range(blocks):
            c_out = 32 * 2 ** i
            for j in range(2 if double else 1):
                layers.append(nn.Conv2d(c_in, c_out, 3, padding=1))
                if batchnorm:
                    layers.append(nn.BatchNorm2d(c_out))
                layers.append(nn.ReLU())
                c_in = c_out
            layers.append(nn.MaxPool2d(2))
            if dropout:
                layers.append(nn.Dropout(dropout / 2))
        self.features = nn.Sequential(*layers)
        side = size // 2 ** blocks
        self.classifier = nn.Sequential(
            nn.Flatten(), nn.Linear(c_in * side * side, fc), nn.ReLU(),
            nn.Dropout(dropout), nn.Linear(fc, NUM_CLASSES))

    def forward(self, x):
        return self.classifier(self.features(x))

    def first_conv_maps(self, x):
        """Pirmā Conv2D slāņa izeja (pēc BatchNorm un ReLU, ja tādi ir) — "filtru redze"."""
        out = x
        for layer in self.features:
            out = layer(out)
            if isinstance(layer, nn.ReLU):
                return out
        return out


def model_kwargs(cfg):
    return {k: cfg[k] for k in ("size", "blocks", "double", "batchnorm", "dropout") if k in cfg}


def class_weights(labels):
    counts = torch.bincount(labels, minlength=NUM_CLASSES).float()
    return counts.sum() / (NUM_CLASSES * counts)


# ---------------------------------------------------------------- treniņš

@torch.no_grad()
def predict_proba(model, x_uint8, mean, std, batch=512):
    model.eval()
    out = [F.softmax(model(normalize(x_uint8[i:i + batch], mean, std)), 1) for i in range(0, len(x_uint8), batch)]
    return torch.cat(out)


@torch.no_grad()
def evaluate_loss_acc(model, x_uint8, y, mean, std, batch=512):
    model.eval()
    loss, correct = 0.0, 0
    for i in range(0, len(x_uint8), batch):
        logits = model(normalize(x_uint8[i:i + batch], mean, std))
        loss += F.cross_entropy(logits, y[i:i + batch], reduction="sum").item()
        correct += (logits.argmax(1) == y[i:i + batch]).sum().item()
    return loss / len(y), correct / len(y)


def train(cfg, x_train, y_train, x_val, y_val, epochs, on_epoch=None, on_batch=None, batch_size=128):
    """Trenē modeli. Atgriež (modelis ar labāko validācijas precizitāti, vēsture, mean, std).

    on_epoch(epoch, history, model) izsauc katras epohas beigās, on_batch(step, loss) — pēc katras partijas.
    """
    set_seed(SEED)
    generator = torch.Generator().manual_seed(SEED)   # sajaukšana un augmentācija
    mean, std = channel_stats(x_train)
    model = SignCNN(**model_kwargs(cfg))
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.get("lr", 1e-3))
    weight = class_weights(y_train) if cfg.get("class_weights") else None
    history = {k: [] for k in ("train_loss", "train_acc", "val_loss", "val_acc")}
    best_acc, best_state, step = -1.0, None, 0

    for epoch in range(1, epochs + 1):
        model.train()
        order = torch.randperm(len(y_train), generator=generator)
        total_loss, correct = 0.0, 0
        for i in range(0, len(order), batch_size):
            idx = order[i:i + batch_size]
            x = x_train[idx].float() / 255
            if cfg.get("augment"):
                x = augment(x, generator)
            x = (x - torch.tensor(mean).view(1, 3, 1, 1)) / torch.tensor(std).view(1, 3, 1, 1)
            logits = model(x)
            loss = F.cross_entropy(logits, y_train[idx], weight=weight)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * len(idx)
            correct += (logits.argmax(1) == y_train[idx]).sum().item()
            step += 1
            if on_batch:
                on_batch(step, loss.item())
        val_loss, val_acc = evaluate_loss_acc(model, x_val, y_val, mean, std)
        history["train_loss"].append(total_loss / len(y_train))
        history["train_acc"].append(correct / len(y_train))
        history["val_loss"].append(val_loss)
        history["val_acc"].append(val_acc)
        if val_acc > best_acc:
            best_acc = val_acc
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        if on_epoch:
            on_epoch(epoch, history, model)

    model.load_state_dict(best_state)
    return model, history, mean, std


def overfit_epoch(history):
    """Epoha, pēc kuras validācijas loss vairs nesamazinās (minimums), ja pēc tās tas aug. Citādi None."""
    val = history["val_loss"]
    best = int(np.argmin(val))
    if best < len(val) - 1 and val[-1] > val[best] * 1.05:
        return best + 1
    return None


def save_json(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
