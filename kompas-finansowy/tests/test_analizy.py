"""Testy modułów analiz (analizy.py, profil.py, wykresy.py) na syntetycznych profilach z przyklady/.
Uruchom: python3 tests/test_analizy.py   albo   python3 tests/run_tests.py
"""
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import analizy as an      # noqa: E402
import profil as pm       # noqa: E402

SZABLON = os.path.join(HERE, '..', 'przyklady', 'profil_szablon.py')
RODZINA = os.path.join(HERE, '..', 'przyklady', 'profil_rodzina.py')
CISZA = lambda f, *a, **k: f(*a, druk=False, **k)


def test_profil_py_i_json_daja_ten_sam_wynik():
    pr = pm.wczytaj(RODZINA)
    d = {'BAZA': {k: (v if not isinstance(v, dict) else {(','.join(map(str, kk)) if isinstance(kk, tuple) else str(kk)): vv
                                                       for kk, vv in v.items()}) for k, v in pr.BAZA.items()}}
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(d, f)
    pj = pm.wczytaj(f.name)
    a, b = an.licz(pr), an.licz(pj)
    assert a.ev == b.ev and a.rows[-1] == b.rows[-1]


def test_profil_bez_sciezki_to_profil_przykladowy():
    pr = pm.wczytaj(None)
    assert pr.BAZA == {} and 'realistyczny' in pr.SCENARIUSZE


def test_prognoza_ma_piec_horyzontow_wzgledem_startu():
    pr = pm.wczytaj(SZABLON)
    out = CISZA(an.prognoza, pr)
    assert all(list(v) == [1, 2, 3, 5, 10] for v in out.values())
    assert [r for _, r in an.lata_prognozy(pr)] == [2027, 2028, 2029, 2031, 2036]


def test_tornado_i_zycie_licza_kazdy_wariant():
    pr = pm.wczytaj(SZABLON)
    assert len(CISZA(an.tornado, pr)) == len(pr.WARIANTY)
    assert set(CISZA(an.zycie, pr)) == set(pr.ZYCIE)


def test_kariera_ev_miedzy_galeziami_i_fallback_zerowy():
    pr = pm.wczytaj(SZABLON)
    r = CISZA(an.kariera, pr)
    for k, d in r.items():
        lo, hi = sorted((d['sukces'][10], d['porazka'][10]))
        assert lo - 1 <= d['ev'][10] <= hi + 1, k
    fb = r[pr.FALLBACK]
    assert abs(fb['ev'][10] - fb['sukces'][10]) < 1   # ścieżka zapasowa bez kosztu nauki


def test_kariera_mc_dodaje_ruine():
    pr = pm.wczytaj(SZABLON)
    r = CISZA(an.kariera, pr, n=10)
    assert all('ev_skor' in d and 0 <= d['mc']['ruin_share'] <= 1 for d in r.values())


def test_b2b_rownowaga_daje_to_samo_netto():
    from dochody import netto_b2b
    o = CISZA(an.b2b_vs_uop, 20000, 'ryczalt12')
    n = netto_b2b(o['przychod_rownowagi'] * 11 / 12, 'ryczalt12', koszty_mies=250)['netto']
    assert abs(n - o['netto_uop']) < 1 and o['przychod_z_swiadczeniami'] > o['przychod_rownowagi']


def test_nadplata_vs_inwestowanie_rosnie_z_zwrotem():
    pr = pm.wczytaj(SZABLON)
    t = CISZA(an.nadplata_vs_inwestowanie, pr)['tabela']
    roznice = [d for *_, d in t]
    assert roznice[-1] > roznice[0]


def test_certyfikat_wieksza_podwyzka_szybszy_zwrot():
    pr = pm.wczytaj(SZABLON)
    o = CISZA(an.certyfikat, pr, 1700, 12000, podwyzki=(500, 2000))
    assert o[1]['zwrot_mies'] < o[0]['zwrot_mies'] and o[1]['netto'] > o[0]['netto']


def test_ryzyko_zla_dekada_po_odejsciu_najgorsza_dlugoterminowo():
    pr = pm.wczytaj(SZABLON)
    r = CISZA(an.ryzyko, pr, n=10)
    sek = {o['opis'].split(' (')[0]: o for o in r['sekwencja']}
    assert sek['tuż po odejściu']['m1'] < sek['na starcie']['m1']


def test_kontrola_wykrywa_nieaktualna_notatke():
    pr = pm.wczytaj(SZABLON)
    liczby = an.liczby_kluczowe(pr)
    k, v = next((k, v) for k, v in liczby.items() if v >= 100000)
    with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False, encoding='utf-8') as f:
        f.write(f"Majątek: {an._sp(v)} zł. Inna liczba: {an._sp(v + 54321)} zł.")
    wynik = CISZA(an.kontrola, pr, f.name, liczby={k: v, 'stara': v + 12345})
    assert wynik[k] and not wynik['stara']
    assert an.jest('1,32 mln', 1_320_400) and not an.jest('1,3 mln', 1_320_400)


def test_wykresy_tworza_pliki():
    import wykresy
    with tempfile.TemporaryDirectory() as d:
        pliki = wykresy.wszystkie(pm.wczytaj(SZABLON), d, 'T_')
        assert len(pliki) == 6 and all(os.path.getsize(p) > 10000 for p in pliki)


def test_dom_rozklada_oblany_test_i_znajduje_pakiet():
    """Analiza domu: gdy dom nie przechodzi, każdy test ma brak w złotówkach, pakiet kupuje dom,
    a każdy element pakietu ma rolę (warunek / przyspiesza / zbędny). Gdy dom przechodzi - bez pakietu."""
    pr = pm.wczytaj(RODZINA)
    ok = CISZA(an.dom, pr, n=0)
    assert ok['baza']['dom'] is not None and 'pakiet' not in ok and ok['testy'] == []
    # v9.3: scenariusz z drogim domem i krótkim limitem przesunięć - test mechanizmu, niezależny od
    # domyślnych kosztów stylu życia (te zmieniają się z danymi o kosztach)
    pr.SCENARIUSZE['drogi_dom'] = dict(pr.SCENARIUSZE['ostrożny'], house_price=1_300_000, house_max_postpone=2)
    zly = CISZA(an.dom, pr, 'drogi_dom', n=0)
    assert zly['baza']['dom'] is None and len(zly['testy']) >= 2
    assert all(t['brak'] > 0 for t in zly['testy'])
    assert [t['rok'] for t in zly['testy']] == sorted({t['rok'] for t in zly['testy']})
    pak = zly['pakiet']
    assert pak['stan']['dom'] is not None and 1 <= len(pak['elementy']) <= 5
    # pakiet naprawdę kupuje dom: niezależne przeliczenie silnikiem
    grupy = an.dzwignie_domu(pr, pr.SCENARIUSZE['drogi_dom'])
    kw = dict(pr.SCENARIUSZE['drogi_dom'])
    for g in grupy.values():
        for nazwa, x in g.items():
            if nazwa in pak['elementy']: kw.update(x)
    assert 'dom' in an.licz(pr, kw).ev
    assert CISZA(an.dom, pm.wczytaj(SZABLON), n=0) == {}      # profil bez domu: pusty wynik, bez błędu


def test_pytania_wykrywa_niepotwierdzone_koszty_stylu_zycia():
    """v9.3: koszty stylu życia z wartości domyślnych albo bez etykiety [dane] trafiają do wywiadu;
    singiel nie dostaje pytań o dzieci, pomoc domową ani dom."""
    q = CISZA(an.pytania, pm.wczytaj(RODZINA))
    st = {x['param']: x['status'] for x in q['lista']}
    assert st['kid_cost'].startswith('DOMYŚLNA') and st['trav'].startswith('DOMYŚLNA')
    assert len(q['do_pytania']) == len(q['lista'])           # syntetyczny profil nic nie potwierdza
    s = CISZA(an.pytania, pm.wczytaj(SZABLON))
    klucze = {x['param'] for x in s['lista']}
    assert not klucze & {'kid_cost', 'kid_fund', 'outsourcing', 'wedding', 'house_upkeep'}
    pr = pm.wczytaj(SZABLON); pr.ZRODLA['life'] = '[dane: wyciąg z konta]'
    assert {x['param']: x['status'] for x in CISZA(an.pytania, pr)['lista']}['life'] == 'potwierdzona'


def test_skoki_dochodu():
    """Wzrost netto > 15% rocznie jest flagowany (np. senior po 2 latach); zmiany w trakcie roku
    (pierwsza pensja, koniec wsparcia rodziców) i łagodna ścieżka - nie."""
    assert an.skoki_dochodu({(2027, 1): 6000, (2027, 2): 12000, (2028, 7): 11000, 2029: 12000}) == []
    sk = an.skoki_dochodu({2027: 10000, 2028: 10500, 2029: 14000, 2033: 15000})
    assert [r for r, _ in sk] == [2029] and abs(sk[0][1] - 1 / 3) < 1e-9
    assert an.skoki_dochodu({2027: 10000, 2031: 16000}) == []     # +60% w 4 lata = ok. 12,5% rocznie


def test_domyslny_koszt_dziecka_blisko_sredniej_krajowej():
    from fire_pl_engine import DEFAULTS
    k = DEFAULTS['kid_cost']
    assert 1500 <= sum(k[:3]) / 3 <= 1900, k                      # średnia 2026: ok. 1 716 zł/mies.


def test_v10_majatek_oddziela_oszczednosci_od_nieruchomosci():
    pr = pm.wczytaj(RODZINA)
    mj = CISZA(an.majatek, pr)
    m = an.licz(pr)
    for x in mj:
        r = next(r for r in m.rows if r['age'] == x['wiek'])
        assert abs(x['oszczednosci'] - (r['R'] + r['F'] + r['inv'] - r['cd'])) < 1e-6
        assert x['nieruchomosc'] == r['prop'] and x['razem'] == r['net_total']
    assert any(x['nieruchomosc'] > 0 for x in mj)


def test_v10_nadmiar_i_progi():
    pr = pm.wczytaj(RODZINA)
    nd = CISZA(an.nadmiar, pr)
    assert nd['lata'] > 0 and isinstance(nd['ostrzezenie'], bool)
    pp = CISZA(an.progi, pr, n=12, progi_=(0.9, 0.5), wartosci=(0.0, 0.03))
    assert [x['prog'] for x in pp] == [0.9, 0.5]
    ok = [x for x in pp if x['rd'] is not None]
    assert ok and all(x['mc']['survival'] >= x['prog'] for x in ok)
    # niższy próg nie może dać późniejszego odejścia
    if len(ok) == 2: assert ok[1]['wiek'] <= ok[0]['wiek']


def test_v10_raport_zawiera_liczby_kluczowe_i_przechodzi_kontrole():
    pr = pm.wczytaj(SZABLON)
    with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False, encoding='utf-8') as f:
        plik = f.name
    txt = an.raport(pr, n=0, plik=plik, druk=False)
    assert '### Najważniejsze liczby' in txt and '### Majątek w wieku' in txt and 'silnik 11.' in txt and '### Słowniczek' in txt and '### Koszty w fazach' in txt
    wynik = CISZA(an.kontrola, pr, plik)
    assert all(wynik.values()), wynik


def test_v10_profil_wymaga_nowszego_silnika():
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, encoding='utf-8') as f:
        f.write("BAZA = {}\nWYMAGA_SILNIKA = '99.0'\n")
    try:
        pm.wczytaj(f.name)
    except SystemExit as e:
        assert '99.0' in str(e) and 'FIRE_SKILL_SCRIPTS' in str(e)
    else:
        raise AssertionError('brak błędu wersji')
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, encoding='utf-8') as f:
        f.write("BAZA = {}\nWYMAGA_SILNIKA = '10.0'\nPROG = 0.8\nMC = dict(dochod_sd=0.1)\n")
    pr = pm.wczytaj(f.name)
    assert pr.PROG == 0.8 and pr.MC == {'dochod_sd': 0.1}


def test_v10_pytania_pytaja_o_emeryture_i_opcje():
    pr = pm.wczytaj(RODZINA)
    q = CISZA(an.pytania, pr)
    assert 'emerytura_zus' in q['emerytura']
    assert 'prog_przezycia' in q['opcje'] and 'smierc_partnera' in q['opcje'] and 'kariera_w_mc' in q['opcje']
    assert any(x['param'] == 'kid_until' for x in q['lista'])


def test_v11_blokada_niepotwierdzonych_skokow():
    """A2: skok dochodu > 15% rocznie bez potwierdzenia blokuje liczenie (CLI), potwierdzony - nie."""
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, encoding='utf-8') as f:
        f.write("BAZA = dict(partner=False, births=(), incK={2027: 8000, 2029: 13000})\n")
    pr = pm.wczytaj(f.name)
    assert an.skoki_profilu(pr) and an.skoki_profilu(pr)[0]['rok'] == 2029
    try:
        an.blokada_skokow(pr)
    except SystemExit as e:
        assert 'POTWIERDZONE_SKOKI' in str(e)
    else:
        raise AssertionError('brak blokady')
    pr.POTWIERDZONE_SKOKI = {2029: 'awans potwierdzony umową'}
    an.blokada_skokow(pr)
    pr.SKOKI = []                                   # profil z wywiadu bez skoków: liczy się z brutto
    pr.POTWIERDZONE_SKOKI = {}
    an.blokada_skokow(pr)


def test_v11_koszty_w_fazach_i_zakupy_w_dzwigniach():
    pr = pm.wczytaj(RODZINA)
    kf = an.koszty_fazy(pr)
    fazy = [x['faza'] for x in kf]
    assert fazy[0] == 'start' and 'małe dzieci' in fazy and 'wiek 85+' in fazy
    for x in kf:
        assert abs(sum(x.get(k, 0) for k in ('mieszkanie', 'dzieci', 'auta', 'podroze', 'zycie_i_zdrowie',
                                              'jednorazowe')) - x['razem']) < 1
    tr = CISZA(an.tornado, pr)
    assert all('zakupy' in x for x in tr)
    bez = next(x for x in tr if x['nazwa'] == 'bez_domu')
    assert 'bez domu' in bez['zakupy']


def test_v11_siatka_zdrowia_dziala_przy_kosztach_zaleznych_od_wieku():
    """Regresja v10.1: health_creep_ages nadpisywało wariant health_creep w siatce zwrot x zdrowie."""
    pr = pm.wczytaj(RODZINA)
    ry = CISZA(an.ryzyko, pr, n=5)
    wiersz = ry['siatka'][0.04]
    assert wiersz[0] is None or wiersz[2] is None or wiersz[0] <= wiersz[1] <= wiersz[2]
    assert len(set(wiersz)) > 1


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
