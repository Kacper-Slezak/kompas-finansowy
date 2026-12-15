"""Testy modulu dochody.py (brutto -> netto, widelki rynkowe, scieki awansow).
Uruchom: python3 tests/test_dochody.py   albo   python3 tests/run_tests.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import dochody as d  # noqa: E402
from dochody import (netto_uop, netto_b2b, zdrowotna_ryczalt, netto_z_poziomu, sciezka_netto,
                     rozklad_sciezek, POZIOMY, ULGA_MLODYCH_LIMIT, _pit_skala,
                     netto_zlecenie, netto_nierejestrowana, limit_nierejestrowana,
                     emerytura_zus, szacuj_kapital_zus, trwanie_zycia, EMERYTURA_MIN_2026,
                     zus_dzialalnosc, sciezka_b2b, zasilek_macierzynski, sciezka_awansow, netto_ze_sciezki)


def test_pit_skala_prog_i_kwota_zmniejszajaca():
    assert abs(_pit_skala(0) - 0) < 1e-9
    assert abs(_pit_skala(30000) - (0.12 * 30000 - 3600)) < 1e-9
    assert abs(_pit_skala(30000) - 0) < 1e-9                  # 3 600 zl zjada caly podatek
    assert abs(_pit_skala(200000) - (0.12 * 120000 + 0.32 * 80000 - 3600)) < 1e-9
    assert _pit_skala(1000) == 0.0                            # nigdy ujemny


def test_netto_uop_rozbicie_sumuje_sie():
    o = netto_uop(15000, ulga_mlodych=False)
    assert abs(o['netto'] - (o['brutto'] - o['zus'] - o['zdrowotna'] - o['pit'] - o['ppk'])) < 1e-9
    assert abs(o['zus'] - 15000 * 0.1371) < 0.01
    assert abs(o['zdrowotna'] - (15000 - o['zus']) * 0.09) < 0.01


def test_prog_32_procent_nie_jest_pomijany():
    """Przy 15 000 zl brutto i braku ulgi podstawa roczna > 120 tys. zl, wiec czesc wpada w 32%.
    Notatka w vaulcie liczyla tu tylko 12% i zawyzala netto o ~500 zl/mies."""
    o = netto_uop(15000, ulga_mlodych=False)
    assert o['podstawa_roczna'] > 120000, o['podstawa_roczna']
    tylko12 = (0.12 * o['podstawa_roczna'] - 3600) / 12
    assert o['pit'] > tylko12 + 300, (o['pit'], tylko12)
    assert 9500 < o['netto'] < 9800, o['netto']


def test_ulga_dla_mlodych_ma_limit_roczny():
    """Ulga zwalnia tylko 85 528 zl przychodu rocznie, nie caly rok przy wysokiej pensji."""
    o = netto_uop(15000, ulga_mlodych=True)
    assert abs(o['objety_ulga'] - ULGA_MLODYCH_LIMIT) < 1e-6
    assert o['pit'] > 0                                   # reszta roku jest opodatkowana
    assert 10700 < o['netto'] < 11100, o['netto']
    # mala pensja miesci sie w limicie w calosci -> PIT zero
    maly = netto_uop(6000, ulga_mlodych=True)
    assert maly['pit'] == 0.0 and maly['objety_ulga'] == 72000


def test_ulga_czesciowy_rok_26_urodziny():
    """Ulga tylko przez czesc roku (26. urodziny w marcu) daje netto miedzy wariantem z ulga i bez."""
    z = netto_uop(15000, ulga_mlodych=True, mies_ulgi=12)['netto']
    bez = netto_uop(15000, ulga_mlodych=False)['netto']
    czesc = netto_uop(15000, ulga_mlodych=True, mies_ulgi=3)['netto']
    assert bez < czesc < z, (bez, czesc, z)


def test_zdrowotna_ryczalt_progi():
    a = zdrowotna_ryczalt(50_000)
    b = zdrowotna_ryczalt(200_000)
    c = zdrowotna_ryczalt(400_000)
    assert a < b < c
    assert abs(a - 0.09 * 0.60 * 10033) < 0.01
    assert abs(c - 0.09 * 1.80 * 10033) < 0.01


def test_netto_b2b_formy_i_kolejnosc():
    """Ryczalt 8,5% musi dac wiecej na reke niz 12%, a liniowy 19% mniej niz ryczalt 12%
    przy braku kosztow (ryczalt placi od przychodu, ale stawka jest nizsza)."""
    r85 = netto_b2b(25000, 'ryczalt8_5')['netto']
    r12 = netto_b2b(25000, 'ryczalt12')['netto']
    lin = netto_b2b(25000, 'liniowy')['netto']
    assert r85 > r12 > lin, (r85, r12, lin)
    o = netto_b2b(25000, 'ryczalt12')
    assert abs(o['netto'] - (o['przychod'] - o['zus'] - o['zdrowotna'] - o['podatek'] - o['koszty'])) < 1e-9
    assert o['uwagi'], 'brak ostrzezenia o oszacowanej skladce zdrowotnej'
    try:
        netto_b2b(25000, 'nieistniejaca')
    except ValueError:
        pass
    else:
        raise AssertionError('brak wyjatku dla nieznanej formy')


def test_widelki_sa_monotoniczne():
    for forma in ('uop', 'b2b'):
        poprzedni = 0
        for poz in POZIOMY:
            n10 = netto_z_poziomu(poz, 'p10', forma)
            n50 = netto_z_poziomu(poz, 'p50', forma)
            n90 = netto_z_poziomu(poz, 'p90', forma)
            assert n10 < n50 < n90, (forma, poz, n10, n50, n90)
            assert n50 > poprzedni, (forma, poz)
            poprzedni = n50


def test_sciezka_netto_i_rozklad():
    awanse = {2027: 'junior', 2029: 'mid', 2033: 'senior', 2039: 'staff'}
    s = sciezka_netto(awanse)
    assert sorted(s) == [2027, 2029, 2033, 2039]
    assert s[2027] < s[2029] < s[2033] < s[2039]
    r = rozklad_sciezek(awanse)
    assert set(r) == {'p10', 'p50', 'p90'}
    for y in s:
        assert r['p10'][y] < r['p50'][y] < r['p90'][y]
    # realny wzrost stawek podnosi pozniejsze lata, a nie pierwszy rok
    w = sciezka_netto(awanse, realny_wzrost=0.02)
    assert w[2027] == s[2027] and w[2039] > s[2039]


def test_zlecenie_student_bez_zus_i_kup_20_procent():
    """Uczen lub student do 26 lat na zleceniu nie placi ZUS wcale; KUP to 20% przychodu po
    skladkach spolecznych, nie kwota ryczaltowa jak na etacie."""
    zwykly = netto_zlecenie(8000)
    stud = netto_zlecenie(8000, student=True)
    assert zwykly['zus'] > 0 and zwykly['zdrowotna'] > 0
    assert stud['zus'] == 0 and stud['zdrowotna'] == 0
    assert stud['netto'] > zwykly['netto']
    assert abs(stud['podstawa_roczna'] - 8000 * 12 * 0.8) < 1e-6      # sam KUP 20%
    bez_chor = netto_zlecenie(8000, chorobowe=False)
    assert bez_chor['zus'] < zwykly['zus'] and 'chorobowego' in bez_chor['uwagi']


def test_zlecenie_z_ulga_dla_mlodych_nie_placi_pit():
    pelna = netto_zlecenie(5000, ulga_mlodych=True)
    assert pelna['pit'] == 0 and pelna['objety_ulga'] == 60000
    duza = netto_zlecenie(12000, ulga_mlodych=True)   # 144 tys. rocznie, ulga do 85 528
    assert duza['objety_ulga'] == ULGA_MLODYCH_LIMIT and duza['pit'] > 0


def test_nierejestrowana_limit_kwartalny_i_brak_skladek():
    """Od 2026 r. limit jest KWARTALNY i wynosi 225% minimalnego wynagrodzenia, a nie 75%
    miesiecznie. Dzialalnosc nierejestrowana nie placi ZUS ani skladki zdrowotnej."""
    lim = limit_nierejestrowana(2027)
    assert abs(lim['kwartal'] - 4950.0 * 2.25) < 1e-9
    assert abs(lim['rok'] - lim['kwartal'] * 4) < 1e-9
    w = netto_nierejestrowana(3000, koszty_mies=500)
    assert w['zus'] == 0 and w['zdrowotna'] == 0
    assert abs(w['netto'] - (3000 - 500 - w['pit'])) < 1e-9
    assert w['miesci_sie_w_limicie'] and w['uwagi'] == ''
    za_duzo = netto_nierejestrowana(4000)
    assert not za_duzo['miesci_sie_w_limicie'] and 'CEIDG' in za_duzo['uwagi']


def test_nierejestrowana_dolicza_sie_do_innych_dochodow():
    """PIT ze skali liczy sie od sumy dochodow, wiec ta sama dzialalnosc kosztuje wiecej
    podatku komus, kto ma juz etat przy progu 120 tys. zl."""
    sama = netto_nierejestrowana(3000)
    przy_progu = netto_nierejestrowana(3000, inny_dochod_rok=130000)
    assert przy_progu['pit'] > sama['pit']
    assert abs(przy_progu['pit'] - 3000 * 0.32) < 1.0      # caly dochod w drugim progu

def test_widelki_dowolnego_zawodu():
    """Widełki nie są przypisane do jednej branży: własne poziomy i kwoty z rynku zawodu osoby."""
    w = {'specjalista': (7000, 8500, 10000), 'kierownik': (10000, 12500, 15000)}
    s = sciezka_netto({2027: 'specjalista', 2030: 'kierownik'}, widelki=w, zrodlo='mediana')
    assert s[2027] == round(netto_uop(8500)['netto']) and s[2030] == round(netto_uop(12500)['netto'])
    o = sciezka_netto({2027: 'specjalista'}, widelki=w)          # ogłoszenia domyślnie -10%
    assert o[2027] == round(netto_uop(8500 * 0.9)['netto'])
    try:
        netto_z_poziomu('mid', zawod='pielegniarka')
    except ValueError as e:
        assert 'WebSearch' in str(e)
    else:
        raise AssertionError('brak błędu dla zawodu bez widełek')


def test_emerytura_zus_ze_skladek():
    """Kapitał = 19,52% podstawy x lata z waloryzacją; emerytura = kapitał / dalsze trwanie życia GUS."""
    r = emerytura_zus({2027: 10000}, rok_urodzenia=1962, wiek_emerytalny=65, waloryzacja=0.0, wzrost_trwania=0.0)
    # 1962 + 65 = 2027 -> brak składek po roku startu; sam kapitał startowy = 0
    assert r['kapital'] == 0 and r['brutto'] == 0 and r['staz'] == 0
    r = emerytura_zus({2027: 10000}, rok_urodzenia=1972, wiek_emerytalny=65, waloryzacja=0.0, wzrost_trwania=0.0,
                      staz_przed=20)
    kap = 0.1952 * 10000 * 12 * 10                       # lata 2027-2036
    assert abs(r['kapital'] - kap) < 1 and abs(r['brutto'] - max(kap / 222.7, EMERYTURA_MIN_2026)) < 0.01
    assert r['staz'] == 30
    # brak stażu 25 lat: bez dopłaty do najniższej
    m = emerytura_zus({2027: 5000}, rok_urodzenia=1972, waloryzacja=0.0, wzrost_trwania=0.0)
    assert m['brutto'] < EMERYTURA_MIN_2026 and m['uwagi']
    # działalność: składka od podstawy minimalnej, nie od przychodu -> niższa emerytura niż etat
    uop = emerytura_zus({2027: 20000}, 1990); b2b = emerytura_zus({2027: 20000}, 1990, formy={2027: 'dzialalnosc'})
    assert b2b['brutto'] < uop['brutto'] * 0.5
    # wcześniejsze odejście: mniej składek, mniejsza emerytura
    wcz = emerytura_zus({2027: 20000}, 1990, do_roku=2040)
    assert wcz['brutto'] < uop['brutto'] and wcz['uwagi']
    assert trwanie_zycia(60, 2026, 0) == 268.9 and trwanie_zycia(65, 2036, 1.0) == 232.7
    assert szacuj_kapital_zus(10, 8000) == round(10 * 12 * 0.1952 * 8000)


def test_v11_etapy_zus_dzialalnosci_i_ryczalt14():
    assert zus_dzialalnosc('ulga_na_start') == 0 and zus_dzialalnosc('preferencyjny') == 469.85
    assert zus_dzialalnosc('duzy') == 2052.15 and zus_dzialalnosc('duzy', chorobowe=False) == 1904.66
    u = netto_b2b(14000, 'ryczalt14', etap_zus='ulga_na_start')['netto']
    p = netto_b2b(14000, 'ryczalt14', etap_zus='preferencyjny')['netto']
    d = netto_b2b(14000, 'ryczalt14', etap_zus='duzy')['netto']
    assert u > p > d
    assert netto_b2b(14000, 'ryczalt12')['netto'] > d          # 14% < 12% na rękę
    s = sciezka_b2b((2031, 7), {2031: 14000}, 'ryczalt14')
    assert list(s) == [(2031, 7), (2032, 1), (2034, 1)]        # start, +6 mies., +30 mies.
    assert s[(2031, 7)] > s[(2032, 1)] > s[(2034, 1)]
    lin = netto_b2b(20000, 'liniowy', koszty_mies=1000)
    assert abs(lin['zdrowotna'] - 0.049 * (20000 - 1000 - 2052.15)) < 0.01


def test_v11_zasilek_macierzynski():
    """2026 kontrolnie: duży ZUS 3 974,85 zł brutto przy podstawie 5 652 zł (ifirma.pl): 0,815 x 5652 x 0,8629."""
    assert abs(0.815 * 5652 * (1 - 0.1371) - 3974.85) < 2
    d = zasilek_macierzynski('dzialalnosc', etap_zus='duzy')
    assert abs(d['brutto'] - 0.815 * 6019.80 * (1 - 0.1371)) < 0.01 and d['netto'] < d['brutto']
    assert zasilek_macierzynski('dzialalnosc', etap_zus='ulga_na_start')['netto'] == 1000
    assert zasilek_macierzynski('dzialalnosc', etap_zus='preferencyjny')['netto'] >= 1000
    assert zasilek_macierzynski('dzialalnosc', chorobowe=False)['netto'] == 1000
    u = zasilek_macierzynski('uop', brutto=10000)
    assert abs(u['brutto'] - 0.815 * 10000 * (1 - 0.1371)) < 0.01


def test_v11_sciezka_awansow_bez_skokow():
    s = sciezka_awansow(2027, 10000, [(3, 12000), (4, 14500)])
    assert s['brutto'] == {2027: 10000, 2030: 12000, 2034: 14500} and s['skoki'] == []
    j = sciezka_awansow(2027, 10000, [(2, 16300)])             # +63% w 2 lata = skok do potwierdzenia
    assert j['skoki'] and j['skoki'][0][0] == 2029
    w = sciezka_awansow(2027, 10000, [(2, 11000)], realny_wzrost=0.01, do_roku=2031)
    assert w['brutto'][2028] == 10100 and w['brutto'][2031] > 11000
    inc, pit = netto_ze_sciezki({2027: 7000, 2029: 9000, 2032: 12000}, 'uop', rok_urodzenia=2004)
    assert pit[2027] == 0.0                     # 84 000 zł < limit ulgi 85 528 zł
    assert pit[2029] == 0.12                    # ponad limit ulgi: krańcowa 12%
    assert pit[2032] == 0.32                    # bez ulgi, podstawa > 120 tys. zł
    assert inc[2027] > round(netto_uop(7000)['netto'])


def test_v11_sciezka_z_rynku_obniza_przechwalki():
    """Relacje z forów: kwoty -20%, terminy x1,4; poziomy poniżej obecnej pensji pomijane."""
    P = [dict(nazwa='junior', lata=0, brutto=9000, zrodlo='forum'),
         dict(nazwa='mid', lata=2, brutto=16000, zrodlo='forum'),
         dict(nazwa='senior', lata=6, brutto=25000, zrodlo='mediana')]
    r = d.sciezka_z_rynku(8000, P)
    assert r['poziom_teraz'] == 'junior'
    assert r['kroki'][0] == (3, 12800)                     # 2 l. x 1,4 = 2,8 -> 3; 16 000 x 0,8
    assert r['kroki'][1] == (4, 25000)                     # mediana bez korekty kwoty; 6 x 1,1 = 6,6 -> 4 l. po mid
    assert d.sciezka_z_rynku(26000, P)['kroki'] == []       # już powyżej wszystkich poziomów
    try:
        d.sciezka_z_rynku(8000, [dict(nazwa='x', lata=1, brutto=1, zrodlo='plotka')]); assert False
    except ValueError:
        pass


def test_v11_rynek_srednia_zrodel_i_poziom_ze_stazu():
    """Kilka źródeł jednego poziomu = średnia po korekcie; przy stażu 0 wysoka pensja nie daje lat doświadczenia."""
    P = [dict(nazwa='junior', lata=0, brutto=8650, zrodlo='deklaracja'),
         dict(nazwa='mid', lata=3, brutto=15000, zrodlo='deklaracja'),
         dict(nazwa='mid', lata=3, brutto=18400, zrodlo='ogloszenia'),
         dict(nazwa='senior', lata=6, brutto=24500, zrodlo='deklaracja'),
         dict(nazwa='senior', lata=6, brutto=28800, zrodlo='ogloszenia')]
    r = d.sciezka_z_rynku(13865, P, staz_lat=0)
    assert r['poziom_teraz'] == 'junior'
    assert r['kroki'][0] == (4, round((12750 + 16560) / 2))          # mid: lata (3,9 + 3,6) / 2 = 3,75
    assert r['kroki'][1][1] == round((20825 + 25920) / 2)
    assert d.sciezka_z_rynku(15000, P)['poziom_teraz'] == 'mid'       # bez stażu poziom z pensji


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
