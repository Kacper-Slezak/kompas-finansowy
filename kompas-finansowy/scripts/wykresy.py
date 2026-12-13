"""wykresy.py - wykresy PNG do notatki, na profilu dowolnej osoby.

python3 wykresy.py KATALOG_DOCELOWY [--profil ŚCIEŻKA] [--prefiks FIRE_wykres_]
Paleta zgodna ze SKILL.md. Tworzy: scenariusze, majatek (oszczędności osobno od nieruchomości), plynnosc,
dzwignie (gdy są WARIANTY), kariera (gdy są SCIEZKI), przeplywy. Zwraca listę zapisanych plików.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import matplotlib                       # noqa: E402
matplotlib.use('Agg')
import matplotlib.pyplot as plt         # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

import analizy as an                    # noqa: E402
import profil as profil_mod             # noqa: E402

PALETA = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac']
TYS = FuncFormatter(lambda v, _: f"{v / 1e6:.1f} mln" if abs(v) >= 1e6 else f"{v / 1000:.0f} tys.")


def _styl(ax, tytul, ylabel='zł realne', os_kwot='y'):
    ax.set_title(tytul, fontsize=11, loc='left')
    ax.set_ylabel(ylabel, fontsize=9)
    (ax.yaxis if os_kwot == 'y' else ax.xaxis).set_major_formatter(TYS)
    ax.grid(True, alpha=0.25, linewidth=0.6)
    ax.spines[['top', 'right']].set_visible(False)
    ax.tick_params(labelsize=8)


def _zapisz(fig, kat, prefiks, nazwa):
    p = os.path.join(kat, f"{prefiks}{nazwa}.png"); fig.tight_layout(); fig.savefig(p); plt.close(fig)
    return p


def scenariusze(pr, kat, prefiks, do_roku=None):
    s = an.start(pr); do_roku = do_roku or s + 45
    fig, ax = plt.subplots(figsize=(9, 5), dpi=130)
    for i, (nazwa, kw) in enumerate(pr.SCENARIUSZE.items()):
        m = an.licz(pr, kw); rows = [r for r in m.rows if r['y'] <= do_roku]
        c = PALETA[i % len(PALETA)]
        ax.plot([r['y'] for r in rows], [r['net_total'] for r in rows], color=c, linewidth=1.8, label=nazwa)
        k = m.ev.get('K_koniec')
        if k and k[1] <= do_roku: ax.scatter([k[1]], [an.wiersz(m, k[1])], color=c, s=28, zorder=5)
    _styl(ax, f'Majątek razem (nieruchomości + portfel − długi), ceny z {s} r.\nKropka = koniec pełnej pracy')
    ax.set_xlabel('rok', fontsize=9); ax.legend(frameon=False, fontsize=8)
    return _zapisz(fig, kat, prefiks, 'scenariusze')


def majatek(pr, kat, prefiks):
    """Oszczędności (płynne) i nieruchomość minus kredyt osobno, przez całe życie, z kosztami rocznymi.
    Kwota 'majątek razem' z domem myli: dom nie płaci rachunków."""
    m = an.licz(pr); rows = [r for r in m.rows if r['age'] <= 95]; lata = [r['y'] for r in rows]
    osz = [r['R'] + r['F'] + r['inv'] - r['cd'] for r in rows]; nier = [r['prop'] - r['debt'] for r in rows]
    fig, ax = plt.subplots(figsize=(9, 5), dpi=130)
    ax.stackplot(lata, osz, nier, colors=[PALETA[0], PALETA[2]], alpha=0.85,
                 labels=['oszczędności i inwestycje', 'nieruchomość minus kredyt'])
    import numpy as np
    k10 = [10 * float(np.median([x['cost'] for x in rows[max(0, i - 2):i + 3]])) for i in range(len(rows))]
    ax.plot(lata, k10, color=PALETA[1], linewidth=1.4, linestyle='--', label='10 lat kosztów (mediana 5 lat, dla skali)')
    k = m.ev.get('K_koniec')
    if k: ax.axvline(k[1], color='#555', linewidth=0.8); ax.text(k[1], ax.get_ylim()[1] * 0.95, ' koniec pracy', fontsize=8)
    _styl(ax, f'Z czego składa się majątek (scenariusz bazowy), ceny z {an.start(pr)} r.')
    ax.set_xlabel('rok', fontsize=9); ax.legend(frameon=False, fontsize=8, loc='upper left')
    return _zapisz(fig, kat, prefiks, 'majatek')


def plynnosc(pr, kat, prefiks):
    s = an.start(pr); m = an.licz(pr); lata = list(range(s, s + 10))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 6), dpi=130, sharex=True)
    rows = {r['y']: r for r in m.rows}
    a1.bar([y - 0.2 for y in lata], [rows[y]['inv'] + rows[y]['R'] + rows[y]['F'] for y in lata], width=0.4,
           color=PALETA[0], label='portfel i gotówka')
    a1.bar([y + 0.2 for y in lata], [rows[y]['prop'] - rows[y]['debt'] for y in lata], width=0.4,
           color=PALETA[2], label='nieruchomość minus kredyt')
    _styl(a1, 'Z czego składa się majątek w pierwszych 10 latach'); a1.legend(frameon=False, fontsize=8)
    a2.plot(lata, [an.plynnosc_roku(m, y) for y in lata], color=PALETA[1], linewidth=1.8, marker='o', markersize=3)
    a2.axhline(0, color='#888', linewidth=0.8)
    _styl(a2, 'Najniższe saldo gotówki w roku (rezerwa + fundusz − dług konsumpcyjny)'); a2.set_xlabel('rok', fontsize=9)
    return _zapisz(fig, kat, prefiks, 'plynnosc')


def dzwignie(pr, kat, prefiks):
    if not pr.WARIANTY: return None
    s = an.start(pr); dane = an.tornado(pr, druk=False); dane.sort(key=lambda t: t['d1'])
    fig, osie = plt.subplots(1, 2, figsize=(11, max(4, 0.35 * len(dane) + 1.5)), dpi=130, sharey=True)
    for ax, kl, tyt in ((osie[0], 'd1', f'po 10 latach ({s + 9})'), (osie[1], 'd2', f'po 34 latach ({s + 33})')):
        war = [t[kl] for t in dane]
        ax.barh([t['nazwa'] for t in dane], war, color=[PALETA[2] if v > 0 else PALETA[1] for v in war])
        ax.axvline(0, color='#888', linewidth=0.8); _styl(ax, tyt, ylabel='', os_kwot='x')
        ax.set_xlabel('różnica majątku wobec bazy', fontsize=9)
    fig.suptitle('Jedno założenie naraz. Wariant opóźniający odejście rośnie w długim horyzoncie tylko przez dłuższą pracę.',
                 fontsize=10, x=0.01, ha='left')
    return _zapisz(fig, kat, prefiks, 'dzwignie')


def kariera(pr, kat, prefiks):
    if not pr.SCIEZKI: return None
    r = an.kariera(pr, druk=False); kl = sorted(r, key=lambda k: r[k]['ev'][10]); y = range(len(kl))
    fig, ax = plt.subplots(figsize=(9, max(4, 0.4 * len(kl) + 1.5)), dpi=130)
    ax.barh(kl, [r[k]['ev'][10] for k in kl], color=PALETA[0], label='wartość oczekiwana')
    ax.scatter([r[k]['sukces'][10] for k in kl], list(y), color=PALETA[2], s=22, zorder=5, label='przy sukcesie')
    ax.scatter([r[k]['porazka'][10] for k in kl], list(y), color=PALETA[1], s=22, zorder=5, label='przy porażce')
    _styl(ax, 'Ścieżki kariery: majątek po 10 latach. Słupek = EV ważona p; punkty = obie gałęzie', ylabel='', os_kwot='x')
    ax.legend(frameon=False, fontsize=8, loc='lower right')
    return _zapisz(fig, kat, prefiks, 'kariera')


def przeplywy(pr, kat, prefiks, do_roku=None):
    s = an.start(pr); do_roku = do_roku or s + 45
    m = an.licz(pr); rows = [r for r in m.rows if r['y'] <= do_roku]; lata = [r['y'] for r in rows]
    inc = [r['inc'] for r in rows]; cost = [r['cost'] for r in rows]
    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=130)
    ax.plot(lata, inc, color=PALETA[0], linewidth=1.8, label='dochód roczny')
    ax.plot(lata, cost, color=PALETA[1], linewidth=1.8, label='koszty roczne')
    ax.fill_between(lata, cost, inc, where=[i >= c for i, c in zip(inc, cost)], color=PALETA[2], alpha=0.18, label='nadwyżka')
    _styl(ax, 'Dochód i koszty rocznie (scenariusz bazowy)'); ax.set_xlabel('rok', fontsize=9); ax.legend(frameon=False, fontsize=8)
    return _zapisz(fig, kat, prefiks, 'przeplywy')


def wszystkie(pr, kat, prefiks='FIRE_wykres_'):
    os.makedirs(kat, exist_ok=True)
    return [p for p in (f(pr, kat, prefiks) for f in (scenariusze, majatek, plynnosc, dzwignie, kariera, przeplywy)) if p]


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('katalog'); a.add_argument('--profil'); a.add_argument('--prefiks', default='FIRE_wykres_')
    x = a.parse_args()
    for p in wszystkie(profil_mod.wczytaj(x.profil), x.katalog, x.prefiks): print('zapisano', p)
