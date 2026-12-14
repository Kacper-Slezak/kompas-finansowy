"""Szablon profilu osoby - SYNTETYCZNY przykład (singiel, najem, potem mieszkanie, bez domu).

Skopiuj ten plik POZA folder skilla (np. ~/fire/profil_<imie>.py) i wpisz dane osoby.
Każda liczba ma etykietę źródła w słowniku ZRODLA:
  [dane: skąd]            - liczba podana przez osobę albo wprost z jej notatki / wyciągu
  [szacunek: uzasadnienie] - wyliczona z danych (np. dochody.py), uzasadnienie obok
  [źródło: URL, data]     - przepisy, widełki rynkowe, ceny - tylko ze źródła sprawdzonego WebSearch
  [założenie]             - brak danych; do potwierdzenia, trafia do notatki jako „do sprawdzenia”

Szablon nie zakłada żadnego zawodu: ścieżkę dochodu bierze się z oferty, umowy albo widełek zawodu
osoby sprawdzonych WebSearch (dochody.sciezka_netto(..., widelki={...})).

Uruchom: python3 <skill>/scripts/analizy.py wszystko --profil profil_<imie>.py
"""
import glob
import os
import re
import sys


def _skrypty():
    """Folder scripts/ skilla: FIRE_SKILL_SCRIPTS, folder obok szablonu albo NAJNOWSZA wersja spośród
    zainstalowanych kopii (stara kopia skilla potrafi liczyć bez nowych parametrów)."""
    if os.environ.get('FIRE_SKILL_SCRIPTS'):
        return os.environ['FIRE_SKILL_SCRIPTS']
    kand = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts')]
    for nazwa in ('kompas-finansowy', 'fire-planer-polska'):        # druga to dawna nazwa skilla
        kand += glob.glob(os.path.expanduser(f'~/.claude/skills/**/{nazwa}/scripts'), recursive=True)
    kand = [k for k in kand if os.path.isfile(os.path.join(k, 'fire_pl_engine.py'))]

    def wersja(k):
        m = re.search(r"__version__ = '([\d.]+)'", open(os.path.join(k, 'fire_pl_engine.py'), encoding='utf-8').read())
        return tuple(int(x) for x in m.group(1).split('.')) if m else (0,)
    if not kand:
        raise SystemExit('Nie znaleziono skilla kompas-finansowy - ustaw FIRE_SKILL_SCRIPTS')
    return max(kand, key=wersja)


sys.path.insert(0, _skrypty())
from dochody import netto_uop, netto_b2b, sciezka_netto, emerytura_zus   # noqa: E402

WYMAGA_SILNIKA = '11.0'          # profil korzysta z parametrów v11 - starszy silnik zgłosi błąd
PROG = 0.88                      # próg przeżycia Monte Carlo: DECYZJA OSOBY (analizy.py progi)
MC = dict(awans_opoznienie={0: 0.6, 12: 0.3, 24: 0.1}, dochod_sd=0.10)   # [założenie] kariera w losowaniu

START = 2027

# --- dochód: z brutto przez dochody.py, nie wpisywany z głowy ---------------------
BRUTTO = {2027: 11000, 2029: 15000, 2032: 19000, 2036: 23000}          # [założenie] plan awansów brutto
INC = {y: round(netto_uop(b)['netto']) for y, b in BRUTTO.items()}     # [szacunek: dochody.netto_uop]
PIT = {y: (0.32 if netto_uop(b)['podstawa_roczna'] > 120000 else 0.12) for y, b in BRUTTO.items()}
# emerytura z ZUS ze składek: stan konta z PUE ZUS; gdy osoba go nie zna - dochody.szacuj_kapital_zus
ZUS = emerytura_zus(BRUTTO, rok_urodzenia=1998, wiek_emerytalny=65, kapital_start=60000, staz_przed=4)

BAZA = dict(
    start_year=START, birth_year=1998, birth_month=5,
    partner=False, births=(), wedding=((START, 1), 0), parents=(),
    outsourcing=(START, START, 0), insurance=(START, 2060, 150),
    incK=INC, pitK=PIT, taxK={START: 'uop'}, pensK=round(ZUS['netto']),
    # stan kont na start (OBOWIĄZKOWE - bez tego model zaczyna od zera)
    init_R=15000, init_T=10000, init_T_basis=0.9, init_IKE=8000, init_IKE_basis=0.85,
    # mieszkanie: najem do zakupu, zakup w 2030
    rent=2500, rent_from=(START, 1), buy_flat=True, flat_buy=(2031, 6), flat_price=600000, flat_price_year=START,
    flat_loan=510000, flat_cash_need=110000, flat_aid=0, flat_rate=0.065, flat_years=30,
    flat_fees=800, flat_reno=60000, flat_reno_months=12,
    buy_house=False,
    # wydatki (zł/mies., realnie)
    life=2600, hobby=600, irregular=300, health=200,
    car_run=700, car_two_from=(2100, 1), car_buys=((2030, 30000), (2038, 40000), (2046, 40000), (2054, 40000)),
    trav=dict(couple=6000, small=6000, school=6000, cycle=20000, go=20000, slow=10000, nogo=3000),
    care85=6500, care85_prob=0.6,
    decline_age=65,                                   # od kiedy wydatki maleją (wybór osoby)
    health_creep_ages=((0, 0.0), (50, 0.01), (70, 0.02)),   # koszty zdrowia rosną głównie po 50. r.ż.
    limits_growth=0.02, flat_fund_share=1.0,
)

ZRODLA = {
    'incK': '[założenie] plan awansów - podmień na ofertę, terminy i kwoty potwierdzone przez osobę (dochody.sciezka_awansow)',
    'init_*': '[założenie] stan kont - zapytaj o saldo każdego konta i cenę zakupu (baza Belki)',
    'flat_price': '[założenie] cena 45 m² w mieście średniej wielkości, ceny z roku startu - sprawdź ogłoszenia',
    'rent': '[założenie] najem kawalerki',
    'pensK': '[szacunek: dochody.emerytura_zus ze ścieżki BRUTTO; kapitał startowy - [założenie], sprawdź w PUE ZUS]',
    'health_creep_ages': '[założenie] do potwierdzenia z osobą (0 / 1 / 2% ponad inflację)',
}

SCENARIUSZE = {
    'ostrożny': dict(incK={y: round(v * 0.85) for y, v in INC.items()}, ret=0.03),
    'realistyczny': {},
    'ambitny': dict(incK={**INC, 2032: 21000}, taxK={START: 'uop', 2032: 'ryczalt12'}, pitK={START: 0.12},
                    pensK=1900, ret=0.05),
    'pakiet': dict(trav={k: v * 0.7 for k, v in BAZA['trav'].items()}, reserve_months=9, barista=(3000, 60)),
}

WARIANTY = {                     # jedno założenie naraz (tornado)
    'zwrot_3': dict(ret=0.03), 'zwrot_5': dict(ret=0.05),
    'bez_nadplat': dict(overpay=False), 'najem_zamiast_zakupu': dict(buy_flat=False),
    'zakup_2034': dict(flat_buy=(2034, 6)), 'zdrowie_+2%': dict(health_creep_ages=((0, 0.02),)),
    'zdrowie_0%': dict(health_creep_ages=None, health_creep=0.0), 'mieszkanie_+1,3%': dict(fees_creep=0.013),
    'polowa_przed_zakupem_na_IKE': dict(flat_fund_share=0.5), 'bez_spadku_wydatkow': dict(decline_age=None),
    'glidepath': dict(glide=True), 'rd_1%': dict(rd=0.01),
    'ceny_nieruchomosci_0%': dict(prop_growth=0.0), 'ceny_nieruchomosci_3%': dict(prop_growth=0.03),
}

OPISY_SCENARIUSZY = {            # co zakłada każdy scenariusz - trafia do raportu
    'ostrożny': 'pensja o 15% niższa niż w planie, zwrot 3% realnie',
    'realistyczny': 'ścieżka BRUTTO z profilu, zwrot 4% realnie',
    'ambitny': 'działalność od 2032 r. (21 tys. zł netto), niższa emerytura z ZUS, zwrot 5% realnie',
    'pakiet': 'podróże -30%, rezerwa 9 mies., dorabianie 3 000 zł przez 5 lat po odejściu',
}
POTWIERDZONE_SKOKI = {}          # {rok: 'powód'} - skok dochodu > 15% rocznie potwierdzony przez osobę

ZYCIE = {                        # scenariusze życiowe
    'utrata_pracy_6m_2029': dict(shocks=((12 * (2029 - START), 6, 'K', 0.0),)),
    'wypalenie_2040_-20%': dict(shocks=((12 * (2040 - START), 10 ** 6, 'K', 0.8),)),
    'dziecko_2033': dict(births=((2033, 6),)),
    'choroba_rok_2045': dict(shocks=((12 * (2045 - START), 12, 'K', 0.4),), extra_flows=(((2045, 3), 20000),)),
}

# ścieżki kariery: p = prawdopodobieństwo powodzenia Z UZASADNIENIEM; porażka = FALLBACK minus koszt nauki
SCIEZKI = {
    'A_etat': dict(nazwa='A. Etat, awanse rynkowe p50', p=0.85, koszt_nauki=0, nauka_mies=0,
                   uzasadnienie='kontynuacja obecnej pracy', ryzyko='niskie', kw={}),
    'B_b2b_2031': dict(nazwa='B. B2B ryczałt 12% od 2031', p=0.55, koszt_nauki=2000, nauka_mies=12,
                       uzasadnienie='[szacunek] kontrakty wymagają zwykle 3-5 lat doświadczenia',
                       ryzyko='brak urlopu i chorobowego, trudniejszy kredyt, niższa emerytura',
                       kw=dict(incK={**{y: v for y, v in INC.items() if y < 2031},
                                     2031: round(netto_b2b(20000 * 11 / 12, 'ryczalt12', koszty_mies=250)['netto'])},
                               taxK={START: 'uop', 2031: 'ryczalt12'}, pitK={START: 0.12}, pensK=1900)),
    'C_specjalizacja': dict(nazwa='C. Specjalizacja, widełki p90 od 2032', p=0.4, koszt_nauki=6000, nauka_mies=24,
                            uzasadnienie='[założenie] wymaga zmiany pracy i certyfikatów',
                            ryzyko='średnie',
                            # widełki zawodu osoby z WebSearch (tu przykładowe poziomy i kwoty brutto UoP)
                            kw=dict(incK=sciezka_netto({START: 'specjalista', 2029: 'starszy', 2032: 'ekspert'}, 'p90',
                                                       widelki={'specjalista': (9000, 11000, 13000),
                                                                'starszy': (12000, 15000, 18500),
                                                                'ekspert': (16000, 20000, 25000)}))),
}
FALLBACK = 'A_etat'
