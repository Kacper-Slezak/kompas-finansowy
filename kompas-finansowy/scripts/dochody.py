"""dochody.py - brutto na netto (UoP, B2B, zlecenie), widelki rynkowe dowolnego zawodu, sciezki
wynagrodzen i emerytura z ZUS ze skladek. Wersja 2 (v10.0 skilla).

Modul generyczny: zadnych danych osobowych. Kwoty w zlotych nominalnych danego roku, chyba
ze napisano inaczej. Silnik `fire_pl_engine` przyjmuje dochod NETTO, wiec ten modul sluzy do
zamiany ofert i widelek rynkowych (podawanych brutto albo "na reke" na B2B) na wejscie silnika.

Zrodla parametrow podatkowych (stan 2026-12-03):
- przecietne wynagrodzenie prognozowane na 2027: 10 033 zl -> limity IKE 30 099 (3x),
  IKZE 12 039,60 (1,2x), IKZE dla dzialalnosci 18 059,40 (1,8x)
  [https://finwire.pl/artykuly/limit-ike-ikze-oipe-2027-30099-zl-12039-60-zl-wzrost-6-5-proc]
  [https://ppcg.com.pl/limity-ike-i-ikze-2027-ile-wplacisz-i-ile-zyskasz-na-pit/]
- skladki pracownika: emerytalna 9,76% + rentowa 1,5% + chorobowa 2,45% = 13,71% brutto
- zdrowotna pracownika 9% od (brutto - skladki spoleczne), nieodliczalna od PIT
- PIT skala: 12% do 120 000 zl podstawy, 32% wyzej; kwota zmniejszajaca 3 600 zl/rok
- ulga dla mlodych: PIT 0 do 85 528 zl przychodu rocznie, do 26. urodzin
- PPK pracownik 2% brutto (domyslnie wlaczony)
UWAGA: stawki skladki zdrowotnej na ryczalcie i kwoty ZUS dla dzialalnosci zmieniaja sie co rok
i w zrodlach z grudnia 2026 sie roznia - podawaj je jawnie w `zus_spoleczny` i `zdrowotna_mies`,
inaczej wynik jest tylko orientacyjny (funkcje zwracaja wtedy ostrzezenie w polu `uwagi`).
"""

# --- parametry skali podatkowej i skladek ---------------------------------------
ZUS_PRAC = 0.1371            # emerytalna + rentowa + chorobowa, czesc pracownika
ZDROW_PRAC = 0.09
KUP_MIES = 250.0             # koszty uzyskania przychodu, podstawowe (podwyzszone: 300)
KWOTA_ZMNIEJSZAJACA = 3600.0
PROG_SKALI = 120000.0
ULGA_MLODYCH_LIMIT = 85528.0
PPK_PRAC = 0.02
PRZEC_WYNAGR = {2026: 8673.0, 2027: 10033.0}   # prognozowane, do limitow IKE/IKZE
# skladka zdrowotna na ryczalcie: 9% od 60%/100%/180% przecietnego wynagrodzenia,
# progi przychodu rocznego 60 tys. i 300 tys. zl [infakt, ZUS - do weryfikacji co rok]
RYCZALT_ZDROW_MNOZNIK = ((60000, 0.60), (300000, 1.00), (float('inf'), 1.80))
# ZUS spoleczny dla dzialalnosci (duzy ZUS, z chorobowym), orientacyjnie 2026
ZUS_DZIALALNOSC_2026 = 1773.0
# Etapy ZUS dzialalnosci w 2027 r. (obwieszczenie z 3.11.2026; sprawdzone 2026-12-14: fakturownia.pl,
# norman.finance, firmove.pl): ulga na start 6 pelnych miesiecy (bez skladek spolecznych, tylko zdrowotna),
# potem preferencyjny ZUS 24 miesiace od podstawy 30% minimalnego (1 485 zl), potem duzy ZUS od 60%
# prognozowanego przecietnego (6 019,80 zl). Maly ZUS Plus (od dochodu, do 36 mies.) - poza modelem.
ZUS_ETAPY_2027 = {
    'ulga_na_start': dict(z_chorobowym=0.0, bez_chorobowego=0.0, podstawa=0.0, miesiecy=6),
    'preferencyjny': dict(z_chorobowym=469.85, bez_chorobowego=433.47, podstawa=1485.0, miesiecy=24),
    'duzy': dict(z_chorobowym=2052.15, bez_chorobowego=1904.66, podstawa=6019.80, miesiecy=None),
}
ZDROW_MIN_2027 = 445.50          # minimalna skladka zdrowotna (skala, liniowy) od lutego 2027 (9% x 4 950 zl)
ZDROW_LINIOWY = 0.049            # liniowy: 4,9% dochodu, nie mniej niz minimalna
# Zasilek macierzynski (sprawdzone 2026-12-14: ifirma.pl, poradnikprzedsiebiorcy.pl): 81,5% podstawy przez caly
# okres (wariant jednolity) albo 100% przez 6 mies. i 70% dalej; podstawa = przychod/podstawa skladek pomniejszona
# o 13,71%. Na dzialalnosci tylko z dobrowolnym chorobowym; przy uldze na start albo bez chorobowego -
# swiadczenie rodzicielskie 1 000 zl/mies. przez 52 tygodnie. Przyklad 2026: preferencyjny 1 013,97 zl,
# duzy ZUS 3 974,85 zl (ebook ifirma.pl).
SWIADCZENIE_RODZICIELSKIE = 1000.0
# Umowa zlecenie: te same stawki skladek co etat, ale KUP to 20% przychodu po skladkach
# spolecznych (a nie kwota ryczaltowa) i nie ma PPK. Uczen lub student do 26. roku zycia
# jest zwolniony ze skladek ZUS w calosci - zostaje sam PIT (i ulga dla mlodych).
KUP_ZLECENIE = 0.20
# Dzialalnosc nierejestrowana. Od 2026 r. limit liczy sie KWARTALNIE i wynosi 225%
# minimalnego wynagrodzenia (wczesniej 75% miesiecznie) [zrodlo, sprawdzone 2026-12-03:
# bezprawnik.pl, interia.pl, pitax.pl]. Minimalne wynagrodzenie 2027: 4 950 zl (projekt).
MIN_WYNAGRODZENIE = {2026: 4806.0, 2027: 4950.0}
NIEREJESTROWANA_MNOZNIK_KWARTAL = 2.25


def _pit_skala(podstawa_roczna):
    """PIT wg skali od podstawy rocznej, po kwocie zmniejszajacej (nie moze zejsc ponizej 0)."""
    if podstawa_roczna <= PROG_SKALI:
        p = 0.12 * podstawa_roczna
    else:
        p = 0.12 * PROG_SKALI + 0.32 * (podstawa_roczna - PROG_SKALI)
    return max(0.0, p - KWOTA_ZMNIEJSZAJACA)


def netto_uop(brutto_mies, ulga_mlodych=False, ppk=PPK_PRAC, kup=KUP_MIES, mies_ulgi=12):
    """Netto z umowy o prace. Zwraca slownik z rozbiciem.

    brutto_mies  - wynagrodzenie brutto miesiecznie (ze stalymi dodatkami)
    ulga_mlodych - czy obowiazuje ulga dla mlodych (PIT 0 do limitu rocznego)
    mies_ulgi    - ile miesiecy w roku ulga faktycznie obowiazuje (26. urodziny w trakcie roku)

    Zwraca SREDNIA ROCZNA netto (PIT rozlozony na 12 miesiecy), nie kwote z konkretnego miesiaca.
    Przyklad kontrolny (15 000 zl brutto): bez ulgi czesc podstawy rocznej przekracza 120 tys. zl
    i wpada w 32%; z ulga dla mlodych pierwsze miesiace sa bez PIT, a po wyczerpaniu limitu 85 528 zl
    przychodu PIT wraca - dlatego funkcja zwraca srednia roczna, a nie kwote z jednego miesiaca.
    """
    b = float(brutto_mies)
    spol = b * ZUS_PRAC
    zdrow = (b - spol) * ZDROW_PRAC
    ppk_kw = b * ppk
    przychod_rok = b * 12
    # ulga dla mlodych zwalnia przychod do limitu; przychod objety ulga NIE wchodzi do podstawy
    # i nie zuzywa progu 120 tys. zl, a przypisane mu skladki i KUP nie sa odliczane (proporcjonalnie)
    objety_ulga = min(przychod_rok * mies_ulgi / 12, ULGA_MLODYCH_LIMIT) if ulga_mlodych else 0.0
    opodatkowany = max(0.0, przychod_rok - objety_ulga)
    udzial = opodatkowany / przychod_rok if przychod_rok else 0.0
    podstawa_rok = max(0.0, opodatkowany - spol * 12 * udzial - kup * 12 * udzial)
    pit_m = _pit_skala(podstawa_rok) / 12
    return dict(brutto=b, zus=spol, zdrowotna=zdrow, pit=pit_m, ppk=ppk_kw,
                netto=b - spol - zdrow - pit_m - ppk_kw,
                podstawa_roczna=podstawa_rok, objety_ulga=objety_ulga,
                koszt_pracodawcy=b * (1 + 0.0976 + 0.065 + 0.0167 + 0.0245 + 0.001 + 0.015),
                uwagi=[])


def zdrowotna_ryczalt(przychod_roczny, rok=2027):
    """Miesieczna skladka zdrowotna na ryczalcie wg progu przychodu."""
    pw = PRZEC_WYNAGR.get(rok, PRZEC_WYNAGR[2027])
    for prog, mn in RYCZALT_ZDROW_MNOZNIK:
        if przychod_roczny <= prog:
            return 0.09 * mn * pw
    return 0.09 * RYCZALT_ZDROW_MNOZNIK[-1][1] * pw


RYCZALT_STAWKI = {'ryczalt8_5': 0.085, 'ryczalt12': 0.12, 'ryczalt14': 0.14}


def zus_dzialalnosc(etap='duzy', chorobowe=True):
    """Miesieczne skladki spoleczne na dzialalnosci w 2027 r. wg etapu: 'ulga_na_start', 'preferencyjny',
    'duzy'. `chorobowe` - dobrowolne; bez niego nie ma zasilku chorobowego ani macierzynskiego."""
    if etap not in ZUS_ETAPY_2027:
        raise ValueError(f"etap ZUS: {', '.join(ZUS_ETAPY_2027)}")
    e = ZUS_ETAPY_2027[etap]
    return e['z_chorobowym'] if chorobowe else e['bez_chorobowego']


def netto_b2b(przychod_mies, forma='ryczalt12', koszty_mies=0.0, zus_spoleczny=None,
              zdrowotna_mies=None, rok=2027, etap_zus='duzy', chorobowe=True):
    """Netto z dzialalnosci. `forma`: 'ryczalt8_5', 'ryczalt12', 'ryczalt14' (uslugi medyczne, PKWiU 86),
    'liniowy', 'skala_b2b'. Skladki spoleczne: jawnie `zus_spoleczny` albo z etapu ZUS (`etap_zus`:
    'ulga_na_start' / 'preferencyjny' / 'duzy', kwoty 2027).

    Ryczalt: podatek od przychodu pomniejszonego o skladki spoleczne i o 50% zdrowotnej.
    Liniowy/skala: podatek od dochodu (przychod - koszty - skladki spoleczne); zdrowotna 4,9% (liniowy)
    albo 9% (skala) dochodu, nie mniej niz minimalna 445,50 zl (2027).
    """
    uwagi = []
    p = float(przychod_mies)
    roczny = p * 12
    if zus_spoleczny is None:
        zus_spoleczny = zus_dzialalnosc(etap_zus, chorobowe)
    if zdrowotna_mies is None:
        if forma.startswith('ryczalt'):
            zdrowotna_mies = zdrowotna_ryczalt(roczny, rok)
        else:
            st = ZDROW_LINIOWY if forma == 'liniowy' else 0.09
            zdrowotna_mies = max(st * (p - koszty_mies - zus_spoleczny), ZDROW_MIN_2027)
        uwagi.append('skladka zdrowotna oszacowana z progow - stawki zmieniaja sie co rok, podaj jawnie')
    if forma in RYCZALT_STAWKI:
        podstawa = max(0.0, p - zus_spoleczny - 0.5 * zdrowotna_mies)
        podatek = RYCZALT_STAWKI[forma] * podstawa
    elif forma == 'liniowy':
        podstawa = max(0.0, p - koszty_mies - zus_spoleczny)
        podatek = 0.19 * podstawa
    elif forma == 'skala_b2b':
        podstawa = max(0.0, p - koszty_mies - zus_spoleczny)
        podatek = _pit_skala(podstawa * 12) / 12
    else:
        raise ValueError(f"nieznana forma '{forma}'")
    netto = p - koszty_mies - zus_spoleczny - zdrowotna_mies - podatek
    return dict(przychod=p, zus=zus_spoleczny, zdrowotna=zdrowotna_mies, podatek=podatek,
                koszty=koszty_mies, netto=netto, etap_zus=etap_zus, uwagi=uwagi)


def sciezka_b2b(start, przychod, forma='ryczalt12', koszty_mies=0.0, ulga_na_start=True, preferencyjny=True,
                chorobowe=True, do_roku=None):
    """Netto z dzialalnosci {(rok, mies): netto} z etapami ZUS od dnia startu: ulga na start (6 mies.),
    preferencyjny (24 mies.), duzy ZUS. `przychod` - {rok: przychod mies.} (wartosc do kolejnego klucza).
    Wynik wklada sie do incK/incG; razem z nim taxK = {start: forma}."""
    y0, m0 = start
    i0 = y0 * 12 + m0 - 1
    etapy = []
    if ulga_na_start: etapy.append(('ulga_na_start', 6))
    if preferencyjny: etapy.append(('preferencyjny', 24))
    granice = [(i0, 'ulga_na_start' if ulga_na_start else ('preferencyjny' if preferencyjny else 'duzy'))]
    k = i0
    for i, (e, n) in enumerate(etapy):
        k += n
        nast = etapy[i + 1][0] if i + 1 < len(etapy) else 'duzy'
        granice.append((k, nast))
    klucze = sorted(przychod)
    for y in klucze:
        granice.append((max(i0, y * 12), None))
    out = {}
    for idx in sorted({g[0] for g in granice}):
        etap = [e for (g, e) in granice if e and g <= idx][-1]
        y = idx // 12
        pr = next((przychod[k_] for k_ in reversed(klucze) if k_ <= y), przychod[klucze[0]])
        out[(y, idx % 12 + 1)] = round(netto_b2b(pr, forma, koszty_mies, etap_zus=etap, chorobowe=chorobowe)['netto'])
    if do_roku: out = {k_: v for k_, v in out.items() if k_[0] <= do_roku}
    return out


PODSTAWA_ZUS_MAX = 25083   # 250% prognozowanego przeciętnego 2027 (10 033 zł) [źródło: GUS/MF; do sprawdzenia co rok]
SKLADKI_SPOLECZNE_DZ = 0.3409  # emerytalna 19,52 + rentowa 8 + chorobowa 2,45 + wypadkowa 1,67 + FP 2,45 [%]


def zasilek_macierzynski(forma='uop', brutto=None, etap_zus='duzy', chorobowe=True, wariant='81.5', podstawa=None):
    """Zasilek macierzynski netto zl/mies. (srednio przez 12 mies.) do parametru `maternity` silnika.

    forma   - 'uop' (podstawa: brutto - 13,71%) albo 'dzialalnosc' (podstawa skladek z etapu ZUS)
    wariant - '81.5' (81,5% przez caly rok) albo '100/70' (100% przez 6 mies., 70% przez kolejne 6)
    Bez chorobowego albo na uldze na start: swiadczenie rodzicielskie 1 000 zl. PIT 12% z kwota
    zmniejszajaca 300 zl/mies. (zasilek jako jedyny dochod - przyblizenie)."""
    if forma == 'uop':
        if brutto is None: raise ValueError('zasilek z etatu wymaga brutto')
        podstawa = brutto * (1 - ZUS_PRAC)
    else:
        if not chorobowe or etap_zus == 'ulga_na_start':
            return dict(netto=SWIADCZENIE_RODZICIELSKIE, brutto=SWIADCZENIE_RODZICIELSKIE,
                        uwagi=['bez chorobowego / ulga na start: swiadczenie rodzicielskie 1 000 zl przez 52 tyg.'])
        # podstawa zadeklarowana dobrowolnie wyżej przez 12 mies. przed porodem (zasiłek ze średniej 12 mies.;
        # górna granica 250% prognozowanego przeciętnego, ZUS bada, czy pasuje do przychodu)
        podstawa = max(ZUS_ETAPY_2027[etap_zus]['podstawa'], min(podstawa or 0, PODSTAWA_ZUS_MAX)) * (1 - ZUS_PRAC)
    sr = 0.815 if wariant == '81.5' else (1.0 + 0.7) / 2
    br = sr * podstawa
    netto = br - max(0.0, 0.12 * br - 300.0)
    uw = [] if forma == 'uop' else ['wymaga dobrowolnego chorobowego przez 90 dni przed porodem']
    if netto < SWIADCZENIE_RODZICIELSKIE:
        netto = SWIADCZENIE_RODZICIELSKIE; uw.append('wyrownanie do kwoty swiadczenia rodzicielskiego')
    return dict(netto=round(netto, 2), brutto=round(br, 2), uwagi=uw)


# --- rynek: widelki brutto UoP wg poziomu (zl/mies., ceny 2026) -----------------
# Zrodla (sprawdzone 2026-12-03, rozbieznosci miedzy portalami sa duze - dlatego p10/p50/p90):
#   solid.jobs (dane XI 2026): mediana UoP 17 519 brutto; regular 20 440-24 680 i senior
#       24 470-29 080 to widelki B2B netto [https://solid.jobs/praca/devops]
#   eitt.pl: mid 18 000-25 000 brutto UoP; stawki SRE 200-280 zl/h
#       [https://eitt.pl/baza-wiedzy/devops-engineer-zarobki-polska-2026/]
#   freenance.io: senior 21 000-30 000 brutto UoP, SRE 22 000-38 000 netto B2B (mid-senior)
#       [https://freenance.io/zarobki/zarobki-w-it-polska-2026/]
#   smartways.io: senior z certyfikatami chmurowymi 30 000-42 000 B2B (deklaracja firmy
#       rekrutacyjnej, nie badanie) [https://smartways.io/zlec-rekrutacje-specjalisty/devops-engineer-3/]
# Nie znaleziono osobnego raportu placowego dla SRE/Platform Engineer z podzialem mid/senior,
# wiec p50 dla senior i staff jest szacunkiem z przeciecia powyzszych zrodel.
def netto_zlecenie(brutto_mies, ulga_mlodych=False, chorobowe=True, student=False,
                   mies_ulgi=12):
    """Netto z umowy zlecenia. `student=True` (uczen/student do 26 lat) znosi skladki ZUS
    w calosci. `chorobowe` to skladka dobrowolna (2,45%) - bez niej nie ma zasilku chorobowego.
    Zwraca te same pola co netto_uop, zeby dalo sie je porownywac wprost."""
    przychod_rok = brutto_mies * 12
    if student:
        spol = zdrow = 0.0
    else:
        stawka = 0.0976 + 0.015 + (0.0245 if chorobowe else 0.0)
        spol = brutto_mies * stawka
        zdrow = (brutto_mies - spol) * ZDROW_PRAC
    objety_ulga = min(przychod_rok * mies_ulgi / 12, ULGA_MLODYCH_LIMIT) if ulga_mlodych else 0.0
    opodatkowany = max(0.0, przychod_rok - objety_ulga)
    udzial = opodatkowany / przychod_rok if przychod_rok else 0.0
    po_spol = max(0.0, opodatkowany - spol * 12 * udzial)
    podstawa_rok = po_spol * (1 - KUP_ZLECENIE)        # KUP 20% liczony po skladkach spolecznych
    pit_m = _pit_skala(podstawa_rok) / 12
    return dict(brutto=brutto_mies, zus=spol, zdrowotna=zdrow, pit=pit_m, ppk=0.0,
                netto=brutto_mies - spol - zdrow - pit_m,
                podstawa_roczna=podstawa_rok, objety_ulga=objety_ulga,
                koszt_zleceniodawcy=brutto_mies * (1 + (0.0 if student else 0.2048)),
                uwagi=('student do 26 lat: bez ZUS' if student else
                       'bez chorobowego: brak zasilku' if not chorobowe else ''))


def limit_nierejestrowana(rok=2027):
    """Kwartalny i roczny limit przychodu dzialalnosci nierejestrowanej (225% minimalnej)."""
    mw = MIN_WYNAGRODZENIE.get(rok, MIN_WYNAGRODZENIE[max(MIN_WYNAGRODZENIE)])
    kwartal = mw * NIEREJESTROWANA_MNOZNIK_KWARTAL
    return dict(minimalne=mw, kwartal=kwartal, rok=kwartal * 4, miesiac_srednio=kwartal / 3)


def netto_nierejestrowana(przychod_mies, koszty_mies=0.0, rok=2027, inny_dochod_rok=0.0):
    """Netto z dzialalnosci nierejestrowanej: bez ZUS i bez skladki zdrowotnej, PIT wg skali
    od dochodu (przychod minus koszty), laczony z innymi dochodami ze skali. Zwraca tez
    informacje, czy miesieczny przychod miesci sie w limicie kwartalnym."""
    lim = limit_nierejestrowana(rok)
    dochod_rok = max(0.0, (przychod_mies - koszty_mies)) * 12
    pit_lacznie = _pit_skala(dochod_rok + inny_dochod_rok)
    pit_bez = _pit_skala(inny_dochod_rok)
    pit_m = max(0.0, pit_lacznie - pit_bez) / 12
    miesci = przychod_mies * 3 <= lim['kwartal'] + 1e-9
    return dict(przychod=przychod_mies, koszty=koszty_mies, zus=0.0, zdrowotna=0.0, pit=pit_m,
                netto=przychod_mies - koszty_mies - pit_m,
                limit_kwartalny=lim['kwartal'], miesci_sie_w_limicie=miesci,
                uwagi='' if miesci else
                      f"przekroczenie limitu {lim['kwartal']:,.2f} zl/kwartal - 7 dni na CEIDG")

# Widelki to dane RYNKOWE jednego zawodu i chwili - nie ma uniwersalnych. Dla kazdej osoby sprawdz
# WebSearch widelki jej zawodu, poziomu i miasta (raporty placowe, ogloszenia, GUS) i podaj je jako
# `widelki={'poziom': (p10, p50, p90), ...}` - poziomy moga sie nazywac dowolnie (np. 'stazysta',
# 'specjalista', 'kierownik' albo 'rezydent', 'specjalista'). Ponizszy slownik to TYLKO przyklad jednego
# zawodu (IT/DevOps, 2026-12-03), zostawiony do testow i jako wzor formatu.
WIDELKI = {
    'it_devops': dict(
        uop={'junior': (9000, 11500, 14000), 'mid': (16000, 20000, 25000),
             'senior': (21000, 25000, 30000), 'staff': (27000, 32000, 40000)},
        b2b={'junior': (8000, 10000, 12500), 'mid': (15000, 19000, 24000),
             'senior': (20000, 25000, 32000), 'staff': (28000, 33000, 42000)},
        zrodla='solid.jobs, eitt.pl, freenance.io, smartways.io (2026-12-03)', typ='ogloszenia'),
}
# Typ zrodla widelek (v11). Ogloszenia i benchmarki portali pokazuja zwykle stawki ofert (czesto gorne),
# a nie mediane wyplat - domyslnie mnozy sie je przez 0,9 [zalozenie, do sprawdzenia z GUS / raportem placowym].
KOREKTA_ZRODLA = {'mediana': 1.0, 'gus': 1.0, 'umowa': 1.0, 'ogloszenia': 0.9, 'deklaracja': 0.85, 'forum': 0.8}
# Tempo awansow z relacji ludzi (fora, Reddit, wpisy, ankiety portali) jest zawyzone: chwala sie ci, ktorym
# poszlo szybko (efekt przezycia). Lata do kolejnego poziomu mnozy sie przez ponizszy wspolczynnik
# [zalozenie: ostroznie, do zmiany, gdy sa dane z raportu placowego o stazu na poziomie].
ROZCIAGNIECIE_TERMINOW = {'mediana': 1.1, 'gus': 1.1, 'umowa': 1.0, 'ogloszenia': 1.2, 'deklaracja': 1.3, 'forum': 1.4}
# GUS: prognozowane przecietne wynagrodzenie 2027 10 033 zl brutto - punkt odniesienia dla kazdego
# zawodu, gdy brak lepszych danych (mediana jest nizsza od sredniej o ok. 15-20%).
WIDELKI_UOP_BRUTTO = WIDELKI['it_devops']['uop']       # zgodnosc wstecz (v9.x)
WIDELKI_B2B_NETTO = WIDELKI['it_devops']['b2b']
POZIOMY = tuple(WIDELKI_UOP_BRUTTO)


def _widelki(forma, zawod, widelki):
    if widelki is not None:
        return widelki
    if zawod not in WIDELKI:
        raise ValueError(f"brak widelek dla zawodu '{zawod}' - sprawdz rynek (WebSearch) i podaj widelki="
                         "{'poziom': (p10, p50, p90)}")
    return WIDELKI[zawod]['uop' if forma == 'uop' else 'b2b']


def netto_z_poziomu(poziom, kwantyl='p50', forma='uop', zawod='it_devops', widelki=None, zrodlo=None, **kw):
    """Netto miesieczne dla poziomu rynkowego i kwantyla ('p10'/'p50'/'p90').
    `widelki` - wlasne widelki zawodu osoby {poziom: (p10, p50, p90)}: brutto dla UoP, netto dla B2B.
    `zrodlo` - typ zrodla widelek ('mediana', 'gus', 'umowa', 'ogloszenia', 'deklaracja'): ogloszenia
    i deklaracje sa korygowane w dol (KOREKTA_ZRODLA). Domyslnie typ z WIDELKI albo 'ogloszenia'."""
    i = {'p10': 0, 'p50': 1, 'p90': 2}[kwantyl]
    w = _widelki(forma, zawod, widelki)
    if poziom not in w:
        raise ValueError(f"poziom '{poziom}' nie wystepuje w widelkach ({', '.join(w)})")
    if zrodlo is None:
        zrodlo = WIDELKI.get(zawod, {}).get('typ', 'ogloszenia') if widelki is None else 'ogloszenia'
    kor = KOREKTA_ZRODLA[zrodlo]
    if forma == 'uop':
        return netto_uop(w[poziom][i] * kor, **kw)['netto']
    return w[poziom][i] * kor      # widelki B2B sa juz "na reke"


def sciezka_netto(awanse, kwantyl='p50', forma='uop', start_year=2027, do_roku=2047,
                  realny_wzrost=0.0, zawod='it_devops', widelki=None, zrodlo=None, **kw):
    """Slownik {rok: netto} do parametru `incK`/`incG` silnika.

    awanse - {rok: poziom}, np. {2027: 'junior', 2029: 'mid', 2032: 'senior'} (nazwy poziomow z widelek)
    realny_wzrost - realny wzrost stawek rynkowych na poziomie (0,0 = ostroznie, bez wzrostu)
    """
    out = {}
    biezacy = None
    for y in range(start_year, do_roku + 1):
        if y in awanse:
            biezacy = awanse[y]
        if biezacy is None:
            continue
        if y in awanse or not out:
            baza = netto_z_poziomu(biezacy, kwantyl, forma, zawod=zawod, widelki=widelki, zrodlo=zrodlo, **kw)
            out[y] = round(baza * (1 + realny_wzrost) ** (y - start_year))
    return out


def sciezka_awansow(start_rok, brutto_teraz, kroki=(), realny_wzrost=0.0, do_roku=None):
    """Sciezka brutto {rok: brutto} z obecnej pensji i krokow awansu potwierdzonych przez osobe.

    kroki          - [(lat_od_poprzedniego_kroku, brutto_po_awansie), ...], np. [(3, 12000), (4, 15000)]:
                     terminy i kwoty z widelek zawodu (mediana, nie gorna granica ogloszen) i oceny osoby
    realny_wzrost  - realny wzrost plac miedzy awansami (np. 0,01 = 1% rocznie; 0 = ostroznie)
    Zwraca tez `skoki`: kroki, w ktorych realny wzrost przekracza 15% rocznie (do potwierdzenia).
    """
    out = {start_rok: round(brutto_teraz)}
    y, b = start_rok, float(brutto_teraz)
    skoki = []
    for lat, nowe in kroki:
        if lat <= 0: raise ValueError('kroki: lata do awansu musza byc dodatnie')
        roczny = (nowe / b) ** (1 / lat) - 1 if b > 0 else 0.0
        if roczny > 0.15: skoki.append((y + lat, round(roczny, 3)))
        if realny_wzrost:
            for k in range(1, lat): out[y + k] = round(b * (1 + realny_wzrost) ** k)
        y += lat; b = float(nowe)
        out[y] = round(b)
    if realny_wzrost and do_roku:
        for k in range(y + 1, do_roku + 1): out[k] = round(b * (1 + realny_wzrost) ** (k - y))
    return dict(brutto=out, skoki=skoki)


def sciezka_z_rynku(brutto_teraz, poziomy, staz_lat=None):
    """Kroki awansu z danych rynku dla zawodu, po korekcie na chwalenie sie (v11).

    poziomy - lista slownikow z WebSearch, od najnizszego poziomu:
              {'nazwa': 'mid', 'lata': 3, 'brutto': 20000, 'zrodlo': 'forum'}
              lata   - typowy staz pracy (lata od startu kariery), od ktorego ludzie podaja ten poziom
              brutto - typowa pensja na poziomie (mediana albo srodek widelek), brutto/mies.
              zrodlo - 'mediana' / 'gus' (raport placowy), 'ogloszenia', 'deklaracja' (ankiety), 'forum'
    staz_lat - lata pracy osoby dzis (0 = start kariery); None = poziom ustalany z obecnej pensji
    Kwoty * KOREKTA_ZRODLA, lata * ROZCIAGNIECIE_TERMINOW; kilka zrodel dla jednej nazwy poziomu = srednia. Zwraca dict(kroki=[(lat, brutto)], opis=[...],
    poziom_teraz=nazwa); kroki wchodza do sciezka_awansow()."""
    if not poziomy:
        return dict(kroki=[], opis=[], poziom_teraz=None)
    grupy = {}                       # kilka źródeł dla jednego poziomu -> średnia po korekcie
    for p in poziomy:
        zr = p.get('zrodlo', 'forum')
        if zr not in KOREKTA_ZRODLA: raise ValueError(f"nieznane zrodlo '{zr}' ({', '.join(KOREKTA_ZRODLA)})")
        grupy.setdefault(p.get('nazwa', '?'), []).append(
            (float(p['lata']) * ROZCIAGNIECIE_TERMINOW[zr], float(p['brutto']) * KOREKTA_ZRODLA[zr], zr))
    pz = [dict(nazwa=n, lata=sum(x[0] for x in g) / len(g), brutto=sum(x[1] for x in g) / len(g),
               zrodlo='+'.join(sorted({x[2] for x in g}))) for n, g in grupy.items()]
    pz.sort(key=lambda p: p['lata'])
    if staz_lat is not None:         # poziom ze stażu, nie z pensji (ktoś może zarabiać ponad medianę juniora)
        t0 = float(staz_lat)
        teraz = max([i for i, p in enumerate(pz) if p['lata'] <= t0 + 1e-9] or [0])
    else:
        teraz = max([i for i, p in enumerate(pz) if p['brutto'] <= brutto_teraz * 1.05] or [0])
        t0 = pz[teraz]['lata']
    kroki, opis, b, t = [], [], float(brutto_teraz), t0
    for p in pz[teraz + 1:]:
        if p['brutto'] <= b * 1.02:      # poziom nie daje podwyzki wzgledem obecnej pensji - pomin
            continue
        lat = max(1, round(p['lata'] - t))
        kroki.append((lat, round(p['brutto'])))
        opis.append(f"{p['nazwa']} po {lat} l. ({round(p['brutto']):,} zł; źródło: {p['zrodlo']})".replace(',', ' '))
        b, t = p['brutto'], t + lat
    return dict(kroki=kroki, opis=opis, poziom_teraz=pz[teraz]['nazwa'])


def netto_ze_sciezki(brutto, forma='uop', rok_urodzenia=None, koszty_mies=0.0, etap_zus='duzy'):
    """{rok: brutto} -> ({rok: netto}, {rok: krancowa stawka PIT}) z ulga dla mlodych do 26 lat (UoP, zlecenie)
    i forma zatrudnienia ('uop', 'zlecenie', 'ryczalt8_5', 'ryczalt12', 'ryczalt14', 'liniowy', 'skala_b2b')."""
    inc, pit = {}, {}
    for y, b in brutto.items():
        rr = y if not isinstance(y, tuple) else y[0]
        mlody = rok_urodzenia is not None and rr - rok_urodzenia < 26
        if forma in ('uop', 'zlecenie'):
            f = netto_uop if forma == 'uop' else netto_zlecenie
            n = f(b, ulga_mlodych=mlody)
            inc[y] = round(n['netto'])
            pit[y] = 0.0 if (mlody and b * 12 <= ULGA_MLODYCH_LIMIT) else (0.32 if n['podstawa_roczna'] > PROG_SKALI else 0.12)
        else:
            inc[y] = round(netto_b2b(b, forma, koszty_mies, etap_zus=etap_zus)['netto'])
            pit[y] = {'liniowy': 0.19, 'skala_b2b': 0.12}.get(forma, RYCZALT_STAWKI.get(forma, 0.12))
    return inc, pit


def rozklad_sciezek(awanse, forma='uop', **kw):
    """Trzy scieki: p10 / p50 / p90 dla tego samego planu awansow."""
    return {k: sciezka_netto(awanse, k, forma, **kw) for k in ('p10', 'p50', 'p90')}


# --- emerytura z ZUS ze skladek -----------------------------------------------------
# Zrodla (sprawdzone 2026-12-13):
#   GUS, komunikat z 25.03.2026 (obowiazuje 1.04.2026-31.03.2027): srednie dalsze trwanie zycia
#       60 lat - 268,9 mies., 65 lat - 222,7 mies. (rok wczesniej 266,4 i 220,8)
#       [https://stat.gov.pl/sygnalne/komunikaty-i-obwieszczenia/lista-komunikatow-i-obwieszczen/komunikat-w-sprawie-tablicy-sredniego-dalszego-trwania-zycia-kobiet-i-mezczyzn,285,14.html]
#   ZUS: najnizsza emerytura od 1.03.2026: 1 978,49 zl brutto (wymaga stazu 20 lat kobiety, 25 lat mezczyzni)
#       [https://api.sejm.gov.pl/eli/acts/MP/2026/220/text.pdf]
#   Skladka emerytalna 19,52% podstawy (po polowie pracownik i pracodawca): 12,22% konto, 7,3% subkonto;
#       roczny limit podstawy 30-krotnosc prognozowanego przecietnego wynagrodzenia (2027: 300 990 zl).
#   Dzialalnosc (duzy ZUS): podstawa min. 60% prognozowanego przecietnego wynagrodzenia (2027: 6 019,80 zl).
#   Kapital i subkonto sa waloryzowane (fundusz plac, PKB) - w kwotach realnych ok. realnego wzrostu plac.
TRWANIE_ZYCIA_2026 = {60: 268.9, 65: 222.7}
EMERYTURA_MIN_2026 = 1978.49
SKLADKA_EMERYTALNA = 0.1952
LIMIT_30X_2027 = 30 * 10033.0
PODSTAWA_DZIALALNOSC_2027 = 0.60 * 10033.0


def trwanie_zycia(wiek, rok=2026, wzrost_mies_rok=1.0):
    """Srednie dalsze trwanie zycia (mies.) wg tablicy GUS 2026, interpolowane liniowo miedzy 60 a 65 lat
    i ekstrapolowane poza ten zakres [szacunek]. `wzrost_mies_rok` - o ile miesiecy rosnie co rok
    (2024->2025 i 2025->2026: +1,9 mies. dla 65 lat; domyslnie ostroznie 1,0 [zalozenie])."""
    a60, a65 = TRWANIE_ZYCIA_2026[60], TRWANIE_ZYCIA_2026[65]
    t = a60 + (a65 - a60) * (wiek - 60) / 5
    return max(60.0, t + wzrost_mies_rok * max(0, rok - 2026))


def emerytura_zus(brutto, rok_urodzenia, wiek_emerytalny=65, formy=None, do_roku=None, rok_start=2027,
                  kapital_start=0.0, staz_przed=0, waloryzacja=0.015, wzrost_trwania=1.0, plec='M',
                  podstawa_dzialalnosc=PODSTAWA_DZIALALNOSC_2027):
    """Emerytura z ZUS (system zdefiniowanej skladki) w zlotych realnych z roku startu.

    brutto         - {rok: brutto miesieczne} ze sciezki dochodu (wartosc obowiazuje do kolejnego klucza)
    formy          - {rok: 'uop'|'zlecenie'|'dzialalnosc'|'dzialalnosc_maly'|'brak'}; domyslnie 'uop'
                     (dzialalnosc: skladka od podstawy minimalnej, NIE od przychodu - stad nizsza emerytura)
    do_roku        - ostatni rok oplacania skladek (przy FIRE: rok konca pracy; domyslnie rok emerytalny)
    kapital_start  - kapital + subkonto na dzis z PUE ZUS (informacja o stanie konta). Gdy osoba go nie zna:
                     szacuj_kapital_zus(lata_pracy, srednie_brutto) i oznacz [szacunek]
    staz_przed     - lata skladkowe przed rokiem startu (do prawa do emerytury minimalnej)
    waloryzacja    - realna roczna waloryzacja kapitalu [zalozenie: 1,5%; zakres 0-2,5% - waloryzacja idzie
                     za funduszem plac w gospodarce, nie za pensja osoby]
    Zwraca brutto, netto (po zdrowotnej 9% i PIT 12% z kwota zmniejszajaca), kapital, trwanie, staz, uwagi.
    """
    formy = formy or {rok_start: 'uop'}
    rok_em = rok_urodzenia + wiek_emerytalny
    do_roku = min(do_roku or rok_em - 1, rok_em - 1)
    kap = float(kapital_start) * (1 + waloryzacja) ** max(0, rok_em - rok_start)
    staz = staz_przed; uwagi = []
    klucze = sorted(brutto)
    for y in range(rok_start, do_roku + 1):
        b = next((brutto[k] for k in reversed(klucze) if k <= y), 0.0)
        f = next((formy[k] for k in sorted(formy, reverse=True) if k <= y), 'uop')
        if f in ('uop', 'zlecenie'): podst = min(b * 12, LIMIT_30X_2027)
        elif f == 'dzialalnosc': podst = podstawa_dzialalnosc * 12
        elif f == 'dzialalnosc_maly': podst = 0.30 * 4950 * 12
        elif f == 'brak': podst = 0.0
        else: raise ValueError(f"nieznana forma '{f}'")
        if podst > 0: staz += 1
        kap += SKLADKA_EMERYTALNA * podst * (1 + waloryzacja) ** (rok_em - 1 - y)
    trw = trwanie_zycia(wiek_emerytalny, rok_em, wzrost_trwania)
    br = kap / trw
    wymagany = 20 if plec == 'K' else 25
    minimalna = False
    if br < EMERYTURA_MIN_2026:
        if staz >= wymagany:
            br = EMERYTURA_MIN_2026; minimalna = True
            uwagi.append('emerytura podniesiona do najnizszej (staz wystarczajacy)')
        else:
            uwagi.append(f'staz {staz} lat < {wymagany}: bez gwarancji najnizszej emerytury')
    if do_roku < rok_em - 1:
        uwagi.append(f'skladki tylko do {do_roku} r. (wczesniejsze odejscie z pracy) - kapital dalej waloryzowany')
    pit = max(0.0, 0.12 * br * 12 - 3600.0) / 12
    netto = br - 0.09 * br - pit
    ost = next((brutto[k] for k in reversed(klucze) if k <= do_roku), 0.0)
    return dict(brutto=round(br, 2), netto=round(netto, 2), kapital=round(kap), trwanie_mies=round(trw, 1),
                staz=staz, minimalna=minimalna, rok_emerytury=rok_em,
                stopa_zastapienia=round(br / ost, 3) if ost else None, uwagi=uwagi)


def szacuj_kapital_zus(lata_pracy, srednie_brutto_mies, forma='uop'):
    """Szacunek kapitalu ZUS dla osoby, ktora nie zna stanu konta: lata x 12 x 19,52% x srednia podstawa,
    bez waloryzacji (ostroznie). Wynik oznacz [szacunek] i popros o informacje z PUE ZUS."""
    podst = srednie_brutto_mies if forma in ('uop', 'zlecenie') else PODSTAWA_DZIALALNOSC_2027
    return round(lata_pracy * 12 * SKLADKA_EMERYTALNA * podst)


if __name__ == '__main__':
    o = netto_uop(15000, ulga_mlodych=True)
    print(f"UoP 15 000 brutto, ulga dla mlodych: netto {o['netto']:,.0f} zl")
    o = netto_uop(15000)
    print(f"UoP 15 000 brutto, bez ulgi:          netto {o['netto']:,.0f} zl")
    for poz in POZIOMY:
        n10 = netto_z_poziomu(poz, 'p10'); n50 = netto_z_poziomu(poz, 'p50'); n90 = netto_z_poziomu(poz, 'p90')
        print(f"{poz:8s} UoP netto p10/p50/p90: {n10:>8,.0f} / {n50:>8,.0f} / {n90:>8,.0f} zl")
    b = netto_b2b(25000, 'ryczalt12')
    print(f"B2B ryczalt 12%, 25 000 przychodu: netto {b['netto']:,.0f} zl  uwagi: {b['uwagi']}")
    print('scieka p50:', sciezka_netto({2027: 'junior', 2029: 'mid', 2033: 'senior', 2039: 'staff'}))
