"""wywiad.py - interaktywny wywiad: suwaki, wybory i pola wyboru zamiast wpisywania danych (v11).

Jedno źródło pytań (PYTANIA) daje:
  karty(odp)               kolejne karty pytań (najwyżej 4 na kartę) w formacie narzędzia pytań
                           (kind 'number': min, max, step, defaultValue, unit; wybór: 2-4 opcje; multiSelect)
  formularz(odp, plik)     jeden formularz HTML (suwaki, przyciski wyboru, pola wyboru, pytania warunkowe
                           chowane na bieżąco, motyw jasny/ciemny); przycisk „Wyślij” wywołuje sendPrompt(JSON)
  zalozenia(odp)           lista „przyjmuję X” do potwierdzenia PRZED liczeniem (karta: które zmienić?)
  profil(odp, plik)        gotowy profil .py; etykiety w ZRODLA mają klucze parametrów silnika

Tryby (pierwsze pytanie): 'ogolny' - kilka kart, reszta to jawne założenia (pokazane w `zalozenia`);
'dokladny' - osie czasu obu osób, staż, zmiana formy zatrudnienia, wydatki i podróże w fazach,
mieszkanie krok po kroku.

Ścieżka dochodu NIE ma gotowych „+8% / +15% co 3 lata”. Buduje się ją z obecnej pensji (albo kwoty z oferty)
i awansów liczonych domyślnie Z RYNKU dla zawodu: Claude szuka (WebSearch) typowych poziomów, pensji i stażu
na poziomie (raporty płacowe, GUS, ogłoszenia, relacje ludzi na forach) i zapisuje je w odpowiedziach jako
`k_rynek` / `g_rynek` = {"zrodla": "...", "poziomy": [{"nazwa", "lata", "brutto", "zrodlo"}]}. Kwoty i tempo są
obniżane wg typu źródła (dochody.KOREKTA_ZRODLA, ROZCIAGNIECIE_TERMINOW), bo ludzie chwalą się szybkimi awansami.
Osoba nie musi niczego potwierdzać; może zamiast tego podać własne terminy i kwoty albo wybrać „bez awansów”.

Użycie (z katalogu scripts/):
  python3 wywiad.py karty [--odpowiedzi odp.json]
  python3 wywiad.py formularz --plik formularz.html [--odpowiedzi odp.json] [--motyw dark]
  python3 wywiad.py zalozenia --odpowiedzi odp.json
  python3 wywiad.py profil --odpowiedzi odp.json --plik ~/fire/profil_jan.py
"""
import argparse
import datetime
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dochody import (PODSTAWA_ZUS_MAX, SKLADKI_SPOLECZNE_DZ, ZUS_ETAPY_2027, netto_uop, emerytura_zus, szacuj_kapital_zus, sciezka_awansow, sciezka_z_rynku,       # noqa: E402
                     netto_ze_sciezki, sciezka_b2b, zasilek_macierzynski, MIN_WYNAGRODZENIE)
from fire_pl_engine import __version__ as WERSJA                                                # noqa: E402

ROK = 2027


def _o(wartosc, etykieta, opis=''):
    return dict(wartosc=wartosc, etykieta=etykieta, opis=opis)


def _q(id, karta, naglowek, typ, pytanie, domyslna, gdy=None, tryb='oba', **kw):
    g = dict(gdy or {})
    if tryb == 'dokladny': g['tryb'] = ['dokladny']
    return dict(id=id, karta=karta, naglowek=naglowek, typ=typ, pytanie=pytanie, domyslna=domyslna, gdy=g,
                tryb=tryb, **kw)


_TEKSTY = {
    'etap': ('Twój etap teraz?', 'Etap partnera teraz?'),
    'zawod': ('Twój zawód i miasto (do widełek płac na rynku)?', 'Zawód i miasto partnera?'),
    'forma': ('Twoja forma zatrudnienia (teraz albo planowana)?', 'Forma zatrudnienia partnera (teraz albo planowana)?'),
    'brutto': ('Twoja pensja brutto/mies. - dziś albo z oferty; na działalności przychód (przy nauce: na starcie pracy)?',
               'Pensja partnera brutto/mies. - dziś albo z oferty; na działalności przychód (przy nauce: na starcie)?'),
    'start': ('W którym roku zaczynasz pracę zarobkową?', 'W którym roku partner zaczyna pracę zarobkową?'),
    'awanse': ('Jak liczyć Twoje awanse i podwyżki?', 'Jak liczyć awanse i podwyżki partnera?'),
}


def _osoba(p, kto, karta_praca, karta_sciezka):
    """Pytania o pracę i ścieżkę dochodu jednej osoby (p='k' - Ty, p='g' - partner)."""
    ty = kto == 'Ty'
    para = {'gospodarstwo': ['para', 'rodzina']} if not ty else {}
    z = lambda k: _TEKSTY[k][0 if ty else 1]
    return [
        _q(f'{p}_etap', karta_praca, 'Etap', 'wybor', z('etap'), 'praca', gdy=para,
           opcje=[_o('praca', 'Pracuję' if ty else 'Pracuje'), _o('nauka', 'Uczę się / studiuję' if ty else 'Uczy się / studiuje'),
                  _o('przerwa', 'Przerwa / szukam pracy' if ty else 'Przerwa / szuka pracy')]),
        _q(f'{p}_zawod', karta_praca, 'Zawód', 'tekst', z('zawod'), '',
           gdy=para, placeholder='np. lekarz dentysta, Kraków'),
        _q(f'{p}_forma', karta_praca, 'Umowa', 'wybor', z('forma'), 'uop',
           gdy=para, opcje=[_o('uop', 'Umowa o pracę'), _o('zlecenie', 'Umowa zlecenie'),
                            _o('dzialalnosc', 'Działalność (B2B)', 'podatek w następnym pytaniu')]),
        _q(f'{p}_brutto', karta_praca, 'Dochód', 'liczba',
           z('brutto'),
           6000, gdy=para, min=0, max=60000, step=250, jednostka='zł/mies.'),
        _q(f'{p}_podatek', karta_sciezka, 'Podatek', 'wybor', 'Podatek na działalności?', 'ryczalt12',
           gdy={**para, f'{p}_forma': ['dzialalnosc']},
           opcje=[_o('ryczalt8_5', 'Ryczałt 8,5%', 'np. IT, usługi'), _o('ryczalt12', 'Ryczałt 12%', 'np. programowanie'),
                  _o('ryczalt14', 'Ryczałt 14%', 'usługi medyczne, architekci'), _o('liniowy', 'Liniowy 19%')]),
        _q(f'{p}_start_pracy', karta_sciezka, 'Start', 'liczba', z('start'), ROK + 2,
           gdy={**para, f'{p}_etap': ['nauka', 'przerwa']}, min=ROK, max=ROK + 12, step=1),
        _q(f'{p}_wsparcie', karta_sciezka, 'Na życie', 'liczba',
           'Ile miesięcznie na życie w czasie nauki - rodzice, stypendium, praca dorywcza (netto)?', 0,
           gdy={**para, f'{p}_etap': ['nauka', 'przerwa']}, min=0, max=10000, step=100, jednostka='zł/mies.'),
        _q(f'{p}_staz', karta_sciezka, 'Staż', 'wybor', 'Przed pełną pracą: staż lub praktyka?', 'brak',
           gdy={**para, f'{p}_etap': ['nauka']}, tryb='dokladny',
           opcje=[_o('brak', 'Brak'), _o('platny', 'Staż płatny'), _o('bezplatny', 'Staż bezpłatny')]),
        _q(f'{p}_staz_mies', karta_sciezka, 'Ile mies.', 'liczba', 'Ile miesięcy trwa staż?', 12,
           gdy={**para, f'{p}_staz': ['platny', 'bezplatny']}, tryb='dokladny', min=1, max=36, step=1, jednostka='mies.'),
        _q(f'{p}_staz_brutto', karta_sciezka, 'Staż zł', 'liczba', 'Wynagrodzenie na stażu brutto/mies.?',
           MIN_WYNAGRODZENIE[2027], gdy={**para, f'{p}_staz': ['platny']}, tryb='dokladny',
           min=0, max=20000, step=50, jednostka='zł/mies.'),
        _q(f'{p}_awanse', karta_sciezka, 'Awanse', 'wybor',
           z('awanse'), 'rynek', gdy=para,
           opcje=[_o('rynek', 'Z danych rynku', 'typowa ścieżka w zawodzie, obniżona o przechwałki'),
                  _o('wlasne', 'Podam swoje', 'terminy i kwoty awansów'),
                  _o('bez', 'Bez awansów', 'najostrożniej: tylko +1% realnie rocznie')]),
        _q(f'{p}_awans1_lata', karta_sciezka, 'Za ile lat', 'liczba', 'Za ile lat od startu kolejny poziom (awans)?', 3,
           gdy={**para, f'{p}_awanse': ['wlasne', 'znam', 'mniej_wiecej']}, min=1, max=12, step=1, jednostka='lat'),
        _q(f'{p}_awans1_brutto', karta_sciezka, 'Po awansie', 'liczba',
           'Pensja po tym awansie brutto/mies. (mediana widełek, nie górna granica ogłoszeń)?', 7500,
           gdy={**para, f'{p}_awanse': ['wlasne', 'znam', 'mniej_wiecej']}, min=0, max=80000, step=250, jednostka='zł/mies.',
           domyslna_z=(f'{p}_brutto', 1.2)),
        _q(f'{p}_awans2_lata', karta_sciezka, 'Drugi awans', 'liczba', 'Za ile lat po nim kolejny poziom (0 = brak)?', 0,
           gdy={**para, f'{p}_awanse': ['wlasne', 'znam', 'mniej_wiecej']}, tryb='dokladny', min=0, max=15, step=1, jednostka='lat'),
        _q(f'{p}_awans2_brutto', karta_sciezka, 'Po 2. awansie', 'liczba', 'Pensja po drugim awansie brutto/mies.?', 9000,
           gdy={**para, f'{p}_awanse': ['wlasne', 'znam', 'mniej_wiecej']}, tryb='dokladny', min=0, max=100000, step=250,
           jednostka='zł/mies.', domyslna_z=(f'{p}_brutto', 1.45)),
        _q(f'{p}_zmiana', karta_sciezka, 'Zmiana', 'wybor', 'Czy planowana jest zmiana etatu na działalność?', 'nie',
           gdy={**para, f'{p}_forma': ['uop', 'zlecenie']}, tryb='dokladny',
           opcje=[_o('nie', 'Nie'), _o('tak', 'Tak')]),
        _q(f'{p}_zmiana_rok', karta_sciezka, 'Od roku', 'liczba', 'Od którego roku działalność?', ROK + 5,
           gdy={**para, f'{p}_zmiana': ['tak']}, tryb='dokladny', min=ROK, max=ROK + 30, step=1),
        _q(f'{p}_zmiana_przychod', karta_sciezka, 'Przychód', 'liczba', 'Przychód na działalności zł/mies.?', 9000,
           gdy={**para, f'{p}_zmiana': ['tak']}, tryb='dokladny', min=0, max=100000, step=500, jednostka='zł/mies.',
           domyslna_z=(f'{p}_brutto', 1.25)),
        _q(f'{p}_zmiana_podatek', karta_sciezka, 'Podatek', 'wybor', 'Podatek po zmianie?', 'ryczalt12',
           gdy={**para, f'{p}_zmiana': ['tak']}, tryb='dokladny',
           opcje=[_o('ryczalt8_5', 'Ryczałt 8,5%'), _o('ryczalt12', 'Ryczałt 12%'), _o('ryczalt14', 'Ryczałt 14%'),
                  _o('liniowy', 'Liniowy 19%')]),
    ]


# --------------------------------------------------------------------------- bank pytań
# typ: liczba (suwak) | wybor (jedna opcja, 2-4) | wiele (pola wyboru) | tekst
# gdy: {id: [wartości]} - pytanie tylko, gdy wcześniejsza odpowiedź jest jedną z wartości (wiele: zawiera którąś)
# tryb: 'dokladny' - tylko w trybie dokładnym; w ogólnym wartość domyślna trafia do listy założeń
# domyslna_z: (id, mnożnik) - wartość startowa liczona z wcześniejszej odpowiedzi
PYTANIA = [
    _q('tryb', 'Start', 'Tryb', 'wybor', 'Jak dokładnie liczymy?', 'ogolny',
       opcje=[_o('ogolny', 'Ogólnie', 'kilka kart, reszta jako jawne założenia'),
              _o('dokladny', 'Dokładnie', 'osie czasu, koszty w fazach, mieszkanie krok po kroku')]),
    _q('rok_urodzenia', 'O Tobie', 'Rok ur.', 'liczba', 'W którym roku się urodziłeś/urodziłaś?', 1995,
       min=1950, max=2010, step=1),
    _q('plec', 'O Tobie', 'Płeć', 'wybor', 'Płeć (wiek emerytalny w ZUS i urlop macierzyński)?', 'M',
       opcje=[_o('M', 'Mężczyzna', 'emerytura od 65 lat'), _o('K', 'Kobieta', 'emerytura od 60 lat')]),
    _q('gospodarstwo', 'O Tobie', 'Kto', 'wybor', 'Kogo obejmuje plan?', 'singiel',
       opcje=[_o('singiel', 'Sam/sama'), _o('para', 'Para bez dzieci'), _o('rodzina', 'Para z dziećmi lub w planach')]),
    _q('cele', 'O Tobie', 'Cele', 'wiele', 'Co chcesz policzyć? (można kilka)', ['koniec_pracy'],
       opcje=[_o('koniec_pracy', 'Kiedy mogę przestać pracować'), _o('mieszkanie', 'Zakup mieszkania lub domu'),
              _o('dzialalnosc', 'Działalność zamiast etatu'), _o('emerytura', 'Ile dostanę z ZUS')]),
    *_osoba('k', 'Ty', 'Twoja praca', 'Twoja ścieżka'),
    _q('gotowka', 'Pieniądze', 'Gotówka', 'liczba', 'Gotówka, konta oszczędnościowe, lokaty, obligacje skarbowe (razem z partnerem, jeśli wspólne)?',
       20000, min=0, max=1000000, step=1000, jednostka='zł'),
    _q('inwestycje', 'Pieniądze', 'Inwestycje', 'liczba', 'Inwestycje na zwykłym rachunku (ETF, akcje, fundusze)?', 0,
       min=0, max=3000000, step=5000, jednostka='zł'),
    _q('ike_ikze', 'Pieniądze', 'IKE/IKZE', 'liczba', 'Razem na IKE i IKZE (bez PPK)?', 0,
       min=0, max=1000000, step=1000, jednostka='zł'),
    _q('wsparcie_rodziny', 'Pieniądze - wsparcie', 'Wsparcie', 'liczba',
       'Stałe wsparcie od rodziny teraz, poza nauką (netto, np. przelew od rodziców)?', 0,
       gdy={'k_etap': ['praca']}, tryb='dokladny', min=0, max=10000, step=100, jednostka='zł/mies.'),
    _q('wsparcie_mies', 'Pieniądze - wsparcie', 'Jak długo', 'liczba', 'Przez ile jeszcze miesięcy?', 12,
       gdy={'k_etap': ['praca']}, tryb='dokladny', min=1, max=120, step=1, jednostka='mies.'),
    _q('dlugi', 'Pieniądze', 'Długi', 'liczba', 'Długi konsumpcyjne (karta, kredyt gotówkowy, raty) - bez hipoteki?', 0,
       min=0, max=500000, step=1000, jednostka='zł'),
    _q('g_rok_urodzenia', 'Partner', 'Rok ur. P.', 'liczba', 'Rok urodzenia partnera/partnerki?', 1995,
       gdy={'gospodarstwo': ['para', 'rodzina']}, min=1950, max=2010, step=1),
    *_osoba('g', 'Partner', 'Partner', 'Ścieżka partnera'),
    # mieszkanie teraz i potem
    _q('mieszkanie_teraz', 'Mieszkanie teraz', 'Mieszkasz', 'wybor', 'Gdzie mieszkasz teraz?', 'najem',
       opcje=[_o('rodzice', 'U rodziców'), _o('akademik', 'Akademik / stancja / pokój'),
              _o('najem', 'Wynajmuję mieszkanie'), _o('wlasne', 'Własne mieszkanie')]),
    _q('koszt_teraz', 'Mieszkanie teraz', 'Koszt', 'liczba', 'Ile płacisz za mieszkanie teraz (z mediami; przy własnym: rata + czynsz)?',
       1500, min=0, max=15000, step=50, jednostka='zł/mies.'),
    _q('teraz_do', 'Mieszkanie teraz', 'Do kiedy', 'liczba', 'Do którego roku tak mieszkasz?', ROK + 2,
       gdy={'mieszkanie_teraz': ['rodzice', 'akademik', 'najem']}, min=ROK, max=ROK + 15, step=1),
    _q('wspolne_od', 'Mieszkanie teraz', 'Razem od', 'liczba', 'Od którego roku wspólne finanse i wspólne mieszkanie?',
       ROK, gdy={'gospodarstwo': ['para', 'rodzina']}, min=ROK, max=ROK + 12, step=1),
    _q('potem', 'Potem', 'Potem', 'wybor', 'Co potem?', 'najem', gdy={'mieszkanie_teraz': ['rodzice', 'akademik', 'najem']},
       opcje=[_o('najem', 'Wynajem mieszkania'), _o('zakup', 'Od razu zakup'), _o('bez_zmian', 'Bez zmian')]),
    _q('najem_koszt', 'Potem', 'Najem', 'liczba', 'Ile będzie kosztował najem potem (z mediami, całe mieszkanie)?', 3000,
       gdy={'potem': ['najem']}, min=0, max=15000, step=100, jednostka='zł/mies.'),
    _q('plan_zakupu', 'Potem', 'Zakup', 'wybor', 'Czy planujesz zakup?', 'nie', gdy={'cele': ['mieszkanie']},
       opcje=[_o('nie', 'Nie planuję'), _o('mieszkanie', 'Mieszkanie'), _o('dom', 'Dom'),
              _o('mieszkanie_dom', 'Najpierw mieszkanie, potem dom')]),
    _q('rok_zakupu', 'Potem', 'Kiedy', 'liczba', 'W którym roku pierwszy zakup?', ROK + 3,
       gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom']}, min=ROK, max=ROK + 20, step=1),
    _q('cena_sposob', 'Zakup', 'Cena', 'wybor', 'Co wiesz o cenie mieszkania lub domu?', 'm2',
       gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom']},
       opcje=[_o('m2', 'Metraż i cenę za m²'), _o('pokoje', 'Liczbę pokoi i cenę za m²', 'metraż przyjmę typowy'),
              _o('kwota', 'Cenę całkowitą', 'z parkingiem i dodatkami')]),
    _q('metraz', 'Zakup', 'Metraż', 'liczba', 'Metraż mieszkania lub domu?', 50,
       gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom'], 'cena_sposob': ['m2']},
       min=20, max=250, step=1, jednostka='m²'),
    _q('pokoje', 'Zakup', 'Pokoje', 'liczba', 'Ile pokoi (przy dzieciach zwykle liczba dzieci + 1)?', 3,
       gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom'], 'cena_sposob': ['pokoje']}, min=1, max=7, step=1),
    _q('cena_m2', 'Zakup', 'Cena m²', 'liczba', 'Cena za m² w wybranej lokalizacji (dzisiejsza; średnia z ogłoszeń/raportów)?',
       11000, gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom'], 'cena_sposob': ['m2', 'pokoje']},
       min=3000, max=35000, step=100, jednostka='zł/m²'),
    _q('cena_calkowita', 'Zakup', 'Cena', 'liczba', 'Cena całkowita w dzisiejszych cenach (z parkingiem, komórką, dodatkami)?',
       650000, gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom'], 'cena_sposob': ['kwota']},
       min=100000, max=5000000, step=10000, jednostka='zł'),
    _q('pomoc_rodziny', 'Zakup', 'Pomoc', 'liczba', 'Pomoc rodziny przy wkładzie (darowizna)?', 0,
       gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom']}, min=0, max=500000, step=5000, jednostka='zł'),
    _q('wykonczenie_m2', 'Zakup - szczegóły', 'Wykończenie', 'liczba',
       'Wykończenie za m² (2026: ok. 1 000-2 500 zł, pod klucz 1 800-3 500 zł)?', 1800,
       gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom'], 'cena_sposob': ['m2', 'pokoje']}, tryb='dokladny',
       min=0, max=5000, step=100, jednostka='zł/m²'),
    _q('wykonczenie_zl', 'Zakup - szczegóły', 'Wykończenie', 'liczba', 'Wykończenie i wyposażenie razem (0 = pod klucz w cenie)?',
       100000, gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom'], 'cena_sposob': ['kwota']}, tryb='dokladny',
       min=0, max=1000000, step=5000, jednostka='zł', domyslna_z=('cena_calkowita', 0.16)),
    _q('parking', 'Zakup - szczegóły', 'Parking', 'liczba', 'Miejsce parkingowe / komórka (0 = bez)?', 0,
       gdy={'plan_zakupu': ['mieszkanie', 'mieszkanie_dom'], 'cena_sposob': ['m2', 'pokoje']}, tryb='dokladny',
       min=0, max=200000, step=5000, jednostka='zł'),
    _q('cena_domu', 'Zakup - szczegóły', 'Cena domu', 'liczba', 'Cena domu (drugi zakup), dzisiejsze ceny?', 1200000,
       gdy={'plan_zakupu': ['mieszkanie_dom']}, min=300000, max=5000000, step=10000, jednostka='zł'),
    _q('rok_domu', 'Zakup - szczegóły', 'Rok domu', 'liczba', 'W którym roku dom?', ROK + 12,
       gdy={'plan_zakupu': ['mieszkanie_dom']}, min=ROK + 3, max=ROK + 30, step=1),
    _q('slub', 'Ślub', 'Ślub', 'wybor', 'Ślub?', 'nie', gdy={'gospodarstwo': ['para', 'rodzina']},
       opcje=[_o('juz', 'Już po ślubie'), _o('planujemy', 'Planujemy'), _o('nie', 'Nie planujemy')]),
    _q('slub_rok', 'Ślub', 'Rok', 'liczba', 'W którym roku ślub?', ROK + 3, gdy={'slub': ['planujemy']},
       min=ROK, max=ROK + 15, step=1),
    _q('slub_koszt', 'Ślub', 'Koszt', 'liczba', 'Koszt ślubu i wesela po prezentach (Wasza część)?', 40000,
       gdy={'slub': ['planujemy']}, min=0, max=300000, step=5000, jednostka='zł'),
    # wydatki w fazach
    _q('wydatki_teraz', 'Wydatki', 'Teraz', 'liczba',
       'Twoje wydatki teraz bez mieszkania (jedzenie, transport, telefon, hobby, ubrania), które płacisz sam(a)?', 1500,
       min=0, max=20000, step=100, jednostka='zł/mies.'),
    _q('wydatki_praca', 'Wydatki', 'Potem', 'liczba',
       'Wydatki gospodarstwa po starcie pracy / razem - bez mieszkania, aut, podróży i dzieci?', 3500,
       min=500, max=40000, step=100, jednostka='zł/mies.'),
    _q('auta', 'Wydatki', 'Auto', 'wybor', 'Ile aut w gospodarstwie?', 'jedno',
       opcje=[_o('brak', 'Bez auta'), _o('jedno', 'Jedno auto'), _o('dwa', 'Dwa auta', 'drugie od urodzenia 1. dziecka')]),
    _q('podroze', 'Wydatki', 'Podróże', 'liczba', 'Podróże i wakacje rocznie teraz (sam/we dwoje)?', 6000,
       min=0, max=100000, step=500, jednostka='zł/rok'),
    _q('podroze_dzieci', 'Wydatki w fazach', 'Z dziećmi', 'liczba', 'Podróże rocznie z małymi dziećmi?', 8000,
       gdy={'gospodarstwo': ['rodzina']}, tryb='dokladny', min=0, max=100000, step=500, jednostka='zł/rok',
       domyslna_z=('podroze', 1.3)),
    _q('podroze_emerytura', 'Wydatki w fazach', 'Po pracy', 'liczba', 'Podróże rocznie po zakończeniu pracy (do ok. 75 lat)?',
       10000, tryb='dokladny', min=0, max=100000, step=500, jednostka='zł/rok', domyslna_z=('podroze', 1.5)),
    _q('wydatki_starosc', 'Wydatki w fazach', 'Od wieku', 'liczba',
       'Od jakiego wieku wydatki mogą maleć (mniej potrzeb, bez nowych aut)?', 70, min=55, max=85, step=1, jednostka='lat'),
    _q('zdrowie', 'Wydatki w fazach', 'Zdrowie', 'wybor', 'Koszty zdrowia w przyszłości?', '1',
       opcje=[_o('0', 'Jak inflacja'), _o('1', 'Rosną z wiekiem', 'od 50 lat +1%, od 70 lat +2% realnie'),
              _o('2', 'Rosną szybko', '+1% od razu, +2% od 50 lat, +3% od 70 lat')]),
    # rodzina
    _q('pomoc_rodzicom', 'Rodzice', 'Rodzice', 'liczba', 'Pomoc rodzicom na ich starość (0 = nie planuję)?', 0,
       tryb='dokladny', min=0, max=10000, step=100, jednostka='zł/mies.'),
    _q('pomoc_rodzicom_od', 'Rodzice', 'Od roku', 'liczba', 'Od którego roku?', ROK + 20,
       gdy={'pomoc_rodzicom': ['>0']}, tryb='dokladny', min=ROK, max=ROK + 50, step=1),
    _q('pomoc_rodzicom_lat', 'Rodzice', 'Ile lat', 'liczba', 'Przez ile lat?', 15,
       gdy={'pomoc_rodzicom': ['>0']}, tryb='dokladny', min=1, max=40, step=1, jednostka='lat'),
    _q('dzieci', 'Rodzina', 'Dzieci', 'tekst', 'Lata urodzenia dzieci (obecnych i planowanych)?', '',
       gdy={'gospodarstwo': ['rodzina']}, placeholder='np. 2030, 2033'),
    _q('koszt_dziecka', 'Rodzina', 'Dziecko', 'wybor', 'Koszt dziecka (bez 800+)?', 'srednia', gdy={'gospodarstwo': ['rodzina']},
       opcje=[_o('oszczednie', 'Oszczędnie', 'ok. 1 200 zł/mies.'), _o('srednia', 'Średnia krajowa', 'ok. 1 700 zł/mies.'),
              _o('wiecej', 'Więcej', 'ok. 2 500 zł/mies.')]),
    _q('kto_rodzi', 'Rodzina', 'Urlop', 'wybor', 'Kto będzie na urlopie macierzyńskim?', 'G', gdy={'gospodarstwo': ['rodzina']},
       opcje=[_o('K', 'Ja'), _o('G', 'Partner(ka)'), _o('GK', 'Partner(ka), część ja', 'np. 9 tyg. dla drugiego rodzica'),
              _o('KG', 'Ja, część partner(ka)')], domyslna_plec=True),
    _q('podstawa_zus_urlop', 'Rodzina', 'ZUS', 'liczba',
       'Osoba na działalności przed porodem: podstawa składek przez 12 mies. (0 = minimalna; wyższa = wyższy zasiłek)?', 0,
       gdy={'gospodarstwo': ['rodzina']}, tryb='dokladny', min=0, max=25000, step=500, jednostka='zł/mies.'),
    _q('urlop_drugi_mies', 'Rodzina', 'Część', 'liczba', 'Ile miesięcy urlopu bierze druga osoba (9 tyg. ≈ 2 mies. jest tylko dla niej)?',
       2, gdy={'gospodarstwo': ['rodzina'], 'kto_rodzi': ['GK', 'KG']}, min=1, max=10, step=1, jednostka='mies.'),
    # emerytura i ryzyko
    _q('kapital_zus', 'Emerytura', 'ZUS', 'liczba', 'Kapitał + subkonto w ZUS (PUE ZUS); 0 = nie wiem, oszacuję ze stażu', 0,
       min=0, max=1500000, step=5000, jednostka='zł'),
    _q('staz', 'Emerytura', 'Staż', 'liczba', 'Ile lat już pracujesz ze składkami ZUS?', 0, min=0, max=45, step=1, jednostka='lat'),
    _q('ryzyko', 'Emerytura', 'Ryzyko', 'wybor', 'Ile ryzyka akceptujesz przy decyzji o końcu pracy?', 'tabela',
       opcje=[_o('0.9', 'Bardzo ostrożnie', '90% losowań bez braku pieniędzy'), _o('0.85', 'Ostrożnie', '85%'),
              _o('0.8', 'Umiarkowanie', '80% - krócej praca'), _o('tabela', 'Pokaż tabelę i zdecyduję')]),
    _q('opcje', 'Co sprawdzić', 'Opcje', 'wiele', 'Co dodatkowo sprawdzić? (można kilka)', ['utrata_pracy'],
       opcje=[_o('utrata_pracy', 'Utrata pracy na 6 mies.'), _o('smierc_partnera', 'Śmierć partnera, z polisą i bez'),
              _o('wiecej_ikze', 'Część oszczędności przed zakupem na IKE/IKZE'), _o('ceny_nieruchomosci', 'Szybszy wzrost cen nieruchomości')]),
]
INDEKS = {q['id']: q for q in PYTANIA}


def _dom(q, odp):
    """Wartość startowa pytania (z odpowiedzi, od której zależy, albo stała)."""
    if q.get('domyslna_z') and q['domyslna_z'][0] in odp:
        k, mn = q['domyslna_z']
        try:
            v = float(odp[k]) * mn
            st = q.get('step', 1)
            return int(min(q['max'], max(q['min'], round(v / st) * st)))
        except (TypeError, ValueError):
            pass
    if q.get('domyslna_plec') and 'plec' in odp:
        return 'K' if odp['plec'] == 'K' else 'G'
    return q['domyslna']


def _dotyczy(q, odp):
    for k, wart in (q.get('gdy') or {}).items():
        v = odp.get(k, _dom(INDEKS[k], odp))
        if wart == ['>0']:                                  # warunek liczbowy: odpowiedź większa od zera
            try:
                if not float(v) > 0: return False
            except (TypeError, ValueError):
                return False
        elif isinstance(v, (list, tuple)):
            if not any(x in v for x in wart): return False
        elif v not in wart:
            return False
        if not _dotyczy(INDEKS[k], odp): return False
    return True


def _warunki_znane(q, odp):
    """Czy odpowiedzi, od których zależy pytanie, już są (inaczej pytanie poczeka na kolejną turę kart)."""
    return all(k in odp and _warunki_znane(INDEKS[k], odp) for k in (q.get('gdy') or {}))


def pytania_dla(odp=None):
    """Pytania, które dotyczą osoby przy dotychczasowych odpowiedziach (bez już zadanych). Pytania
    warunkowe pojawiają się dopiero, gdy jest odpowiedź, od której zależą."""
    odp = odp or {}
    return [q for q in PYTANIA if q['id'] not in odp and _warunki_znane(q, odp) and _dotyczy(q, odp)]


def _karta_tool(q, odp):
    """Pytanie w formacie narzędzia pytań (AskUserQuestion): suwak, wybór, pola wyboru, tekst."""
    d = dict(question=q['pytanie'], header=q['naglowek'][:12], multiSelect=q['typ'] == 'wiele', options=[])
    if q['typ'] == 'liczba':
        d.update(kind='number', min=q['min'], max=q['max'], step=q['step'], defaultValue=_dom(q, odp))
        if q.get('jednostka'): d['unit'] = q['jednostka']
    elif q['typ'] == 'tekst':
        d.update(kind='text', placeholder=q.get('placeholder', ''))
    else:
        dom = _dom(q, odp)
        opc = sorted(q['opcje'], key=lambda o: o['wartosc'] != dom) if q['typ'] == 'wybor' else q['opcje']
        d['options'] = [dict(label=o['etykieta'], **({'description': o['opis']} if o['opis'] else {})) for o in opc]
    return d


def karty(odp=None, ile=None):
    """Następne karty (po najwyżej 4 pytania z tej samej grupy), z mapą etykieta -> wartość do odczytu
    odpowiedzi. Zadaj 1-2 karty, zapisz odpowiedzi (odczytaj), wywołaj ponownie - kolejne pytania zależą
    od odpowiedzi (tryb, gospodarstwo, etap nauki, plany mieszkaniowe)."""
    odp = odp or {}
    grupy = {}
    for q in pytania_dla(odp):
        grupy.setdefault(q['karta'], []).append(q)
    out = []
    for tytul, qs in grupy.items():
        for i in range(0, len(qs), 4):
            cz = qs[i:i + 4]
            out.append(dict(tytul=tytul, ids=[q['id'] for q in cz], questions=[_karta_tool(q, odp) for q in cz],
                            mapa={q['id']: {o['etykieta']: o['wartosc'] for o in q.get('opcje', [])} for q in cz}))
    return out[:ile] if ile else out


def odczytaj(karta, odpowiedzi_tool):
    """Odpowiedzi z narzędzia pytań ({treść pytania: odpowiedź}) -> {id: wartość}. Etykiety opcji zamienia
    na wartości, liczby na float/int; odpowiedź spoza opcji zostaje tekstem (osoba wpisała własną)."""
    out = {}
    for qid, qt in zip(karta['ids'], karta['questions']):
        if qt['question'] not in odpowiedzi_tool: continue
        v = odpowiedzi_tool[qt['question']]; q = INDEKS[qid]; m = karta['mapa'][qid]
        if q['typ'] == 'liczba':
            try:
                x = float(str(v).replace(' ', '').replace(',', '.')); out[qid] = int(x) if x.is_integer() else x
            except ValueError:
                out[qid] = v
        elif q['typ'] == 'wiele':
            lab = v if isinstance(v, list) else [s.strip() for s in str(v).split(',')]
            out[qid] = [m.get(s, s) for s in lab if s]
        elif q['typ'] == 'wybor':
            out[qid] = m.get(v, v)
        else:
            out[qid] = v
    return out


# --------------------------------------------------------------------------- formularz HTML

_CSS = """
.ff{--bg:#fbfaf7;--card:#ffffff;--tx:#1d1d1f;--mut:#6e6e73;--ln:#e7e5e0;--ac:#257de0;--acs:rgba(37,125,224,.10);--tr:#e3e1dc}
.ff[data-theme=dark]{--bg:#141416;--card:#1c1c1f;--tx:#f2f2f0;--mut:#9a9aa0;--ln:#2c2c30;--ac:#5b9cf0;--acs:rgba(91,156,240,.16);--tr:#34343a}
.ff{background:var(--bg);color:var(--tx);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,system-ui,sans-serif;
  padding:36px 28px 44px;border-radius:18px;max-width:760px;margin:0 auto;transition:background .25s,color .25s}
.ff *{box-sizing:border-box}
.ff .top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:28px}
.ff h1{font-size:22px;font-weight:600;letter-spacing:-.01em;margin:0 0 6px}
.ff .sub{color:var(--mut);font-size:14px;margin:0;max-width:480px}
.ff .theme{display:flex;border:1px solid var(--ln);border-radius:999px;padding:3px;flex-shrink:0}
.ff .theme button{border:0;background:transparent;color:var(--mut);font:inherit;font-size:12px;padding:5px 12px;border-radius:999px;cursor:pointer}
.ff .theme button.on{background:var(--card);color:var(--tx);box-shadow:0 1px 3px rgba(0,0,0,.12)}
.ff section{background:var(--card);border:1px solid var(--ln);border-radius:14px;padding:6px 22px 8px;margin-bottom:14px}
.ff .hd{display:flex;align-items:baseline;gap:12px;padding:16px 0 6px}
.ff .nr{font:600 11px/1 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--ac);letter-spacing:.08em}
.ff h2{font-size:15px;font-weight:600;margin:0}
.ff .q{padding:16px 0;border-top:1px solid var(--ln)}
.ff .hd + .q,.ff .q.pierwsze{border-top:0}
.ff .q.off{display:none}
.ff .lab{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:12px}
.ff .lab span{font-size:14px}
.ff .val{display:flex;align-items:baseline;gap:4px;flex-shrink:0}
.ff .val input{width:96px;border:0;border-bottom:1px solid transparent;background:transparent;color:var(--tx);
  font:600 17px/1.2 inherit;font-variant-numeric:tabular-nums;text-align:right;padding:0 2px}
.ff .val input:focus{outline:0;border-bottom-color:var(--ac)}
.ff .val small{color:var(--mut);font-size:12px;white-space:nowrap}
.ff input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:4px;border-radius:4px;margin:6px 0;
  background:linear-gradient(to right,var(--ac) var(--p,0%),var(--tr) var(--p,0%));cursor:pointer}
.ff input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:18px;height:18px;border-radius:50%;background:var(--card);
  border:2px solid var(--ac);box-shadow:0 1px 4px rgba(0,0,0,.18);transition:transform .12s}
.ff input[type=range]:active::-webkit-slider-thumb{transform:scale(1.15)}
.ff input[type=range]::-moz-range-thumb{width:16px;height:16px;border-radius:50%;background:var(--card);border:2px solid var(--ac)}
.ff .rng{display:flex;justify-content:space-between;color:var(--mut);font-size:11px;font-variant-numeric:tabular-nums}
.ff .opts{display:flex;flex-wrap:wrap;gap:8px}
.ff .opts label{position:relative;cursor:pointer}
.ff .opts input{position:absolute;opacity:0;pointer-events:none}
.ff .opts span{display:inline-block;padding:7px 14px;border:1px solid var(--ln);border-radius:999px;font-size:13px;
  color:var(--tx);transition:all .15s}
.ff .opts span em{font-style:normal;color:var(--mut);font-size:12px;margin-left:6px}
.ff .opts label:hover span{border-color:var(--mut)}
.ff .opts input:checked + span{border-color:var(--ac);background:var(--acs);color:var(--ac)}
.ff .opts input[type=checkbox] + span::before{content:"";display:inline-block;width:12px;height:12px;margin-right:7px;
  border:1.5px solid var(--mut);border-radius:3px;vertical-align:-1px}
.ff .opts input[type=checkbox]:checked + span::before{background:var(--ac);border-color:var(--ac);
  box-shadow:inset 0 0 0 2px var(--card)}
.ff input.txt{width:100%;border:0;border-bottom:1px solid var(--ln);background:transparent;color:var(--tx);
  font:inherit;padding:6px 0}
.ff input.txt:focus{outline:0;border-bottom-color:var(--ac)}
.ff input.txt::placeholder{color:var(--mut)}
.ff .foot{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:22px}
.ff .foot p{color:var(--mut);font-size:12px;margin:0}
.ff .send{border:0;background:var(--ac);color:#fff;font:600 14px/1 inherit;padding:12px 22px;border-radius:10px;cursor:pointer;
  transition:transform .1s,opacity .15s}
.ff .send:hover{opacity:.92}.ff .send:active{transform:scale(.98)}
.ff .ghost{border:0;background:transparent;color:var(--mut);font:inherit;font-size:13px;cursor:pointer;text-decoration:underline;
  text-underline-offset:3px}
.ff textarea{width:100%;height:110px;margin-top:14px;font:12px/1.4 ui-monospace,monospace;display:none;background:var(--card);
  color:var(--tx);border:1px solid var(--ln);border-radius:10px;padding:10px}
.ff .ok{color:var(--ac);font-size:13px;margin-top:10px;display:none}
@media (max-width:560px){.ff{padding:24px 16px 32px}.ff section{padding:4px 16px 6px}.ff .top{flex-direction:column}}
"""


def _fmt(v, q):
    """Liczba z odstępami tysięcy (bez odstępów dla lat)."""
    if q['max'] < 3000: return str(int(v))
    return f"{int(v):,}".replace(',', ' ')


def _pole(q, wart):
    i = html.escape(q['id']); e = html.escape
    gdy = html.escape(json.dumps(q.get('gdy') or {}, ensure_ascii=False))
    t = f'<div class="q" data-id="{i}" data-typ="{q["typ"]}" data-gdy="{gdy}">'
    if q['typ'] == 'liczba':
        v = wart if wart is not None else q['domyslna']
        rok = q['max'] < 3000
        t += (f'<div class="lab"><span>{e(q["pytanie"])}</span><span class="val">'
              f'<input type="text" inputmode="numeric" value="{_fmt(v, q)}" data-rok="{int(rok)}">'
              f'<small>{e(q.get("jednostka", ""))}</small></span></div>'
              f'<input type="range" min="{q["min"]}" max="{q["max"]}" step="{q["step"]}" value="{v}">'
              f'<div class="rng"><span>{_fmt(q["min"], q)}</span><span>{_fmt(q["max"], q)}</span></div>')
    elif q['typ'] == 'tekst':
        t += (f'<div class="lab"><span>{e(q["pytanie"])}</span></div>'
              f'<input type="text" class="txt" placeholder="{e(q.get("placeholder", ""))}" value="{e(str(wart or ""))}">')
    else:
        typ = 'checkbox' if q['typ'] == 'wiele' else 'radio'
        dom = wart if wart is not None else q['domyslna']
        dom = dom if isinstance(dom, list) else [dom]
        def opcja(o):
            opis = f'<em>{e(o["opis"])}</em>' if o['opis'] else ''
            zazn = ' checked' if o['wartosc'] in dom else ''
            return (f'<label><input type="{typ}" name="{i}" value="{e(o["wartosc"])}"{zazn}>'
                    f'<span>{e(o["etykieta"])}{opis}</span></label>')
        t += f'<div class="lab"><span>{e(q["pytanie"])}</span></div><div class="opts">' + ''.join(map(opcja, q['opcje'])) + '</div>'
    return t + '</div>'


_JS = """
<script>
(function(){
const all=document.querySelectorAll('.ff');const F=(document.currentScript&&document.currentScript.previousElementSibling&&document.currentScript.previousElementSibling.classList.contains('ff'))?document.currentScript.previousElementSibling:all[all.length-1];
const fmt=(v,rok)=>rok?String(v):Number(v).toLocaleString('pl-PL').replace(/\\u202f/g,'\\u00a0');
function fill(r){const p=(r.value-r.min)/(r.max-r.min)*100;r.style.setProperty('--p',p+'%')}
F.querySelectorAll('.q[data-typ=liczba]').forEach(q=>{const r=q.querySelector('input[type=range]'),
  v=q.querySelector('.val input'),rok=v.dataset.rok==='1';fill(r);
  r.addEventListener('input',()=>{v.value=fmt(r.value,rok);fill(r);upd()});
  v.addEventListener('change',()=>{let n=Number(v.value.replace(/[^0-9]/g,''))||0;
    n=Math.min(Number(r.max),Math.max(Number(r.min),n));r.value=n;v.value=fmt(n,rok);fill(r);upd()})});
F.querySelectorAll('.opts input').forEach(x=>x.addEventListener('change',upd));
function zbierz(wszystkie){const o={};F.querySelectorAll('.q').forEach(q=>{if(!wszystkie&&q.classList.contains('off'))return;
  const id=q.dataset.id,t=q.dataset.typ;
  if(t==='liczba')o[id]=Number(q.querySelector('input[type=range]').value);
  else if(t==='tekst')o[id]=q.querySelector('input.txt').value;
  else if(t==='wiele')o[id]=[...q.querySelectorAll('input:checked')].map(x=>x.value);
  else{const c=q.querySelector('input:checked');o[id]=c?c.value:null}});return o}
function upd(){const o=zbierz(true);F.querySelectorAll('.q').forEach(q=>{const g=JSON.parse(q.dataset.gdy||'{}');
  let ok=true;for(const k in g){const v=o[k];const hit=(g[k].length===1&&g[k][0]==='>0')?Number(v)>0:(Array.isArray(v)?v.some(x=>g[k].includes(x)):g[k].includes(v));
    const src=F.querySelector('.q[data-id="'+k+'"]');if(!hit||(src&&src.classList.contains('off')))ok=false}
  q.classList.toggle('off',!ok)});
  let n=0;F.querySelectorAll('section').forEach(s=>{const on=!!s.querySelector('.q:not(.off)');s.style.display=on?'':'none';
    s.querySelectorAll('.q').forEach(q=>q.classList.remove('pierwsze'));
    const p1=s.querySelector('.q:not(.off)');if(p1)p1.classList.add('pierwsze');
    if(on){n++;s.querySelector('.nr').textContent=String(n).padStart(2,'0')}})}
const dark=window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches;
function theme(t){F.dataset.theme=t;F.querySelectorAll('.theme button').forEach(b=>b.classList.toggle('on',b.dataset.t===t))}
F.querySelectorAll('.theme button').forEach(b=>b.addEventListener('click',()=>theme(b.dataset.t)));
theme(F.dataset.theme||(dark?'dark':'light'));
F.querySelector('.ghost').addEventListener('click',()=>{F.querySelectorAll('.q').forEach(q=>{
  const r=q.querySelector('input[type=range]');if(r){r.value=r.defaultValue;q.querySelector('.val input').value=
  fmt(r.value,q.querySelector('.val input').dataset.rok==='1');fill(r)}
  q.querySelectorAll('.opts input').forEach(x=>x.checked=x.defaultChecked)});upd()});
F.querySelector('.send').addEventListener('click',()=>{const j=JSON.stringify(zbierz(false));
  if(typeof sendPrompt==='function'){sendPrompt('Odpowiedzi do Kompasu finansowego (wywiad.py): '+j);
    const k=F.querySelector('.ok');k.style.display='block'}
  else{const a=F.querySelector('textarea');a.style.display='block';a.value=j;a.select();
    try{navigator.clipboard.writeText(j)}catch(e){}
    const k=F.querySelector('.ok');k.textContent='Skopiowano - wklej odpowiedzi w rozmowie.';k.style.display='block'}});
upd();
})();
</script>"""


def formularz(odp=None, plik=None, motyw=None):
    """Formularz HTML wszystkich pytań: suwaki z wartością na żywo, przyciski wyboru, pola wyboru.
    Pytania warunkowe chowają się i pokazują na bieżąco. Motyw jasny/ciemny (przełącznik; domyślnie
    wg ustawień systemu, `motyw='light'|'dark'` wymusza). Fragment bez <html>/<head>: działa jako widżet
    w czacie (przycisk wywołuje sendPrompt) i jako zwykła strona (JSON do skopiowania)."""
    odp = odp or {}
    motyw_attr = f' data-theme="{motyw}"' if motyw in ('light', 'dark') else ''
    T = [f'<style>{_CSS}</style>', f'<div class="ff"{motyw_attr}>',
         '<div class="top"><div><h1>Kompas finansowy – dane na start</h1>'
         '<p class="sub">Przesuń suwaki i zaznacz, co do Ciebie pasuje. Wartości startowe to punkty odniesienia, '
         'kwoty w dzisiejszych złotych. Resztę doprecyzujemy w rozmowie.</p></div>'
         '<div class="theme"><button data-t="light">Jasny</button><button data-t="dark">Ciemny</button></div></div>']
    karty_ = []
    for q in PYTANIA:
        if not karty_ or karty_[-1][0] != q['karta']: karty_.append((q['karta'], []))
        karty_[-1][1].append(q)
    for n, (tytul, qs) in enumerate(karty_, 1):
        T.append(f'<section><div class="hd"><span class="nr">{n:02d}</span><h2>{html.escape(tytul)}</h2></div>')
        T += [_pole(q, odp.get(q['id'], _dom(q, odp))) for q in qs]
        T.append('</section>')
    T.append('<div class="foot"><button class="ghost" type="button">Przywróć wartości startowe</button>'
             '<button class="send" type="button">Wyślij odpowiedzi</button></div>'
             '<div class="ok">Wysłano – za chwilę policzę plan.</div><textarea readonly></textarea></div>')
    T.append(_JS)
    txt = '\n'.join(T)
    if plik:
        with open(plik, 'w', encoding='utf-8') as f: f.write(txt)
    return txt




# --------------------------------------------------------------------------- profil z odpowiedzi

def _dzieci(tekst):
    out = []
    for s in str(tekst or '').replace(';', ',').replace(' ', ',').split(','):
        s = s.strip()
        if s.isdigit() and 1990 <= int(s) <= 2070: out.append((int(s), 7))
    return tuple(sorted(set(out)))


def _zl(x):
    return f"{x:,.0f}".replace(',', '\u00a0')


def _mi(y, mo=1):
    return y * 12 + mo - 1


def _ym(i):
    return (i // 12, i % 12 + 1)


class _Zbior:
    """Odpowiedzi + etykiety źródeł + lista założeń (wartości przyjętych bez odpowiedzi)."""

    def __init__(s, odp):
        s.odp = odp; s.zal = []; s.ostrz = []; s.zr = {}

    def g(s, k):
        q = INDEKS[k]
        if k in s.odp and s.odp[k] not in (None, ''):
            return s.odp[k]
        v = _dom(q, s.odp)
        if _dotyczy(q, s.odp) and k != 'tryb':
            s.zal.append(dict(pytanie=k, tekst=f"{q['pytanie']} -> {v if not isinstance(v, list) else ', '.join(v)}"
                              f"{(' ' + q['jednostka']) if q.get('jednostka') else ''}",
                              zrodlo='wartość odniesienia (brak odpowiedzi)'))
        return v

    def zal_(s, tekst, param, pytanie=None):
        s.zal.append(dict(pytanie=pytanie, param=param, tekst=tekst, zrodlo='założenie modelu'))


def _osoba_dochod(Z, p, rok_ur, start):
    """Ścieżka dochodu osoby: netto, PIT, forma, brutto (do ZUS), start pracy, niepewność do MC, opis."""
    g = Z.g
    etap = g(f'{p}_etap'); forma = g(f'{p}_forma'); brutto = float(g(f'{p}_brutto'))
    podatek = g(f'{p}_podatek') if forma == 'dzialalnosc' else None
    aw = g(f'{p}_awanse')
    aw = {'nie_wiem': 'rynek'}.get(aw, aw)          # odpowiedzi z v10/v11-beta
    if etap == 'praca':
        s0 = _mi(start, 1)
    else:
        s0 = _mi(int(g(f'{p}_start_pracy')), 7)
    wsp = float(g(f'{p}_wsparcie')) if etap in ('nauka', 'przerwa') else 0.0
    inc, pit, tax, brutto_zus, formy_zus = {(start, 1): wsp}, {(start, 1): 0.0}, {(start, 1): 'uop'}, {}, {}
    staz = g(f'{p}_staz') if etap == 'nauka' else 'brak'
    if staz in ('platny', 'bezplatny'):
        n = int(g(f'{p}_staz_mies')); sb = float(g(f'{p}_staz_brutto')) if staz == 'platny' else 0.0
        y_, m_ = _ym(s0)
        if sb > 0:
            i_, p_ = netto_ze_sciezki({y_: sb}, 'uop', rok_ur)
            inc[(y_, m_)] = i_[y_]; pit[(y_, m_)] = p_[y_]; brutto_zus[y_] = sb; formy_zus[y_] = 'uop'
        else:
            inc[(y_, m_)] = 0
        s0 += n
    y0, m0 = _ym(s0)
    kroki, rynek_opis = [], []
    kto = 'Twoja' if p == 'k' else 'Partnera'
    if aw == 'rynek':
        dane = Z.odp.get(f'{p}_rynek') or {}
        if dane.get('poziomy'):
            # staż: start kariery (nauka/przerwa) = 0; osoba pracująca - z pytania o staż, gdy padła odpowiedź
            st = 0 if etap in ('nauka', 'przerwa') else (
                float(Z.odp['staz']) if p == 'k' and Z.odp.get('staz') not in (None, '') else dane.get('staz_lat'))
            sr = sciezka_z_rynku(brutto, dane['poziomy'], staz_lat=st)
            kroki, rynek_opis = sr['kroki'], sr['opis']
            realny = 0.005
            Z.zal_(f"{kto} ścieżka z rynku ({g(f'{p}_zawod') or 'zawód'}): poziom dziś {sr['poziom_teraz']}; "
                   + ('; '.join(rynek_opis) or 'brak wyższego poziomu w danych')
                   + "; kwoty obniżone wg źródła (fora -20%, ankiety -15%, ogłoszenia -10%), terminy wydłużone "
                   "(fora x1,4, ankiety x1,3, ogłoszenia x1,2), między awansami +0,5% realnie rocznie do 50 lat"
                   + (f" [źródła: {dane['zrodla']}]" if dane.get('zrodla') else ''), f'inc{p.upper()}', f'{p}_awanse')
        else:
            aw = 'bez'
            Z.ostrz.append(f"Brak danych rynku dla zawodu ({kto.lower()} ścieżka): wyszukaj typowe poziomy, pensje i "
                           f"staż (WebSearch) i dopisz `{p}_rynek` do odpowiedzi - do tego czasu liczę bez awansów")
    if aw in ('wlasne', 'znam', 'mniej_wiecej'):
        kroki.append((int(g(f'{p}_awans1_lata')), float(g(f'{p}_awans1_brutto'))))
        l2 = int(g(f'{p}_awans2_lata')) if g('tryb') == 'dokladny' else 0
        if l2 > 0: kroki.append((l2, float(g(f'{p}_awans2_brutto'))))
        realny = 0.0
    elif aw == 'bez':
        realny = 0.01
        Z.zal_(f"{kto} pensja bez awansów, realnie +1% rocznie do 50 lat (ostrożnie)", f'inc{p.upper()}', f'{p}_awanse')
    sc = sciezka_awansow(y0, brutto, kroki, realny_wzrost=realny, do_roku=min(rok_ur + 50, y0 + 40))
    BR = dict(sc['brutto'])
    skoki = sc['skoki']
    # klucze: pierwszy rok pracy od miesiąca startu, kolejne od stycznia
    def klucz(y): return (y, m0) if y == y0 else y
    zmiana = g(f'{p}_zmiana') if (forma in ('uop', 'zlecenie') and g('tryb') == 'dokladny') else 'nie'
    zm_rok = int(g(f'{p}_zmiana_rok')) if zmiana == 'tak' else None
    if forma == 'dzialalnosc':
        s_b2b = sciezka_b2b((y0, m0), BR, podatek)
        inc.update(s_b2b)
        for k in s_b2b: tax[k] = podatek
        _, pp = netto_ze_sciezki(BR, podatek, rok_ur)
        for y, v in pp.items(): pit[klucz(y)] = v
        for y in BR: formy_zus[y] = 'dzialalnosc'
    else:
        BRx = {y: b for y, b in BR.items() if not zm_rok or y < zm_rok}
        ii, pp = netto_ze_sciezki(BRx, forma, rok_ur)
        for y in BRx:
            inc[klucz(y)] = ii[y]; pit[klucz(y)] = pp[y]; tax[klucz(y)] = 'uop'
            formy_zus[y] = forma
        if zm_rok:
            pod = g(f'{p}_zmiana_podatek'); prz = float(g(f'{p}_zmiana_przychod'))
            s_b2b = sciezka_b2b((zm_rok, 1), {zm_rok: prz}, pod)
            for k in list(inc):
                if (k[0] if isinstance(k, tuple) else k) >= zm_rok: inc.pop(k); pit.pop(k, None); tax.pop(k, None)
            inc.update(s_b2b)
            for k in s_b2b: tax[k] = pod
            pit[zm_rok] = netto_ze_sciezki({zm_rok: prz}, pod)[1][zm_rok]
            formy_zus[zm_rok] = 'dzialalnosc'; BR = {**BRx, zm_rok: prz}
    for y, b in BR.items(): brutto_zus[y] = b
    MC = {}
    if aw in ('mniej_wiecej', 'wlasne'): MC = dict(awans_opoznienie={0: 0.5, 12: 0.3, 24: 0.2}, dochod_sd=0.10)
    elif aw == 'rynek': MC = dict(awans_opoznienie={0: 0.4, 12: 0.35, 24: 0.25}, dochod_sd=0.10)
    elif aw == 'bez': MC = dict(dochod_sd=0.10)
    else: MC = dict(dochod_sd=0.05)
    opis = (f"start {m0:02d}.{y0}, {_zl(brutto)} zł brutto/mies. ({forma}{' ' + podatek if podatek else ''})"
            + (f"; w nauce {_zl(wsp)} zł/mies." if wsp else '')
            + (''.join(f"; {o}" for o in rynek_opis) if rynek_opis else
               ''.join(f"; awans po {l} l. do {_zl(b)} zł" for l, b in kroki))
            + ('; awanse z rynku' if aw == 'rynek' else '; bez awansów' if aw == 'bez' else '')
            + (f"; od {zm_rok} r. działalność" if zm_rok else ''))
    # skoki z własnych deklaracji wymagają potwierdzenia; z rynku są już skorygowane - tylko informacja
    potw = aw in ('wlasne', 'mniej_wiecej')
    return dict(inc=inc, pit=pit, tax=tax, BR=brutto_zus, formy=formy_zus, start=s0, MC=MC, skoki=skoki,
                potw=potw, aw=aw, opis=opis, forma=forma, podatek=podatek, zm_rok=zm_rok)


def _zasilek(os_, rok, podstawa=0.0):
    """Zasiłek macierzyński netto osoby w roku porodu (zależny od formy, etapu ZUS i zadeklarowanej podstawy)."""
    if os_['start'] > _mi(rok, 7):
        return 1000.0, 'nie pracuje przy porodzie: świadczenie rodzicielskie 1 000 zł'
    b = next((os_['BR'][k] for k in sorted(os_['BR'], reverse=True) if k <= rok), 0.0)
    forma_y = next((os_['formy'][k] for k in sorted(os_['formy'], reverse=True) if k <= rok), 'uop')
    if forma_y in ('uop', 'zlecenie'):
        z = zasilek_macierzynski('uop', brutto=b)
        return z['netto'], f'zasiłek z etatu od {_zl(b)} zł brutto'
    start_dz = _mi(os_['zm_rok'], 1) if os_['zm_rok'] else os_['start']
    mies = _mi(rok, 7) - start_dz
    etap = 'ulga_na_start' if mies < 6 else ('preferencyjny' if mies < 30 else 'duzy')
    if podstawa and etap != 'ulga_na_start':
        z = zasilek_macierzynski('dzialalnosc', etap_zus=etap, podstawa=podstawa)
        return z['netto'], f'działalność; etap ZUS: {etap}, podstawa {_zl(min(podstawa, PODSTAWA_ZUS_MAX))} zł'
    z = zasilek_macierzynski('dzialalnosc', etap_zus=etap)
    return z['netto'], f'działalność; etap ZUS: {etap}'


# typowy metraż wg liczby pokoi [założenie: przeciętne mieszkania w ofertach dużych miast]
METRAZ_POKOJE = {1: 32, 2: 46, 3: 60, 4: 75, 5: 90, 6: 105, 7: 120}
CENA_M2_ODNIESIENIA = 11000   # do szacunku metrażu, gdy osoba zna tylko cenę całkowitą [założenie]


def _mieszkanie(Z, plan):
    """Cena, metraż, pokoje i wykończenie z tego, co osoba wie: metraż x cena za m², pokoje x cena za m²
    albo cena całkowita. Brakujące wielkości są szacowane i trafiają do założeń (raz)."""
    g = Z.g; sp = g('cena_sposob'); jest = getattr(Z, '_mieszk', None)
    if jest: return jest
    park = float(g('parking')) if (plan != 'dom' and sp != 'kwota') else 0.0
    if sp == 'kwota':
        cena = float(g('cena_calkowita')); m2 = round(cena / CENA_M2_ODNIESIENIA)
        cm2 = cena / m2; pok = max(k for k, v in METRAZ_POKOJE.items() if v <= max(m2, 32))
        reno = float(g('wykonczenie_zl'))
        Z.zal_(f'Metraż ok. {m2} m² i {pok} pok. oszacowane z ceny ({_zl(CENA_M2_ODNIESIENIA)} zł/m²) - tylko do '
               'czynszu i wariantu +1 pokój', 'flat_fees', 'cena_sposob')
        opis = f'cena całkowita {_zl(cena)} zł'
    else:
        cm2 = float(g('cena_m2'))
        if sp == 'pokoje':
            pok = int(g('pokoje')); m2 = METRAZ_POKOJE.get(pok, 60)
            Z.zal_(f'{pok} pok. = ok. {m2} m² (typowy metraż)', 'flat_price', 'cena_sposob')
        else:
            m2 = float(g('metraz'))
            pok = int(Z.odp['pokoje']) if Z.odp.get('pokoje') else max(k for k, v in METRAZ_POKOJE.items() if v <= max(m2, 32))
        reno = m2 * float(g('wykonczenie_m2'))
        cena = m2 * cm2 + park
        opis = f'{m2:.0f} m² x {_zl(cm2)} zł/m²' + (f' + parking {_zl(park)} zł' if park else '')
    Z._mieszk = dict(m2=float(m2), pok=pok, cm2=cm2, cena=cena, park=park, reno=reno, opis=opis)
    return Z._mieszk


def _etykieta(os_, rynek):
    if os_['aw'] == 'znam': return f"[dane: wywiad] {os_['opis']}"
    if os_['aw'] == 'rynek':
        return f"[źródło: rynek zawodu, po korekcie; {(rynek or {}).get('zrodla', 'WebSearch')}] {os_['opis']}"
    return f"[szacunek: wywiad] {os_['opis']}"


def _buduj(odp, start=ROK):
    Z = _Zbior(dict(odp)); g = Z.g; zr = Z.zr
    tryb = g('tryb'); rok_ur = int(g('rok_urodzenia')); plec = g('plec'); gosp = g('gospodarstwo')
    para = gosp in ('para', 'rodzina'); wiek_em = 60 if plec == 'K' else 65
    K = _osoba_dochod(Z, 'k', rok_ur, start)
    zr.update(incK=_etykieta(K, Z.odp.get('k_rynek')),
              taxK='[dane: wywiad]', pitK='[szacunek: dochody.netto_ze_sciezki]')
    if K['skoki'] and K['potw']:
        Z.ostrz.append(f"Skok dochodu do potwierdzenia: {', '.join(f'{y} r. +{r:.0%} rocznie' for y, r in K['skoki'])} "
                       "(wzrost realny > 15% rocznie)")
    # emerytura K
    kap = float(g('kapital_zus')); staz = int(g('staz'))
    if kap <= 0 and staz > 0:
        kap = szacuj_kapital_zus(staz, float(g('k_brutto')) * 0.8)
        zr['init_zus'] = '[szacunek: szacuj_kapital_zus(staż, 80% obecnego brutto)] - sprawdź w PUE ZUS'
        Z.zal_(f'Kapitał w ZUS oszacowany ze stażu: {_zl(kap)} zł (sprawdź w PUE ZUS)', 'pensK', 'kapital_zus')
    zus = emerytura_zus(K['BR'], rok_ur, wiek_em, formy=K['formy'], rok_start=start, kapital_start=kap, staz_przed=staz,
                        plec=plec)
    # pieniądze i wydatki
    gotowka = float(g('gotowka')); wyd_t = float(g('wydatki_teraz')); wyd_p = float(g('wydatki_praca'))
    mt = g('mieszkanie_teraz'); kt = float(g('koszt_teraz'))
    BAZA = dict(start_year=start, birth_year=rok_ur, birth_month=6, partner=para, horizon_age=100,
                incK=K['inc'], pitK=K['pit'], taxK=K['tax'], pensK=round(zus['netto']), pensK_age=wiek_em,
                init_R=0, init_F=0, init_T=round(float(g('inwestycje'))), init_T_basis=0.9,
                init_IKE=round(float(g('ike_ikze'))), init_IKE_basis=0.9, init_cd=round(float(g('dlugi'))),
                parents=(), outsourcing=(start, start, 0), insurance=(start, start + 30, 300 if para else 150),
                rd=0.01, limits_growth=0.02, decline_age=int(g('wydatki_starosc')), creep=0.0,
                life=round(wyd_p * 0.75), hobby=round(wyd_p * 0.15), irregular=round(wyd_p * 0.10),
                health=400 if para else 200, gap=0)
    zr.update(pensK=f"[szacunek: dochody.emerytura_zus, kapitał {_zl(kap)} zł, staż {staz} lat; brutto {_zl(zus['brutto'])} zł]",
              life='[dane: wywiad - 75% wydatków po starcie pracy]', hobby='[dane: wywiad - 15% wydatków]',
              irregular='[dane: wywiad - 10% wydatków]', health='[założenie]', creep='[założenie] bez wzrostu standardu',
              insurance='[założenie] ubezpieczenia na życie', rd='[założenie] do kalibracji: analizy.py progi',
              decline_age='[dane: wywiad]', limits_growth='[szacunek: realny wzrost płac ok. 2%]')
    Z.zal_('Zdrowie 200 zł/mies. na osobę do 65 lat, potem co najmniej 900 zł; ubezpieczenia na życie '
           f"{300 if para else 150} zł/mies. przez 30 lat", 'health')
    Z.zal_('Kwoty w dzisiejszych złotych: inflacja jest w modelu (wszystko liczone realnie); drożej od inflacji rosną '
           'zdrowie (wybór w wywiadzie), a w wariantach także opłaty mieszkaniowe i ceny nieruchomości', 'infl')
    Z.zal_('Zwrot z inwestycji 4% realnie rocznie (warianty 3% i 5%), zmienność akcji 12%', 'ret')
    Z.zal_('Standard życia stały realnie (bez wzrostu); od wieku z wywiadu wydatki maleją o 1% rocznie, '
           'od 75 lat życie 90% i hobby 55%, od 85 lat 80% i 20%', 'creep')
    pr = float(g('pomoc_rodzicom'))
    if pr > 0:
        pr_od = int(g('pomoc_rodzicom_od')); pr_lat = int(g('pomoc_rodzicom_lat'))
        BAZA['parents'] = ((pr_od, pr_od + pr_lat, round(pr)),)
        Z.zal_(f'Pomoc rodzicom {_zl(pr)} zł/mies. od {pr_od} r. przez {pr_lat} lat; bez pomocy domowej', 'parents',
               'pomoc_rodzicom')
    else:
        Z.zal_('Bez pomocy rodzicom na starość i bez pomocy domowej (dopisz, jeśli planowane)', 'parents', 'pomoc_rodzicom')
    Z.zal_('Opieka po 85. roku życia: 6 500 zł/mies. na osobę x 60% prawdopodobieństwa potrzeby', 'care85')
    zr.update(parents='[dane: wywiad]' if pr > 0 else '[założenie] brak - dopytaj', outsourcing='[założenie] brak pomocy domowej',
              care85='[założenie] wartość odniesienia silnika', kid_fund='[założenie] bez odkładania na dziecko')
    # osoba K przed startem pracy: niższe wydatki
    k_start_y = _ym(K['start'])[0]
    flows = []
    if not para and k_start_y > start:
        flows.append((start, k_start_y, round(wyd_t - wyd_p)))
    # mieszkanie teraz / potem
    teraz_do = int(g('teraz_do')) if mt != 'wlasne' else None
    potem = g('potem') if mt != 'wlasne' else 'bez_zmian'
    rent = {(start, 1): kt}
    if teraz_do and potem == 'najem':
        rent[(teraz_do, 7)] = float(g('najem_koszt'))
    BAZA.update(rent=rent, rent_from=(start, 1))      # para: przed wspólnymi finansami koszt w single_cost
    zr['rent'] = '[dane: wywiad] koszt teraz' + (', potem najem' if len(rent) > 1 else '')
    if mt == 'wlasne':
        Z.zal_('Własne mieszkanie: rata i czynsz jako stały koszt; wartość mieszkania poza majątkiem modelu', 'rent',
               'koszt_teraz')
    # partner
    if para:
        G = _osoba_dochod(Z, 'g', int(g('g_rok_urodzenia')), start)
        J = int(g('wspolne_od'))
        plec_g = 'M' if plec == 'K' else 'K'
        zus_g = emerytura_zus(G['BR'], int(g('g_rok_urodzenia')), 60 if plec_g == 'K' else 65, formy=G['formy'],
                              rok_start=start, plec=plec_g)
        BAZA.update(partner_birth=(int(g('g_rok_urodzenia')), 6), partner_start=(J, 1), partner_follows=True,
                    incG=G['inc'], pitG=G['pit'], taxG=G['tax'], pensG=round(zus_g['netto']),
                    pensG_age=60 if plec_g == 'K' else 65)
        zr.update(incG=_etykieta(G, Z.odp.get('g_rynek')),
                  pensG='[szacunek: dochody.emerytura_zus ze ścieżki partnera, bez kapitału startowego]')
        Z.zal_(f'Emerytura partnera z ZUS ze ścieżki dochodu, bez dotychczasowego kapitału (płeć przyjęta: {plec_g})',
               'pensG')
        if G['skoki'] and G['potw']:
            Z.ostrz.append(f"Skok dochodu partnera do potwierdzenia: "
                           f"{', '.join(f'{y} r. +{r:.0%} rocznie' for y, r in G['skoki'])}")
        if J > start:
            # koszt all-in singla idzie za zmianą mieszkania (np. akademik -> najem)
            BAZA['single_cost'] = {k: round(wyd_t + v) for k, v in rent.items()}; BAZA['single_living'] = round(wyd_t)
            BAZA['rent_from'] = (J, 1)
            zr['single_cost'] = '[dane: wywiad] wydatki teraz + mieszkanie teraz (do wspólnych finansów)'
        # do startu pracy obojga: wydatki studenckie x2
        both = max(J, min(_ym(K['start'])[0], _ym(G['start'])[0]))
        if both > J:
            flows.append((J, both, round(2 * wyd_t - wyd_p)))
            Z.zal_(f'Od wspólnych finansów do pierwszego startu pracy ({both} r.): wydatki 2 x {_zl(wyd_t)} zł',
                   'extra_flows', 'wydatki_teraz')
        slub = g('slub')
        BAZA['wedding'] = ((int(g('slub_rok')), 6), float(g('slub_koszt'))) if slub == 'planujemy' else ((start, 1), 0)
        zr['wedding'] = '[dane: wywiad]'
    else:
        BAZA.update(wedding=((start, 1), 0))
    # rezerwa i fundusz z gotówki
    R = min(gotowka, 6 * (wyd_t + kt)); BAZA['init_R'] = round(R); reszta = gotowka - R
    # zakup
    cele = g('cele'); plan = g('plan_zakupu') if 'mieszkanie' in cele else 'nie'
    births = _dzieci(g('dzieci')) if gosp == 'rodzina' else ()
    if plan != 'nie':
        rz = int(g('rok_zakupu')); pomoc = float(g('pomoc_rodziny'))
        M = _mieszkanie(Z, plan)
        m2, pok, cm2, cena, park, reno = M['m2'], M['pok'], M['cm2'], M['cena'], M['park'], M['reno']
        if births and pok < len(births) + 1:
            Z.ostrz.append(f'{pok} pokoje przy {len(births)} dzieciach - zwykle potrzeba {len(births) + 1}; '
                           'wariant „mieszkanie +1 pokój” w tornado')
        Z.zal_('Wkład własny 20% ceny + 3% kosztów zakupu (notariusz, prowizja, PCC na rynku wtórnym 2% gdy to nie '
               'pierwsze mieszkanie)', 'flat_cash_need')
        Z.zal_(f'Czynsz i media po zakupie: {_zl(10 * m2 + 450)} zł/mies. (10 zł/m² + 450 zł)', 'flat_fees')
        Z.zal_('Ceny nieruchomości rosną realnie o 1% rocznie, także do dnia zakupu (warianty 0% i 3%)', 'prop_growth')
        if plan in ('mieszkanie', 'mieszkanie_dom'):
            BAZA.update(buy_flat=True, flat_buy=(rz, 6), flat_price=round(cena), flat_price_year=start,
                        flat_loan=round(0.8 * cena), flat_cash_need=round(0.23 * cena), flat_aid=round(pomoc),
                        flat_rate=0.065, flat_years=30, flat_fees=round(10 * m2 + 450), flat_reno=round(reno),
                        flat_reno_months=12, init_F=round(reszta),
                        flat_fund_share=0.7 if 'wiecej_ikze' in g('opcje') else 1.0)
            zr.update(flat_price=f"[dane: wywiad] {M['opis']} (ceny {start})",
                      flat_reno=f"[dane: wywiad] wykończenie {_zl(reno)} zł",
                      flat_rate='[założenie] 6,5%', flat_loan='[założenie] 80% ceny', flat_fees='[założenie]')
        else:
            BAZA.update(buy_flat=False, init_F=round(reszta))
        if plan in ('dom', 'mieszkanie_dom'):
            rd_ = rz if plan == 'dom' else int(g('rok_domu')); cd_ = cena if plan == 'dom' else float(g('cena_domu'))
            BAZA.update(buy_house=True, house=(rd_, 7), house_price=round(cd_), house_price_year=start,
                        house_upkeep=round(1500 + cd_ / 2000), house_furnish=round(0.06 * cd_), house_rate=0.065,
                        house_max_postpone=8)
            zr.update(house_price='[dane: wywiad] (ceny z roku startu)', house_upkeep='[założenie] 1 500 zł + 0,05% ceny',
                      house_furnish='[założenie] 6% ceny')
            Z.zal_(f'Utrzymanie domu {_zl(1500 + cd_ / 2000)} zł/mies.; wyposażenie 6% ceny', 'house_upkeep')
        else:
            BAZA['buy_house'] = False
    else:
        BAZA.update(buy_flat=False, buy_house=False, init_T=BAZA['init_T'] + round(reszta))
    # auta
    auta = g('auta'); n_aut = {'brak': 0, 'jedno': 1, 'dwa': 2}[auta]
    if n_aut == 0:
        BAZA.update(car_run=0, car_buys=(), car_two_from=(2200, 1))
    else:
        dwa_od = births[0] if (n_aut == 2 and births) else ((start, 1) if n_aut == 2 else (2200, 1))
        co = 8 // n_aut
        BAZA.update(car_run=800 if para else 800 * n_aut, car_two_from=dwa_od,
                    car_buys=tuple((y, 40000) for y in range(k_start_y + 1, rok_ur + 78, co)))
        if para and BAZA.get('rent_from', (start, 1)) > (start, 1):
            BAZA['car_single_from'] = (k_start_y + 1, 7)     # własne auto przed wspólnymi finansami
            Z.zal_(f'Przed wspólnymi finansami jedno auto na Twój koszt od 07.{k_start_y + 1}', 'car_single_from', 'auta')
        zr.update(car_run='[założenie] 800 zł/mies. na auto (paliwo, OC, serwis)',
                  car_buys='[założenie] używane auto 40 tys. zł co 8 lat na auto, do ok. 78 lat')
        Z.zal_('Auto: 800 zł/mies. utrzymania, używane za 40 tys. zł co 8 lat (zakup przesuwa się poza urlop '
               'macierzyński i utratę pracy)', 'car_run')
    # podróże w fazach
    pod = float(g('podroze')); pd_ = float(g('podroze_dzieci')) if gosp == 'rodzina' else pod
    pe = float(g('podroze_emerytura'))
    BAZA['trav'] = dict(couple=pod, small=pd_, school=round(pd_ * 1.15), cycle=round((pod + pe) / 2), go=pe,
                        slow=round(pe * 0.6), nogo=round(pe * 0.2))
    zr['trav'] = ('[dane: wywiad - podróże w fazach]' if tryb == 'dokladny' else
                  '[dane: wywiad - podróże teraz; fazy z mnożników]')
    if tryb != 'dokladny':
        Z.zal_('Podróże: dzieci w szkole +15%, cykl pracy - średnia z „teraz” i „po pracy”, po 75 lat 60%, po 85 lat 20%',
               'trav')
    zdr = str(g('zdrowie'))
    BAZA['health_creep_ages'] = {'0': None, '1': ((0, 0.0), (50, 0.01), (70, 0.02)),
                                 '2': ((0, 0.01), (50, 0.02), (70, 0.03))}[zdr]
    zr['health_creep_ages'] = '[dane: wywiad]'
    # dzieci
    if gosp == 'rodzina':
        kc = {'oszczednie': (1200, 1100, 1200, 1600), 'srednia': (1700, 1550, 1700, 2200),
              'wiecej': (2500, 2300, 2500, 3000)}[g('koszt_dziecka')]
        kr = g('kto_rodzi'); rodzi = kr[0]
        if kr in ('GK', 'KG') and not para: kr = rodzi
        BAZA.update(births=births, kid_cost=kc, kid_fund=0, kid_until=24, rodzi=rodzi)
        Z.zal_('Dzieci na utrzymaniu do 24 lat (studia), bez pomocy przy ich mieszkaniu', 'kid_until')
        zr.update(kid_until='[założenie] 24 lata', kid_flat_help='[założenie] brak')
        zr.update(births='[dane: wywiad]', kid_cost='[dane: wywiad - poziom kosztu dziecka]')
        if births:
            os_ = K if rodzi == 'K' else G
            pzu = float(g('podstawa_zus_urlop')) if tryb == 'dokladny' else 0.0
            zz = [_zasilek(os_, b[0], pzu) for b in births]
            BAZA['maternity'] = tuple(round(z_) for z_, _ in zz)
            zr['maternity'] = '[szacunek: dochody.zasilek_macierzynski - ' + '; '.join(o for _, o in zz) + ']'
            opis = ' / '.join(f'{b[0]}: {_zl(z_)} zł ({o})' for b, (z_, o) in zip(births, zz))
            if pzu and os_['forma'] == 'dzialalnosc' or (pzu and os_.get('zm_rok')):
                pod_ = os_['podatek'] or 'ryczalt12'
                ulga = {'ryczalt8_5': 0.085, 'ryczalt12': 0.12, 'ryczalt14': 0.14, 'liniowy': 0.19}.get(pod_, 0.12)
                for b in births:
                    y_, m_ = _ym(_mi(b[0], b[1]) - 12)
                    et = _zasilek(os_, b[0])[1].split('etap ZUS: ')[-1].split(',')[0]
                    baza_min = ZUS_ETAPY_2027.get(et, ZUS_ETAPY_2027['duzy'])['podstawa']
                    dop = max(0.0, min(pzu, PODSTAWA_ZUS_MAX) - baza_min) * SKLADKI_SPOLECZNE_DZ * (1 - ulga)
                    if dop > 0: flows.append(((y_, m_), (b[0], b[1]), round(dop)))
                Z.zal_(f'Wyższa podstawa ZUS {_zl(pzu)} zł przez 12 mies. przed każdym porodem: dopłata składek '
                       f'(po odliczeniu od podatku) w kosztach, wyższa też przyszła emerytura (nieliczona)', 'extra_flows',
                       'podstawa_zus_urlop')
            if len(kr) == 2:
                n2 = int(g('urlop_drugi_mies')); dr = G if rodzi == 'K' else K
                zz2 = [_zasilek(dr, b[0]) for b in births]
                BAZA['urlop_drugi'] = (n2, tuple(round(z_) for z_, _ in zz2))
                zr['urlop_drugi'] = '[dane: wywiad; zasiłek: ' + '; '.join(o for _, o in zz2) + ']'
                opis2 = ' / '.join(f'{b[0]}: {_zl(z_)} zł' for b, (z_, _) in zip(births, zz2))
                Z.zal_(f'Urlop: {12 - n2} mies. {"Ty" if rodzi == "K" else "partner(ka)"} ({opis}), '
                       f'potem {n2} mies. {"partner(ka)" if rodzi == "K" else "Ty"} ({opis2})', 'maternity')
            else:
                Z.zal_(f'Urlop macierzyński 12 mies.: {opis}', 'maternity')
        else:
            Z.ostrz.append('Rodzina bez lat urodzenia dzieci - dopytaj; profil bez dzieci')
    else:
        BAZA['births'] = ()
    wsp_r = float(g('wsparcie_rodziny')) if (g('k_etap') == 'praca' and tryb == 'dokladny') else 0.0
    if wsp_r > 0:
        n_w = int(g('wsparcie_mies')); y_w, m_w = _ym(_mi(start) + n_w)
        flows.append(((start, 1), (y_w, m_w), -round(wsp_r)))
        Z.zal_(f'Wsparcie rodziny {_zl(wsp_r)} zł/mies. przez {n_w} mies. (do {m_w:02d}.{y_w} bez tego miesiąca)',
               'extra_flows', 'wsparcie_rodziny')
    if flows: BAZA['extra_flows'] = tuple(flows); zr['extra_flows'] = '[dane: wywiad] wydatki przed startem pracy, wsparcie rodziny'
    # ryzyko i scenariusze
    ryz = str(g('ryzyko')); PROG = 0.88 if ryz == 'tabela' else float(ryz)
    MC = dict(K['MC'])
    if para:
        for k_, v_ in G['MC'].items(): MC[k_ + '_G'] = v_
    from fire_pl_engine import _przesun_sciezke
    def wolniej(d): return {k: round(v * 0.9) if isinstance(v, (int, float)) else v
                            for k, v in _przesun_sciezke(d, 24, start).items()}
    def szybciej(d): return {k: round(v * 1.1) if isinstance(v, (int, float)) else v for k, v in d.items()}
    ostr = dict(incK=wolniej(K['inc']), pitK=_przesun_sciezke(K['pit'], 24, start), taxK=_przesun_sciezke(K['tax'], 24, start),
                ret=0.03)
    amb = dict(incK=szybciej(K['inc']), ret=0.05)
    if para:
        ostr.update(incG=wolniej(G['inc']), pitG=_przesun_sciezke(G['pit'], 24, start),
                    taxG=_przesun_sciezke(G['tax'], 24, start))
        amb.update(incG=szybciej(G['inc']))
    SCEN = {'ostrożny': ostr, 'realistyczny': {}, 'ambitny': amb}
    OPISY = {'ostrożny': 'zmiany pensji (awanse, start) 2 lata później i o 10% niższe, zwrot 3% realnie',
             'realistyczny': 'ścieżka z wywiadu: ' + K['opis'] + (f" | partner: {G['opis']}" if para else '') +
                             ', zwrot 4% realnie',
             'ambitny': 'ścieżka z wywiadu o 10% wyżej, zwrot 5% realnie'}
    if K['aw'] == 'bez' and (not para or G['aw'] == 'bez'):
        OPISY['realistyczny'] += ' (bez awansów - ścieżka najostrożniejsza)'
    WAR = {'zwrot_3': dict(ret=0.03), 'zwrot_5': dict(ret=0.05), 'wydatki_-30%': dict(spend_mult=0.7),
           'wydatki_+30%': dict(spend_mult=1.3), 'podroze_+30%': dict(trav={k: v * 1.3 for k, v in BAZA['trav'].items()}),
           'zdrowie_+2%': dict(health_creep_ages=((0, 0.02),)), 'bez_spadku_wydatkow': dict(decline_age=None),
           'oplaty_mieszkaniowe_+1%': dict(fees_creep=0.01),
           'ceny_nieruchomosci_0%': dict(prop_growth=0.0), 'ceny_nieruchomosci_3%': dict(prop_growth=0.03)}
    if BAZA.get('buy_house'): WAR['bez_domu'] = dict(buy_house=False)
    if BAZA.get('urlop_drugi', (0, 0))[0]: WAR['urlop_bez_podzialu'] = dict(urlop_drugi=(0, 0.0))
    if BAZA.get('buy_flat'):
        WAR['najem_zamiast_zakupu'] = dict(buy_flat=False)
        M = _mieszkanie(Z, plan)
        c2 = BAZA['flat_price'] + 12 * M['cm2']
        WAR['mieszkanie_+1_pokoj'] = dict(flat_price=round(c2), flat_loan=round(0.8 * c2), flat_cash_need=round(0.23 * c2),
                                          flat_fees=round(10 * (M['m2'] + 12) + 450),
                                          flat_reno=round(M['reno'] * (M['m2'] + 12) / M['m2']))
    ZYCIE = {}
    opcje = g('opcje')
    if 'utrata_pracy' in opcje:
        ZYCIE['utrata_pracy_6m'] = dict(shocks=((K['start'] - _mi(start) + 36, 6, 'K', 0.0),))
    if 'smierc_partnera' in opcje and para:
        ZYCIE['smierc_partnera_po_20_latach'] = dict(partner_death=(start + 20, 6))
        ZYCIE['smierc_partnera_po_20_latach_polisa_500_tys'] = dict(partner_death=(start + 20, 6),
                                                                    partner_death_payout=500000)
    if 'ceny_nieruchomosci' in opcje:
        ZYCIE['ceny_nieruchomosci_3%'] = dict(prop_growth=0.03)
    if Z.ostrz:
        for o in Z.ostrz: Z.zal.append(dict(pytanie=None, param=None, tekst='UWAGA: ' + o, zrodlo='kontrola wywiadu'))
    SKOKI = [dict(kto='K', rok=y, wzrost=r) for y, r in K['skoki'] if K['potw']]
    if para: SKOKI += [dict(kto='G', rok=y, wzrost=r) for y, r in G['skoki'] if G['potw']]
    return dict(BAZA=BAZA, PROG=PROG, MC=MC, SCENARIUSZE=SCEN, OPISY_SCENARIUSZY=OPISY, WARIANTY=WAR, ZYCIE=ZYCIE,
                ZRODLA=zr, ZALOZENIA=Z.zal, SKOKI=SKOKI, BRUTTO={'K': K['BR'], **({'G': G['BR']} if para else {})})


def zalozenia(odp, start=ROK):
    """Lista „przyjmuję X” do pokazania PRZED liczeniem: wartości odniesienia (bez odpowiedzi), założenia
    modelu i uwagi (skoki dochodu, za mało pokoi). Każdy element ma `pytanie` - id pytania do zmiany."""
    return _buduj(odp, start)['ZALOZENIA']


def karty_zalozen(odp, start=ROK):
    """Karty narzędzia pytań: „Które założenia zmienić?” (pola wyboru, po 4). Zaznaczone = dopytaj."""
    z = zalozenia(odp, start); out = []
    for i in range(0, len(z), 4):
        cz = z[i:i + 4]
        if len(cz) == 1: cz = cz + [dict(tekst='Wszystkie powyższe są w porządku', pytanie=None, zrodlo='')]
        out.append(dict(tytul='Założenia', questions=[dict(
            question='Które z tych założeń zmienić? (niezaznaczone przyjmuję)', header='Założenia', multiSelect=True,
            options=[dict(label=x['tekst'][:80], description=x['zrodlo']) for x in cz])],
            elementy=cz))
    return out


def profil(odp, plik=None, start=ROK):
    """Profil .py z odpowiedzi. Zwraca tekst; z `plik` zapisuje. Liczby pochodzą z dochody.py i odpowiedzi;
    brakujące odpowiedzi to wartości odniesienia (lista ZALOZENIA w profilu)."""
    b = _buduj(odp, start)
    txt = (f'"""Profil wygenerowany przez wywiad.py ({datetime.date.today().isoformat()}, silnik {WERSJA}).\n'
           'Każda wartość ma etykietę w ZRODLA (klucze = parametry silnika). Popraw [założenie] po rozmowie\n'
           'i przelicz; nie trzymaj tego pliku w folderze skilla."""\n'
           f"WYMAGA_SILNIKA = '{WERSJA}'\n"
           f"ODPOWIEDZI = {odp!r}\n"
           + ''.join(f"{k} = {b[k]!r}\n" for k in ('BRUTTO', 'BAZA', 'PROG', 'MC', 'SCENARIUSZE', 'OPISY_SCENARIUSZY',
                                                  'WARIANTY', 'ZYCIE', 'ZRODLA', 'ZALOZENIA', 'SKOKI')))
    if plik:
        with open(os.path.expanduser(plik), 'w', encoding='utf-8') as f: f.write(txt)
    return txt


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('tryb', choices=('karty', 'formularz', 'zalozenia', 'profil'))
    a.add_argument('--odpowiedzi'); a.add_argument('--plik'); a.add_argument('--motyw', choices=('light', 'dark'))
    a.add_argument('--ile', type=int, help='ile kart zwrócić (karty)')
    x = a.parse_args(argv)
    odp = json.load(open(x.odpowiedzi, encoding='utf-8')) if x.odpowiedzi else {}
    if x.tryb == 'karty':
        print(json.dumps(karty(odp, x.ile), ensure_ascii=False, indent=1))
    elif x.tryb == 'formularz':
        t = formularz(odp, x.plik, x.motyw)
        if not x.plik: print(t)
        else: print('zapisano', x.plik)
    elif x.tryb == 'zalozenia':
        for z in zalozenia(odp): print('-', z['tekst'], f"[{z['zrodlo']}]")
        print(json.dumps(karty_zalozen(odp), ensure_ascii=False, indent=1))
    else:
        if not x.plik: sys.exit('profil wymaga --plik')
        profil(odp, x.plik); print('zapisano', x.plik)


if __name__ == '__main__':
    main()
