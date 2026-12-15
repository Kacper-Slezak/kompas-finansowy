"""Red team silnika: przypadki brzegowe i wrogie wejscia (Faza 2 misji).
Uruchom: python3 tests/test_brzegowe.py   albo   python3 tests/run_tests.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from fire_pl_engine import P, M, mpay, monte_carlo

BASE = dict(partner=False, buy_flat=False, buy_house=False, births=(), wedding=((2030, 1), 0), parents=(),
            outsourcing=(2030, 2030, 0), insurance=(2030, 2030, 0), car_buys=(), car_run=0, infl=0.0, ret=0.0,
            safe_ret=0.0, bond_ret=0.0, ter=0.0, cd_rate=0.0, rent=3000, rent_from=(2027, 1), b2b_health_may=0,
            incK={2027: 15000}, taxK={2027: 'uop'},
            trav=dict(couple=0, small=0, school=0, cycle=0, go=0, slow=0, nogo=0))


def test_zerowy_dochod_nie_wysadza_modelu():
    """Zerowy dochod przez caly horyzont: model musi dojsc do konca, oznaczyc dziure i ruine."""
    m = M(P(**dict(BASE, incK={2027: 0}, cd_rate=0.10))).run(log=True)
    assert len(m.rows) == m.N // 12
    assert m.hole > 0 and m.ruin_at is not None
    assert 'K_koniec' not in m.ev            # nie wolno "przejsc na FIRE" bez majatku
    assert m.max_cd > 0


def test_ujemne_kwoty_odrzucone_a_ujemna_nadwyzka_dozwolona():
    """Ujemne parametry kwotowe to blad wejscia, ale ujemne saldo miesiaca jest normalne."""
    for kw in (dict(life=-1), dict(rent=-100), dict(flat_price=-1), dict(cd_rate=-0.1),
               dict(reserve_months=-1), dict(ret=-0.9), dict(infl=0.8)):
        try:
            P(**kw)
        except ValueError:
            pass
        else:
            raise AssertionError(f'brak wyjatku dla {kw}')
    # ale ujemny REALNY zwrot i ujemna inflacja to legalne scenariusze, nie bledy wejscia
    for kw in (dict(ret=-0.02), dict(bond_ret=-0.01), dict(safe_ret=-0.015), dict(infl=-0.01)):
        M(P(**dict(BASE, **kw))).run()
    m = M(P(**dict(BASE, incK={2027: 1000}, cd_rate=0.0))).run(log=True)
    assert any(r['sur'] < 0 for r in m.L)


def test_dwa_zrodla_dochodu_bez_podwojnego_liczenia():
    """Dochod podstawowy + boost: w logu musi byc dokladnie suma, bez dublowania."""
    m = M(P(**dict(BASE, incK={2027: 10000}, boost=((2028, 2031), 3000)))).run(log=True)
    w2027 = next(x for x in m.L if x['y'] == 2027 and x['m'] % 12 == 6)
    w2029 = next(x for x in m.L if x['y'] == 2029 and x['m'] % 12 == 6)
    w2032 = next(x for x in m.L if x['y'] == 2032 and x['m'] % 12 == 6)
    assert abs(w2027['inc'] - 10000) < 1e-6
    assert abs(w2029['inc'] - 13000) < 1e-6          # boost dziala w latach 2028-2030
    assert abs(w2032['inc'] - 10000) < 1e-6          # i konczy sie po 2030


def test_dochod_nieregularny_nie_jest_gwarantowany():
    """Nieregularny dochod podany jako boost z szokiem: szok musi go zdjac, a nie tylko podstawe."""
    szok = (M(P(**BASE)).mi(2029, 1), 12, 'K', 0.0)
    m = M(P(**dict(BASE, incK={2027: 10000}, boost=((2028, 2032), 5000), shocks=(szok,)))).run(log=True)
    w = next(x for x in m.L if x['y'] == 2029 and x['m'] % 12 == 6)
    assert abs(w['inc']) < 1e-6, w['inc']            # 0% x (podstawa + boost) = 0


def test_wydatek_roczny_rozlozony_miesiecznie():
    """Wydatek roczny 12 tys. zl podany jako 1 tys. zl/mies. musi dac ten sam koszt roczny
    co jednorazowy wpis 12 tys. zl - to kontrola spojnosci rozliczania."""
    a = M(P(**dict(BASE, extra_flows=((2029, 2030, 1000),)))).run(log=True)
    b = M(P(**dict(BASE, extra_flows=(((2029, 6), 12000),)))).run(log=True)
    ra = next(x for x in a.rows if x['y'] == 2029)['cost']
    rb = next(x for x in b.rows if x['y'] == 2029)['cost']
    assert abs(ra - rb) < 1.0, (ra, rb)


def test_duplikat_wydatku_jest_widoczny_w_koszcie():
    """Ten sam wydatek wpisany dwa razy w extra_flows musi sie zsumowac (model nie deduplikuje -
    to swiadoma decyzja, bo dwa takie same wydatki w jednym miesiacu sa mozliwe)."""
    raz = M(P(**dict(BASE, extra_flows=(((2029, 6), 5000),)))).run(log=True)
    dwa = M(P(**dict(BASE, extra_flows=(((2029, 6), 5000), ((2029, 6), 5000))))).run(log=True)
    r1 = next(x for x in raz.L if x['y'] == 2029 and x['m'] % 12 == 5)['cost']
    r2 = next(x for x in dwa.L if x['y'] == 2029 and x['m'] % 12 == 5)['cost']
    assert abs((r2 - r1) - 5000) < 1e-6


def test_osoba_z_dlugiem_i_bez_oszczednosci():
    """Start z dlugiem konsumpcyjnym i zerowymi oszczednosciami: dlug ma byc splacony z pierwszych
    nadwyzek, PRZED rezerwa i inwestycjami."""
    m = M(P(**dict(BASE, init_cd=30000.0, init_R=0.0, incK={2027: 15000}, cd_rate=0.0,
                   reserve_months=6))).run(log=True)
    assert m.L[0]['cd'] > 0
    splata = next(i for i, r in enumerate(m.L) if r['cd'] == 0)
    assert splata <= 7, splata                                  # 30 tys. / 4,8 tys. nadwyzki
    for r in m.L[:splata]:
        assert r['R'] == 0 and r['T'] == 0 and r['IKE'] == 0    # nic nie idzie obok splaty dlugu


def test_brakujace_daty_i_niepelne_miesiace():
    """Pusty slownik dochodow, zdarzenia na granicy horyzontu i miesiac 12 nie moga wysadzic modelu."""
    m = M(P(**dict(BASE, incK={}))).run(log=True)
    assert all(r['inc'] == 0 for r in m.L[:12])
    ost = M(P(**BASE))
    y_ost = ost.ym(ost.N - 1)[0]
    m2 = M(P(**dict(BASE, incK={},
                    extra_flows=(((y_ost, 12), 1000), ((y_ost + 50, 1), 9999))))).run(log=True)
    assert abs(m2.L[-1]['cost'] - (m.L[-1]['cost'] + 1000)) < 1e-6   # ostatni miesiac dziala
    # zdarzenie poza horyzontem jest po cichu pomijane (_add pilnuje zakresu), bez wyjatku
    assert len(m2.L) == len(m.L)


def test_nagly_skok_kosztow_i_zmiana_liczby_domownikow():
    """Trwaly skok kosztow o 4 tys. zl/mies. musi opoznic odejscie i podniesc cel rezerwy."""
    a = M(P(**dict(BASE, incK={2027: 20000}, ret=0.04, reserve_months=6))).run(log=True)
    b = M(P(**dict(BASE, incK={2027: 20000}, ret=0.04, reserve_months=6,
                   extra_flows=((2032, 2100, 4000),)))).run(log=True)
    wa = a.ev.get('K_koniec', (None,))[0]
    wb = b.ev.get('K_koniec', (None,))[0]
    assert wa is not None and wb is not None and wb > wa, (wa, wb)
    ra = next(x for x in a.L if x['y'] == 2035 and x['m'] % 12 == 0)['R']
    rb = next(x for x in b.L if x['y'] == 2035 and x['m'] % 12 == 0)['R']
    assert abs((rb - ra) - 6 * 4000) < 1.0, (ra, rb)


def test_kilka_kryzysow_naraz():
    """Utrata pracy + wysoka inflacja + wysoka stopa kredytu + zly rynek jednoczesnie:
    model musi to przejsc, policzyc dziure i nie wypuscic nikogo na FIRE w trakcie."""
    mm = M(P(**BASE))
    kw = dict(BASE, incK={2027: 12000}, buy_flat=True, flat_buy=(2029, 10), flat_price=700000,
              flat_loan=560000, flat_cash_need=180000, flat_aid=0, flat_rate=0.095,
              flat_reno=60000, flat_reno_months=24, infl=0.09, ret=-0.02, cd_rate=0.10,
              shocks=((mm.mi(2030, 1), 12, 'K', 0.0), (mm.mi(2034, 1), 24, 'K', 0.6)))
    m = M(P(**kw)).run(log=True)
    assert m.hole > 0
    if m.ev.get('K_koniec'):
        rok = m.ev['K_koniec'][1]
        assert rok > 2035, m.ev['K_koniec']
    mc = monte_carlo(kw, n=15)
    assert 0.0 <= mc['survival'] <= 1.0 and mc['ruin_share'] > 0


def test_rata_wyzsza_niz_dochod_nie_tworzy_ujemnego_salda_kredytu():
    """Skrajnie drogi kredyt: saldo kredytu nie moze zejsc ponizej zera ani wzrosnac w nieskonczonosc."""
    m = M(P(**dict(BASE, incK={2027: 4000}, buy_flat=True, flat_buy=(2027, 1), flat_price=1_000_000,
                   flat_loan=900_000, flat_cash_need=100000, flat_aid=0, flat_reno=0,
                   flat_reno_months=0, flat_rate=0.12, flat_years=30, cd_rate=0.10))).run(log=True)
    assert all(r['debt'] >= -1e-6 for r in m.L)
    assert m.ruin_at is not None


def test_mpay_i_horyzont_graniczne():
    assert mpay(1000.0, 0.05, 0) == 1000.0            # zero rat = caly kapital
    assert abs(mpay(1200.0, 0.0, 12) - 100.0) < 1e-9
    try:
        P(horizon_age=0)
    except ValueError:
        pass
    else:
        raise AssertionError('brak wyjatku dla horizon_age=0')
    m = M(P(**dict(BASE, horizon_age=23)))           # horyzont krotszy niz plan
    assert m.N == 12 * (P(**BASE)['birth_year'] + 23 - 2027 + 1)
    M(P(**dict(BASE, horizon_age=23))).run()


def test_waluta_obca_jako_dochod_z_ryzykiem_kursowym():
    """Silnik nie ma walut. Kontrakt w EUR trzeba wprowadzac jako netto w PLN po jawnym kursie,
    a ryzyko kursowe modelowac osobnym wariantem - ten test pilnuje, ze roznica jest widoczna."""
    kurs, kurs_slaby = 4.40, 4.40 * 0.85
    eur = 8000
    a = M(P(**dict(BASE, incK={2027: round(eur * kurs)}, ret=0.04))).run()
    b = M(P(**dict(BASE, incK={2027: round(eur * kurs_slaby)}, ret=0.04))).run()
    wa = a.ev.get('K_koniec', (None,))[0]
    wb = b.ev.get('K_koniec', (None,))[0]
    assert wa is not None and wb is not None and wb > wa, (wa, wb)



def test_brak_ostrzezenia_single_cost_gdy_wspolne_finanse_od_startu():
    """v9.1: ostrzeżenie o single_cost tylko, gdy najem zaczyna się przed wspólnymi finansami."""
    m = M(P(partner=True, partner_start=(2027, 1), rent_from=(2027, 1)))
    assert not any('single_cost' in w for w in m.warnings), m.warnings
    m2 = M(P(partner=True, partner_start=(2033, 7), rent_from=(2028, 10)))
    assert any('single_cost' in w for w in m2.warnings)

def test_extra_flows_okresowy_z_miesiacami():
    """(od (rok, mies.), do (rok, mies.), kwota): od miesiąca od do miesiąca przed do; regresja 12.2026."""
    m = M(P(extra_flows=(((2027, 3), (2027, 6), 100.0), ((2028, 1), 500.0))))
    m.run()
    assert [m.EXTRA[m.mi(2027, k)] for k in (2, 3, 5, 6)] == [0.0, 100.0, 100.0, 0.0]
    assert m.EXTRA[m.mi(2028, 1)] == 500.0


if __name__ == '__main__':
    fails = 0
    for name, f in sorted(globals().items()):
        if name.startswith('test_') and callable(f):
            try:
                f(); print('OK  ', name)
            except Exception as e:
                fails += 1; print('FAIL', name, '->', repr(e))
    print('wynik:', 'wszystkie OK' if not fails else f'{fails} błędów')
    sys.exit(1 if fails else 0)
