#!/usr/bin/env python3
"""Miary i rysunki do sprawozdania z aktualnego modelu (inwersja 0.6, predkosc 3.2)."""

import io
import json
import os
import tarfile
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent / "raport" / "latex"
IMG = ROOT / "img"
ANIM = ROOT / "anim"
IMG.mkdir(parents=True, exist_ok=True)
ANIM.mkdir(parents=True, exist_ok=True)

DT = 1e-5
INV = 0.6
LIFT = 3.2
GROUND = 0.10
A_MAIN = 60.0
W = 0.08
XC = 0.5

RUNS = [
    ("bez", "bez działka", "run_20261124_231508", dict(amp=0, t0=0, period=0.03, dur=0.03, shots=0)),
    ("emisja", "start w czasie emisji", "run_20261124_232538", dict(amp=60, t0=0.005, period=0.03, dur=0.03, shots=1)),
    ("wznoszenie", "start w trakcie wznoszenia", "run_20261124_232925", dict(amp=60, t0=0.09, period=0.03, dur=0.03, shots=1)),
    ("po", "start po uformowaniu", "run_20261124_233106", dict(amp=60, t0=0.20, period=0.03, dur=0.03, shots=1)),
    ("seria", "seria 3 strzałów", "run_20261124_234010", dict(amp=25, t0=0.10, period=0.05, dur=0.02, shots=3)),
]

# co 500 kroków: krzywe. Osobno klatki do GIF-a (co 800) i klatki opisywane w tekście.
STEPS = list(range(0, 30000, 500))
GIF_STEPS = list(range(0, 30000, 800))
KEY_STEPS = [700, 2100, 2500, 3500, 7000, 9000, 10500, 12000, 16000, 18000, 19000, 21000, 23000, 25000, 29900]
NEED = sorted(set(STEPS + GIF_STEPS + KEY_STEPS))


def source_s(it):
    d, c = 0.7, 10000
    if it >= c:
        return 0.0
    return max((np.cos(it * np.pi / c) - d) / (1 - d), 0.0)


def firing(t, p):
    if p["amp"] == 0 or p["shots"] <= 0 or t < p["t0"]:
        return False
    if t - p["t0"] >= p["shots"] * p["period"]:
        return False
    return (t - p["t0"]) % p["period"] < p["dur"]


def pulse(t, p):
    t = np.asarray(t, dtype=float)
    if p["amp"] == 0 or p["shots"] <= 0:
        return np.zeros_like(t)
    on = (t >= p["t0"]) & (t - p["t0"] < p["shots"] * p["period"])
    ph = np.mod(t - p["t0"], p["period"])
    return np.where(on & (ph < p["dur"]), np.sin(np.pi * ph / p["dur"]), 0.0)


def grid_from_bytes(raw):
    d = np.loadtxt(io.BytesIO(raw))
    x, y, u = d[:, 0], d[:, 1], d[:, 2]
    jumps = np.where(np.diff(x) != 0)[0]
    ny = int(jumps[0] + 1)
    nx = len(x) // ny
    g = u.reshape(nx, ny).T
    return g, np.unique(y), np.unique(x)


def fetch(run, steps):
    names = " ".join(f"out_{s}.data" for s in steps)
    raw = subprocess.check_output(
        ["docker", "exec", "iga-ads-dev", "bash", "-lc", f"cd /tmp/pollution/{run} && tar cf - {names}"],
    )
    out = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for m in tar.getmembers():
            step = int(m.name.split("_")[1].split(".")[0])
            f = tar.extractfile(m)
            g, ys, xs = grid_from_bytes(f.read())
            out[step] = (g, ys, xs)
    return out


def metrics(g, ys):
    prof = g.mean(axis=1)
    total = float(np.trapezoid(prof, ys))
    under = float(np.trapezoid(np.where(ys < INV, prof, 0.0), ys))
    above = total - under
    ground = float(prof[ys <= GROUND].mean()) if np.any(ys <= GROUND) else 0.0
    cen = float(np.trapezoid(prof * ys, ys) / total) if total > 1e-12 else 0.0
    if prof.max() > 0:
        top = float(ys[np.where(prof > 0.5 * prof.max())[0][-1]])
        peak = float(ys[int(np.argmax(prof))])
    else:
        top = peak = 0.0
    u_inv = float(np.interp(INV, ys, prof))
    return dict(total=total, under=under, above=above, ground=ground, cen=cen, top=top, peak=peak, u_inv=u_inv, prof=prof)


def avg(t, y):
    return float(np.trapezoid(y, t) / (t[-1] - t[0]))


def save_gif(frames, path, vmax, amp_on):
    images = []
    buf = io.BytesIO()
    fig, ax = plt.subplots(figsize=(6.2, 5.4))
    g0, ys, xs = frames[0][1]
    extent = [xs[0], xs[-1], ys[0], ys[-1]]
    im = ax.imshow(g0, origin="lower", extent=extent, cmap="viridis", vmin=0, vmax=vmax,
                   interpolation="nearest", aspect="equal")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="stężenie u")
    ax.axhline(INV, color="white", ls="--", lw=1.0, label="inwersja y = 0,6")
    ax.plot([XC], [0.0], "^", color="red", ms=10, mec="k", clip_on=False, zorder=5, label="działko x = 0,5")
    ax.legend(loc="upper right", fontsize=7, framealpha=0.85)
    ax.set_xlabel("x")
    ax.set_ylabel("y (wysokość)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    for step, (g, ys, xs) in frames:
        im.set_data(g)
        t = step * DT
        shot = "   STRZAŁ" if amp_on and firing(t, amp_on) else ""
        ax.set_title(f"krok {step},   t = {t:.4f}{shot}", color="red" if shot else "black")
        fig.tight_layout()
        buf.seek(0)
        buf.truncate(0)
        fig.savefig(buf, format="png", dpi=80)
        buf.seek(0)
        image = Image.open(buf).convert("RGB")
        image.load()
        images.append(image.copy())
    plt.close(fig)
    images[0].save(path, save_all=True, append_images=images[1:], duration=120, loop=0, disposal=2)
    print(f"gif {path.name}  {len(images)} klatek")


def save_frame(g, ys, xs, path, vmax, step, title):
    fig, ax = plt.subplots(figsize=(6.2, 5.4))
    im = ax.imshow(g, origin="lower", extent=[xs[0], xs[-1], ys[0], ys[-1]],
                   cmap="viridis", vmin=0, vmax=vmax, interpolation="nearest", aspect="equal")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="stężenie u")
    ax.axhline(INV, color="white", ls="--", lw=1.0, label="inwersja y = 0,6")
    ax.plot([XC], [0.0], "^", color="red", ms=10, mec="k", clip_on=False, zorder=5, label="działko x = 0,5")
    ax.legend(loc="upper right", fontsize=7, framealpha=0.85)
    ax.set_xlabel("x")
    ax.set_ylabel("y (wysokość)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_title(f"{title}\nkrok {step},  t = {step * DT:.4f}")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main():
    data = {}
    for key, name, run, par in RUNS:
        print("czytam", run)
        grids = fetch(run, NEED)
        rows = []
        for s in STEPS:
            m = metrics(*grids[s][:2])
            m["step"] = s
            m["t"] = s * DT
            rows.append(m)
        data[key] = dict(name=name, run=run, par=par, rows=rows, grids=grids)

    # wspólna skala: 99,5 percentyl wszystkich klatek GIF-ów
    sample = np.concatenate([data[k]["grids"][s][0].ravel() for k, *_ in [(r[0],) for r in RUNS] for s in GIF_STEPS])
    vmax = float(np.quantile(sample, 0.995))
    print(f"vmax 99.5% = {vmax:.4f}, max próbki = {sample.max():.4f}")

    # --- wznoszenie bez działka ---
    bez = data["bez"]["rows"]
    t = np.array([r["t"] for r in bez])
    cen = np.array([r["cen"] for r in bez])
    top = np.array([r["top"] for r in bez])
    peak = np.array([r["peak"] for r in bez])
    win = (t >= 0.04) & (t <= 0.14)
    v_cen = float(np.polyfit(t[win], cen[win], 1)[0])
    v_peak = float(np.polyfit(t[win], peak[win], 1)[0])
    # uformowana: środek masy pierwszy raz powyżej 0.45 i prędkość spada poniżej 1
    dpeak = np.gradient(peak, t)
    # Jądro: maksimum profilu dochodzi pod pokrywę i zwalnia poniżej 1 (kod daje 3,2).
    formed = np.where((peak >= 0.57) & (dpeak < 1.0))[0]
    t_formed = float(t[formed[0]]) if len(formed) else 0.19
    # Czoło warstwy: poziom 50% maksimum przecina y = 0,6.
    reach = np.where(top >= INV)[0]
    t_reach = float(t[reach[0]]) if len(reach) else float("nan")
    # emisja
    its = np.arange(0, 30000)
    s = np.array([source_s(i) for i in its])
    on = np.where(s > 0)[0]
    t_em_end = float(on[-1] * DT)

    summary = {
        "vmax": vmax,
        "emisja_kroki": [int(on[0]), int(on[-1])],
        "emisja_t": [0.0, t_em_end],
        "calka_zrodla": float(np.sum(9.375 * s) * DT),  # ∫(150-1200y)dy na [0,0.125] = 9.375
        "v_srodek": v_cen,
        "v_szczyt": v_peak,
        "t_czolo": t_reach,
        "krok_czolo": None if t_reach != t_reach else int(round(t_reach / DT)),
        "t_uformowana": t_formed,
        "krok_uformowana": None if t_formed != t_formed else int(round(t_formed / DT)),
    }

    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.plot(t, cen, label="środek masy")
    ax.plot(t, peak, label="wysokość maksimum profilu")
    ax.plot(t, top, label="górna krawędź (50% maksimum)")
    tt = t[win]
    ax.plot(tt, cen[win][0] + LIFT * (tt - tt[0]), "k:", label="nachylenie 3,2 z kodu")
    ax.axhline(INV, color="k", ls="--", lw=1, label="inwersja y = 0,6")
    ax.axvspan(0, t_em_end, color="gray", alpha=0.18, label="emisja")
    ax.axvline(t_reach, color="tab:olive", lw=1, label=f"czoło na inwersji, t = {t_reach:.3f}")
    ax.axvline(t_formed, color="tab:green", lw=1, label=f"jądro pod pokrywą, t = {t_formed:.3f}")
    ax.set_xlabel("t")
    ax.set_ylabel("y")
    ax.set_ylim(0, 1)
    ax.set_xlim(0, 0.3)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="lower right")
    ax.set_title("Wznoszenie chmury bez działka")
    fig.tight_layout()
    fig.savefig(IMG / "wznoszenie.png", dpi=130)
    plt.close(fig)

    # --- działko: przestrzeń (A = 60, sin = 1) ---
    X, Y = np.meshgrid(np.linspace(0, 1, 201), np.linspace(0, 1, 201))
    C = -A_MAIN * np.exp(-((X - XC) / W) ** 2) * np.exp(-Y)
    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    im = ax.imshow(C, origin="lower", extent=[0, 1, 0, 1], cmap="Blues_r")
    fig.colorbar(im, ax=ax, label="cannon(x, y) przy sin = 1, A = 60")
    ax.axhline(INV, color="k", ls="--", lw=1, label="inwersja")
    ax.plot(XC, 0, "^", color="red", ms=11, mec="k", clip_on=False, label="działko")
    ax.set_xlabel("x")
    ax.set_ylabel("y (wysokość)")
    ax.legend(loc="upper right", fontsize=8)
    ax.set_title("rozkład przestrzenny")
    fig.tight_layout()
    fig.savefig(IMG / "cannon_przestrzen.png", dpi=130)
    plt.close(fig)

    # --- czas strzałów ---
    tt = np.linspace(0, 0.3, 3001)
    shooters = [r for r in RUNS if r[0] != "bez"]
    fig, axs = plt.subplots(len(shooters), 1, figsize=(10, 6.2), sharex=True)
    for a, (key, name, run, p) in zip(axs, shooters):
        a.fill_between(tt, pulse(tt, p), color="tab:red", alpha=0.7)
        a.set_ylim(0, 1.15)
        a.set_ylabel("sin", fontsize=8)
        a.axvspan(0, t_em_end, color="gray", alpha=0.18)
        a.grid(alpha=0.3)
        a.set_title(
            f"{name}: A = {p['amp']:g}, t0 = {p['t0']:g} (krok {round(p['t0']/DT)}), "
            f"τ = {p['dur']:g}, P = {p['period']:g}, n = {p['shots']}",
            fontsize=9, loc="left",
        )
    axs[-1].set_xlabel("t  (szare: emisja przy ziemi)")
    sec = axs[0].secondary_xaxis("top", functions=(lambda z: z / DT, lambda k: k * DT))
    sec.set_xlabel("numer kroku")
    fig.tight_layout()
    fig.savefig(IMG / "cannon_czas.png", dpi=130)
    plt.close(fig)

    # --- miary ---
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    fig2, ax2 = plt.subplots(figsize=(8, 4.2))
    table = []
    for key, name, run, par in RUNS:
        rows = data[key]["rows"]
        tt = np.array([r["t"] for r in rows])
        under = np.array([r["under"] for r in rows])
        ground = np.array([r["ground"] for r in rows])
        total = np.array([r["total"] for r in rows])
        above = np.array([r["above"] for r in rows])
        ax[0].plot(tt, under, label=name)
        ax[1].plot(tt, ground, label=name)
        ax2.plot(tt, total, label=name)
        # po zakończeniu strzałów (albo cały czas, gdy nie ma działka)
        if par["shots"] > 0:
            t_after = par["t0"] + (par["shots"] - 1) * par["period"] + par["dur"]
        else:
            t_after = 0.0
        mask = tt >= max(t_after, 0.23)
        table.append({
            "wariant": name,
            "run": run,
            "pod_koniec": float(under[-1]),
            "pod_srednia": avg(tt, under),
            "pod_po_strzale": avg(tt[mask], under[mask]),
            "ziemia_srednia": avg(tt, ground),
            "ziemia_max": float(ground.max()),
            "ziemia_t003": float(np.interp(0.03, tt, ground)),
            "calkowita_max": float(total.max()),
            "calkowita_koniec": float(total[-1]),
            "nad_koniec": float(above[-1]),
            "nad_max": float(above.max()),
        })
    ax[0].set_title(r"ilość pod inwersją $\int_{y<0{,}6} u$")
    ax[1].set_title(rf"średnie stężenie przy ziemi ($y \leq {GROUND}$)")
    for a in ax:
        a.set_xlabel("t")
        a.grid(alpha=0.3)
        a.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(IMG / "miary.png", dpi=130)
    plt.close(fig)
    ax2.set_title(r"całkowita ilość zanieczyszczeń $\int_\Omega u$")
    ax2.set_xlabel("t")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    fig2.tight_layout()
    fig2.savefig(IMG / "masa_calkowita.png", dpi=130)
    plt.close(fig2)
    summary["miary"] = table
    summary["wznoszenie_cen_t"] = {str(r["step"]): r["cen"] for r in bez[::2]}

    # różnica: po strzale „po uformowaniu”, krok 23000 (koniec impulsu)
    g_po = data["po"]["grids"][23000][0]
    g_bez = data["bez"]["grids"][23000][0]
    ys = data["bez"]["grids"][23000][1]
    xs = data["bez"]["grids"][23000][2]
    diff = g_po - g_bez
    lim = float(np.quantile(np.abs(diff), 0.995))
    fig, ax = plt.subplots(figsize=(6.2, 5.2))
    im = ax.imshow(diff, origin="lower", extent=[xs[0], xs[-1], ys[0], ys[-1]],
                   cmap="RdBu_r", vmin=-lim, vmax=lim, interpolation="nearest", aspect="equal")
    fig.colorbar(im, ax=ax, label="u (strzał po uformowaniu) − u (bez działka)")
    ax.axhline(INV, color="k", ls="--", lw=1)
    ax.plot([XC], [0], "^", color="red", ms=11, mec="k", clip_on=False)
    ax.set_xlabel("x")
    ax.set_ylabel("y (wysokość)")
    ax.set_title("krok 23000, t = 0,2300\nkoniec strzału rozpoczętego w t = 0,20")
    fig.tight_layout()
    fig.savefig(IMG / "roznica.png", dpi=130)
    plt.close(fig)

    if os.environ.get("SKIP_HEAVY") == "1":
        (IMG / "wyniki.json").write_text(json.dumps(
            {k: summary[k] for k in summary if k != "wznoszenie_cen_t"},
            indent=2, ensure_ascii=False))
        print("t_czolo", t_reach, "t_uformowana", t_formed, "v", v_cen, v_peak)
        return

    # klatki o jednakowej skali
    frames_spec = [
        ("bez", 700, "k_emisja"),
        ("bez", 2500, "k_koniec_emisji"),
        ("bez", 9000, "k_wznoszenie"),
        ("bez", 19000, "k_pod_inwersja"),
        ("bez", 29900, "k_koniec_bez"),
        ("emisja", 2100, "k_strzal_emisja"),
        ("wznoszenie", 10500, "k_strzal_wznoszenie"),
        ("po", 21000, "k_strzal_po"),
        ("po", 29900, "k_koniec_po"),
        ("seria", 16000, "k_seria"),
    ]
    for key, step, stem in frames_spec:
        g, ys, xs = data[key]["grids"][step]
        save_frame(g, ys, xs, IMG / f"{stem}.png", vmax, step, data[key]["name"])

    for key, name, run, par in RUNS:
        frames = [(s, data[key]["grids"][s]) for s in GIF_STEPS]
        marker = par if par["amp"] else None
        save_gif(frames, ANIM / f"{key}.gif", vmax, marker)

    # skrót liczb do tekstu
    slim = {k: summary[k] for k in summary if k != "wznoszenie_cen_t"}
    (IMG / "wyniki.json").write_text(json.dumps(slim, indent=2, ensure_ascii=False))
    print(json.dumps(slim, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
