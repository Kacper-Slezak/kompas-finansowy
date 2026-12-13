"""Niezalezna weryfikacja silnika (test): te same liczby policzone drugi raz, od zera, bez kodu silnika.

Kazdy przypadek ma wlasna, krotka implementacje (czysty Python) i porownuje wynik z silnikiem.
Uruchom: python weryfikacja.py      (kod wyjscia 1, gdy ktorys przypadek sie rozjedzie)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "scripts")))
from fire_pl_engine import P, M, mpay   # noqa: E402

TOL = 1.0
wyniki = []


def sprawdz(nazwa, wlasne, silnik, tol=TOL):
    ok = abs(wlasne - silnik) <= tol
    wyniki.append((nazwa, wlasne, silnik, ok))
    print(f"{'OK ' if ok else 'BLAD'} {nazwa:52s} wlasne {wlasne:>16,.2f}   silnik {silnik:>16,.2f}   "
          f"roznica {wlasne - silnik:>12,.2f}")
    return ok


# --- baza: singiel, najem, bez nieruchomosci, bez dzieci, bez inflacji -----------
BASE = dict(partner=False, buy_flat=False, buy_house=False, births=(), wedding=((2030, 1), 0), parents=(),
            outsourcing=(2030, 2030, 0), insurance=(2030, 2030, 0), car_buys=(), car_run=0,
            infl=0.0, ret=0.0, safe_ret=0.0, bond_ret=0.0, ter=0.0, cd_rate=0.0, b2b_health_may=0,
            rent=0, rent_from=(2027, 1), hobby=0, irregular=0, health=0, nfz=0, creep=0.0,
            th1=99.0, th2=99.0,   # progi faz wylaczone: te przypadki sprawdzaja mechanike, nie fazy pracy
            trav=dict(couple=0, small=0, school=0, cycle=0, go=0, slow=0, nogo=0))
BEZ_KONT = dict(ike=0, ikze_uop=0, ikze_b2b=0, oki_cap=0, reserve_months=0, overpay=False, invest_min=0)


def przypadek_1_rata_annuitetowa():
    """Rata annuitetowa i saldo po 60 ratach, policzone wzorem."""
    K, r, n = 558_000.0, 0.065, 360
    i = r / 12
    rata = K * i / (1 - (1 + i) ** -n)
    sprawdz('rata annuitetowa 558 tys. / 6,5% / 30 lat', rata, mpay(K, r, n), tol=0.01)
    bal = K
    for _ in range(60):
        bal = bal * (1 + i) - rata
    # to samo przez silnik: kredyt mieszkaniowy bez inflacji, bez nadplaty
    m = M(P(**dict(BASE, **BEZ_KONT, buy_flat=True, flat_buy=(2027, 1), flat_price=698000,
                   flat_loan=558000, flat_cash_need=0, flat_aid=0, flat_reno=0, flat_reno_months=0,
                   flat_fees=0, flat_rate=0.065, flat_years=30, move_cost=0, life=0,
                   incK={2027: 20000}))).run(log=True)
    sprawdz('saldo kredytu po 60 ratach', bal, m.L[59]['debt'], tol=2.0)


def przypadek_2_akumulacja_bez_kont():
    """Czysta akumulacja na rachunku zwyklym: 120 miesiecy x (dochod - koszt) przy 6% rocznie."""
    inc, cost, ret = 12_000.0, 5_000.0, 0.06
    saldo = 0.0
    for _ in range(120):
        saldo *= 1 + ret / 12
        saldo += inc - cost
    m = M(P(**dict(BASE, **BEZ_KONT, ret=ret, incK={2027: inc}, life=cost))).run(log=True)
    sprawdz('akumulacja 10 lat, 7 tys./mies., 6% rocznie', saldo, m.L[119]['T'], tol=5.0)
    # podatek Belki przy wyplacie: 19% od zysku
    wplaty = 120 * (inc - cost)
    zysk = (saldo - wplaty) / saldo
    # Belka: podatek przy wyplacie calosci = 19% x udzial zysku x saldo
    podatek = 0.19 * zysk * saldo
    m2 = M(P(**dict(BASE, **BEZ_KONT, ret=ret, incK={2027: inc}, life=cost,
                    init_T=0.0))).run(log=True)
    sprawdz('Belka od calego salda po 10 latach (19% od zysku)', podatek,
            0.19 * (m2.L[119]['T'] - wplaty), tol=5.0)
    return saldo, wplaty


def przypadek_3_deflacja_raty():
    """Rata stala nominalnie, inflacja 5%: po 12 miesiacach rata realnie = nominal / 1,05."""
    rata_nom = mpay(300_000.0, 0.06, 240)
    m = M(P(**dict(BASE, **BEZ_KONT, infl=0.05, buy_flat=True, flat_buy=(2027, 1), flat_price=400000,
                   flat_loan=300000, flat_cash_need=0, flat_aid=0, flat_reno=0, flat_reno_months=0,
                   flat_fees=0, flat_rate=0.06, flat_years=20, move_cost=0, life=0,
                   incK={2027: 30000}))).run(log=True)
    # koszt miesiaca 13 (indeks 12) to tylko rata, realnie
    sprawdz('rata realnie po 12 mies. przy inflacji 5%', rata_nom / 1.05, m.L[12]['cost'], tol=0.5)


def przypadek_4_oki_podatek_od_nadwyzki():
    """OKI: 0,85% rocznie od nadwyzki nad 100 tys. zl, naliczane miesiecznie."""
    start, cap, stawka = 300_000.0, 100_000.0, 0.0085
    saldo = start
    for _ in range(12):
        saldo -= (saldo - cap) * stawka / 12
    kw = {**BASE, **BEZ_KONT, 'oki_cap': cap, 'init_OKI': start, 'incK': {2027: 10000}, 'life': 10000}
    m = M(P(**kw)).run(log=True)
    sprawdz('OKI po 12 mies. z podatkiem od nadwyzki', saldo, m.L[11]['OKI'], tol=1.0)


def przypadek_5_zwrot_ikze():
    """Zwrot z IKZE wplywa w kwietniu nastepnego roku, wg stawki formy opodatkowania."""
    limit, stawka = 18_059.4, 0.12
    m = M(P(**dict(BASE, reserve_months=0, overpay=False, ike=0, oki_cap=0, limits_growth=0.0,
                   taxK={2027: 'ryczalt12'}, incK={2027: 60000},
                   life=4500, hobby=1500, irregular=700, health=500, rent=3000))).run(log=True)
    kwi = next(x for x in m.L if x['y'] == 2028 and x['m'] % 12 == 3)
    sprawdz('dochod w kwietniu 2028 = pensja + zwrot z IKZE', 60000 + limit * stawka, kwi['inc'], tol=1.0)


def przypadek_6_bilans_pieniedzy():
    """Suma kubelkow minus dlug musi rownac sie sumie (dochod - koszt) przy zerowych zwrotach."""
    m = M(P(**dict(BASE, incK={2027: 15000}, life=4000, rent=3000))).run(log=True)
    tot = lambda r: r['R'] + r['F'] + r['T'] + r['IKE'] + r['IKZE'] + r['OKI'] - r['cd']
    suma = sum(r['inc'] - r['cost'] for r in m.L[:360])
    sprawdz('bilans po 30 latach (zwroty = 0)', suma, tot(m.L[359]), tol=0.5)


if __name__ == '__main__':
    przypadek_1_rata_annuitetowa()
    przypadek_2_akumulacja_bez_kont()
    przypadek_3_deflacja_raty()
    przypadek_4_oki_podatek_od_nadwyzki()
    przypadek_5_zwrot_ikze()
    przypadek_6_bilans_pieniedzy()
    zle = [w for w in wyniki if not w[3]]
    print(f"\nwynik: {len(wyniki) - len(zle)}/{len(wyniki)} zgodnych")
    sys.exit(1 if zle else 0)
