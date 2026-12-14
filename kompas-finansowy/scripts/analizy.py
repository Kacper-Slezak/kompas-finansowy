"""analizy.py - analizy na profilu dowolnej osoby (generyczne, bez danych osobowych).

Użycie (z katalogu scripts/):
  python3 analizy.py <tryb> [--profil ŚCIEŻKA] [--n 300] [--notatka PLIK.md] [--brutto 20000] [--forma ryczalt12]

Tryby:
  scenariusze   scenariusze z profilu + Monte Carlo (wiek odejścia p10/p50/p90, przeżycie, ruina, dług)
  prognoza      majątek razem i najniższe saldo gotówki po 1/2/3/5/10 latach dla każdego scenariusza
  tornado       jedno założenie naraz (WARIANTY): zmiana momentu odejścia i majątku po 10 i 34 latach
  sweep         kalibracja stopy dyskonta rd pod próg przeżycia z profilu (PROG, domyślnie 88%)
  progi         tabela: próg przeżycia 90/85/80/75/70% -> rd, wiek odejścia, ruina, kapitał w wieku 85 lat
  majatek       oszczędności osobno od nieruchomości w wieku 35-85 lat i ile lat wydatków pokrywają
  raport        tabele do notatki w markdown prosto z wyników (--plik PLIK.md, --progi dołącza tabelę progów)
  zycie         scenariusze życiowe (ZYCIE): majątek, płynność, wiek odejścia, ostrzeżenia
  kariera       ścieżki kariery (SCIEZKI): wartość oczekiwana ważona p; z --n > 0 także MC i ruina
  breakeven     B2B vs UoP, nadpłata vs inwestowanie, certyfikat vs podwyżka
  ryzyko        kolejność zwrotów, wrażliwość na zmienność, siatka dwóch założeń
  dom           co blokuje zakup domu (testy na złotówki), dźwignie, najkrótszy pakiet, rozkład, MC
                (--scenariusz NAZWA liczy na scenariuszu z profilu)
  kontrola      liczby z notatki przeliczone od nowa (--notatka) - wykrywa nieaktualne notatki
  pytania       lista kosztów stylu życia wziętych z wartości domyślnych albo niepotwierdzonych
                (do wywiadu PRZED liczeniem) i skoki dochodu > 15% rocznie
  wszystko      prognoza + scenariusze + majątek + tornado + zycie + kariera + ryzyko + dom (bez kontroli i progów)

Bez --profil liczy profil przykładowy z wartości domyślnych P() (syntetyczny, nie do wniosków).
Każda funkcja zwraca też dane (słowniki), więc można jej użyć z kodu, nie tylko z konsoli.
"""
import argparse
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from fire_pl_engine import P, M, monte_carlo, lk, STYL_ZYCIA, DEFAULTS      # noqa: E402
from dochody import netto_uop, netto_b2b              # noqa: E402
import profil as profil_mod                           # noqa: E402

LINIA = '-' * 96


# ------------------------------------------------------------------ pomocnicze

def mc_profil(pr, kwp, n, **extra):
    """Monte Carlo z opcjami z profilu (MC: awans_opoznienie, dochod_sd, vol...)."""
    return monte_carlo(kwp, n=n, **{**pr.MC, **extra})


def licz(pr, kw=None, **extra):
    return M(P(**{**pr.BAZA, **(kw or {})}), **extra).run(log=True)


def start(pr):
    return P(**pr.BAZA)['start_year']


def lata_prognozy(pr):
    s = start(pr)
    return [(1, s), (2, s + 1), (3, s + 2), (5, s + 4), (10, s + 9)]


def wiersz(m, rok, klucz='net_total'):
    return next((x for x in m.rows if x['y'] == rok), {}).get(klucz, 0)


def plynnosc_roku(m, rok):
    """Najniższe saldo gotówki (rezerwa + fundusz - dług konsumpcyjny) w danym roku."""
    mies = [r['R'] + r['F'] - r['cd'] for r in m.L if r['y'] == rok]
    return min(mies) if mies else 0.0


def miesiac_odejscia(m):
    e = m.ev.get('K_koniec')
    return None if not e else e[1] * 12 + e[2]


def wiek(m):
    return m.ev.get('K_koniec', (None,))[0]


def _mc_txt(mc):
    return (f"wiek p10/p50/p90 {mc['p10']}/{mc['p50']}/{mc['p90']}  odejście {mc['exit_share']:.0%}  "
            f"przeżycie {mc['survival']:.0%}  bez dziury {mc['no_hole']:.0%}  ruina {mc['ruin_share']:.0%}  "
            f"dług p90 {mc['max_cd_p90']:,.0f} zł")


# ------------------------------------------------------------------ tryby

def prognoza(pr, druk=True):
    lata = lata_prognozy(pr); out = {}
    if druk:
        print('Majątek razem (net_total) | najniższe saldo gotówki w roku; zł realne z roku startu')
        print(f"{'':18s}" + '  '.join(f"{lat:>2} l. ({rok})" for lat, rok in lata))
    for nazwa, kw in pr.SCENARIUSZE.items():
        m = licz(pr, kw)
        out[nazwa] = {lat: (wiersz(m, rok), plynnosc_roku(m, rok)) for lat, rok in lata}
        if druk:
            kom = '  '.join(f"{v[0]:>9,.0f}|{v[1]:>8,.0f}" for v in out[nazwa].values())
            print(f"{nazwa:18s}{kom}  koniec pracy: {wiek(m)}")
            for w in m.warnings: print(f"{'':20s}! {w}")
    return out


def scenariusze(pr, n=300, druk=True):
    out = {}
    for nazwa, kw in pr.SCENARIUSZE.items():
        kwp = {**pr.BAZA, **kw}
        m = M(P(**kwp)).run(log=True)
        mc = mc_profil(pr, kwp, n) if n else None
        out[nazwa] = dict(ev=m.ev, hole=m.hole, max_cd=m.max_cd, ruin=m.ruin_at, mc=mc, warnings=m.warnings)
        if druk:
            e = m.ev
            if nazwa in pr.OPISY_SCENARIUSZY: print(f"{nazwa:16s} ({pr.OPISY_SCENARIUSZY[nazwa]})")
            print(f"{nazwa:16s} 4/5 {e.get('4/5')}  cykl {e.get('cykl')}  koniec pracy {e.get('K_koniec')}  "
                  f"dom {e.get('dom') or e.get('dom_porzucony', '-')}")
            print(f"{'':16s} dziura {m.hole:,.0f} zł  maks. dług {m.max_cd:,.0f} zł  ruina {m.ruin_at}")
            if 'dom_test' in e: print(f"{'':16s} test domu: {e['dom_test']}")
            if mc: print(f"{'':16s} MC n={n}: {_mc_txt(mc)}")
            for w in m.warnings: print(f"{'':16s} ! {w}")
    return out


def _zakupy(m):
    """Krótki opis zakupów w przebiegu: wariant, który zmienia decyzję o zakupie, zmienia też wiek odejścia
    (np. niższe wydatki -> jest wkład -> zakup -> dłuższa praca). Bez tej kolumny dźwignie mylą."""
    e = m.ev; t = []
    if m.p['buy_flat'] and m.BUY is not None:
        t.append(f"mieszkanie {m.ym(m.BUY)[0]}")
    else:
        t.append('mieszkanie: najem')
    t.append(f"dom {e['dom'][1]}" if e.get('dom') else 'bez domu')
    return ', '.join(t) or '-'


def tornado(pr, druk=True):
    """Jedno założenie naraz. Dwa horyzonty (10 i 34 lata), bo glidepath i rd działają dopiero
    w fazach wychodzenia z pracy - na 10 latach wyglądają na zerowe, a nie są."""
    s = start(pr); h1, h2 = s + 9, s + 33
    baza = licz(pr); k0 = miesiac_odejscia(baza)
    r0, d0 = wiersz(baza, h1), wiersz(baza, h2)
    out = []
    for nazwa, kw in pr.WARIANTY.items():
        m = licz(pr, kw); k = miesiac_odejscia(m)
        out.append(dict(nazwa=nazwa, wiek=wiek(m), dmies=None if (k is None or k0 is None) else k - k0,
                        d1=wiersz(m, h1) - r0, d2=wiersz(m, h2) - d0, zakupy=_zakupy(m)))
    out.sort(key=lambda t: -t['d1'])
    if druk:
        print(f"baza: koniec pracy {baza.ev.get('K_koniec')}, majątek {h1}: {r0:,.0f} zł, {h2}: {d0:,.0f} zł")
        print(f"{'wariant':26s} {'wiek':>5s} {'Δ mies.':>8s} {'Δ majątek ' + str(h1):>18s} {'Δ majątek ' + str(h2):>18s}")
        for t in out:
            dm = '-' if t['dmies'] is None else f"{t['dmies']:+d}"
            print(f"{t['nazwa']:26s} {str(t['wiek']):>5s} {dm:>8s} {t['d1']:>+18,.0f} {t['d2']:>+18,.0f}")
        print(f"Uwaga: wariant opóźniający odejście ma wyższy majątek w {h2} tylko dlatego, że zakłada więcej")
        print("lat pracy - kolumnę długiego horyzontu czyta się razem z kolumną 'Δ mies.'.")
    return out


RD_SIATKA = (0.0, 0.0025, 0.005, 0.0075, 0.01, 0.0125, 0.015, 0.02, 0.025)


def sweep(pr, n=300, wartosci=RD_SIATKA, druk=True):
    """Kalibracja stopy dyskonta rd pod próg przeżycia z profilu (PROG, domyślnie 88%). Próg to decyzja
    osoby (ile ryzyka akceptuje), nie stała modelu - tabela progów: analizy.py progi."""
    out = []
    if druk:
        print(f"{'rd':>7s} {'wiek det.':>10s} {'p10/p50/p90':>16s} {'przeżycie':>10s} {'bez dziury':>11s} {'ruina':>7s}")
    for rd in wartosci:
        kwp = {**pr.BAZA, 'rd': rd}
        m = M(P(**kwp)).run(); mc = mc_profil(pr, kwp, n)
        out.append(dict(rd=rd, wiek=wiek(m), mc=mc))
        if druk:
            q = f"{mc['p10']}/{mc['p50']}/{mc['p90']}"
            print(f"{rd:>7.4f} {str(wiek(m)):>10s} {q:>16s} {mc['survival']:>9.0%} {mc['no_hole']:>10.0%} "
                  f"{mc['ruin_share']:>6.0%}")
    ok = [o for o in out if o['mc']['survival'] >= pr.PROG]
    if druk:
        print(f'Najwyższe rd z przeżyciem >= {pr.PROG:.0%}: ' + (f"{max(o['rd'] for o in ok):.4f}" if ok else
              f"brak w zakresie - najwyższe przeżycie {max(o['mc']['survival'] for o in out):.0%} przy rd "
              f"{max(out, key=lambda o: o['mc']['survival'])['rd']:.4f}"))
    return out


def zycie(pr, druk=True):
    s = start(pr); h = s + 9
    baza = licz(pr); w0 = wiek(baza); r0 = wiersz(baza, h)
    out = {}
    for nazwa, kw in pr.ZYCIE.items():
        m = licz(pr, kw)
        out[nazwa] = dict(wiek=wiek(m), dmaj=wiersz(m, h) - r0, plyn=min(plynnosc_roku(m, y) for y in range(s, h + 1)),
                          hole=m.hole, ruin=m.ruin_at, warnings=m.warnings)
        if druk:
            dw = '-' if (out[nazwa]['wiek'] is None or w0 is None) else f"{out[nazwa]['wiek'] - w0:+d}"
            print(f"{nazwa:28s} wiek {str(out[nazwa]['wiek']):>4s} ({dw})  Δ majątek {h}: {out[nazwa]['dmaj']:>+12,.0f} zł  "
                  f"najniższa gotówka 10 lat: {out[nazwa]['plyn']:>10,.0f} zł  dziura {m.hole:,.0f}  ruina {m.ruin_at}")
            for wn in m.warnings: print(f"{'':30s}! {wn}")
    return out


def kariera(pr, n=0, druk=True):
    """Ścieżki kariery: EV = p x sukces + (1-p) x (ścieżka FALLBACK minus koszt nauki).
    Z n > 0: Monte Carlo każdej ścieżki i ranking EV x (1 - udział ruiny)."""
    if not pr.SCIEZKI:
        if druk: print('Profil nie ma SCIEZKI - pomijam (wzór w przyklady/profil_szablon.py).')
        return {}
    lata = lata_prognozy(pr)
    fb = licz(pr, pr.SCIEZKI[pr.FALLBACK]['kw'])
    out = {}
    for key, sc in pr.SCIEZKI.items():
        m = licz(pr, sc['kw'])
        suk = {lat: wiersz(m, rok) for lat, rok in lata}
        por = {lat: wiersz(fb, rok) - sc.get('koszt_nauki', 0) for lat, rok in lata}
        ev = {lat: sc['p'] * suk[lat] + (1 - sc['p']) * por[lat] for lat, _ in lata}
        out[key] = dict(wiek=wiek(m), sukces=suk, porazka=por, ev=ev)
        if n:
            mc = mc_profil(pr, {**pr.BAZA, **sc['kw']}, n)
            out[key].update(mc=mc, ev_skor=ev[10] * (1 - mc['ruin_share']))
    if druk:
        ref = out[pr.FALLBACK]['ev'][10]
        print('EV = p x sukces + (1-p) x (ścieżka zapasowa minus koszt nauki). Kolumna "prawdopodobniejszy"')
        print('to gałąź z szansą > 50% - EV nagradza ogon, a przeżywa się medianę.')
        print(f"{'ścieżka':26s} {'p':>5s} {'wiek':>5s} {'3 lata':>11s} {'10 l. sukces':>13s} {'10 l. EV':>12s} "
              f"{'EV - zapas.':>12s} {'prawdopodob.':>13s}" + (f" {'ruina':>6s} {'EV skoryg.':>12s}" if n else ''))
        klucz = (lambda k: -out[k]['ev_skor']) if n else (lambda k: -out[k]['ev'][10])
        for k in sorted(out, key=klucz):
            d, sc = out[k], pr.SCIEZKI[k]
            prawd = d['sukces'][10] if sc['p'] >= 0.5 else d['porazka'][10]
            extra = f" {d['mc']['ruin_share']:>6.0%} {d['ev_skor']:>12,.0f}" if n else ''
            print(f"{k:26s} {sc['p']:>5.0%} {str(d['wiek']):>5s} {d['sukces'][3]:>11,.0f} {d['sukces'][10]:>13,.0f} "
                  f"{d['ev'][10]:>12,.0f} {d['ev'][10] - ref:>+12,.0f} {prawd:>13,.0f}{extra}")
        for k in sorted(out, key=klucz)[:3]:
            sc = pr.SCIEZKI[k]
            print(f"  {sc.get('nazwa', k)}: p {sc['p']:.0%} - {sc.get('uzasadnienie', 'brak uzasadnienia p!')}; "
                  f"ryzyko: {sc.get('ryzyko', '-')}")
    return out


def b2b_vs_uop(brutto_uop=20000, forma='ryczalt12', ksiegowosc=250.0, czynne=11 / 12, ulga_mlodych=False,
               dni_urlopu=26, dni_choroby=10, druk=True):
    """Przychód B2B dający to samo netto co etat (po księgowości i przestojach) + wartość utraconych
    świadczeń (urlop, chorobowe). Niższej emerytury i zdolności kredytowej nie da się tu wycenić -
    licz je silnikiem (pensK, test domu) i opisz słownie."""
    u = netto_uop(brutto_uop, ulga_mlodych=ulga_mlodych)
    f = lambda p: netto_b2b(p * czynne, forma, koszty_mies=ksiegowosc)['netto']
    lo, hi = 1000.0, 300000.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < u['netto'] else (lo, mid)
    rowno = (lo + hi) / 2
    urlop = u['netto'] * dni_urlopu / 250; chor = u['netto'] * 0.8 * dni_choroby / 250
    stawka = {'ryczalt12': 0.12, 'ryczalt8_5': 0.085, 'liniowy': 0.19}.get(forma, 0.32)
    pelny = rowno + (urlop + chor) / (1 - stawka)
    out = dict(netto_uop=u['netto'], przychod_rownowagi=rowno, przychod_z_swiadczeniami=pelny,
               stawka_h=rowno / 168, stawka_h_pelna=pelny / 168)
    if druk:
        print(LINIA)
        print(f"B2B ({forma}) vs UoP {brutto_uop:,.0f} zł brutto: netto UoP {u['netto']:,.0f} zł")
        print(f"  równowaga netto przy przychodzie {rowno:,.0f} zł ({rowno / 168:,.0f} zł/h; {rowno / brutto_uop:.2f}× brutto)")
        print(f"  w rachunku: księgowość {ksiegowosc:,.0f} zł/mies., fakturowane {czynne * 12:.0f} z 12 miesięcy")
        print(f"  z urlopem ({dni_urlopu} dni) i chorobowym ({dni_choroby} dni po 80%): {pelny:,.0f} zł ({pelny / 168:,.0f} zł/h)")
        print("  poza rachunkiem: niższa emerytura (obniż pensK w profilu), bank liczy B2B ostrożniej (zwykle 12-24 mies.)")
    return out


def nadplata_vs_inwestowanie(pr, rok=None, rets=(0.01, 0.02, 0.025, 0.03, 0.035, 0.04, 0.05, 0.06), druk=True):
    """Przy jakim realnym zwrocie inwestowanie wyprzedza nadpłatę - silnikiem, na majątku razem."""
    rok = rok or start(pr) + 13
    out = []; gran = None; prev = None
    for ret in rets:
        w = {np_: wiersz(M(P(**{**pr.BAZA, 'ret': ret, 'overpay': np_})).run(), rok) for np_ in (True, False)}
        d = w[False] - w[True]; out.append((ret, w[True], w[False], d))
        if prev is not None and (prev[1] <= 0) != (d <= 0): gran = (prev[0], ret)
        prev = (ret, d)
    if druk:
        print(LINIA)
        print(f"Nadpłata vs inwestowanie: majątek razem w {rok}")
        print(f"  {'ret realny':>10s} {'nadpłata':>14s} {'inwestowanie':>14s} {'różnica':>12s}")
        for ret, a, b, d in out: print(f"  {ret:>10.1%} {a:>14,.0f} {b:>14,.0f} {d:>+12,.0f}")
        print(f"  break-even: {'między ' + format(gran[0], '.1%') + ' a ' + format(gran[1], '.1%') if gran else 'brak przejścia w zakresie'}")
        print("  Nadpłata daje wynik pewny, inwestowanie oczekiwany - przy zbliżonej EV wygrywa nadpłata dla osoby unikającej ryzyka.")
    return dict(tabela=out, granica=gran)


def certyfikat(pr, koszt, brutto_bazowe, podwyzki=(500, 1000, 1500, 2500, 4000), od_roku=None, ulga_mlodych=False,
               druk=True):
    """Ile miesięcy zwraca się kurs/certyfikat przy danej podwyżce brutto i jak przesuwa odejście."""
    od_roku = od_roku or start(pr) + 2
    baza = M(P(**pr.BAZA)).run(); h = start(pr) + 13
    out = []
    inc0 = P(**pr.BAZA)['incK']
    for dbr in podwyzki:
        dn = netto_uop(brutto_bazowe + dbr, ulga_mlodych=ulga_mlodych)['netto'] - netto_uop(brutto_bazowe, ulga_mlodych=ulga_mlodych)['netto']
        rk = lambda k: k if isinstance(k, tuple) else (k, 1)
        inc = {y: v + (round(dn) if rk(y) >= (od_roku, 1) else 0) for y, v in inc0.items()}
        if od_roku not in inc: inc[od_roku] = lk(inc0, od_roku, 1) + round(dn)
        m = M(P(**{**pr.BAZA, 'incK': inc, 'extra_flows': tuple(pr.BAZA.get('extra_flows', ())) + (((od_roku - 1, 6), koszt),)})).run()
        out.append(dict(podwyzka=dbr, netto=dn, zwrot_mies=koszt / dn if dn > 0 else float('inf'), wiek=wiek(m),
                        dmaj=wiersz(m, h) - wiersz(baza, h)))
    if druk:
        print(LINIA)
        print(f"Certyfikat/kurs {koszt:,.0f} zł, wpływ od {od_roku}; baza: koniec pracy {wiek(baza)}")
        for o in out:
            print(f"  +{o['podwyzka']:>6,} brutto = +{o['netto']:>6,.0f} netto  zwrot kosztu {o['zwrot_mies']:>5.1f} mies.  "
                  f"wiek {o['wiek']}  Δ majątek {h}: {o['dmaj']:>+11,.0f} zł")
        print("  Prawdziwym kosztem jest zwykle czas nauki - porównaj z alternatywą (projekt, zmiana pracy).")
    return out


def _sciezka_zwrotow(n, s0, dobry, zly, zle_od, zle_lat):
    r = np.full(n, (1 + dobry) ** (1 / 12) - 1)
    a = max(0, (zle_od - s0) * 12); r[a:a + zle_lat * 12] = (1 + zly) ** (1 / 12) - 1
    return r


def ryzyko(pr, n=200, druk=True):
    """1) kolejność zwrotów przy tej samej średniej, 2) wrażliwość na zmienność MC, 3) siatka zwrot x zdrowie."""
    p = P(**pr.BAZA); s0 = p['start_year']; baza = M(p).run(); N = baza.N
    ke = baza.ev.get('K_koniec'); ky = ke[1] if ke else s0 + 30
    h1, h2 = min(ky + 10, s0 + N // 12 - 1), min(ky + 30, s0 + N // 12 - 1)
    br = np.full(N, (1 + p['bond_ret']) ** (1 / 12) - 1)
    sek = []
    for opis, od in (('na starcie', s0), ('10 lat przed odejściem', ky - 10), ('tuż po odejściu', ky),
                     ('15 lat po odejściu', ky + 15)):
        r = _sciezka_zwrotow(N, s0, p['ret'], -0.02, od, 10)
        m = M(p, rets=r, brets=br).run()
        sek.append(dict(opis=f"{opis} ({od}-{od + 9})", wiek=wiek(m), m1=wiersz(m, h1), m2=wiersz(m, h2),
                        frozen=getattr(m, 'frozen', 0), hole=m.hole))
    zm = [(v, mc_profil(pr, pr.BAZA, n, vol=v)) for v in (0.10, 0.12, 0.15, 0.18)]
    zdr = (0.0, 0.01, 0.02); siatka = {}
    for ret in (p['ret'] - 0.01, p['ret'], p['ret'] + 0.01):
        # health_creep_ages=None, bo inaczej stopa zależna od wieku nadpisuje health_creep (błąd do v10.1)
        siatka[ret] = [wiek(M(P(**{**pr.BAZA, 'ret': ret, 'health_creep': hc, 'health_creep_ages': None})).run())
                       for hc in zdr]
    if druk:
        print(LINIA)
        print(f"1. Kolejność zwrotów: zła dekada -2% realnie zamiast {p['ret']:.1%}. Baza: odejście {ke}, "
              f"majątek {h1}: {wiersz(baza, h1):,.0f}, {h2}: {wiersz(baza, h2):,.0f} zł")
        for o in sek:
            print(f"   {o['opis']:36s} wiek {str(o['wiek']):>4s}  majątek {h1}: {o['m1']:>12,.0f}  {h2}: {o['m2']:>12,.0f}  "
                  f"lat z zamrożoną indeksacją {o['frozen']:>3d}  dziura {o['hole']:,.0f}")
        print("   Najgroźniejsza jest dekada tuż po odejściu - nie ma już dochodu, a wypłaty utrwalają stratę.")
        print("   Brak dziury nie znaczy odporności, jeśli model broni się zamrożeniem wydatków na dekady.")
        print("2. Zmienność (12% to dolna granica; MSCI ACWI 10-letnie odch. std. ok. 14-17%):")
        for v, mc in zm: print(f"   vol {v:.0%}: {_mc_txt(mc)}")
        print("3. Siatka: realny zwrot x realny wzrost kosztów zdrowia -> wiek odejścia")
        print(f"   {'zwrot / zdrowie':>16s}" + ''.join(f"{h:>8.0%}" for h in zdr))
        for ret, w in siatka.items(): print(f"   {ret:>16.1%}" + ''.join(f"{str(x):>8s}" for x in w))
        print("   Dwa błędne założenia naraz nie sumują się liniowo - jedna liczba 'FIRE w wieku X' nie jest prognozą.")
    return dict(sekwencja=sek, zmiennosc=zm, siatka=siatka)


# ------------------------------------------------------------------ majątek płynny, nadmiar, progi przeżycia

def _osz(r):
    """Oszczędności i inwestycje brutto (rezerwa, fundusz, rachunki, IKE, IKZE, OKI) minus dług konsumpcyjny."""
    return r['R'] + r['F'] + r['inv'] - r['cd']


def majatek(pr, kw=None, wieki=(35, 40, 45, 50, 55, 60, 65, 70, 75, 85), druk=True):
    """Majątek w wybranym wieku rozbity na oszczędności (płynne), nieruchomość i kredyty, z liczbą lat
    wydatków, które pokrywają same oszczędności. Kwota 'majątek razem' z domem myli - dom nie płaci rachunków."""
    m = licz(pr, kw); out = []
    for a in wieki:
        r = next((x for x in m.rows if x['age'] == a), None)
        if r is None: continue
        o = _osz(r)
        out.append(dict(wiek=a, rok=r['y'], oszczednosci=o, kredyty=r['debt'], nieruchomosc=r['prop'],
                        razem=r['net_total'], koszty=r['cost'], lata=o / r['cost'] if r['cost'] > 0 else None,
                        faza=r['phase']))
    if druk:
        print('Majątek: oszczędności (płynne) osobno od nieruchomości; "lata" = oszczędności / roczne koszty')
        print(f"{'wiek':>5s} {'rok':>5s} {'oszczędności':>14s} {'nieruchomość':>14s} {'kredyty':>12s} "
              f"{'razem':>14s} {'koszty/rok':>12s} {'lata':>6s}")
        for x in out:
            print(f"{x['wiek']:>5d} {x['rok']:>5d} {x['oszczednosci']:>14,.0f} {x['nieruchomosc']:>14,.0f} "
                  f"{x['kredyty']:>12,.0f} {x['razem']:>14,.0f} {x['koszty']:>12,.0f} "
                  f"{(x['lata'] or 0):>6.1f}")
    return out


def nadmiar(pr, kw=None, wiek_kontrolny=85, prog_lat=10, druk=True):
    """Czy plan zostawia dużo niewykorzystanego kapitału. Przebieg bazowy (bez losowania) ze średnim
    zwrotem: jeśli w wieku 85 lat oszczędności pokrywają ponad `prog_lat` lat wydatków, próg odejścia
    jest bardzo ostrożny - te pieniądze można było wydać wcześniej albo przez nie krócej pracować."""
    m = licz(pr, kw)
    r = next((x for x in m.rows if x['age'] == wiek_kontrolny), None)
    if r is None or r['cost'] <= 0:
        return dict(ostrzezenie=False)
    lata = _osz(r) / r['cost']
    out = dict(wiek=wiek_kontrolny, oszczednosci=_osz(r), koszty=r['cost'], lata=lata,
               koniec=_osz(m.rows[-1]), ostrzezenie=lata > prog_lat, rd=P(**{**pr.BAZA, **(kw or {})})['rd'])
    if druk and out['ostrzezenie']:
        print(f"! Nadmiar kapitału: w wieku {wiek_kontrolny} lat zostaje {out['oszczednosci']:,.0f} zł oszczędności "
              f"({lata:.0f} lat wydatków), na końcu horyzontu {out['koniec']:,.0f} zł. To cena progu przeżycia "
              f"(rd {out['rd']:.2%}) i ostrożnych założeń - pokaż osobie tabelę progów (analizy.py progi) "
              "i zapytaj, ile ryzyka akceptuje; guardrails tną wydatki w złych latach.")
    return out


def progi(pr, n=300, progi_=(0.90, 0.85, 0.80, 0.75, 0.70), wartosci=RD_SIATKA, druk=True):
    """Tabela: próg przeżycia MC -> stopa dyskonta rd -> wiek odejścia, ruina i niewykorzystany kapitał.
    Wybór progu należy do osoby: wyższy próg = dłuższa praca i więcej pieniędzy zostawionych na koniec."""
    sw = sweep(pr, n, wartosci, druk=False)
    out = []
    for pg in progi_:
        ok = [o for o in sw if o['mc']['survival'] >= pg]
        if not ok:
            out.append(dict(prog=pg, rd=None)); continue
        o = max(ok, key=lambda x: x['rd'])
        nd = nadmiar(pr, {'rd': o['rd']}, druk=False)
        mm = licz(pr, {'rd': o['rd']})
        k85 = nd.get('koszty') or 0
        out.append(dict(prog=pg, rd=o['rd'], wiek=o['wiek'], ev=mm.ev.get('K_koniec'), mc=o['mc'],
                        osz85=o['mc']['osz85_p50'], lata85=(o['mc']['osz85_p50'] / k85) if (k85 and o['mc']['osz85_p50'] is not None) else None,
                        osz85_det=nd.get('oszczednosci')))
    if druk:
        print('Próg przeżycia to wybór osoby: ile losowań (z utratą pracy, złymi dekadami, szokami inflacji)')
        print('może skończyć się brakiem pieniędzy. Wyższy próg = dłuższa praca i więcej kapitału na koniec.')
        print(f"{'próg':>6s} {'rd':>7s} {'koniec pracy':>14s} {'MC p50':>7s} {'przeżycie':>10s} {'ruina':>6s} "
              f"{'oszczędności w 85 l. (mediana MC)':>34s}")
        for x in out:
            if x['rd'] is None:
                print(f"{x['prog']:>6.0%}   nieosiągalny w siatce rd"); continue
            e = x['ev']; kp = f"{e[0]} ({e[2]:02d}.{e[1]})" if e else '-'
            print(f"{x['prog']:>6.0%} {x['rd']:>7.2%} {kp:>14s} {str(x['mc']['p50']):>7s} {x['mc']['survival']:>10.0%} "
                  f"{x['mc']['ruin_share']:>6.0%} {(x['osz85'] or 0):>16,.0f} ({(x['lata85'] or 0):.0f} l.)")
    return out


# ------------------------------------------------------------------ raport: tabele do notatki prosto z kodu

def _zl(x):
    return '-' if x is None else f"{x:,.0f}".replace(',', ' ')


def _l(x):
    """Liczba z przecinkiem dziesiętnym (wiek z Monte Carlo)."""
    return '-' if x is None else (str(x).replace('.', ',') if isinstance(x, float) else str(x))


def _zlz(x):
    """Kwota ze znakiem (zmiany)."""
    return f"{x:+,.0f}".replace(',', ' ')


def _kiedy(e):
    """(wiek, rok, mies[, ...]) -> 'wiek (mm.rrrr)'."""
    return '-' if not e else f"{e[0]} ({e[2]:02d}.{e[1]})"


def _tabela(naglowki, wiersze):
    lin = ['| ' + ' | '.join(naglowki) + ' |', '|' + '---|' * len(naglowki)]
    lin += ['| ' + ' | '.join(str(c) for c in w) + ' |' for w in wiersze]
    return '\n'.join(lin)


CO_UWZGLEDNIA = """### Co model uwzględnia, a czego nie

| Uwzględnia | Poza modelem |
|---|---|
| PIT (skala, liniowy, ryczałt 8,5/12/14%, ulga dla młodych), ZUS i składkę zdrowotną, etapy ZUS działalności | danina solidarnościowa, podatki od spadków i darowizn |
| inflację: wszystkie kwoty w dzisiejszych złotych (realnie); szybciej od inflacji: zdrowie (wybór), opcjonalnie opłaty mieszkaniowe (`fees_creep`) i ceny nieruchomości (`prop_growth`) | kursy walut, inwestycje w walutach obcych |
| IKE, IKZE (zwrot PIT), OKI, podatek Belki, limity rosnące z płacami | IP Box, ulgi B+R, specyficzne ulgi branżowe |
| kredyt hipoteczny (DSTI, LTV, test wkładu), nadpłaty, wzrost cen nieruchomości | rozwód, podział majątku, spadki |
| 800+, ulgę prorodzinną, urlop macierzyński (etat, działalność - etap ZUS), koszty dzieci do `kid_until` | szczegółowe koszty edukacji prywatnej |
| emeryturę z ZUS ze składek, rentę wdowią, koszty po śmierci partnera | KRUS, emerytury mundurowe i pomostowe |
| utratę pracy, wypalenie, szoki inflacji, złe dekady na giełdzie (Monte Carlo) | wojna, zmiana ustroju emerytalnego |"""

SLOWNICZEK = """### Słowniczek

- **Koniec pełnej pracy** - pierwszy miesiąc, w którym kapitał pokrywa wszystkie przyszłe wydatki (z emeryturą z ZUS) przy założonej stopie dyskonta `rd`.
- **4/5** i **cykl** - wcześniejsze etapy: praca na 4/5 etatu i praca z przerwami (część roku), gdy kapitał wystarcza na dopłatę do niższego dochodu.
- **p10 / p50 / p90** - z 100 losowań: 10% kończy pracę wcześniej niż p10, połowa przed p50, 90% przed p90.
- **Przeżycie kapitału** - odsetek losowań, w których po odejściu z pracy pieniędzy wystarcza do końca horyzontu (100 lat).
- **Bez dziury** - odsetek losowań bez żadnego miesiąca, w którym zabrakło gotówki (nawet przejściowo).
- **Ruina** - dług konsumpcyjny większy niż 24 miesiące kosztów; od tego momentu ścieżka nie ma sensu finansowo. „Mediana wieku ruiny” mówi, czy to problem młodości (zakup ponad siły) czy starości (koszty opieki).
- **rd** - realna stopa dyskonta przy liczeniu kapitału potrzebnego do odejścia; niższa = ostrożniej (dłuższa praca, więcej zostaje na koniec). Dobierana do progu przeżycia, który wybiera osoba.
- **Lata wydatków** - oszczędności podzielone przez roczne koszty; nieruchomość się nie liczy, bo nie płaci rachunków.
- **Dlaczego mediana zostawia miliony** - próg odejścia chroni przed złymi scenariuszami (10-20% najgorszych losowań), więc w typowym losowaniu kapitał rośnie dalej. Niższy próg przeżycia albo guardrails (cięcie podróży i hobby w złych latach) skracają pracę kosztem ryzyka."""


def _skad(pr, m, mc, glowny):
    """Jedno zdanie na liczbę wyniku: skąd się bierze i od czego najbardziej zależy (top dźwignie)."""
    out = []
    try:
        tr = [x for x in tornado(pr, druk=False) if x['dmies'] is not None]
        top = sorted(tr, key=lambda x: -abs(x['dmies']))[:3]
        dz = ', '.join(f"{x['nazwa'].replace('_', ' ')} ({x['dmies']:+d} mies.)" for x in top)
    except Exception:
        dz = ''
    e = m.ev; p = m.p
    if e.get('K_koniec'):
        out.append(f"- **Koniec pełnej pracy {_kiedy(e['K_koniec'])}** ({glowny}): moment, gdy kapitał "
                   f"{_zl(e.get('kapital_przy_odejsciu'))} zł pokrywa przyszłe wydatki z emeryturą z ZUS "
                   f"{_zl(p['pensK'])} zł/mies. od {p['pensK_age']} lat. Najbardziej zależy od: {dz or 'dochodu i kosztów'}.")
    if mc:
        out.append(f"- **Monte Carlo p50 = {_l(mc['p50'])} l.**, przeżycie {mc['survival']:.0%}: {mc['n']} losowań zwrotów, "
                   "inflacji, utraty pracy i wypalenia" + (", z niepewnymi awansami" if pr.MC else '') +
                   f"; próg przeżycia wybrany przez osobę: {pr.PROG:.0%}.")
    if p['buy_flat'] or e.get('mieszkanie_porzucone'):
        if e.get('mieszkanie_porzucone'):
            mt_ = e.get('mieszkanie_test') or {}
            out.append(f"- **Mieszkanie**: test wkładu nie przeszedł do {e['mieszkanie_porzucone'][1]} r. "
                       f"(ostatnio potrzeba {_zl(mt_.get('potrzeba'))} zł, dostępne {_zl(mt_.get('dostepne'))} zł); "
                       "bank nie da kredytu bez wkładu, więc plan zostaje przy najmie.")
        else:
            out.append(f"- **Mieszkanie**: cena {_zl(p['flat_price'] * m.FG)} zł w dniu zakupu (ceny "
                       f"{p['flat_price_year'] or 'z dnia zakupu'} + wzrost {p['prop_growth']:.0%} rocznie), wkład "
                       f"i koszty {_zl(p['flat_cash_need'] * m.FG)} zł.")
    if e.get('dom'):
        out.append(f"- **Dom {_kiedy(e['dom'])}**: pierwszy rok, w którym przechodzi test LTV, DSTI i budżetu; kredyt {_zl(e['dom'][3])} zł.")
    elif e.get('dom_porzucony'):
        out.append(f"- **Dom nie kupiony**: ostatni test ({e.get('dom_test', {}).get('oblany', '-')}) nie przeszedł.")
    out.append(f"- **Emerytura z ZUS {_zl(p['pensK'])} zł netto**: {pr.ZRODLA.get('pensK', 'z profilu (bez etykiety)')}.")
    return out


def raport(pr, n=300, plik=None, glowny=None, z_progami=False, druk=True):
    """Tabele do notatki wygenerowane z wyników (bez przepisywania liczb ręcznie). Notatkę uzupełnia się
    o streszczenie, wnioski i pytania; tabel nie edytuje się ręcznie - przy zmianie profilu generuje się
    je od nowa. Zwraca tekst markdown; z `plik` zapisuje go do pliku."""
    import datetime
    from fire_pl_engine import __version__ as wersja
    glowny = glowny or ('realistyczny' if 'realistyczny' in pr.SCENARIUSZE else next(iter(pr.SCENARIUSZE)))
    s = start(pr); lata = lata_prognozy(pr); h10 = s + 9
    sc = scenariusze(pr, n, druk=False)
    ms = {k: licz(pr, kw) for k, kw in pr.SCENARIUSZE.items()}
    T = [f"<!-- wygenerowane: analizy.py raport, silnik {wersja}, {datetime.date.today().isoformat()}, "
         f"Monte Carlo n={n}; tabel nie poprawia się ręcznie -->", '']
    # 0. co zakłada każdy scenariusz (E18)
    domysl = {'ostrożny': 'niższa i wolniejsza ścieżka dochodu, zwrot 3% realnie',
              'realistyczny': 'ścieżka dochodu z profilu, zwrot 4% realnie',
              'ambitny': 'wyższa ścieżka dochodu (np. działalność, szybsze awanse), zwrot 5% realnie',
              'pakiet': 'kilka dźwigni naraz (tańszy dom, niższe koszty)'}
    T += ['### Scenariusze - co zakładają', '',
          _tabela(['scenariusz', 'założenia'],
                  [[k, pr.OPISY_SCENARIUSZY.get(k) or next((v for kk, v in domysl.items() if kk in k),
                                                           'zmiany: ' + ', '.join(sorted(kw)) if kw else 'profil bazowy')]
                   for k, kw in pr.SCENARIUSZE.items()]), '']
    # 1. najważniejsze liczby
    nag = [''] + [f"**{k}**" if k == glowny else k for k in pr.SCENARIUSZE]
    def w(etykieta, f):
        return [etykieta] + [f(k) for k in pr.SCENARIUSZE]
    rows = [w('koniec pełnej pracy', lambda k: _kiedy(ms[k].ev.get('K_koniec'))),
            w('4/5 etatu od', lambda k: _kiedy(ms[k].ev.get('4/5'))),
            w('cykl (praca z przerwami) od', lambda k: _kiedy(ms[k].ev.get('cykl')))]
    if any(P(**{**pr.BAZA, **kw})['buy_flat'] for kw in pr.SCENARIUSZE.values()):
        def mieszk(k):
            e = ms[k].ev
            if 'mieszkanie_porzucone' in e: return f"brak wkładu do {e['mieszkanie_porzucone'][1]} r. - najem"
            if ms[k].BUY is None: return '-'
            y_, mo_ = ms[k].ym(ms[k].BUY)
            return f"{mo_:02d}.{y_}" + (f" (przesunięte o {e['mieszkanie_przesuniete']} l.)" if 'mieszkanie_przesuniete' in e else '')
        rows.append(w('mieszkanie (zakup)', mieszk))
    if any(P(**{**pr.BAZA, **kw})['buy_house'] for kw in pr.SCENARIUSZE.values()):
        rows.append(w('dom (kredyt)', lambda k: (f"{_kiedy(ms[k].ev['dom'])}, {_zl(ms[k].ev['dom'][3])} zł"
                                                  if 'dom' in ms[k].ev else ('nie kupiony' if 'dom_porzucony' in ms[k].ev else '-'))))
    if n:
        rows += [w('MC: wiek odejścia p10 / p50 / p90', lambda k: f"{_l(sc[k]['mc']['p10'])} / {_l(sc[k]['mc']['p50'])} / {_l(sc[k]['mc']['p90'])}"),
                 w('przeżycie kapitału do końca horyzontu', lambda k: f"{sc[k]['mc']['survival']:.0%}"),
                 w('bez dziury w płynności', lambda k: f"{sc[k]['mc']['no_hole']:.0%}"),
                 w('ruina (mediana wieku ruiny)', lambda k: f"{sc[k]['mc']['ruin_share']:.0%}" + (
                     f" ({_l(sc[k]['mc']['ruin_age_p50'])} l.)" if sc[k]['mc'].get('ruin_age_p50') else '')),
                 w('dług konsumpcyjny p90', lambda k: f"{_zl(sc[k]['mc']['max_cd_p90'])} zł")]
    rows += [w(f'majątek razem w {h10} r.', lambda k: f"{_zl(wiersz(ms[k], h10))} zł"),
             w('dziura w płynności (bez losowania)', lambda k: f"{_zl(ms[k].hole)} zł")]
    T += ['### Najważniejsze liczby', '', _tabela(nag, rows), '']
    # 2. majątek płynny vs nieruchomość
    mj = majatek(pr, pr.SCENARIUSZE[glowny], druk=False)
    T += [f'### Majątek w wieku ({glowny}): oszczędności osobno od nieruchomości', '',
          _tabela(['wiek', 'rok', 'oszczędności i inwestycje', 'nieruchomość', 'kredyty', 'majątek razem',
                   'koszty roczne', 'oszczędności = lat wydatków'],
                  [[x['wiek'], x['rok'], _zl(x['oszczednosci']), _zl(x['nieruchomosc']), _zl(x['kredyty']),
                    _zl(x['razem']), _zl(x['koszty']), f"{x['lata']:.1f}".replace('.', ',') if x['lata'] else '-'] for x in mj]), '']
    nd = nadmiar(pr, pr.SCENARIUSZE[glowny], druk=False)
    med = sc[glowny]['mc']['osz85_p50'] if (n and sc[glowny]['mc']) else None
    if nd.get('ostrzezenie') or (med and nd.get('koszty') and med / nd['koszty'] > 10):
        T += [f"> [!note] Niewykorzystany kapitał: w wieku {nd['wiek']} lat zostaje {_zl(nd['oszczednosci'])} zł "
              f"oszczędności ({nd['lata']:.0f} lat wydatków) przy średnim zwrocie" +
              (f"; mediana z losowań: {_zl(med)} zł ({med / nd['koszty']:.0f} lat wydatków)" if med else '') +
              ". To skutek progu przeżycia i ostrożnych założeń, nie cel planu - tabela progów pokazuje, "
              "ile krócej można pracować przy większym ryzyku.", '']
    # 2b. koszty w fazach (D17)
    kf = koszty_fazy(pr, pr.SCENARIUSZE[glowny])
    if kf:
        kol = ['mieszkanie', 'dzieci', 'auta', 'podroze', 'zycie_i_zdrowie', 'jednorazowe']
        T += [f'### Koszty w fazach ({glowny}, zł/mies. średnio, ceny dzisiejsze)', '',
              _tabela(['faza', 'lata', 'wiek', 'mieszkanie', 'dzieci', 'auta', 'podróże', 'życie i zdrowie',
                       'jednorazowe', 'razem'],
                      [[x['faza'], f"{x['od']}-{x['do']}", x['wiek']] + [_zl(x.get(k, 0)) for k in kol] + [_zl(x['razem'])]
                       for x in kf]), '',
              '„Życie i zdrowie” obejmuje też składki NFZ po pracy i rozliczenie składki zdrowotnej; spadek na '
              'starość wynika z parametrów decline_age i late_life, koniec kosztów dzieci z kid_until.', '']
    # 3. prognoza
    pg = prognoza(pr, druk=False)
    T += ['### Prognoza: majątek razem | najniższe saldo gotówki w roku', '',
          _tabela(['scenariusz'] + [f"{lat} l. ({rok})" for lat, rok in lata],
                  [[k] + [f"{_zl(v[0])} \\| {_zl(v[1])}" for v in pg[k].values()] for k in pg]), '']
    # 4. dźwignie
    if pr.WARIANTY:
        tr = sorted(tornado(pr, druk=False), key=lambda x: (x['dmies'] is None, x['dmies'] or 0))
        b0 = _zakupy(licz(pr))
        T += [f'### Dźwignie (jedno założenie naraz, {glowny if glowny == "realistyczny" else "baza"})', '',
              f'Baza: {b0}. Wariant, który zmienia decyzję o zakupie, zmienia też wiek odejścia (kolumna „zakupy”).', '',
              _tabela(['wariant', 'koniec pracy', 'Δ mies.', f'Δ majątek {h10}', 'zakupy'],
                      [[x['nazwa'].replace('_', ' '), x['wiek'] if x['wiek'] is not None else '-',
                        '-' if x['dmies'] is None else f"{x['dmies']:+d}", _zlz(x['d1']),
                        x['zakupy'] + (' (zmiana)' if x['zakupy'] != b0 else '')] for x in tr]), '']
    # 5. życie
    if pr.ZYCIE:
        zy = zycie(pr, druk=False); w0 = wiek(licz(pr))
        T += ['### Scenariusze życiowe', '',
              _tabela(['zdarzenie', 'koniec pracy', 'Δ lat', 'najniższa gotówka 10 lat', 'dziura', 'ruina'],
                      [[k.replace('_', ' '), v['wiek'] if v['wiek'] is not None else '-',
                        '-' if (v['wiek'] is None or w0 is None) else f"{v['wiek'] - w0:+d}", _zl(v['plyn']),
                        _zl(v['hole']), _kiedy(v['ruin']) if v['ruin'] else '-'] for k, v in zy.items()]), '']
    # 6. kariera
    if pr.SCIEZKI:
        ka = kariera(pr, min(n, 200), druk=False)
        T += ['### Ścieżki kariery', '',
              _tabela(['ścieżka', 'p', 'koniec pracy', f'majątek {h10} (sukces)', f'EV {h10}'] + (['ruina'] if n else []),
                      [[pr.SCIEZKI[k].get('nazwa', k), f"{pr.SCIEZKI[k]['p']:.0%}", v['wiek'], _zl(v['sukces'][10]),
                        _zl(v['ev'][10])] + ([f"{v['mc']['ruin_share']:.0%}"] if n else []) for k, v in ka.items()]), '']
    # 7. progi przeżycia
    if z_progami and n:
        pp = progi(pr, n, druk=False)
        T += ['### Próg przeżycia Monte Carlo (wybór osoby)', '',
              _tabela(['próg', 'rd', 'koniec pracy', 'MC p50', 'przeżycie', 'ruina (mediana wieku)', 'oszczędności w wieku 85 (mediana MC)'],
                      [[f"{x['prog']:.0%}", '-', 'nieosiągalny', '', '', '', ''] if x['rd'] is None else
                       [f"{x['prog']:.0%}", f"{x['rd']:.2%}".replace('.', ','), _kiedy(x['ev']), _l(x['mc']['p50']),
                        f"{x['mc']['survival']:.0%}", f"{x['mc']['ruin_share']:.0%}" + (
                            f" ({_l(x['mc']['ruin_age_p50'])} l.)" if x['mc'].get('ruin_age_p50') else ''),
                        f"{_zl(x['osz85'])} zł ({(x['lata85'] or 0):.0f} lat wydatków)"] for x in pp]), '']
    # 8. ryzyko
    if n:
        ry = ryzyko(pr, min(n, 200), druk=False)
        T += ['### Ryzyko', '', _tabela(['zmienność akcji', 'MC p10 / p50 / p90', 'przeżycie', 'ruina'],
                                         [[f"{v:.0%}", f"{_l(mc['p10'])} / {_l(mc['p50'])} / {_l(mc['p90'])}", f"{mc['survival']:.0%}",
                                           f"{mc['ruin_share']:.0%}"] for v, mc in ry['zmiennosc']]), '',
              _tabela(['zwrot / wzrost kosztów zdrowia', '0%', '1%', '2%'],
                      [[f"{r:.1%}".replace('.', ',')] + [str(x) for x in v] for r, v in ry['siatka'].items()]), '']
    # 9. rok po roku
    m = ms[glowny]; wy = {s, s + 3, s + 6, s + 9}
    wy |= {r['y'] for r in m.rows if r['age'] % 5 == 0 and r['age'] <= 90}
    T += [f'### Rok po roku ({glowny}, tys. zł realnie)', '',
          _tabela(['rok', 'wiek', 'dochód', 'koszty', 'nadwyżka', 'oszczędności', 'kredyty', 'nieruchomość', 'razem', 'faza'],
                  [[r['y'], r['age'], round(r['inc'] / 1000), round(r['cost'] / 1000), round(r['sur'] / 1000),
                    round(_osz(r) / 1000), round(r['debt'] / 1000), round(r['prop'] / 1000), round(r['net_total'] / 1000),
                    ['praca', '4/5', 'cykl', 'emerytura'][r['phase']]] for r in m.rows if r['y'] in wy]), '']
    # 10. ostrzeżenia i niepotwierdzone
    q = pytania(pr, druk=False)
    ostrz = sorted({x for k in ms for x in ms[k].warnings})
    if ostrz or q['do_pytania'] or q['skoki']:
        T += ['### Ostrzeżenia z modelu', '']
        T += [f"- {x}" for x in ostrz]
        if q['do_pytania']:
            def _kr(v):
                s_ = str(v); return s_ if len(s_) <= 40 else s_[:37] + '...'
            T.append(f"- Niepotwierdzone koszty stylu życia ({len(q['do_pytania'])}): " +
                     ', '.join(f"{x['param']} = {_kr(x['wartosc'])}" for x in q['do_pytania']) + '.')
        for rok, g in q['skoki']:
            T.append(f"- Skok dochodu +{g:.0%} rocznie w {rok} r. - niepotwierdzony (liczone z --mimo-skokow).")
        T.append('')
    # 11. założenia pokazane osobie (wywiad.py)
    if pr.ZALOZENIA:
        T += ['### Założenia przyjęte w wywiadzie', ''] + [f"- {z_['tekst']}" for z_ in pr.ZALOZENIA] + ['']
    # 12. skąd te liczby (E21)
    T += ['### Skąd te liczby', ''] + _skad(pr, ms[glowny], sc.get(glowny, {}).get('mc'), glowny) + ['']
    # 13. co model uwzględnia (E20) i słowniczek (E19)
    T += [CO_UWZGLEDNIA, '', SLOWNICZEK, '']
    txt = '\n'.join(T)
    if plik:
        io.open(plik, 'w', encoding='utf-8').write(txt)
    if druk:
        print(txt)
    return txt


# ------------------------------------------------------------------ kontrola notatki

def _sp(n):
    return f"{int(round(n)):,}".replace(',', ' ')


def jest(txt, liczba):
    """Czy liczba występuje w tekście (pełna, w tys. albo w mln z dwoma miejscami). Zaokrąglenie do
    jednego miejsca w mln ("1,3 mln") jest celowo odrzucane - daje fałszywe potwierdzenia."""
    n = int(round(liczba)); w = {_sp(n), _sp(n).replace(' ', ' '), str(n)}
    if abs(n) >= 1000:
        t = _sp(round(n / 1000.0)); w |= {t + ' tys.', t.replace(' ', ' ') + ' tys.'}
    if abs(n) >= 1_000_000: w.add(f"{n / 1e6:.2f} mln".replace('.', ','))
    return any(x in txt for x in w)


def liczby_kluczowe(pr):
    """Standardowy zestaw liczb, które trafiają do notatki: wiek odejścia i majątek po 10 latach na scenariusz."""
    out = {}; h = start(pr) + 9
    for nazwa, kw in pr.SCENARIUSZE.items():
        m = licz(pr, kw)
        if wiek(m) is not None: out[f"{nazwa}: wiek odejścia"] = wiek(m)
        out[f"{nazwa}: majątek {h}"] = wiersz(m, h)
    return out


def kontrola(pr, notatka, liczby=None, druk=True):
    """Przelicza liczby od nowa i sprawdza, czy są w notatce. Brak = notatka nieaktualna, nie silnik."""
    txt = io.open(notatka, encoding='utf-8').read()
    liczby = liczby or liczby_kluczowe(pr)
    wynik = {k: jest(txt, v) if v >= 100 else (str(v) in txt) for k, v in liczby.items()}
    if druk:
        for k, ok in wynik.items(): print(f"{'OK  ' if ok else 'BRAK'} {k}: {liczby[k]:,.0f}")
        print(f"zgodnych {sum(wynik.values())}/{len(wynik)}")
    return wynik


# ------------------------------------------------------------------ wywiad: koszty stylu życia i skoki dochodu

POTWIERDZONE = ('[dane', 'potwierdz', '[decyzja')
SKOK_DOCHODU = 0.15            # roczny wzrost netto powyżej 15% wymaga uzasadnienia (awans, zmiana pracy)


def _etykieta(pr, klucz):
    for k, v in pr.ZRODLA.items():
        if k == klucz or (k.endswith('*') and klucz.startswith(k[:-1])) or klucz in k.replace(',', ' ').split():
            return v
    return None


def _status(pr, klucz):
    if klucz not in pr.BAZA:
        return 'DOMYŚLNA SILNIKA - zapytaj'
    e = _etykieta(pr, klucz)
    if e is None:
        return 'bez etykiety - zapytaj'
    if any(x in e.lower() for x in POTWIERDZONE):
        return 'potwierdzona'
    return 'założenie - potwierdź'


def skoki_dochodu(inc, prog=SKOK_DOCHODU):
    """Lata, w których netto rośnie szybciej niż `prog` rocznie (bez pierwszej pensji w roku startu).
    Typowy błąd: poziom senior po 2 latach pracy. Zwraca [(rok, wzrost_roczny)]."""
    pozycje = sorted(((k if isinstance(k, tuple) else (k, 1)), v) for k, v in (inc or {}).items())
    out = []
    for (k0, v0), (k1, v1) in zip(pozycje, pozycje[1:]):
        if k1[1] != 1 or k1[0] == k0[0] or v0 <= 0:
            continue                          # zmiany w trakcie roku (start pracy, koniec wsparcia) pomijamy
        lat = max(1, k1[0] - k0[0])
        g = (v1 / v0) ** (1 / lat) - 1
        if g > prog:
            out.append((k1[0], g))
    return out


def skoki_profilu(pr):
    """Skoki dochodu do potwierdzenia: z budowy ścieżki (pr.SKOKI, wywiad.py - liczone z brutto i kroków
    awansu) albo, w profilu ręcznym, z netto incK/incG. Bez tych, które osoba potwierdziła
    (POTWIERDZONE_SKOKI: {rok: powód} albo {('G', rok): powód})."""
    if pr.SKOKI is not None:
        sk = [dict(x) for x in pr.SKOKI]
    else:
        p = P(**pr.BAZA)
        sk = [dict(kto='K', rok=y, wzrost=g) for y, g in skoki_dochodu(p['incK'])]
        if p['partner']: sk += [dict(kto='G', rok=y, wzrost=g) for y, g in skoki_dochodu(p['incG'])]
    pot = pr.POTWIERDZONE_SKOKI
    return [x for x in sk if x['rok'] not in pot and (x['kto'], x['rok']) not in pot]


def blokada_skokow(pr):
    """v11: niepotwierdzony skok dochodu BLOKUJE liczenie (wcześniej tylko ostrzeżenie) - plan oparty na
    pensji, której osoba nie potwierdziła, daje zbyt optymistyczny wiek odejścia."""
    sk = skoki_profilu(pr)
    if sk:
        opis = '; '.join(f"{'partner' if x['kto'] == 'G' else 'osoba'} {x['rok']} r.: +{x['wzrost']:.0%} rocznie" for x in sk)
        raise SystemExit(f"Niepotwierdzony skok dochodu ({opis}). Potwierdź z osobą (awans, zmiana pracy, koniec stażu) "
                         "i wpisz do POTWIERDZONE_SKOKI = {rok: 'powód'} albo popraw ścieżkę. Liczenie mimo to: --mimo-skokow.")


def koszty_fazy(pr, kw=None):
    """Średnie koszty miesięczne w fazach życia (z rozbiciem na kategorie), z przebiegu bazowego: start,
    praca przed dziećmi, małe dzieci, dzieci w szkole, praca po dzieciach, emerytura do 75 lat, 75-84, 85+.
    Pokazuje, jak plan zakłada zmianę wydatków w czasie (spadek na starość, koniec kosztów dzieci)."""
    p = P(**{**pr.BAZA, **(kw or {})}); m = licz(pr, kw)
    y0 = p['start_year']; by = p['birth_year']
    kx = m.ev.get('K_koniec'); yk = kx[1] if kx else by + 67
    gr = {y0: 'start'}
    if p['births']:
        b0 = min(b[0] for b in p['births']); bl = max(b[0] for b in p['births'])
        gr.setdefault(b0, 'małe dzieci'); gr.setdefault(b0 + 7, 'dzieci w szkole')
        gr.setdefault(bl + 19, 'po dzieciach')
    gr.setdefault(yk, 'po zakończeniu pracy'); gr.setdefault(by + 75, 'wiek 75-84'); gr.setdefault(by + 85, 'wiek 85+')
    granice = sorted(y for y in gr if y0 <= y <= by + p['horizon_age'])
    out = []
    for i, y in enumerate(granice):
        do = granice[i + 1] if i + 1 < len(granice) else by + p['horizon_age'] + 1
        rows = [r for r in m.rows if y <= r['y'] < do and 'skl' in r]
        if not rows: continue
        kat = {}
        for r in rows:
            for k, v in r['skl'].items(): kat[k] = kat.get(k, 0) + v
        n = 12 * len(rows)
        out.append(dict(faza=gr[y], od=y, do=do - 1, wiek=f"{y - by}-{do - 1 - by}",
                        **{k: v / n for k, v in kat.items()}, razem=sum(kat.values()) / n))
    return out


def pytania(pr, druk=True):
    """Co trzeba ustalić z osobą PRZED liczeniem: koszty stylu życia, które profil bierze z wartości
    domyślnych silnika albo ma oznaczone jako założenie, oraz skoki dochodu. Wartości domyślne są
    przykładem, nie danymi osoby - nie wolno ich przyjmować za nią bez pytania."""
    p = P(**pr.BAZA)
    rodzina = p['partner'] or bool(p['births'])
    pomin = set()
    if not p['births']: pomin |= {'kid_cost', 'kid_fund'}
    if not p['births']: pomin |= {'kid_until', 'kid_flat_help'}
    if not rodzina: pomin |= {'outsourcing', 'wedding', 'car_two_from'}
    if not p['buy_house']: pomin |= {'house_upkeep', 'house_furnish'}
    lista = []
    for k, (opis, ref) in STYL_ZYCIA.items():
        if k in pomin: continue
        st = _status(pr, k)
        lista.append(dict(param=k, wartosc=p[k], status=st, pytanie=opis, odniesienie=ref,
                          domyslna=DEFAULTS[k]))
    sk = [(x['rok'], x['wzrost']) for x in skoki_profilu(pr)]
    opcje = dict(prog_przezycia=pr.PROG, rd=p['rd'],
                 spadek_wydatkow=(p['decline_age'], p['decline_rate'], p['decline_floor']),
                 elastyczne_auta=p['car_flex'],
                 koszty_zdrowia=p['health_creep_ages'] or p['health_creep'], oplaty_mieszkaniowe=p['fees_creep'],
                 guardrails=p['guardrails'], glidepath=p['glide'], zwrot=p['ret'], sciezki_kariery=len(pr.SCIEZKI),
                 kariera_w_mc=pr.MC or 'brak (awans_opoznienie, dochod_sd)',
                 nadwyzka_przed_zakupem_na_wklad=p['flat_fund_share'] if p['buy_flat'] else '-',
                 limity_ike_ikze_wzrost=p['limits_growth'],
                 emerytura_K=(p['pensK'], p['pensK_age']), emerytura_partnera=(p['pensG'], p['pensG_age']) if p['partner'] else '-')
    if p['partner']:
        opcje['smierc_partnera'] = p['partner_death'] or 'scenariusz w ZYCIE: partner_death + polisa (partner_death_payout)'
    zr_pens = _etykieta(pr, 'pensK')
    pens_status = 'potwierdzona' if zr_pens and any(x in zr_pens.lower() for x in POTWIERDZONE + ('[szacunek',)) else \
        'nie wyliczona - dochody.emerytura_zus (PUE ZUS albo szacuj_kapital_zus)'
    do_pytania = [x for x in lista if x['status'] != 'potwierdzona']
    if druk:
        print(f"Emerytura z ZUS (pensK): {pens_status}")
        print('Koszty stylu życia: każdy ma pochodzić od osoby. Wartości domyślne silnika to przykład.')
        print(f"{'parametr':14s} {'status':28s} {'pytanie':60s} odniesienie")
        for x in lista:
            print(f"{x['param']:14s} {x['status']:28s} {x['pytanie'][:60]:60s} {x['odniesienie']}")
            if x['status'] != 'potwierdzona':
                print(f"{'':14s} w profilu: {x['wartosc']}")
        print(LINIA)
        if sk:
            for rok, g in sk:
                print(f"! Skok dochodu +{g:.0%} rocznie w {rok} (BLOKUJE liczenie) - zapytaj, czy poziom stanowiska i staż to uzasadniają "
                      f"(typowe tempo awansów w zawodzie osoby i jej ocena szans w firmie)")
        else:
            print('Ścieżka dochodu bez skoków powyżej 15% rocznie.')
        print(LINIA)
        print('Kariera - zapytaj (jeśli brak w notatkach): stanowisko i poziom dziś, staż, kiedy realnie kolejny poziom,')
        print('widełki rynkowe zawodu i miasta osoby (WebSearch: raporty płacowe, ogłoszenia, GUS -> widelki=), plany:')
        print('zmiana pracy, działalność, specjalizacja, przerwa; niepewność terminów -> MC (awans_opoznienie, dochod_sd);')
        print('prawdopodobieństwo każdej ścieżki (SCIEZKI, FALLBACK). Ścieżka netto w profilu:')
        print('   ' + ', '.join(f"{(k if isinstance(k, int) else f'{k[1]:02d}.{k[0]}')}: {v:,.0f}".replace(',', ' ')
                                for k, v in sorted(p['incK'].items(), key=lambda kv: kv[0] if isinstance(kv[0], tuple) else (kv[0], 1))))
        print(LINIA)
        print('Opcje symulacji - zapytaj, czego osoba chce (zaawansowane):')
        for k, v in opcje.items(): print(f"   {k}: {v}")
        print('   próg przeżycia MC: ile ryzyka osoba akceptuje (tabela: analizy.py progi); zmienność 12-18%;')
        print('   awanse w MC: opóźnienia z prawdopodobieństwami i rozrzut dochodu; śmierć partnera z polisą;')
        print('   koszty zdrowia zależne od wieku (health_creep_ages); do kiedy dzieci na utrzymaniu i pomoc przy')
        print('   mieszkaniu; część oszczędności przed zakupem mieszkania na emeryturę; warianty +/-30% kosztów')
        print(f"Do ustalenia z osobą: {len(do_pytania)} pozycji kosztów" + (f" i {len(sk)} skoków dochodu" if sk else '') +
              '. Bez odpowiedzi: licz na wartościach odniesienia, oznacz [założenie - niepotwierdzone], dodaj wariant +/-30% '
              'i wypisz pytania w notatce.')
    return dict(lista=lista, do_pytania=do_pytania, skoki=sk, opcje=opcje, emerytura=pens_status)


# ------------------------------------------------------------------ CLI

# ------------------------------------------------------------------ dom: co blokuje zakup i co go odblokowuje

def _brak_domu(t):
    """Ile złotych brakuje do przejścia oblanego warunku testu zdolności (0, gdy dom kupiony)."""
    if not t: return 0
    if t['oblany'] == 'wklad': return t['wklad_min'] - t['dostepne']
    if t['oblany'] == 'rata/DSTI': return t['rata'] - t['limit_raty']
    return t['rata_plus_zycie'] - t['limit_budzetu']


def _dom_stan(pr, kw):
    m = licz(pr, kw); e = m.ev
    return dict(dom=e['dom'][1] if 'dom' in e else None, kredyt=e['dom'][3] if 'dom' in e else None,
                wiek=wiek(m), test=e.get('dom_test'), brak=0 if 'dom' in e else _brak_domu(e.get('dom_test')),
                hole=m.hole)


def dzwignie_domu(pr, baza=None):
    """Dźwignie liczone względem profilu (nie na sztywno): {grupa: {nazwa: kw}}. Z jednej grupy
    pakiet bierze najwyżej jedną dźwignię. Profil może dodać własne w DOM_DZWIGNIE."""
    p = P(**{**pr.BAZA, **(baza or {})}); g = {}
    hp, hu, hy = p['house_price'], p['house_upkeep'], p['house_years']
    g['cena'] = {f'cena -{x}%': dict(house_price=round(hp * (1 - x / 100), -4)) for x in (10, 20)}
    g['utrzymanie'] = {f'utrzymanie -{x}%': dict(house_upkeep=round(hu * (1 - x / 100), -2)) for x in (20, 35)}
    g['kredyt'] = {f'kredyt {hy + x} lat': dict(house_years=hy + x) for x in (5, 10) if hy + x <= 35}
    g['dochod'] = {f'dochód K +{x}%': dict(incK={k: v * (1 + x / 100) for k, v in p['incK'].items()})
                   for x in (10, 20)}
    if any(p['trav'].values()):
        g['podroze'] = {'podróże -30%': dict(trav={k: v * 0.7 for k, v in p['trav'].items()})}
    a, b, v = p['outsourcing']
    if v: g['outsourcing'] = {'bez outsourcingu': dict(outsourcing=(a, b, 0))}
    if p['buy_flat'] and not p['keep_flat']:
        g['mieszkanie'] = {'mieszkanie na wynajem': dict(keep_flat=True)}
    if not p['downsize']:
        g['downsizing'] = {'downsizing w wieku 75': dict(downsize=(75, round(hp * 0.6, -4)))}
    y, mo = p['house']
    g['termin'] = {f'zakup {y + x}': dict(house=(y + x, mo)) for x in (3, 6)}
    for nazwa, kw in getattr(pr, 'DOM_DZWIGNIE', {}).items():
        g.setdefault('profil', {})[nazwa] = kw
    return g


def _scal(*kws):
    out = {}
    for kw in kws: out.update(kw)
    return out


def dom(pr, scenariusz=None, n=200, maks_elementow=5, druk=True):
    """Dom w pięciu krokach: (1) każdy test zdolności rozłożony na złotówki, (2) każda dźwignia osobno
    z ceną w latach pracy, (3) najkrótszy pakiet, który dom kupuje (zachłannie: zawsze dźwignia, która
    najbardziej zmniejsza brak), (4) rozkład pakietu - który element jest warunkiem, a który tylko
    przyspiesza zakup, (5) Monte Carlo pakietu. Zwraca słownik z wynikami każdego kroku."""
    baza = dict(pr.SCENARIUSZE.get(scenariusz, {})) if scenariusz else {}
    p = P(**{**pr.BAZA, **baza})
    if not p['buy_house']:
        if druk: print('Profil nie planuje domu (buy_house=False) - analiza domu nie ma czego liczyć.')
        return {}
    out = {}
    s0 = _dom_stan(pr, baza); out['baza'] = s0
    if druk:
        print(f"Dom: cena {p['house_price']:,.0f} zł (ceny {p['house_price_year']}), plan {p['house'][0]}, "
              f"scenariusz: {scenariusz or 'BAZA'}")
        print(f"Stan wyjściowy: dom {s0['dom'] or 'NIE KUPIONY'}, koniec pracy {s0['wiek']}, "
              f"dziura gotówkowa {s0['hole']:,.0f} zł" + ('  <- problem płynności niezależny od domu' if s0['hole'] > 0 else ''))
        print(LINIA)
        print('1. Testy zdolności rok po roku (wkład >= min. LTV, rata <= DSTI, rata + utrzymanie + życie')
        print('   <= udział budżetu). Koszty życia bez wydatków jednorazowych z miesiąca testu.')
        print(f"{'rok':>5} {'cena':>11} {'dostępne':>11} {'wkład min':>10} {'rata':>7} {'limit DSTI':>10} "
              f"{'rata+życie':>10} {'limit budż.':>11} {'oblany':>9} {'brakuje':>9}")
    testy = []
    for k in range(p['house_max_postpone'] + 1):
        m = licz(pr, {**baza, 'house_max_postpone': k}); t = m.ev.get('dom_test')
        if 'dom' in m.ev and k == 0: break
        if not t or (testy and testy[-1]['rok'] == t['rok']): break
        t = dict(t, brak=_brak_domu(t)); testy.append(t)
        if druk:
            print(f"{t['rok']:>5} {t['cena']:>11,} {t['dostepne']:>11,} {t['wklad_min']:>10,} {t['rata']:>7,} "
                  f"{t['limit_raty']:>10,} {t['rata_plus_zycie']:>10,} {t['limit_budzetu']:>11,} "
                  f"{t['oblany']:>9} {t['brak']:>9,}")
        if 'dom' in m.ev: break
    out['testy'] = testy
    if druk and not testy: print('   pierwszy test przechodzi - dom kupiony w planowanym terminie')
    grupy = dzwignie_domu(pr, baza)
    pojedyncze = {}
    if druk:
        print(LINIA); print('2. Dźwignie pojedynczo')
        print("   brak: zł/mies. przy oblanym budżecie lub DSTI, zł jednorazowo przy oblanym wkładzie")
        print(f"{'dźwignia':28} {'dom':>6} {'koniec pracy':>13} {'zmiana':>7} {'oblany':>9} {'brak':>10} {'dziura':>10}")
    for gr, dz in grupy.items():
        for nazwa, kw in dz.items():
            s = _dom_stan(pr, _scal(baza, kw)); s['grupa'] = gr; pojedyncze[nazwa] = s
            if druk:
                zm = f"{s['wiek'] - s0['wiek']:+d}" if (s['wiek'] and s0['wiek']) else '-'
                ob = '-' if s['dom'] else (s['test'] or {}).get('oblany', '?')
                print(f"{nazwa:28} {str(s['dom'] or 'brak'):>6} {str(s['wiek']):>13} {zm:>7} {ob:>9} "
                      f"{s['brak']:>10,} {s['hole']:>10,.0f}")
    out['dzwignie'] = pojedyncze
    # 3. pakiet zachłanny - tylko gdy dom nie jest kupowany
    if s0['dom'] is None:
        wybrane, uzyte, stan = [], set(), s0
        dostepne = {n: (g, kw) for g, dz in grupy.items() if g != 'termin' for n, kw in dz.items()}
        while len(wybrane) < maks_elementow:
            kand = []
            for nazwa, (gr, kw) in dostepne.items():
                if gr in uzyte: continue
                s = _dom_stan(pr, _scal(baza, *[dostepne[w][1] for w in wybrane], kw))
                kup = s['dom'] is not None
                # najpierw pakiety, które kupują dom bez dziury gotówkowej, potem najwcześniejszy koniec pracy
                klucz = ((0, s['hole'] > s0['hole'] + 1, s['wiek'] or 999, s['dom']) if kup else (1, s['brak'], 0, 0))
                kand.append((klucz, nazwa, s))
            if not kand: break
            if stan['dom'] is None and kand and min(kand)[0][0] == 1 and min(kand)[0][1] >= stan['brak']:
                break                       # żadna dźwignia nie zmniejsza braku
            kand.sort(key=lambda x: x[0]); klucz, nazwa, s = kand[0]
            if stan['dom'] is not None and klucz >= (0, stan['hole'] > s0['hole'] + 1, stan['wiek'] or 999, stan['dom']):
                break                       # dom już kupiony, a kolejna dźwignia niczego nie poprawia
            wybrane.append(nazwa); uzyte.add(dostepne[nazwa][0]); stan = s
        out['pakiet'] = dict(elementy=wybrane, stan=stan)
        if druk:
            print(LINIA); print('3. Pakiet zachłanny: najpierw dźwignia, która najbardziej zmniejsza brak, po zakupie kolejne,\n'
                  '   dopóki przyspieszają koniec pracy (z jednej grupy najwyżej jedna dźwignia)')
            print(f"   {' + '.join(wybrane) or '-'}  ->  dom {stan['dom'] or 'NIE KUPIONY'}, koniec pracy "
                  f"{stan['wiek']}, kredyt {format(stan['kredyt'], ',') if stan['kredyt'] else '-'}")
            if stan['dom'] is None:
                print(f"   Po {len(wybrane)} dźwigniach nadal brakuje {stan['brak']:,} zł - dom w tej cenie wymaga "
                      f"zmiany, której lista nie obejmuje (np. innego dochodu lub ceny).")
        # 4. rozkład pakietu
        if stan['dom'] is not None and len(wybrane) > 1:
            rozkl = {}
            if druk:
                print(LINIA); print('4. Rozkład pakietu: co się stanie, gdy wyjąć jeden element')
                print(f"{'bez elementu':28} {'dom':>6} {'koniec pracy':>13} {'zakup':>26} {'lata pracy':>11}")
            for w in wybrane:
                s = _dom_stan(pr, _scal(baza, *[dostepne[x][1] for x in wybrane if x != w]))
                zakup = ('WARUNEK - bez niego brak domu' if s['dom'] is None else
                         f"przyspiesza o {s['dom'] - stan['dom']} l." if s['dom'] > stan['dom'] else 'bez wpływu')
                lata = (s['wiek'] - stan['wiek']) if (s['wiek'] and stan['wiek']) else None
                rozkl[w] = dict(s, zakup=zakup, lata_pracy=lata)
                if druk:
                    print(f"{w:28} {str(s['dom'] or 'brak'):>6} {str(s['wiek']):>13} {zakup:>26} "
                          f"{(f'{lata:+d}' if lata is not None else '-'):>11}")
            if druk:
                print('   "lata pracy" = o ile później kończy się praca bez tego elementu (jego wartość w latach).')
            out['rozklad'] = rozkl
        # 5. Monte Carlo pakietu
        if stan['dom'] is not None and n:
            kwp = {**pr.BAZA, **_scal(baza, *[dostepne[x][1] for x in wybrane])}
            mc = mc_profil(pr, kwp, n); out['mc'] = mc
            if druk:
                print(LINIA); print(f'5. Monte Carlo pakietu (n={n}): {_mc_txt(mc)}')
                if stan['hole'] > s0['hole'] + 1:
                    print(f"   ! pakiet zwiększa dziurę gotówkową do {stan['hole']:,.0f} zł (bez domu {s0['hole']:,.0f}) - dom kupiony pod dług "
                          f"konsumpcyjny; czytaj jako ostrzeżenie, nie jako wariant")
    elif druk:
        print(LINIA); print('3-5. Dom jest kupowany - pakiet niepotrzebny. Dźwignie wyżej pokazują, co przyspiesza '
                            'koniec pracy.')
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('tryb'); a.add_argument('--profil'); a.add_argument('--n', type=int, default=300)
    a.add_argument('--notatka'); a.add_argument('--brutto', type=float, default=20000)
    a.add_argument('--forma', default='ryczalt12'); a.add_argument('--scenariusz'); a.add_argument('--koszt', type=float, default=1700)
    a.add_argument('--plik'); a.add_argument('--progi', action='store_true')
    a.add_argument('--mimo-skokow', action='store_true', help='licz mimo niepotwierdzonych skoków dochodu')
    x = a.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    pr = profil_mod.wczytaj(x.profil)
    print(f"[{pr}]")
    t = x.tryb
    if t == 'pytania': pytania(pr)
    if t not in ('pytania', 'kontrola', 'breakeven') and not x.mimo_skokow:
        blokada_skokow(pr)
    if t == 'wszystko':
        q = pytania(pr, druk=False)
        if q['do_pytania'] or q['skoki']:
            print(f"UWAGA: {len(q['do_pytania'])} kosztów stylu życia niepotwierdzonych "
                  f"({', '.join(x['param'] for x in q['do_pytania'])})" +
                  (f", skoki dochodu w latach {', '.join(str(r) for r, _ in q['skoki'])}" if q['skoki'] else '') +
                  " - wyniki warunkowe; przed raportem: analizy.py pytania i wywiad z osobą.")
    if t in ('prognoza', 'wszystko'): prognoza(pr)
    if t in ('scenariusze', 'wszystko'): scenariusze(pr, x.n)
    if t in ('majatek', 'wszystko'): majatek(pr); nadmiar(pr)
    if t == 'progi': progi(pr, x.n)
    if t == 'raport': raport(pr, x.n, x.plik, x.scenariusz, x.progi, druk=not x.plik)
    if t in ('tornado', 'wszystko'): tornado(pr)
    if t == 'sweep': sweep(pr, x.n)
    if t in ('zycie', 'wszystko'): zycie(pr)
    if t in ('kariera', 'wszystko'): kariera(pr, x.n if t == 'kariera' else 0)
    if t == 'breakeven':
        b2b_vs_uop(x.brutto, x.forma); nadplata_vs_inwestowanie(pr); certyfikat(pr, x.koszt, x.brutto)
    if t in ('ryzyko', 'wszystko'): ryzyko(pr, min(x.n, 200))
    if t == 'dom' or (t == 'wszystko' and P(**pr.BAZA)['buy_house']): dom(pr, x.scenariusz, min(x.n, 200))
    if t == 'kontrola':
        if not x.notatka: sys.exit('kontrola wymaga --notatka PLIK.md')
        kontrola(pr, x.notatka)


if __name__ == '__main__':
    main()
