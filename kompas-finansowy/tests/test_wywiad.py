"""Testy interaktywnego wywiadu (wywiad.py, v11): tryby, karty z suwakami, formularz, założenia, profil.
Uruchom: python3 tests/test_wywiad.py   albo   python3 tests/run_tests.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import wywiad as w          # noqa: E402
import profil as pm         # noqa: E402
import analizy as an        # noqa: E402

SCEN01 = json.load(open(os.path.join(HERE, 'scenariusz01_odpowiedzi.json'), encoding='utf-8'))


def _profil(odp):
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
        plik = f.name
    w.profil(odp, plik)
    return pm.wczytaj(plik)


def _ids(odp):
    return [i for k in w.karty(odp) for i in k['ids']]


def test_karty_spelniaja_limity_narzedzia_pytan():
    """Najwyżej 4 pytania na kartę, 2-4 opcje w wyborze, nagłówek do 12 znaków, suwak min <= start <= max."""
    for odp in ({}, {'tryb': 'dokladny'}, SCEN01, {'tryb': 'dokladny', 'gospodarstwo': 'rodzina', 'k_etap': 'nauka',
                                                     'cele': ['mieszkanie'], 'plan_zakupu': 'mieszkanie_dom'}):
        for k in w.karty(odp):
            assert 1 <= len(k['questions']) <= 4
            for q in k['questions']:
                assert len(q['header']) <= 12, q['header']
                if q.get('kind') == 'number':
                    assert q['min'] <= q['defaultValue'] <= q['max'] and q['step'] > 0, q
                elif q.get('kind') != 'text':
                    assert 2 <= len(q['options']) <= 4, q


def test_tryb_pierwszy_a_dokladny_dodaje_pytania():
    assert w.karty({})[0]['ids'] == ['tryb']
    baza = {'tryb': 'ogolny', 'gospodarstwo': 'para', 'k_etap': 'nauka', 'k_forma': 'uop', 'g_etap': 'praca',
            'g_forma': 'uop', 'k_awanse': 'znam', 'g_awanse': 'znam'}
    og = set(_ids(baza)); dk = set(_ids({**baza, 'tryb': 'dokladny'}))
    assert {'k_staz', 'k_awans2_lata', 'g_zmiana', 'podroze_emerytura'} <= dk - og
    assert 'k_wsparcie' in og and 'k_start_pracy' in og          # nauka: kiedy start i z czego żyje


def test_partner_od_poczatku_i_pytania_warunkowe():
    assert 'g_etap' not in _ids({'tryb': 'ogolny'})
    ids = _ids({'tryb': 'ogolny', 'gospodarstwo': 'rodzina'})
    assert {'g_rok_urodzenia', 'g_etap', 'g_zawod', 'g_forma', 'g_brutto', 'wspolne_od', 'slub'} <= set(ids)
    assert 'plan_zakupu' not in _ids({}) and 'plan_zakupu' in _ids({'cele': ['mieszkanie']})
    assert 'najem_koszt' in _ids({'mieszkanie_teraz': 'akademik', 'potem': 'najem'})
    assert 'teraz_do' not in _ids({'mieszkanie_teraz': 'wlasne'})


def test_brak_gotowych_awansow_procentowych():
    """v11: nie ma opcji „+8% / +15% co 3 lata” - awans to termin i kwota potwierdzone przez osobę."""
    teksty = json.dumps([q for q in w.PYTANIA], ensure_ascii=False)
    assert '+8%' not in teksty and '+15%' not in teksty
    k = [c for c in w.karty({'k_awanse': 'znam', 'k_brutto': 10000}) if 'k_awans1_brutto' in c['ids']][0]
    q = k['questions'][k['ids'].index('k_awans1_brutto')]
    assert q['defaultValue'] == 12000                            # start: obecna pensja x 1,2 (do zmiany)


def test_odczyt_odpowiedzi_z_etykiet():
    k = [c for c in w.karty({'tryb': 'ogolny'}) if c['tytul'] == 'O Tobie'][0]
    qs = {i: q['question'] for i, q in zip(k['ids'], k['questions'])}
    o = w.odczytaj(k, {qs['rok_urodzenia']: '1990', qs['plec']: 'Kobieta',
                       qs['cele']: ['Kiedy mogę przestać pracować', 'Ile dostanę z ZUS']})
    assert o == {'rok_urodzenia': 1990, 'plec': 'K', 'cele': ['koniec_pracy', 'emerytura']}, o


def test_formularz_ma_wszystkie_pola_i_wysylke():
    t = w.formularz()
    assert all(f'data-id="{q["id"]}"' in t for q in w.PYTANIA)
    assert 'type="range"' in t and 'type="checkbox"' in t and 'type="radio"' in t and 'sendPrompt' in t
    assert '&quot;tryb&quot;: [&quot;dokladny&quot;]' in t     # pytania trybu dokładnego chowane na bieżąco


def test_zalozenia_przed_liczeniem():
    z = w.zalozenia({'tryb': 'ogolny'})
    teksty = ' '.join(x['tekst'] for x in z)
    assert 'Wkład' not in teksty                                  # bez zakupu - bez założeń o wkładzie
    assert any(x['zrodlo'].startswith('wartość odniesienia') for x in z)
    assert 'inflacja' in teksty.lower()
    zs = w.zalozenia(SCEN01)
    assert any('pokoje przy 3 dzieciach' in x['tekst'] for x in zs)
    assert any('Urlop macierzyński' in x['tekst'] for x in zs)
    for k in w.karty_zalozen(SCEN01):
        q = k['questions'][0]
        assert q['multiSelect'] and 2 <= len(q['options']) <= 4


def test_profil_scenariusza_01():
    """Scenariusz testowy 01 (14.12.2026): studentka stomatologii (2004, staż, potem działalność na ryczałcie 14%)
    i junior SRE (2005). Sprawdza oś czasu, etapy ZUS, zasiłek z etapu ZUS, cenę w cenach dzisiejszych,
    podróże w fazach, niepewność obu osób w MC i klucze ZRODLA = parametry silnika."""
    pr = _profil(SCEN01); b = pr.BAZA
    assert b['incK'][(2027, 1)] == 2200 and (2031, 7) in b['incK']             # nauka, potem staż od 07.2031
    assert b['taxK'][(2032, 7)] == 'ryczalt14'
    b2b = [v for k, v in sorted(b['incK'].items(), key=lambda kv: kv[0] if isinstance(kv[0], tuple) else (kv[0], 1))
           if (k[0] if isinstance(k, tuple) else k) in (2032, 2033, 2035)]
    assert b2b[0] > b2b[1] > b2b[2]                                            # ulga na start > preferencyjny > duży
    assert b['rodzi'] == 'K' and 3000 < b['maternity'][0] < 5000                # duży ZUS w 2035 r.
    assert b['flat_price_year'] == 2027 and b['flat_price'] == 60 * 15500 + 50000
    assert b['trav']['couple'] == 30000 and b['trav']['small'] == 20000 and b['trav']['go'] == 25000
    assert 'awans_opoznienie_G' in pr.MC and 'dochod_sd' in pr.MC
    assert 'trav' in pr.ZRODLA and 'podroze' not in pr.ZRODLA                   # F26: klucze parametrów
    assert set(pr.OPISY_SCENARIUSZY) == set(pr.SCENARIUSZE)
    m = an.licz(pr)
    assert 'mieszkanie_porzucone' in m.ev or 'mieszkanie_przesuniete' in m.ev  # 30 tys. zł podróży: brak wkładu
    assert m.ruin_at is None                                                     # zamiast długu na wkład


def test_profil_ogolny_i_singiel_liczy_sie():
    for odp in ({}, {'tryb': 'ogolny', 'gospodarstwo': 'singiel', 'k_forma': 'dzialalnosc', 'k_podatek': 'ryczalt12',
                     'k_brutto': 20000, 'auta': 'brak'},
                {'tryb': 'ogolny', 'gospodarstwo': 'para', 'g_etap': 'nauka', 'g_start_pracy': 2030,
                 'cele': ['mieszkanie'], 'plan_zakupu': 'dom', 'rok_zakupu': 2035}):
        pr = _profil(odp)
        m = an.licz(pr)
        assert m.rows and pr.BAZA['pensK'] > 0
        assert all(k in pr.ZRODLA for k in ('incK', 'pensK', 'life', 'trav'))


def test_polisa_po_smierci_partnera_nie_pogarsza_planu():
    """Regresja v10.1: test zdolności domu liczył dochód zmarłego partnera."""
    pr = _profil({**SCEN01, 'opcje': ['smierc_partnera'], 'podroze': 8000, 'podroze_dzieci': 8000,
                  'podroze_emerytura': 10000})
    bez = an.licz(pr, pr.ZYCIE['smierc_partnera_po_20_latach'])
    z = an.licz(pr, pr.ZYCIE['smierc_partnera_po_20_latach_polisa_500_tys'])
    assert z.hole <= bez.hole and (z.ruin_at is None or (bez.ruin_at and z.ruin_at >= bez.ruin_at))


RYNEK = {'zrodla': 'test', 'poziomy': [dict(nazwa='junior', lata=0, brutto=7000, zrodlo='forum'),
                                       dict(nazwa='mid', lata=3, brutto=14000, zrodlo='forum'),
                                       dict(nazwa='senior', lata=7, brutto=20000, zrodlo='ogloszenia')]}


def test_awanse_domyslnie_z_rynku_bez_potwierdzania():
    """Domyślnie awanse z danych rynku (po korekcie), bez blokady skoków; bez danych - ostrzeżenie i ścieżka bez awansów."""
    odp = {'tryb': 'ogolny', 'k_brutto': 7000, 'k_zawod': 'programista', 'k_rynek': RYNEK}
    b = w._buduj(odp)
    assert b['SKOKI'] == []
    br = b['BRUTTO']['K']
    assert 18000 in br.values() and 11200 in br.values()   # senior 20 000 x 0,9; mid 14 000 x 0,8
    assert any('ścieżka z rynku' in z['tekst'] for z in b['ZALOZENIA'])
    assert 'rynek zawodu' in b['ZRODLA']['incK']
    b0 = w._buduj({'tryb': 'ogolny', 'k_brutto': 7000})
    assert any('Brak danych rynku' in z['tekst'] for z in b0['ZALOZENIA'])
    assert max(b0['BRUTTO']['K'].values()) < 7000 * 1.6     # tylko +1% realnie rocznie
    # własne deklaracje ze skokiem nadal do potwierdzenia
    bw = w._buduj({'tryb': 'ogolny', 'k_brutto': 7000, 'k_awanse': 'wlasne', 'k_awans1_lata': 1, 'k_awans1_brutto': 15000})
    assert bw['SKOKI']
    assert w._buduj({'tryb': 'ogolny', 'k_awanse': 'nie_wiem'})['BRUTTO']    # stare odpowiedzi działają


def test_mieszkanie_z_tego_co_osoba_wie():
    """Cena: metraż x cena m², pokoje x cena m² (metraż typowy) albo cena całkowita (metraż szacowany)."""
    base = {'tryb': 'ogolny', 'cele': ['koniec_pracy', 'mieszkanie'], 'plan_zakupu': 'mieszkanie', 'rok_zakupu': 2030}
    b1 = w._buduj({**base, 'cena_sposob': 'm2', 'metraz': 50, 'cena_m2': 12000})
    assert b1['BAZA']['flat_price'] == 600000
    b2 = w._buduj({**base, 'cena_sposob': 'pokoje', 'pokoje': 3, 'cena_m2': 12000})
    assert b2['BAZA']['flat_price'] == 60 * 12000
    b3 = w._buduj({**base, 'cena_sposob': 'kwota', 'cena_calkowita': 770000})
    assert b3['BAZA']['flat_price'] == 770000 and b3['BAZA']['flat_fees'] == 10 * 70 + 450
    assert any('oszacowane z ceny' in z['tekst'] for z in b3['ZALOZENIA'])
    ids = _ids({**base, 'cena_sposob': 'kwota'})
    assert 'cena_calkowita' in ids and 'metraz' not in ids and 'pokoje' not in ids and 'cena_m2' not in ids
    assert 'metraz' not in _ids({**base, 'cena_sposob': 'pokoje'})


def test_podzial_urlopu_miedzy_rodzicow():
    """„Partner(ka), część ja”: partnerka 10 mies., potem 2 mies. osoba główna ze swoim zasiłkiem; wariant bez podziału."""
    odp = {**SCEN01, 'kto_rodzi': 'GK', 'urlop_drugi_mies': 2}
    b = w._buduj(odp)
    assert b['BAZA']['rodzi'] == 'G' and b['BAZA']['urlop_drugi'][0] == 2 and min(b['BAZA']['urlop_drugi'][1]) > 0
    assert 'urlop_bez_podzialu' in b['WARIANTY']
    from fire_pl_engine import P, M
    kw = {k: v for k, v in b['BAZA'].items()}
    m = M(P(**kw)); m.run(log=True)
    b0 = m.B[0]
    assert m.kac(b0 + 11) == b['BAZA']['urlop_drugi'][1][0]       # ostatni miesiąc urlopu: osoba główna
    assert m.kac(b0 + 3) != b['BAZA']['urlop_drugi'][1][0]


def test_zasilek_na_kazdy_porod_i_wyzsza_podstawa():
    """Zasiłek liczony osobno dla każdego porodu (etap ZUS się zmienia); wyższa podstawa = wyższy zasiłek i dopłata składek."""
    odp = {**SCEN01, 'kto_rodzi': 'G', 'g_forma': 'dzialalnosc', 'g_podatek': 'ryczalt14', 'g_etap': 'nauka',
           'g_start_pracy': 2032, 'dzieci': '2033, 2038'}
    b = w._buduj(odp)
    assert len(b['BAZA']['maternity']) == 2 and b['BAZA']['maternity'][0] < b['BAZA']['maternity'][1]
    b2 = w._buduj({**odp, 'podstawa_zus_urlop': 12000})
    assert all(x > y for x, y in zip(b2['BAZA']['maternity'], b['BAZA']['maternity']))
    assert any(isinstance(f[0], tuple) and len(f) == 3 and f[2] > 0 for f in b2['BAZA']['extra_flows'])


def test_para_przed_wspolnymi_finansami_najem_i_auto():
    """Regresja 12.2026: koszt singla zmienia się z mieszkaniem (akademik -> najem), a jego auto kosztuje przed J."""
    odp = {'tryb': 'ogolny', 'gospodarstwo': 'para', 'mieszkanie_teraz': 'akademik', 'koszt_teraz': 650,
           'teraz_do': 2028, 'potem': 'najem', 'najem_koszt': 3000, 'wspolne_od': 2033, 'wydatki_teraz': 3000,
           'auta': 'jedno'}
    b = w._buduj(odp)['BAZA']
    assert b['single_cost'][(2028, 7)] == 6000 and b['single_cost'][(2027, 1)] == 3650
    from fire_pl_engine import P, M
    m = M(P(**b)); m.run(log=True)
    assert m.CARS[m.mi(2029, 1)] > 0 and m.CARS[m.mi(2027, 3)] == 0


if __name__ == '__main__':
    fails = 0
    for name, f in sorted(globals().items()):
        if name.startswith('test_') and callable(f):
            try: f(); print('OK  ', name)
            except Exception as e: fails += 1; print('FAIL', name, '->', repr(e))
    print('wynik:', 'wszystkie OK' if not fails else f'{fails} błędów'); sys.exit(1 if fails else 0)
