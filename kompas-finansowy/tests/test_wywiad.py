"""Testy interaktywnego wywiadu (wywiad.py): karty z suwakami, formularz, profil z odpowiedzi.
Uruchom: python3 tests/test_wywiad.py   albo   python3 tests/run_tests.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import wywiad as w          # noqa: E402
import profil as pm         # noqa: E402
import analizy as an        # noqa: E402

RODZINA = {'rok_urodzenia': 1992, 'plec': 'K', 'gospodarstwo': 'rodzina', 'cele': ['koniec_pracy', 'mieszkanie'],
           'brutto': 8500, 'forma': 'uop', 'gotowka': 60000, 'mieszkanie': 'najem', 'koszt_mieszkania': 2800,
           'plan_zakupu': 'mieszkanie_dom', 'rok_zakupu': 2029, 'cena': 600000, 'cena_domu': 1100000, 'rok_domu': 2040,
           'rok_partnera': 1990, 'netto_partnera': 7000, 'dzieci': '2022, 2030', 'koszt_dziecka': 'srednia',
           'staz': 9, 'opcje': ['utrata_pracy', 'awanse_niepewne', 'smierc_partnera']}


def test_karty_spelniaja_limity_narzedzia_pytan():
    """Najwyżej 4 pytania na kartę, 2-4 opcje w wyborze, nagłówek do 12 znaków, suwak z min < domyślna < max."""
    for odp in ({}, RODZINA, {'gospodarstwo': 'para', 'cele': ['mieszkanie'], 'plan_zakupu': 'dom'}):
        for k in w.karty(odp):
            assert 1 <= len(k['questions']) <= 4
            for q in k['questions']:
                assert len(q['header']) <= 12
                if q.get('kind') == 'number':
                    assert q['min'] <= q['defaultValue'] <= q['max'] and q['step'] > 0
                elif q.get('kind') != 'text':
                    assert 2 <= len(q['options']) <= 4


def test_pytania_warunkowe_czekaja_na_odpowiedz():
    ids = lambda odp: [i for k in w.karty(odp) for i in k['ids']]
    assert 'plan_zakupu' not in ids({}) and 'rok_partnera' not in ids({})
    assert 'plan_zakupu' in ids({'cele': ['mieszkanie']}) and 'rok_partnera' in ids({'gospodarstwo': 'para'})
    assert 'cena' not in ids({'cele': ['mieszkanie'], 'plan_zakupu': 'nie'})
    assert 'cena_domu' in ids({'cele': ['mieszkanie'], 'plan_zakupu': 'mieszkanie_dom'})
    assert 'rok_urodzenia' not in ids({'rok_urodzenia': 1990})


def test_odczyt_odpowiedzi_z_etykiet():
    k = w.karty({})[0]
    q = {x['question']: x for x in k['questions']}
    odp = {k['questions'][0]['question']: '1990', k['questions'][1]['question']: 'Kobieta',
           k['questions'][3]['question']: ['Kiedy mogę przestać pracować', 'Ile dostanę z ZUS']}
    o = w.odczytaj(k, odp)
    assert o == {'rok_urodzenia': 1990, 'plec': 'K', 'cele': ['koniec_pracy', 'emerytura']}, o


def test_formularz_ma_wszystkie_pola_i_wysylke():
    t = w.formularz()
    assert all(f'data-id="{q["id"]}"' in t for q in w.PYTANIA)
    assert 'type="range"' in t and 'type="checkbox"' in t and 'type="radio"' in t and 'sendPrompt' in t


def test_profil_z_odpowiedzi_liczy_sie_i_ma_etykiety():
    for odp in ({}, RODZINA, {'gospodarstwo': 'singiel', 'forma': 'ryczalt12', 'brutto': 20000, 'auta': 'brak'}):
        with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
            plik = f.name
        w.profil(odp, plik)
        pr = pm.wczytaj(plik)
        m = an.licz(pr)
        assert m.rows and pr.BAZA['pensK'] > 0
        zr = pr.ZRODLA
        for k in odp:
            if k in zr: assert '[dane' in zr[k] or '[szacunek' in zr[k], (k, zr[k])
        assert '[założenie' in zr['insurance']
    pr = pm.wczytaj(plik)
    assert pr.BAZA['taxK'] == {2027: 'ryczalt12'} and pr.BAZA['car_run'] == 0
    w.profil(RODZINA, plik); pr = pm.wczytaj(plik)
    assert pr.BAZA['births'] == ((2022, 7), (2030, 7)) and pr.BAZA['buy_flat'] and pr.BAZA['buy_house']
    assert pr.MC.get('awans_opoznienie') and any('polisa' in k for k in pr.ZYCIE)


def test_polisa_po_smierci_partnera_nie_pogarsza_planu():
    """Regresja v10.0: test zdolności domu liczył średni dochód z 12 mies. razem z pensją zmarłego partnera,
    więc wypłata z polisy finansowała dom, którego nie dało się spłacić - wynik z polisą był gorszy niż bez."""
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
        plik = f.name
    w.profil(RODZINA, plik); pr = pm.wczytaj(plik)
    bez = an.licz(pr, pr.ZYCIE['smierc_partnera_po_20_latach'])
    z = an.licz(pr, pr.ZYCIE['smierc_partnera_po_20_latach_polisa_500_tys'])
    assert z.ruin_at is None and z.hole <= bez.hole


if __name__ == '__main__':
    fails = 0
    for name, f in sorted(globals().items()):
        if name.startswith('test_') and callable(f):
            try: f(); print('OK  ', name)
            except Exception as e: fails += 1; print('FAIL', name, '->', repr(e))
    print('wynik:', 'wszystkie OK' if not fails else f'{fails} błędów'); sys.exit(1 if fails else 0)
