"""
fire_pl_engine.py - silnik symulacji FIRE dla polskich realiów (wersja 11.0).

Model miesięczny, kwoty w złotych z roku bazowego `start_year` (realnie). Kredyty są stałe nominalnie
i deflowane ścieżką inflacji. Uruchomienie przykładu: python3 fire_pl_engine.py
Użycie:  from fire_pl_engine import P, M, monte_carlo
         m = M(P(**zmiany)).run(log=True); print(m.ev, m.warnings)

UWAGA: wartości domyślne P() to SYNTETYCZNY profil przykładowy (para ur. 2000, okrągłe kwoty) -
nie są niczyimi prawdziwymi danymi i nie służą do wniosków. Dla konkretnej osoby nadpisz
WSZYSTKIE parametry datowane (dochody, dzieci, mieszkanie, dom, auta, ślub, rodzice, single_cost).
Nieznany klucz w P(**kw) -> ValueError (ochrona przed literówkami).

Zasady:
- kubełki: R (rezerwa) i F (fundusz celowy) po `safe_ret`, T (zwykły rachunek, baza nominalna), IKE (baza), IKZE, OKI po `ret`;
- ruina: gdy dług konsumpcyjny przekroczy `cd_ruin_months` miesięcznych kosztów, ścieżka jest oznaczona
  jako ruina (`ev['ruina']`, `M.ruin_at`, ostrzeżenie) i od tego momentu `cd` nie rośnie - dalsze braki
  liczy już tylko `hole`, bo nikt nie pożycza bez ograniczeń. Bilans kubełków po ruinie się nie domyka
  (świadomie: taka ścieżka jest nieważna, nie da się jej uratować liczbami);
- wpłaty: dług konsumpcyjny -> R -> nadpłata -> (przed mieszkaniem: F) -> IKZE -> IKE -> (przed domem: F) -> OKI -> T;
- cel rezerwy = `reserve_months` x koszt POWTARZALNY miesiąca (bez wydatków jednorazowych: urodzenie
  dziecka, ortodoncja, zakup auta, ślub, remont domu `HCAP`, remont mieszkania `reno`);
- wypłaty: R -> F -> T (19% od zysku) -> OKI -> IKE (>=60 bez podatku) -> IKZE (>=65 10%, wcześniej 32% od całości)
  -> dług konsumpcyjny `cd` (oprocentowany `cd_rate` realnie, spłacany z pierwszych nadwyżek);
- OKI: wpłaty do limitu salda 100 tys. zł nominalnie na osobę, od nadwyżki 0,85% rocznie;
- zwrot z IKZE wg formy opodatkowania osoby (skala 12/32%, liniowy 19%, ryczałt 12%/8,5%);
- próg odejścia: majątek po podatku odroczonym (Belka od zysku w T, 10% od IKZE) minus wszystkie długi
  >= kapitał potrzebny do końca horyzontu, plus test pomostowy: środki dostępne bez kary pokrywają
  wydatki do 60 r.ż. (bez IKE i IKZE) i do 65 r.ż. (bez IKZE).

Historia: v7 (kubełki, test zdolności), v7.1 (recenzja 3), v7.2 (code review), v8 (audyt wieloetapowy:
P0-P3, testy w tests/test_engine.py), v9 (misja 2026-12: najem przed zakupem mieszkania, walidacja
parametrów słownikowych, progowa ruina długu konsumpcyjnego `cd_ruin_months` i `ruin_share` w MC,
cel rezerwy z kosztów powtarzalnych, pitK/pitG, extra_flows, OKI jako ścieżka roczna, Guyton-Klinger,
health_creep, ev['dom_test']), v9.1 (skill uniwersalny: ostrzeżenie o single_cost tylko, gdy najem
zaczyna się przed wspólnymi finansami), v9.2 (`fees_creep`: czynsz, media, najem i utrzymanie domu
ponad inflację; test budżetu domu bez wydatków jednorazowych z miesiąca testu - wcześniej auto kupowane
w lipcu, jak test, oblewało dom nawet przy zakupie za gotówkę), v9.3 (koszty stylu życia: domyślny koszt
dziecka według średniej krajowej 2026, podróże -30%, pomoc domowa 1 000 zł; słownik STYL_ZYCIA i tryb
`analizy.py pytania` - wywiad o kosztach zamiast przyjmowania wartości domyślnych za osobę; ostrzeżenie
o skokach dochodu), v9.4 (elastyczne zakupy aut poza urlopem macierzyńskim i utratą dochodu - `car_flex`;
spadek wydatków na emeryturze - `decline_age`, `decline_rate`, `decline_floor`), v10.0 (śmierć partnera:
`partner_death` obniża koszty gospodarstwa i liczy rentę wdowią; koszty zdrowia zależne od wieku
`health_creep_ages`; dzieci: `kid_until`, `kid_flat_help`; część nadwyżki przed zakupem mieszkania na
emeryturę `flat_fund_share`; limity IKE/IKZE rosnące z płacami `limits_growth`; numer wersji `__version__`),
v10.1 (test zdolności domu po śmierci partnera liczy dochód tylko od tej daty - wcześniej wypłata z polisy
finansowała dom spłacany z pensji zmarłego; interaktywny wywiad `wywiad.py`),
v11.0 (test wkładu przy mieszkaniu `flat_max_postpone`, cena mieszkania rośnie do zakupu `flat_price_year`,
kto rodzi `rodzi` i zasiłek kwotowy, ryczałt 14%, parametry guardraila i późnych lat, składniki kosztów
w wierszach, MC: niepewność partnera, utrata pracy od startu pracy, wiek ruiny).
"""
import difflib
import numpy as np

__version__ = '11.0'

# ---------------------------------------------------------------- parametry

DEFAULTS = dict(
    # osoby i horyzont
    start_year=2027, birth_year=2000, birth_month=6, horizon_age=100,
    partner=True, partner_birth=(2000, 6), partner_start=(2033, 7), partner_follows=True,
    # inflacja i rynki (realnie)
    infl=0.03, infl_path=None,                 # infl_path: {rok: inflacja} (Monte Carlo)
    ret=0.04, ter=0.002, safe_ret=0.01, bond_ret=0.015, glide=False,
    # dochody netto na rękę {rok: kwota}
    incK={2027: 11000, 2028: 12000, 2029: 13000, 2030: 14000, 2031: 14000, 2032: 15000, 2033: 16000, 2035: 17000},
    incG={2033: 9000, 2036: 11000, 2039: 13000, 2043: 15000},
    boost=None,                                # ((rok_od, rok_do), kwota) dodatkowy dochód osoby K
    # forma opodatkowania {rok: 'uop'|'skala_b2b'|'liniowy'|'ryczalt12'|'ryczalt8_5'}
    taxK={2027: 'uop'}, taxG={2027: 'liniowy'},
    pitK=None, pitG=None,                      # opcjonalna krańcowa stawka PIT {rok: stawka} do zwrotu z IKZE
                                               # (konieczna przy uldze dla młodych: netto wysokie, podstawa < 120 tys.)
    b2b_health_may=2500,                       # roczne rozliczenie składki zdrowotnej B2B (maj, na osobę)
    # rodzicielstwo
    births=((2035, 7), (2038, 7), (2041, 7)),
    maternity='b2b_std', mat_uop_factor=0.6, mat_b2b_std=3400, mat_b2b_max=14000, mat_b2b_max_cost=5000,
    # Kto rodzi (v11): 'G' (partner, jak <= v10) albo 'K'. `maternity` może być też liczbą: kwota zasiłku
    # netto zł/mies. przez 12 mies. (dochody.zasilek_macierzynski - zależy od formy i etapu ZUS).
    rodzi='G',
    # Podział urlopu (v11): (miesięcy, zasiłek netto zł/mies.) drugiej osoby na końcu 12 miesięcy urlopu.
    # Osoba z `rodzi` wraca wtedy do pracy. W Polsce 9 tygodni urlopu rodzicielskiego jest zarezerwowane
    # dla drugiego rodzica (nieprzenoszalne); można wziąć więcej.
    urlop_drugi=(0, 0.0),
    after_birth_factor=0.8, after_birth_months=24,
    # koszt dziecka (0-3 / 3-7 / 7-19 / 19-24 lat) - srednia krajowa ok. 1 716 zl/mies. [zrodlo: Centrum
    # im. Adama Smitha 2026 wg finwire.pl, 2026-12-13]; wczesniej 2 200/2 000/2 200/2 800 (o 15-65% wiecej).
    # To koszt STYLU ZYCIA: zawsze do potwierdzenia z osoba (analizy.py pytania).
    kid_cost=(1700, 1550, 1700, 2200), kid_fund=300, kid_ortho=(12, 12000), kids_study=True,
    ulga_mult=1.0,
    # do jakiego wieku dziecka rodzice je utrzymują (koszt z ostatniego przedziału kid_cost od 19 lat);
    # pomoc przy pierwszym mieszkaniu dziecka: (wiek dziecka, kwota jednorazowo) albo None
    kid_until=24, kid_flat_help=None,
    # konta
    reserve_months=6, overpay=True, invest_min=500,
    # Limity 2027 [zrodlo, sprawdzone 2026-12-03]: IKE/OIPE 30 099 zl, IKZE 12 039,60 zl,
    # IKZE dla dzialalnosci 18 059,40 zl (obwieszczenie MRPiPS; prognozowane wynagrodzenie 10 033 zl).
    ike=30099, ikze_uop=12039.6, ikze_b2b=18059.4, oki_cap=100000, ike_close_on_early=True,
    # Limity IKE i IKZE to wielokrotność prognozowanego przeciętnego wynagrodzenia (3x i 1,2x), więc rosną
    # nominalnie z płacami. W kwotach realnych rosną o realny wzrost płac: 0 = stałe realnie (jak <= v9.4),
    # ok. 0,02 = typowy realny wzrost płac w Polsce w długim okresie [szacunek].
    limits_growth=0.02,
    # Podatek od aktywow OKI ponad limit. W 2027 r. 0,85%; od 2028 r. ustawa liczy go jako 19%
    # stopy referencyjnej NBP z 31 pazdziernika roku poprzedniego, nie mniej niz 0,1%. Liczba albo
    # slownik {rok: stawka} - slownik obowiazuje od podanego roku (jak pozostale sciezki roczne).
    oki_tax={2027: 0.0085, 2028: 0.009},
    cd_rate=0.10,                              # realne oprocentowanie długu konsumpcyjnego (karta, limit)
    cd_ruin_months=24,                         # dług konsumpcyjny > tyle miesięcznych kosztów = ruina (0 = bez limitu)
    init_R=0.0, init_F=0.0, init_T=0.0, init_T_basis=1.0, init_IKE=0.0, init_IKE_basis=1.0,
    init_IKZE=0.0, init_OKI=0.0, init_cd=0.0,
    # mieszkanie
    buy_flat=True, flat_buy=(2029, 10), flat_price=700000, flat_loan=560000, flat_cash_need=180000, flat_aid=20000,
    # Rok cen, w których podano flat_price/flat_loan/flat_cash_need (v11). Gdy podany, cena, kredyt i potrzebna
    # gotówka rosną do dnia zakupu o prop_growth realnie (tak jak dom od house_price_year). None = kwoty już
    # w cenach z dnia zakupu (jak <= v10).
    flat_price_year=None,
    flat_rate=0.065, flat_years=30, flat_fees=1000, flat_reno=120000, flat_reno_months=24,
    # jaka część nadwyżki przed zakupem mieszkania idzie na fundusz wkładu (reszta: IKZE/IKE/OKI);
    # 1,0 = cała nadwyżka na wkład (jak <= v9.4)
    flat_fund_share=1.0,
    rent=3500, rent_from=(2028, 10), move_cost=10000,
    keep_flat=False, flat_rent_net=2600, study_saving=1500,
    # dom
    buy_house=True, house=(2040, 7), house_price=1_800_000, house_price_year=2037, house_extra=0.035,
    house_furnish=150000, house_upkeep=3500, house_rate=0.065, house_years=25, prop_growth=0.01,
    house_dti=0.40, house_budget_share=0.95, house_min_down=0.20, house_target_down=0.30, house_max_postpone=8,
    # Test wkładu przy mieszkaniu (v11): gdy w dniu zakupu brak gotówki na wkład i koszty, zakup przesuwa się
    # o rok (najwyżej flat_max_postpone razy), a potem plan zostaje przy najmie - bank nie udzieli kredytu bez
    # wkładu, a dawniej brak pokrywał dług konsumpcyjny. None = jak <= v10 (zakup zawsze w terminie).
    flat_max_postpone=5,
    house_capex=((15, 80000), (25, 150000), (40, 150000)),
    downsize=None, downsize_upkeep=1500,       # (wiek, cena mieszkania)
    rate_reset_years=5, rate_path=None,        # rate_path: {rok: zmiana stopy} -> przeszacowanie co 5 lat
    # wydatki (zł/mies.)
    single_cost={(2027, 1): 4700, (2028, 10): 5500}, single_living=3000,
    life=4500, hobby=1500, irregular=700, health=500, creep=0.005, creep_from=2033, creep_until=2060,
    # Realny (ponad inflacje) wzrost kosztow zdrowia i opieki. 0 = jak dotad. Wartosc realistyczna
    # to ok. 0,02: GUS - przy inflacji 3% ceny uslug medycznych rosly o ok. 5%; analiza FPP 2026 -
    # jednostkowy koszt swiadczenia NFZ rosl ok. 2,5x szybciej niz CPI; stomatologia ok. 9% r/r
    # przy CPI ok. 2%. Nie jest domyslna, bo zmienia wszystkie dotychczasowe wyniki - wlacz swiadomie.
    health_creep=0.0, health_creep_from=2027,
    # Wzrost kosztów zdrowia zależny od wieku osoby K: ((wiek_od, stopa), ...), np. ((0, 0.0), (50, 0.01),
    # (70, 0.025)) - realne koszty leczenia rosną głównie po 50. r.ż. Gdy podane, zastępuje health_creep.
    health_creep_ages=None,
    # Uzytkowanie mieszkania i nosniki energii drozeja szybciej niz caly koszyk:
    # III 2026 kategoria +4,3% r/r przy CPI 3,0%, II 2026 +4,3% przy CPI 2,1%
    # [zrodlo: komunikaty GUS omawiane w prasie, stat.gov.pl]. 0 = jak w wersjach <= v9.
    fees_creep=0.0, fees_creep_from=2027,
    spend_mult=1.0,
    # Spadek wydatkow na emeryturze (v9.4): od wieku `decline_age` koszty zycia, hobby i nieregularne
    # maleja realnie o `decline_rate` rocznie, nie nizej niz `decline_floor` x poziom wyjsciowy.
    # Badania wydatkow emerytow: ok. 1-2% realnie rocznie (Blanchett, "retirement spending smile").
    # None = wylaczone (jak w wersjach <= v9.3). To wybor osoby - do potwierdzenia w wywiadzie.
    decline_age=None, decline_rate=0.01, decline_floor=0.75,
    # Elastyczne zakupy aut (v9.4): zakup auta wypadajacy w czasie urlopu macierzynskiego (12 mies. od
    # porodu) albo utraty/obnizki dochodu (`shocks`) przesuwa sie na pierwszy miesiac po tym okresie
    # (najwyzej o `car_flex_max` mies.). Auto da sie odlozyc, jedzenia nie. False = jak w <= v9.3.
    car_flex=True, car_flex_max=36,
    # Śmierć partnera (v10.0): (rok, mies.) albo None. Od tego miesiąca znika dochód partnera, koszty
    # życia, hobby, nieregularne i zdrowie gospodarstwa mnożą się przez `death_cost_share` (skala OECD:
    # 1 osoba / 2 osoby = 1 / 1,5 = 0,67), podróże przez `death_trav_share`, zostaje jedno auto, a emerytura
    # liczona jest jako renta wdowia: wyższe świadczenie + `widow_share` drugiego (25% od 2027 r.), razem
    # najwyżej `widow_cap` (3 x najniższa emerytura); renta rodzinna = 85% emerytury zmarłego.
    # `partner_death_payout` - wypłata z polisy na życie (zł, jednorazowo).
    partner_death=None, death_cost_share=0.67, death_trav_share=0.6, partner_death_payout=0.0,
    widow_share=0.25, widow_cap=5935,
    outsourcing=(2036, 2046, 1000), insurance=(2033, 2060, 550),
    extra_flows=(),                            # ogólny kanał wydatków: ((rok, mies), kwota) jednorazowo albo (od, do, zł/mies.); od/do: rok lub (rok, mies.); kwota < 0 = wpływ
                                               # albo (rok_od, rok_do, kwota_mies) okresowo; ujemna = przychód
    wedding=((2034, 9), 60000),
    car_run=1300, car_two_from=(2036, 7),
    car_single_from=None,                       # para: od kiedy osoba główna ma własne auto przed wspólnymi finansami
    car_buys=((2033, 25000), (2036, 80000), (2041, 52500), (2044, 56000), (2049, 42000), (2052, 56000),
              (2057, 42000), (2060, 42000), (2065, 42000), (2068, 42000), (2073, 42000), (2076, 42000),
              (2080, -21000), (2090, -10000)),
    parents=((2050, 2060, 1500), (2060, 2073, 3000)), parents_mult=1.0,
    care85=6500, care85_prob=0.6,              # opieka 85+ na osobę (zł/mies.) x prawdopodobieństwo potrzeby
    # podroze rocznie wg fazy - koszt stylu zycia, do potwierdzenia z osoba (wczesniej 20/30/40/55/50/20/5 tys.)
    trav=dict(couple=14000, small=21000, school=28000, cycle=38500, go=35000, slow=14000, nogo=3500),
    nfz=850, pensK=3500, pensG=2000, pensK_age=65, pensG_age=60,
    capex=0, capex_years=(2038, 2043),
    # fazy pracy
    rd=0.015, th1=0.45, th2=0.65, gap=48, barista=(0, 0), guardrails=True, freeze_indexation=True,
    # Guardrail (v11 parametry): gdy portfel spadnie poniżej `guardrail_trigger` szczytu, podróże i hobby
    # maleją o `guardrail_cut` (dawniej na sztywno 0,8 i 30%).
    guardrail_trigger=0.8, guardrail_cut=0.3,
    # Późne lata (v11; dawniej na sztywno: życie -500/-1000 zł, hobby 800/300 zł, zdrowie 900 zł od 65 lat):
    # ((wiek_od, mnożnik życia, mnożnik hobby), ...) i koszt zdrowia od 65 lat (None = max(health, 900)).
    late_life=((75, 0.9, 0.55), (85, 0.8, 0.2)), health_65=None,
    # freeze_indexation: regula Guytona-Klingera - w roku, w ktorym dziala guardrail, indeksacja
    # wydatkow (`creep`) jest zamrozona i NIE nadrabia sie pozniej. Bez tego sam guardrail tnie
    # tylko podroze i hobby, a reszta kosztow rosnie dalej, jakby nic sie nie stalo.
    shocks=(),
)
# Parametry stylu zycia: wartosci domyslne to tylko przyklad. Przed liczeniem dla konkretnej osoby
# kazdy z nich ma byc potwierdzony w wywiadzie albo jawnie oznaczony jako niepotwierdzone zalozenie
# (analizy.py pytania). Wartosc: (opis do pytania, punkt odniesienia).
STYL_ZYCIA = {
    'life': ('koszty życia dorosłych (jedzenie, chemia, transport, abonamenty), zł/mies.', 'singiel ok. 1 600-2 500, para ok. 3 500-4 500'),
    'hobby': ('hobby i wyjścia, zł/mies.', '300-1 500'),
    'irregular': ('wydatki nieregularne (ubrania, sprzęt, naprawy), zł/mies.', '300-900'),
    'health': ('zdrowie (lekarz, leki, okulary, dentysta), zł/mies.', '150-500'),
    'kid_cost': ('koszt dziecka 0-3 / 3-7 / 7-19 / 19-24 lat, zł/mies.', 'średnia ok. 1 716 zł (Centrum im. A. Smitha 2026)'),
    'kid_fund': ('odkładanie na dziecko, zł/mies.', '0-500'),
    'trav': ('podróże rocznie: para / małe dzieci / szkoła / cykl / po odejściu', 'zależy od stylu: 3-50 tys. zł rocznie'),
    'outsourcing': ('pomoc domowa, opieka (od, do, zł/mies.)', '0-2 500'),
    'insurance': ('ubezpieczenia na życie i od niezdolności (od, do, zł/mies.)', '100-600'),
    'wedding': ('ślub (miesiąc, koszt)', '0-80 tys. zł'),
    'car_run': ('utrzymanie auta, zł/mies. na auto', '500-1 500 (paliwo, OC, serwis)'),
    'car_buys': ('zakupy aut (rok, cena)', 'używane 15-60 tys. zł co 5-10 lat'),
    'car_two_from': ('od kiedy drugie auto', 'nigdy / po dzieciach'),
    'parents': ('pomoc rodzicom (od, do, zł/mies.)', '0 albo 1 000-3 000'),
    'creep': ('realny wzrost standardu życia rocznie (w latach pracy)', '0-1%'),
    'decline_age': ('od jakiego wieku wydatki maleją (mniej potrzeb, bez nowych aut, mniej hobby)', 'np. 60-65 lat; spadek 1-2% realnie rocznie'),
    'kid_until': ('do jakiego wieku utrzymanie dziecka (studia, start)', '18-26 lat'),
    'kid_flat_help': ('pomoc dziecku przy pierwszym mieszkaniu (wiek dziecka, kwota)', 'brak albo 50-200 tys. zł'),
    'house_upkeep': ('utrzymanie domu, zł/mies.', '2 000-4 000'),
    'house_furnish': ('wyposażenie domu', '50-200 tys. zł'),
    'care85': ('opieka po 85. r.ż., zł/mies. na osobę', '4 000-9 500'),
}

REGIMES = ('uop', 'skala_b2b', 'liniowy', 'ryczalt12', 'ryczalt14', 'ryczalt8_5')
# kwoty i stawki, ktore nie moga byc ujemne. UWAGA: `ret`, `bond_ret`, `safe_ret` i `infl` TU NIE SA,
# bo realny zwrot i realna inflacja moga byc ujemne (stracona dekada, deflacja) - to legalny
# scenariusz, a Monte Carlo sam generuje ujemne zwroty miesieczne. Pilnuje ich `_STOPY` ponizej.
_NONNEG = ('ter', 'flat_rate', 'house_rate', 'flat_price', 'flat_loan', 'house_price',
           'reserve_months', 'life', 'hobby', 'irregular', 'health', 'nfz', 'care85', 'cd_rate', 'rent')
_STOPY = ('ret', 'bond_ret', 'safe_ret', 'infl', 'rd', 'prop_growth', 'creep', 'health_creep',
          'fees_creep', 'decline_rate', 'limits_growth')


def P(**kw):
    """Parametry z walidacją. Nieznany klucz -> ValueError z podpowiedzią."""
    kw = dict(kw)
    if 'b2bK_from' in kw:                        # zgodność z v7: przejście K na B2B ryczałt 12%
        y = kw.pop('b2bK_from')
        if y and 'taxK' not in kw:
            kw['taxK'] = {DEFAULTS['start_year']: 'uop', y: 'ryczalt12'}
    for k in kw:
        if k not in DEFAULTS:
            hint = difflib.get_close_matches(k, DEFAULTS, n=1)
            raise ValueError(f"Nieznany parametr '{k}'" + (f" - chodziło o '{hint[0]}'?" if hint else ''))
    p = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    p.update(kw)
    for k in _NONNEG:
        v = p[k]
        if v is None: continue
        bad = next((x for x in (v.values() if isinstance(v, dict) else [v]) if x is not None and x < 0), None)
        if bad is not None:
            raise ValueError(f"Parametr '{k}' nie może być ujemny ({bad})")
    for w in p['extra_flows']:
        ok = (len(w) == 2 and isinstance(w[0], (tuple, list)) and len(w[0]) == 2) or len(w) == 3
        if not ok:
            raise ValueError(f"extra_flows: wpis {w!r} musi być ((rok, mies), kwota) albo (rok_od, rok_do, kwota_mies)")
    for k in _STOPY:
        if p[k] is not None and not -0.5 <= p[k] <= 0.5:
            raise ValueError(f"Parametr '{k}' poza rozsądnym zakresem rocznym -0,5..0,5 ({p[k]})")
    ot = p['oki_tax']
    for v in (ot.values() if isinstance(ot, dict) else [ot]):
        if v is not None and not 0 <= v <= 0.1:
            raise ValueError(f"oki_tax: stawka podatku od aktywow OKI musi byc w przedziale 0-0,1 ({v})")
    if not 0 < p['decline_floor'] <= 1:
        raise ValueError('decline_floor musi byc w przedziale (0, 1]')
    for k in ('flat_fund_share', 'death_cost_share', 'death_trav_share', 'widow_share'):
        if not 0 <= p[k] <= 1:
            raise ValueError(f'{k} musi byc w przedziale 0-1 ({p[k]})')
    if p['health_creep_ages'] is not None:
        hca = p['health_creep_ages']
        if not hca or any(len(x) != 2 or not -0.5 <= x[1] <= 0.5 for x in hca):
            raise ValueError('health_creep_ages: ((wiek_od, stopa), ...), stopy w przedziale -0,5..0,5')
    if p['kid_until'] < 18 or p['kid_until'] > 30:
        raise ValueError('kid_until musi byc w przedziale 18-30 lat')
    if p['partner_death'] is not None and not p['partner']:
        raise ValueError('partner_death wymaga partner=True')
    ud = p['urlop_drugi']
    if not (isinstance(ud, tuple) and len(ud) == 2 and 0 <= ud[0] <= 11
            and (all(x >= 0 for x in ud[1]) if isinstance(ud[1], (tuple, list)) else ud[1] >= 0)):
        raise ValueError('urlop_drugi: (miesięcy 0-11, zasiłek netto zł/mies.)')
    if p['rodzi'] not in ('G', 'K'):
        raise ValueError("rodzi: 'G' (partner) albo 'K' (osoba główna)")
    m_ = p['maternity']
    if isinstance(m_, (tuple, list)):
        if not m_ or not all(isinstance(x, (int, float)) and x >= 0 for x in m_):
            raise ValueError('maternity: krotka kwot zasiłku netto na kolejne porody')
    elif not (m_ in ('uop', 'b2b_std', 'b2b_max') or (isinstance(m_, (int, float)) and not isinstance(m_, bool) and m_ >= 0)):
        raise ValueError("maternity: 'uop', 'b2b_std', 'b2b_max' albo kwota zasiłku netto zł/mies.")
    if not 0 < p['guardrail_trigger'] <= 1 or not 0 <= p['guardrail_cut'] < 1:
        raise ValueError('guardrail_trigger w (0, 1], guardrail_cut w [0, 1)')
    for k in ('pitK', 'pitG'):
        if p[k] and any(not 0 <= v <= 0.5 for v in p[k].values()):
            raise ValueError(f"{k}: krańcowa stawka PIT musi być w przedziale 0-0,5")
    for k in ('taxK', 'taxG'):
        for r in p[k].values():
            if r not in REGIMES:
                raise ValueError(f"{k}: nieznana forma '{r}', dozwolone {REGIMES}")
    if not 0 < p['house_min_down'] <= p['house_target_down'] <= 1:
        raise ValueError('Wymagane 0 < house_min_down <= house_target_down <= 1')
    if p['horizon_age'] <= 0 or p['flat_years'] <= 0 or p['house_years'] <= 0:
        raise ValueError('Horyzont i okresy kredytów muszą być dodatnie')
    return p


# ---------------------------------------------------------------- pomocnicze

def mpay(P_, r, n):
    """Rata annuitetowa; przy oprocentowaniu 0% rata = kapitał / liczba rat."""
    if n <= 0: return P_
    if r == 0: return P_ / n
    r /= 12
    return P_ * r / (1 - (1 + r) ** -n)


def lk(d, y, mo=12):
    """Wartość obowiązująca w (y, mo) ze słownika {rok: v} lub {(rok, mies): v}."""
    best = None; bk = None
    for k, v in d.items():
        kk = k if isinstance(k, tuple) else (k, 1)
        if kk <= (y, mo) and (bk is None or kk > bk): best, bk = v, kk
    return best if best is not None else 0


def refund_rate(regime, net_month):
    if regime in ('uop', 'skala_b2b'): return 0.32 if net_month * 12 > 90000 else 0.12
    return {'liniowy': 0.19, 'ryczalt12': 0.12, 'ryczalt14': 0.14, 'ryczalt8_5': 0.085}[regime]


class Loan:
    """Kredyt stały nominalnie, opcjonalnie przeszacowywany co `reset` lat wg rate_path."""
    def __init__(s, nominal, rate, months, start):
        s.bal = nominal; s.base = rate; s.rate = rate; s.n = months; s.start = start
        s.pay = mpay(nominal, rate, months)

    def step(s, m, y, rate_path, reset):
        if rate_path and m > s.start and (m - s.start) % (12 * reset) == 0:
            s.rate = max(0.0, s.base + rate_path.get(y, 0.0))
            s.pay = mpay(s.bal, s.rate, s.n - (m - s.start))
        s.bal = s.bal * (1 + s.rate / 12) - s.pay
        if s.bal <= 0:
            extra = -s.bal; s.bal = 0.0; return extra
        return 0.0


# ---------------------------------------------------------------- model

class M:
    def __init__(s, p, rets=None, brets=None):
        s.p = p; s.rets = rets; s.brets = brets; s.warnings = []
        s.N = 12 * (p['birth_year'] + p['horizon_age'] - p['start_year'] + 1)
        N = s.N
        # deflator ze ścieżki inflacji
        s.defl = [1.0] * (N + 1)
        for m in range(1, N + 1):
            y = p['start_year'] + (m - 1) // 12
            i = p['infl_path'].get(y, p['infl']) if p['infl_path'] else p['infl']
            s.defl[m] = s.defl[m - 1] * (1 + i) ** (1 / 12)
        s.J = s.mi(*p['partner_start']) if p['partner'] else N + 1
        s.DEATH = s.mi(*p['partner_death']) if p['partner_death'] else N + 1
        s._health_mult()
        s.B = [s.mi(*b) for b in p['births']]
        s.BUY = s.mi(*p['flat_buy']) if p['buy_flat'] else None
        if s.BUY is not None and s.BUY < 0:
            raise ValueError('flat_buy przed start_year - podaj mieszkanie jako już posiadane (init_*)')
        # wzrost ceny mieszkania od roku cen do zakupu (kredyt i gotówka rosną razem z ceną)
        s.FG = ((1 + p['prop_growth']) ** ((s.BUY - s.mi(p['flat_price_year'], 6)) / 12)
                if (s.BUY is not None and p['flat_price_year']) else 1.0)
        s.flat_abandoned = False; s.flat_postponed = 0
        s.HOUSE = s.mi(*p['house']) if p['buy_house'] else None
        s.house_state = 'planned' if p['buy_house'] else 'none'
        s.house_bought_at = None
        s._checks()
        s._arrays()
        s._need()

    # --- czas i wiek
    def mi(s, y, mo=1):
        return (y - s.p['start_year']) * 12 + mo - 1

    def ym(s, m):
        return s.p['start_year'] + m // 12, m % 12 + 1

    def age(s, m):
        y, mo = s.ym(m)
        return y - s.p['birth_year'] - (1 if mo < s.p['birth_month'] else 0)

    def page(s, m):
        y, mo = s.ym(m); by, bm = s.p['partner_birth']
        return y - by - (1 if mo < bm else 0)

    def dead(s, m):
        """Czy partner już nie żyje w miesiącu m (parametr partner_death)."""
        return m >= s.DEATH

    def _health_mult(s):
        """Roczne mnożniki kosztów zdrowia przy stopie zależnej od wieku (health_creep_ages)."""
        p = s.p; s.HC = None
        if not p['health_creep_ages']: return
        prog = sorted(p['health_creep_ages'])
        stopa = lambda a: next((r for (od, r) in reversed(prog) if a >= od), 0.0)
        lat = s.N // 12 + 2; s.HC = [1.0] * lat; y0 = max(p['start_year'], p['health_creep_from'])
        for i in range(1, lat):
            y = p['start_year'] + i
            a = y - 1 - p['birth_year']          # wiek w poprzednim roku decyduje o przyroście
            s.HC[i] = s.HC[i - 1] * ((1 + stopa(a)) if y - 1 >= y0 else 1.0)

    def _add(s, arr, idx, v):
        if 0 <= idx < s.N: arr[idx] += v

    def _checks(s):
        p, w = s.p, s.warnings
        wy = p['wedding'][0]
        if p['partner'] and s.J < s.mi(*wy):
            w.append('Wspólne finanse przed ślubem: przelewy na wspólny wkład/inwestycje to darowizny (grupa III, '
                     'zwolnienie 5 733 zł na 5 lat) - trzymać majątek osobno do ślubu albo zgłaszać darowizny.')
        if p['maternity'] == 'b2b_max':
            w.append('Maksymalna podstawa zasiłku B2B: ZUS często kontroluje nagłe podwyższenie składek przed ciążą.')
        if s.mi(*wy) < 0: w.append('Ślub przed start_year - pominięty.')
        if any(b < 0 for b in s.B): w.append('Dzieci urodzone przed start_year: koszty od start_year, bez wydatków jednorazowych.')
        if p['flat_reno_months'] <= 0 and p['flat_reno'] > 0: w.append('flat_reno_months=0: remont płatny jednorazowo przy zakupie.')
        if p['downsize'] and not p['buy_house']: w.append('downsize bez domu - ignorowane.')
        if p['births'] and not p['partner'] and p['rodzi'] == 'G':
            w.append("Dzieci bez partnera i rodzi='G': urlop macierzyński nie jest liczony - ustaw rodzi='K', jeśli rodzi osoba główna.")
        if p['partner'] and s.mi(*p['rent_from']) < s.J and lk(p['single_cost'], *s.ym(max(0, s.mi(*p['rent_from'])))) > 0:
            w.append('Przed wspolnymi finansami koszt singla bierze sie z single_cost (all-in, z najmem); parametr rent dotyczy wtedy tylko wariantu partner=False.')

    # --- tablice zdarzeń
    def _arrays(s):
        p, N = s.p, s.N
        s.KIDS = [0.0] * N; s.BEN = [0.0] * N; s.ULGA = [0.0] * N; s.NKU = [0] * N; s.KF = [0.0] * N
        s.LUMP = [0.0] * N            # wydatki jednorazowe: urodzenie, ortodoncja, auta, slub
        oa, oc = p['kid_ortho']
        for i, b in enumerate(s.B):
            sc = [1, 0.9, 0.85, 0.85, 0.85][min(i, 4)]
            ul = [1112.04, 1112.04, 2000.04, 2700][min(i, 3)]
            c0, c1, c2, c3 = p['kid_cost']
            for m in range(max(0, b), min(N, b + p['kid_until'] * 12)):
                a = (m - b) / 12
                s.KIDS[m] += (c0 if a < 3 else c1 if a < 7 else c2 if a < 19 else c3) * sc
                if a < 18:
                    s.BEN[m] += 800 / s.defl[m]; s.KF[m] += p['kid_fund']
                if a < 18 or (p['kids_study'] and a < 25):
                    s.ULGA[m] += ul / 12 / s.defl[m] * p['ulga_mult']; s.NKU[m] += 1
            s._add(s.KIDS, b, 10000); s._add(s.LUMP, b, 10000)
            if oc: s._add(s.KIDS, b + 12 * oa, oc); s._add(s.LUMP, b + 12 * oa, oc)
            if p['kid_flat_help']:
                wa, wv = p['kid_flat_help']
                s._add(s.KIDS, b + 12 * wa, wv * sc); s._add(s.LUMP, b + 12 * wa, wv * sc)
        cr = p['car_run']; s.CARS = [0.0] * N; c2 = s.mi(*p['car_two_from'])
        for m in range(N):
            a = s.age(m)
            solo = p['car_single_from'] is not None and m >= s.mi(*p['car_single_from'])
            n = (1 if m >= s.J else (1 if (not p['partner'] or solo) else 0)) + (1 if (p['partner'] and m >= c2) else 0)
            if s.dead(m): n = min(n, 1)                                    # po śmierci partnera jedno auto
            s.CARS[m] = cr * n if cr else 0.0
            if a >= 75: s.CARS[m] = min(s.CARS[m], 1000)
            if a >= 85: s.CARS[m] = min(s.CARS[m], 400)
        s.car_moves = []
        blok = set()
        if p['car_flex']:
            for b in s.B: blok.update(range(b, b + 12))                 # urlop macierzynski
            for (a, n, _w, fac) in p['shocks']:
                if fac < 1: blok.update(range(a, a + min(n, 120)))     # utrata lub obnizka dochodu
        for (y, v) in p['car_buys']:
            m0 = mm = s.mi(y, 7)
            if v > 0:
                while mm in blok and mm < m0 + p['car_flex_max']: mm += 1
            if mm != m0: s.car_moves.append((y, s.ym(mm)))
            if s.age(mm) < 90: s._add(s.CARS, mm, v); s._add(s.LUMP, mm, v)
        s.EXTRA = [0.0] * N
        for (a, b, v) in p['parents']:
            for m in range(max(0, s.mi(a)), min(N, s.mi(b))): s.EXTRA[m] += v * p['parents_mult']
        (wy, wm), wv = p['wedding']
        s._add(s.EXTRA, s.mi(wy, wm), wv); s._add(s.LUMP, s.mi(wy, wm), wv)
        for key in ('outsourcing', 'insurance'):
            a, b, v = p[key]
            for m in range(max(0, s.mi(a)), min(N, s.mi(b))): s.EXTRA[m] += v
        if p['capex']:
            a, b = p['capex_years']; n = max(1, (b - a) * 12)
            for m in range(max(0, s.mi(a)), min(N, s.mi(b))): s.EXTRA[m] += p['capex'] / n
        for wpis in p['extra_flows']:
            if len(wpis) == 2:                               # jednorazowy: ((rok, mies), kwota)
                (ey, em), ev_ = wpis
                s._add(s.EXTRA, s.mi(ey, em), ev_); s._add(s.LUMP, s.mi(ey, em), ev_)
            else:                                            # okresowy: (rok_od, rok_do, kwota_mies)
                a, b, v = wpis                               # rok albo (rok, mies.); koniec bez tego miesiąca
                ma = s.mi(*a) if isinstance(a, (tuple, list)) else s.mi(a)
                mb = s.mi(*b) if isinstance(b, (tuple, list)) else s.mi(b)
                for m in range(max(0, ma), min(N, mb)): s.EXTRA[m] += v
        if p['partner_death'] and p['partner_death_payout']:
            s._add(s.EXTRA, s.DEATH, -p['partner_death_payout']); s._add(s.LUMP, s.DEATH, -p['partner_death_payout'])
        if p['maternity'] == 'b2b_max':
            for b in s.B:
                for m in range(max(0, b - 12), min(N, b)): s.EXTRA[m] += p['mat_b2b_max_cost']
        s.HCAP = [0.0] * N

    def _set_house_capex(s):
        s.HCAP = [0.0] * s.N
        if s.house_bought_at is None: return
        ds = s._downsize_month()
        for (yrs, v) in s.p['house_capex']:
            mm = s.house_bought_at + 12 * yrs
            if ds is None or mm < ds: s._add(s.HCAP, mm, v)

    def _downsize_month(s):
        if not s.p['downsize'] or s.house_state == 'none': return None
        return next((m for m in range(s.N) if s.age(m) >= s.p['downsize'][0]), None)

    # --- składniki kosztów
    def creep(s, m):
        """Indeksacja wydatkow. `s.frozen` to liczba lat, w ktorych dzialal guardrail - te lata
        wypadaja z wykladnika na stale (regula Guytona-Klingera: pominieta podwyzka sie nie nadrabia)."""
        y, _ = s.ym(m); p = s.p
        lat = max(0, min(y, p['creep_until']) - p['creep_from'] - getattr(s, 'frozen', 0))
        return (1 + p['creep']) ** lat

    def decline(s, m):
        """Mnoznik spadku wydatkow na emeryturze (zycie, hobby, nieregularne) od wieku decline_age."""
        p = s.p
        if p['decline_age'] is None: return 1.0
        lat = s.age(m) - p['decline_age']
        if lat <= 0: return 1.0
        return max(p['decline_floor'], (1 - p['decline_rate']) ** lat)

    def health_creep(s, m):
        """Mnoznik realnego wzrostu kosztow zdrowia ponad inflacje (0 = brak, jak w wersjach <= v9).
        Przy health_creep_ages stopa zależy od wieku osoby K (tablica HC)."""
        if s.HC is not None:
            return s.HC[min(len(s.HC) - 1, m // 12)]
        if not s.p['health_creep']: return 1.0
        y, _ = s.ym(m)
        return (1 + s.p['health_creep']) ** max(0, y - s.p['health_creep_from'])

    def fc(s, m):
        """Mnoznik realnego wzrostu kosztow uzytkowania mieszkania i energii ponad inflacje."""
        if not s.p['fees_creep']: return 1.0
        y, _ = s.ym(m)
        return (1 + s.p['fees_creep']) ** max(0, y - s.p['fees_creep_from'])

    def travel(s, m, phase, cut=False):
        t = s.p['trav']; a = s.age(m)
        if m < s.J and s.p['partner']: return 0
        if phase >= 3: v = t['go'] if a < 75 else t['slow'] if a < 85 else t['nogo']
        elif phase == 2: v = t['cycle']
        elif not s.B or m < s.B[0]: v = t['couple']
        else: v = t['small'] if (m - s.B[0]) / 12 < 7 else t['school']
        if s.dead(m): v *= s.p['death_trav_share']
        return v / 12 * ((1 - s.p['guardrail_cut']) if cut else 1)

    def other(s, m, phase, cut=False):
        p, a = s.p, s.age(m)
        ml, mh = 1.0, 1.0
        for (od, l_, h_) in p['late_life']:
            if a >= od: ml, mh = l_, h_
        lf = p['life'] * ml
        hb = p['hobby'] * mh * ((1 - p['guardrail_cut']) if cut else 1)
        hl = p['health'] if a < 65 else (p['health_65'] if p['health_65'] is not None else max(p['health'], 900))
        ds = p['death_cost_share'] if s.dead(m) else 1.0                 # gospodarstwo jednoosobowe
        hl *= ds
        care = (a >= 85) + (p['partner'] and not s.dead(m) and s.page(m) >= 85)
        hl += care * p['care85'] * p['care85_prob']
        hl *= s.health_creep(m)      # zdrowie i opieka drozeja szybciej niz reszta koszyka
        base = (lf + hb + p['irregular']) * ds * s.creep(m) * p['spend_mult'] * s.decline(m) + hl
        st = s.students(m) * p['study_saving'] if (p['keep_flat'] and s.house_state == 'bought') else 0
        return (base + s.CARS[m] + s.KIDS[m] - st - s.BEN[m] + s.KF[m] + s.EXTRA[m] + s.HCAP[m]
                + s.travel(m, phase, cut))

    def students(s, m):
        return sum(1 for b in s.B if 19 * 12 <= m - b < 24 * 12)

    def flat_income(s, m):
        return 0.0 if s.students(m) else s.p['flat_rent_net']

    def house_value(s, m):
        p = s.p
        return p['house_price'] * (1 + p['prop_growth']) ** ((m - s.mi(p['house_price_year'], 7)) / 12)

    def flat_value(s, m):
        p = s.p
        return p['flat_price'] * s.FG * (1 + p['prop_growth']) ** ((m - s.BUY) / 12)

    def rent_at(s, m):
        y, mo = s.ym(m); r = s.p['rent']
        return lk(r, y, mo) if isinstance(r, dict) else r

    def housing_retired(s, m):
        """Koszt mieszkaniowy bez rat (raty są długiem odejmowanym od majątku)."""
        p = s.p; ds = s._downsize_month()
        if s.house_state in ('planned', 'bought'):
            h = p['downsize_upkeep'] if (ds is not None and m >= ds) else p['house_upkeep']
            if p['keep_flat'] and s.students(m): h += p['flat_fees']
            return h * s.fc(m)
        # przed zakupem mieszkania (albo bez zakupu) kosztem mieszkaniowym jest najem,
        # a nie czynsz wlasnego mieszkania - inaczej NEED w latach najmu jest zanizony
        if m < s.mi(*p['rent_from']): return 0.0 if p['buy_flat'] else s.rent_at(m) * s.fc(m)
        if s.BUY is not None and m >= s.BUY: return p['flat_fees'] * s.fc(m)
        return (s.rent_at(m) if (s.BUY is not None or not p['buy_flat'] or s.flat_abandoned)
                else p['flat_fees']) * s.fc(m)

    def pens(s, m):
        p = s.p
        k = p['pensK'] if s.age(m) >= p['pensK_age'] else 0
        if p['partner'] and s.dead(m):
            # renta wdowia: wyższe z (własna + udział renty rodzinnej) i (renta rodzinna + udział własnej),
            # razem najwyżej widow_cap; renta rodzinna = 85% emerytury zmarłego, gdy K ma już wiek emerytalny
            if not k: return 0.0
            rr = 0.85 * p['pensG']; w = p['widow_share']
            return max(k, rr, min(p['widow_cap'], max(k + w * rr, rr + w * k)))
        g = p['pensG'] if (p['partner'] and s.page(m) >= p['pensG_age']) else 0
        return k + g

    def nfz_due(s, m):
        """Dobrowolne NFZ, gdy nikt nie pracuje na etacie/B2B i nikt nie ma emerytury (współmałżonek zgłoszony)."""
        p = s.p
        pensioner = s.age(m) >= p['pensK_age'] or (p['partner'] and s.page(m) >= p['pensG_age'])
        return 0.0 if pensioner else p['nfz']

    def shock(s, m, who):
        f = 1.0
        for (a, n, w, fac) in s.p['shocks']:
            if w == who and a <= m < a + n: f = min(f, fac)
        return f

    def _rodzi(s, m, g, who):
        """Dochód osoby, która rodzi (parametr `rodzi`), w roku urlopu i po nim; None = bez zmian."""
        p = s.p
        if not s.B: return None
        n2, z2 = p['urlop_drugi']
        if n2 and p['rodzi'] != who:                    # druga osoba: końcówka urlopu
            for j, b in enumerate(s.B):
                if b + 12 - n2 <= m < b + 12:
                    return float(z2[min(j, len(z2) - 1)] if isinstance(z2, (tuple, list)) else z2)
            return None
        if p['rodzi'] != who: return None
        if any(b <= m < b + 12 - n2 for b in s.B):       # urlop (nakładające się ciąże liczone raz)
            mt = p['maternity']
            if isinstance(mt, (tuple, list)):                # kwota na każdy poród (v11)
                i = max(j for j, b in enumerate(s.B) if b <= m)
                return float(mt[min(i, len(mt) - 1)])
            if isinstance(mt, (int, float)) and not isinstance(mt, bool): return float(mt)
            if mt == 'uop': return g * p['mat_uop_factor'] * s.shock(m, who)
            return min(g, p['mat_b2b_std'] if mt == 'b2b_std' else p['mat_b2b_max']) if g > 0 else \
                (p['mat_b2b_std'] if mt == 'b2b_std' else p['mat_b2b_max'])
        if any(b + 12 <= m < b + 12 + p['after_birth_months'] for b in s.B):
            return g * p['after_birth_factor'] * s.shock(m, who)
        return None

    def her(s, m):
        p = s.p; y, mo = s.ym(m)
        if not p['partner'] or m < s.J or s.dead(m): return 0.0
        g = lk(p['incG'], y, mo)
        r = s._rodzi(m, g, 'G')
        return r if r is not None else g * s.shock(m, 'G')

    def kac(s, m):
        y, mo = s.ym(m)
        b = s.p['boost']; extra = b[1] if (b and b[0][0] <= y < b[0][1]) else 0
        g = lk(s.p['incK'], y, mo) + extra
        r = s._rodzi(m, g, 'K')
        return r if r is not None else g * s.shock(m, 'K')

    def regime(s, who, m):
        y, mo = s.ym(m)
        return lk(s.p['taxK' if who == 'K' else 'taxG'], y, mo) or 'uop'

    def refund(s, who, m, net_month):
        """Stawka zwrotu z IKZE. Jawna krańcowa stawka PIT (pitK/pitG) ma pierwszeństwo nad
        przybliżeniem z dochodu netto - przy uldze dla młodych netto jest wysokie, a podstawa
        opodatkowania zostaje pod progiem 120 tys. zł, więc stawka krańcowa to 12%, nie 32%."""
        ov = s.p['pitK' if who == 'K' else 'pitG']
        if ov:
            y, mo = s.ym(m); v = lk(ov, y, mo)
            if v: return v
        return refund_rate(s.regime(who, m), net_month)

    # --- kapitał potrzebny (wstecz) i przepływy emerytalne
    def _need(s):
        p, N = s.p, s.N
        s.r_d = (1 + p['rd']) ** (1 / 12) - 1
        ds = s._downsize_month()
        s.NETF = [0.0] * N
        for m in range(N):
            net = s.housing_retired(m) + s.other(m, 3) + s.nfz_due(m) - s.pens(m)
            if p['keep_flat'] and s.house_state == 'bought': net -= s.flat_income(m)
            if ds is not None and m == ds:
                net -= max(0.0, s.house_value(m) * 0.97 - p['downsize'][1] * 1.03 - p['move_cost'])
            s.NETF[m] = net
        s.NEED = [0.0] * (N + 1)
        for m in range(N - 1, -1, -1):
            s.NEED[m] = max(0.0, s.NETF[m] + s.NEED[m + 1] / (1 + s.r_d))
        v = 1 / (1 + s.r_d); s.PVC = [0.0] * (N + 1); acc = 0.0; vm = 1.0
        for m in range(N):
            acc += s.NETF[m] * vm; s.PVC[m + 1] = acc; vm *= v

    def pv_out(s, m, e):
        """Wartość bieżąca (na miesiąc m) przepływów emerytalnych z miesięcy m..e-1."""
        e = min(e, s.N)
        if e <= m: return 0.0
        return (s.PVC[e] - s.PVC[m]) * (1 + s.r_d) ** m

    # --- symulacja
    def run(s, log=False):
        p, N, defl = s.p, s.N, s.defl
        b = dict(R=p['init_R'], F=p['init_F'], T=p['init_T'], Tb=p['init_T'] * p['init_T_basis'],
                 IKE=p['init_IKE'], IKEb=p['init_IKE'] * p['init_IKE_basis'], IKZE=p['init_IKZE'], OKI=p['init_OKI'])
        cd = float(p['init_cd']); hole = 0.0; hole_post = 0.0; max_cd = cd; cd_at_exit = None; ruin_at = None
        flat = house = rental = downsized = False; FL = HL = RL = None
        oki_in = p['init_OKI']; ike_year = {}; ikze_year = {}; refund_due = 0.0; ike_closed = False
        phase = 0; ev = {}; rows = []; L = []; kx = None; tax = dict(paid=0.0, wd=0.0); peak = 0.0; postponed = 0
        s.frozen = 0            # lata z zamrozona indeksacja (guardrail)
        ds = s._downsize_month()
        acc = dict(inc=0.0, cost=0.0)
        gainf = lambda k, bk, m: max(0.0, 1 - b[bk] / (b[k] * defl[m])) if b[k] > 0 else 0.0

        def sell(k, net_need, m, a, close=True):
            """Wypłata netto z kubełka z podatkiem i korektą bazy. Zwraca kwotę netto."""
            nonlocal ike_closed
            if net_need <= 0 or b[k] <= 0: return 0.0
            bk = {'T': 'Tb', 'IKE': 'IKEb'}.get(k); rate = 0.0
            if k == 'T': rate = 0.19 * gainf('T', 'Tb', m)
            elif k == 'IKE' and a < 60: rate = 0.19 * gainf('IKE', 'IKEb', m)
            elif k == 'IKZE': rate = 0.10 if a >= 65 else 0.32
            gross = min(b[k], net_need / (1 - rate))
            if bk: b[bk] = 0.0 if gross >= b[k] - 1e-9 else b[bk] * (1 - gross / b[k])
            b[k] -= gross; tax['paid'] += gross * rate; tax['wd'] += gross
            if k == 'IKE' and a < 60 and close and p['ike_close_on_early']: ike_closed = True
            return gross * (1 - rate)

        def after_tax(m, a):
            t = b['T'] - 0.19 * gainf('T', 'Tb', m) * b['T']
            return b['R'] + b['F'] + t + b['OKI'], b['IKE'], b['IKZE'] * 0.90

        for m in range(N):
            y, mo = s.ym(m); a = s.age(m)
            # stopa zwrotu portfela (glidepath: część obligacyjna w okolicy odejścia)
            eq = (s.rets[m] if s.rets is not None else p['ret'] / 12)
            bd = (s.brets[m] if s.brets is not None else p['bond_ret'] / 12)
            w = 1.0
            if p['glide']:
                if phase in (1, 2): w = 0.6
                elif phase == 3: w = min(0.8, 0.6 + 0.04 * (m - kx) / 12)
            rr = w * eq + (1 - w) * bd - p['ter'] / 12
            move = 0.0
            # --- zakup mieszkania
            if s.BUY is not None and m == s.BUY and p['flat_max_postpone'] is not None:
                need0 = p['flat_cash_need'] * s.FG - p['flat_aid'] + p['move_cost'] + \
                    (p['flat_reno'] if p['flat_reno_months'] <= 0 else 0)
                dost = b['F'] + b['T'] + b['OKI'] + b['IKE'] + max(0.0, b['R'] - 3 * s.other(m, phase)) - cd
                if dost < need0:
                    if s.flat_postponed < p['flat_max_postpone'] and m + 12 < N:
                        s.BUY += 12; s.flat_postponed += 1; ev['mieszkanie_przesuniete'] = s.flat_postponed
                        s.FG *= (1 + p['prop_growth'])
                        ev['mieszkanie_test'] = dict(rok=y, potrzeba=round(need0), dostepne=round(dost))
                    else:
                        ev['mieszkanie_porzucone'] = (a, y, mo); s.BUY = None; s.flat_abandoned = True
                        s.warnings.append(f'Mieszkanie: brak wkładu własnego do {y} r. (dostępne {dost:,.0f} zł z potrzebnych {need0:,.0f} zł) - '.replace(',', ' ')
                                          + 'plan zostaje przy najmie. Zmień cenę, termin albo wydatki.')
            if s.BUY is not None and m == s.BUY:
                flat = True; FL = Loan(p['flat_loan'] * s.FG * defl[m], p['flat_rate'], 12 * p['flat_years'], m)
                need = p['flat_cash_need'] * s.FG - p['flat_aid'] + p['move_cost']
                if p['flat_reno_months'] <= 0: need += p['flat_reno']
                for k in ('F', 'T', 'R', 'OKI', 'IKE'):
                    need -= sell(k, need, m, a)
                if need > 0: cd += need; hole += need; ev.setdefault('dziura', (a, y, mo))
            if flat and FL.bal > 0:
                x = FL.step(m, y, p['rate_path'], p['rate_reset_years'])
                if x: b['T'] += x / defl[m]; b['Tb'] += x
                if FL.bal <= 0 and 'mieszkanie_splacone' not in ev: ev['mieszkanie_splacone'] = (a, y, mo)
            # --- zakup domu (test LTV, DSTI ze średniej 12 mies. i budżetu; limit przesunięć)
            if s.house_state == 'planned' and m == s.HOUSE:
                g = (1 + p['prop_growth']) ** ((m - s.mi(p['house_price_year'], 7)) / 12)
                price = (p['house_price'] * (1 + p['house_extra']) + p['house_furnish']) * g
                eqf = (s.flat_value(m) * 0.97 - 10000 - FL.bal / defl[m]) if (flat and not p['keep_flat']) else 0.0
                core = b['F'] + eqf - p['move_cost']
                tnet = b['T'] - 0.19 * gainf('T', 'Tb', m) * b['T']
                inet = b['IKE'] - (0.19 * gainf('IKE', 'IKEb', m) * b['IKE'] if a < 60 else 0)
                avail = core + tnet + b['OKI'] + inet
                cash_use = max(core, min(avail, p['house_target_down'] * price))
                pay = mpay(max(0.0, price - cash_use), p['house_rate'], 12 * p['house_years'])
                # średni dochód z 12 mies.; po śmierci partnera tylko od tej daty (jego pensja już nie wróci)
                j0 = max(0, m - 12, s.DEATH if s.DEATH <= m else 0)
                hh = np.mean([s.kac(j) + s.her(j) for j in range(j0, m)] or [s.kac(m) + s.her(m)])
                # koszty powtarzalne: bez wydatkow jednorazowych (auto, slub, extra_flows) z miesiaca testu -
                # te sa finansowane z oszczednosci, a test ma sprawdzic, czy rata miesci sie w zwyklym budzecie
                zycie = s.other(m, 0) - s.LUMP[m] - s.HCAP[m]
                if flat and p['keep_flat']:
                    hh += 0.8 * p['flat_rent_net']; pay += (FL.pay / defl[m] if FL.bal > 0 else 0)
                ok = (avail >= p['house_min_down'] * price and pay <= p['house_dti'] * hh
                      and pay + p['house_upkeep'] * s.fc(m) + zycie <= p['house_budget_share'] * hh)
                if not ok:
                    # ktory warunek oblal - bez tego "dom porzucony" nie mowi, czego zabraklo
                    ev['dom_test'] = dict(
                        rok=y, cena=round(price), dostepne=round(avail),
                        wklad_min=round(p['house_min_down'] * price),
                        rata=round(pay), limit_raty=round(p['house_dti'] * hh),
                        rata_plus_zycie=round(pay + p['house_upkeep'] * s.fc(m) + zycie),
                        limit_budzetu=round(p['house_budget_share'] * hh),
                        oblany=('wklad' if avail < p['house_min_down'] * price else
                                'rata/DSTI' if pay > p['house_dti'] * hh else 'budzet'))
                    if postponed < p['house_max_postpone'] and m + 12 < N:
                        s.HOUSE += 12; postponed += 1; ev['dom_przesuniety'] = postponed
                    else:
                        s.house_state = 'none'; ev['dom_porzucony'] = (a, y, mo)
                        s.warnings.append('Dom nie przeszedł testu zdolności w limicie przesunięć - plan bez domu.')
                        s._need()
                else:
                    cash = b['F']; b['F'] = 0.0; cash -= p['move_cost']
                    if flat and p['keep_flat']:
                        RL = FL; FL = None; flat = False; rental = True
                    elif flat:
                        cash += s.flat_value(m) * 0.97 - 10000 - FL.bal / defl[m]; FL = None; flat = False
                    need_down = max(0.0, p['house_target_down'] * price - cash)
                    for k in ('T', 'OKI', 'IKE'):
                        if need_down <= 0: break
                        got = sell(k, need_down, m, a); cash += got; need_down -= got
                        if k == 'IKE' and got > 0: ev['IKE_na_wklad'] = round(got)
                    loan = max(0.0, price - cash)
                    if cash > price: b['T'] += cash - price; b['Tb'] += (cash - price) * defl[m]
                    HL = Loan(loan * defl[m], p['house_rate'], 12 * p['house_years'], m) if loan > 0 else None
                    house = True; s.house_state = 'bought'; s.house_bought_at = m
                    ev['dom'] = (a, y, mo, round(loan))
                    s._set_house_capex(); s._need()
            if house and HL is not None and HL.bal > 0:
                x = HL.step(m, y, p['rate_path'], p['rate_reset_years'])
                if x: b['T'] += x / defl[m]; b['Tb'] += x
            if rental and RL is not None and RL.bal > 0:
                x = RL.step(m, y, p['rate_path'], p['rate_reset_years'])
                if x: b['T'] += x / defl[m]; b['Tb'] += x
            # --- downsizing
            if house and ds is not None and not downsized and m >= ds:
                free = s.house_value(m) * 0.97 - p['downsize'][1] * 1.03 - p['move_cost'] - (HL.bal / defl[m] if HL else 0)
                HL = None; b['T'] += free; b['Tb'] += free * defl[m]; downsized = True; ev['downsizing'] = (a, y, round(free))
            # --- stan majątku i fazy
            debt = sum(l.bal for l in (FL, HL, RL) if l is not None) / defl[m]
            inv = b['T'] + b['IKE'] + b['IKZE'] + b['OKI']
            acc60, ike_n, ikze_n = after_tax(m, a)
            nw = acc60 + ike_n + ikze_n - debt - cd
            if s.house_state in ('bought', 'none') and phase < 3:
                R0 = nw / s.NEED[m] if s.NEED[m] else 9
                if phase == 0 and R0 >= p['th1']: phase = 1; ev['4/5'] = (a, y, mo)
                if phase == 1 and R0 >= p['th2']: phase = 2; ev['cykl'] = (a, y, mo)
                if phase == 2:
                    H = max(p['gap'], p['barista'][1]); end = min(N, m + H)
                    wg = (0.8 * 10 / 12) if p['partner_follows'] else 1.0
                    cum = [0.0]; v = 1.0                       # PV dochodu partnerki (okres gap) i pracy dorywczej
                    for j in range(m, end):
                        ij = (s.her(j) * wg if j < m + p['gap'] else 0) + (p['barista'][0] if j < m + p['barista'][1] else 0)
                        cum.append(cum[-1] + ij * v); v /= (1 + s.r_d)
                    inc_pv = lambda e: cum[max(0, min(e, end) - m)]
                    nk = s.pv_out(m, end) - inc_pv(end) + s.NEED[end] / (1 + s.r_d) ** (end - m)
                    m60 = m + max(0, (60 - a) * 12); m65 = m + max(0, (65 - a) * 12)
                    bridge60 = s.pv_out(m, m60) - inc_pv(m60)
                    bridge65 = s.pv_out(m, m65) - inc_pv(m65)
                    liq = acc60 - debt - cd
                    if nw >= nk and liq >= bridge60 and liq + ike_n >= bridge65:
                        phase = 3; kx = m; cd_at_exit = cd
                        ev['K_koniec'] = (a, y, mo); ev['kapital_przy_odejsciu'] = round(inv + b['R'] + b['F'])
            wK = {0: 1, 1: 0.8, 2: 0.8 * 10 / 12}.get(phase, 0)
            wG = ({0: 1, 1: 0.8, 2: 0.8 * 10 / 12}.get(phase, 0.8 * 10 / 12) if p['partner_follows']
                  else (1.0 if phase < 3 else 0.8 * 10 / 12))
            if phase == 3 and 'ona_koniec' not in ev and m >= kx + p['gap'] and nw >= s.NEED[m]: ev['ona_koniec'] = (a, y, mo)
            if 'ona_koniec' in ev: wG = 0
            incK = s.kac(m) * wK; incG = s.her(m) * wG
            bar = p['barista'][0] if (phase == 3 and kx is not None and m < kx + p['barista'][1]) else 0
            working = incK > 0 or incG > 0
            # --- koszty mieszkaniowe
            renting = False
            if flat: housing = (FL.pay / defl[m] if FL.bal > 0 else 0) + p['flat_fees'] * s.fc(m)
            elif house: housing = (HL.pay / defl[m] if (HL and HL.bal > 0) else 0) + (p['downsize_upkeep'] if downsized else p['house_upkeep']) * s.fc(m)
            elif m >= s.mi(*p['rent_from']) and (s.BUY is None or m < s.BUY):
                housing = s.rent_at(m) * s.fc(m); renting = True   # najem do dnia zakupu (albo bez zakupu)
            else: housing = 0.0
            if rental:
                housing += (RL.pay / defl[m] if RL.bal > 0 else 0) + (p['flat_fees'] * s.fc(m) if s.students(m) else 0)
            reno = (p['flat_reno'] / p['flat_reno_months']
                    if (p['flat_reno_months'] > 0 and s.BUY is not None and s.BUY < m <= s.BUY + p['flat_reno_months']) else 0)
            cut = p['guardrails'] and phase == 3 and inv < p['guardrail_trigger'] * peak
            if cut and p['freeze_indexation'] and mo == 12:
                s.frozen += 1       # rok pod guardrailem: indeksacja wydatkow sie nie nalicza
            if m < s.J and p['partner']:
                # `single_cost` jest kosztem all-in singla (z najmem), wiec zastepuje najem,
                # ale nie rate ani czynsz wlasnego mieszkania.
                if housing == 0 or renting: cost = lk(p['single_cost'], y, mo) * p['spend_mult']
                else: cost = housing + p['single_living'] * p['spend_mult']
                cost += reno + s.KIDS[m] - s.BEN[m] + s.EXTRA[m]      # auto i życie singla są w single_cost
                inc = incK + bar
            else:
                cost = housing + reno + s.other(m, phase, cut) + (0 if working else s.nfz_due(m))
                ulga = s.ULGA[m] if working else 0.0
                if s.NKU[m] == 1 and (incK + incG) * 12 / 0.75 > 112000: ulga = 0.0     # próg dla 1 dziecka
                if not any(s.regime(w_, m) in ('uop', 'skala_b2b') for w_ in ('K', 'G')): ulga = 0.0
                inc = incK + incG + bar + ulga + s.pens(m)
            if rental: inc += s.flat_income(m)
            if mo == 5:   # roczne rozliczenie składki zdrowotnej B2B
                cost += p['b2b_health_may'] * ((incK > 0 and s.regime('K', m) != 'uop') + (incG > 0 and s.regime('G', m) != 'uop'))
            if mo == 4: inc += refund_due; refund_due = 0.0
            sur = inc - cost
            acc['inc'] += inc; acc['cost'] += cost
            if log:      # składniki kosztów do tabeli „koszty w fazach” (analizy.koszty_fazy)
                sk = dict(mieszkanie=housing + reno, dzieci=s.KIDS[m] - s.BEN[m] + s.KF[m], auta=s.CARS[m],
                          podroze=s.travel(m, phase, cut), jednorazowe=s.EXTRA[m] + s.HCAP[m])
                if m < s.J and p['partner']:
                    sk.update(auta=0.0, podroze=0.0, mieszkanie=0.0 if (housing == 0 or renting) else sk['mieszkanie'])
                sk['zycie_i_zdrowie'] = cost - sum(sk.values())
                for k_, v_ in sk.items(): acc[k_] = acc.get(k_, 0.0) + v_
            for k in ('T', 'IKE', 'IKZE', 'OKI'): b[k] *= 1 + rr
            b['R'] *= 1 + p['safe_ret'] / 12; b['F'] *= 1 + p['safe_ret'] / 12
            if ruin_at is None: cd *= 1 + p['cd_rate'] / 12   # po ruinie odsetki nie są już modelowane
            persons = 2 if (p['partner'] and m >= s.J and not s.dead(m)) else 1
            lg = (1 + p['limits_growth']) ** (y - p['start_year'])       # limity IKE/IKZE rosną z płacami
            okicap = p['oki_cap'] / defl[m] * persons
            if b['OKI'] > okicap:
                stawka = lk(p['oki_tax'], y, mo) if isinstance(p['oki_tax'], dict) else p['oki_tax']
                t = (b['OKI'] - okicap) * (stawka or 0.0) / 12; b['OKI'] -= t; tax['paid'] += t
            over = 0.0
            if sur > 0:
                t = min(sur, cd); cd -= t; sur -= t                                   # 0) dług konsumpcyjny
                lump = s.LUMP[m] + s.HCAP[m] + reno        # 1) rezerwa z kosztow powtarzalnych,
                target = p['reserve_months'] * max(0.0, cost - lump)   #    bez wydatkow jednorazowych
                t = min(sur, max(0, target - b['R'])); b['R'] += t; sur -= t
                if p['overpay'] and sur > 0:                                           # 2) nadpłata
                    Lo = FL if (FL and FL.bal > 0) else (HL if (HL and HL.bal > 0) else None)
                    if Lo is not None:
                        keep = min(p['invest_min'], sur); x = min((sur - keep) * defl[m], Lo.bal)
                        Lo.bal -= x; over = x / defl[m]; sur -= over
                if sur > 0 and s.BUY is not None and m < s.BUY:                         # 3) przed mieszkaniem
                    t = sur * p['flat_fund_share']; b['F'] += t; sur -= t                #    (reszta na emeryturę)
                if sur > 0:                                                            # 3a) IKZE wg osób
                    for who, inc_w in (('K', incK), ('G', incG)):
                        if inc_w <= 0 or sur <= 0: continue
                        lim = (p['ikze_uop'] if s.regime(who, m) == 'uop' else p['ikze_b2b']) * lg
                        key = (who, y); t = min(sur, max(0, lim - ikze_year.get(key, 0)))
                        b['IKZE'] += t; ikze_year[key] = ikze_year.get(key, 0) + t; sur -= t
                        refund_due += t * s.refund(who, m, inc_w)
                if sur > 0 and not ike_closed:                                          # 3b) IKE
                    t = min(sur, max(0, p['ike'] * lg * persons - ike_year.get(y, 0)))
                    b['IKE'] += t; b['IKEb'] += t * defl[m]; ike_year[y] = ike_year.get(y, 0) + t; sur -= t
                if sur > 0 and s.house_state == 'planned' and (s.BUY is None or m >= s.BUY):
                    if not (flat and FL.bal > 0 and p['overpay']): b['F'] += sur; sur = 0  # 3c) fundusz domu
                if sur > 0:                                                            # 4) OKI -> zwykły
                    t = min(sur, max(0, okicap - b['OKI'])); b['OKI'] += t; oki_in += t; sur -= t
                    b['T'] += sur; b['Tb'] += sur * defl[m]; sur = 0
            elif sur < 0:
                need = -sur
                for k in ('R', 'F'):
                    t = min(b[k], need); b[k] -= t; need -= t
                need -= sell('T', need, m, a)
                need -= sell('OKI', need, m, a)
                if a >= 60: need -= sell('IKE', need, m, a)
                if a >= 65: need -= sell('IKZE', need, m, a)
                need -= sell('IKE', need, m, a)
                need -= sell('IKZE', need, m, a)
                if need > 1e-6:
                    hole += need; ev.setdefault('dziura', (a, y, mo))
                    if ruin_at is None: cd += need       # po ruinie brak dalszego kredytu; braki liczy `hole`
                    if phase == 3: hole_post += need; ev.setdefault('dziura_po_odejsciu', (a, y, mo))
            max_cd = max(max_cd, cd)
            if ruin_at is None and p['cd_ruin_months'] and cd > p['cd_ruin_months'] * max(1.0, cost):
                ruin_at = (a, y, mo); ev['ruina'] = ruin_at
                s.warnings.append(f'Ruina w {y} (wiek {a}): dług konsumpcyjny przekroczył '
                                  f"{p['cd_ruin_months']} miesięcznych kosztów. Dalsze liczby tej ścieżki "
                                  'nie mają sensu - nikt nie pożyczy takich kwot.')
            inv = b['T'] + b['IKE'] + b['IKZE'] + b['OKI']
            if phase == 3: peak = max(peak, inv)
            if log:
                L.append(dict(y=y, m=m, age=a, phase=phase, inc=inc, cost=cost, sur=inc - cost, over=over, cd=cd,
                              debt=sum(l.bal for l in (FL, HL, RL) if l is not None) / defl[m],
                              **{k: b[k] for k in ('R', 'F', 'T', 'IKE', 'IKZE', 'OKI')}))
            if mo == 12:
                debt = sum(l.bal for l in (FL, HL, RL) if l is not None) / defl[m]
                prop = (s.flat_value(m) if (flat or rental) else 0) + (
                    p['downsize'][1] if downsized else (s.house_value(m) if house else 0))
                a60, ik, iz = after_tax(m, a)
                net_at = a60 + ik + iz - debt - cd
                rows.append(dict(y=y, age=a, inc=round(acc['inc']), cost=round(acc['cost']), sur=round(acc['inc'] - acc['cost']),
                                 inv=round(inv), R=round(b['R']), F=round(b['F']), debt=round(debt), cd=round(cd),
                                 prop=round(prop), net_after_tax=round(net_at), net_total=round(net_at + prop),
                                 phase=phase, hole=round(hole),
                                 **({'skl': {k_: round(v_) for k_, v_ in acc.items() if k_ not in ('inc', 'cost')}}
                                    if log else {})))
                acc = dict(inc=0.0, cost=0.0)
        s.ev = ev; s.rows = rows; s.L = L; s.kx = kx; s.hole = hole; s.hole_post = hole_post
        s.max_cd = max_cd; s.cd_end = cd; s.cd_at_exit = cd_at_exit; s.ruin_at = ruin_at
        s.eff_tax = tax['paid'] / tax['wd'] if tax['wd'] else 0.0
        return s


# ---------------------------------------------------------------- Monte Carlo

def _przesun_sciezke(d, mies, start_year):
    """Przesuwa zmiany ścieżki rocznej {rok | (rok, mies): v} o `mies` miesięcy (pierwszy wpis zostaje)."""
    if not d or not mies: return d
    kl = sorted(d, key=lambda k: k if isinstance(k, tuple) else (k, 1))
    out = {kl[0]: d[kl[0]]}
    for k in kl[1:]:
        y, mo = k if isinstance(k, tuple) else (k, 1)
        i = (y - start_year) * 12 + mo - 1 + int(mies)
        out[(start_year + i // 12, i % 12 + 1)] = d[k]
    return out


def monte_carlo(kw, n=300, mu=None, vol=0.12, bond_vol=0.05, seed=1, burnout_p=0.25, burnout_ages=(35, 57),
                job_loss_p=0.04, bear_job_loss_p=0.15, infl_sd=0.01, infl_shock_p=0.05, infl_shock=0.06,
                rate_beta=0.8, awans_opoznienie=None, dochod_sd=0.0, awans_opoznienie_G=None, dochod_sd_G=0.0,
                zwroc_szoki=False):
    """Losuje zwroty akcji i obligacji, inflację (z szokami) i stopy kredytów, utratę pracy (skorelowaną z bessą)
    i wypalenie. Zwraca rozkład wieku odejścia, przeżycie po odejściu, czystość ścieżki i dług konsumpcyjny.

    Kariera w losowaniu (v10.0):
    awans_opoznienie - {miesiące opóźnienia: prawdopodobieństwo}, np. {0: 0.6, 12: 0.3, 24: 0.1}: w każdym
                       losowaniu wszystkie zmiany ścieżki dochodu osoby K (incK, pitK, taxK) po pierwszej
                       przesuwają się o wylosowaną liczbę miesięcy (awanse przychodzą później);
    dochod_sd        - odchylenie standardowe poziomu dochodu K od planu (np. 0.1 = +-10%), losowane raz
                       na ścieżkę i stosowane od drugiego roku (pierwszy rok to znana pensja), w granicach 0,6-1,6.
    awans_opoznienie_G, dochod_sd_G - to samo dla partnera (incG, pitG, taxG) - v11.
    Utrata pracy jest losowana dopiero od pierwszego miesiąca z dochodem danej osoby (v11: wcześniej także
    w latach nauki, gdy dochód i tak wynosił 0). Wynik zawiera też wiek ruiny (ruin_age_p50, ruin_po_85)."""
    rng = np.random.default_rng(seed)
    if awans_opoznienie:
        s_ = sum(awans_opoznienie.values())
        if abs(s_ - 1) > 1e-6: raise ValueError(f'awans_opoznienie: prawdopodobieństwa sumują się do {s_}, nie 1')
    if awans_opoznienie_G:
        s_ = sum(awans_opoznienie_G.values())
        if abs(s_ - 1) > 1e-6: raise ValueError(f'awans_opoznienie_G: prawdopodobieństwa sumują się do {s_}, nie 1')
    if dochod_sd < 0 or dochod_sd_G < 0: raise ValueError('dochod_sd nie może być ujemne')
    p0 = P(**kw); base = M(p0); N = base.N; out = []
    mu = p0['ret'] if mu is None else mu
    y0 = p0['start_year']; years = range(y0, y0 + N // 12 + 1)
    s0K = next((m for m in range(N) if base.kac(m) > 0), N)                 # start pracy K
    s0G = next((m for m in range(base.J, N) if base.her(m) > 0), N) if p0['partner'] else N
    for _ in range(n):
        r = rng.normal(np.log(1 + mu) / 12, vol / np.sqrt(12), size=N)
        br = rng.normal(np.log(1 + p0['bond_ret']) / 12, bond_vol / np.sqrt(12), size=N)
        infl = {}; shock_left = 0
        for y in years:
            if shock_left == 0 and rng.random() < infl_shock_p: shock_left = 2
            i = p0['infl'] + rng.normal(0, infl_sd) + (infl_shock if shock_left else 0)
            if shock_left:
                shock_left -= 1; i0 = (y - y0) * 12
                r[i0:i0 + 12] -= 0.10 / 12; br[i0:i0 + 12] -= 0.05 / 12     # szok inflacyjny bije w wyceny
            infl[y] = i
        rates = {y: rate_beta * (infl[y] - p0['infl']) for y in years}
        shocks = list(kw.get('shocks', ()))
        for y in years:
            i0 = base.mi(y)
            if i0 + 12 > N or base.age(i0) >= 65: break
            ann = np.exp(r[i0:i0 + 12].sum()) - 1
            pr = bear_job_loss_p if ann < -0.10 else job_loss_p
            if rng.random() < pr and i0 + 12 > s0K:
                shocks.append((max(s0K, base.mi(y, int(rng.integers(1, 13)))), 6, 'K', 0.0))
            if p0['partner'] and i0 + 12 > s0G and rng.random() < pr * 0.7:
                shocks.append((max(s0G, base.mi(y, int(rng.integers(1, 13)))), 6, 'G', 0.0))
        if rng.random() < burnout_p:
            by = p0['birth_year'] + int(rng.integers(burnout_ages[0], burnout_ages[1] + 1))
            shocks.append((base.mi(by), 10 ** 6, 'K', 0.8))
        k2 = dict(kw); k2.update(shocks=tuple(shocks), infl_path=infl, rate_path=rates)
        for kto, ao, sd in (('K', awans_opoznienie, dochod_sd), ('G', awans_opoznienie_G, dochod_sd_G)):
            if kto == 'G' and not p0['partner']: continue
            if ao:
                d = rng.choice(list(ao), p=list(ao.values()))
                for kk in ('inc' + kto, 'pit' + kto, 'tax' + kto):
                    if p0[kk]: k2[kk] = _przesun_sciezke(k2.get(kk) or p0[kk], d, y0)
            if sd:
                f = float(np.clip(rng.normal(1.0, sd), 0.6, 1.6))
                k2['inc' + kto] = {k: (v if (k[0] if isinstance(k, tuple) else k) <= y0 else v * f)
                                   for k, v in (k2.get('inc' + kto) or p0['inc' + kto]).items()}
        m = M(P(**k2), rets=np.exp(r) - 1, brets=np.exp(br) - 1).run()
        r85 = next((x for x in m.rows if x['age'] == 85), None)
        out.append(dict(age=m.ev.get('K_koniec', (None,))[0], clean=m.hole == 0, post_ok=m.hole_post == 0,
                        hole=m.hole, max_cd=m.max_cd, cd_exit=m.cd_at_exit or 0.0, ruin=m.ruin_at is not None,
                        ruin_age=m.ruin_at[0] if m.ruin_at else None,
                        osz85=(r85['R'] + r85['F'] + r85['inv'] - r85['cd']) if r85 else None,
                        szoki=tuple(shocks) if zwroc_szoki else None))
    ages = [o['age'] for o in out if o['age'] is not None]
    exited = [o for o in out if o['age'] is not None]
    q = (lambda x: round(float(np.percentile(ages, x)), 1)) if ages else (lambda x: None)
    holes = [o['hole'] for o in out if o['hole'] > 0]
    return dict(n=n, exit_share=len(ages) / n, p10=q(10), p50=q(50), p90=q(90),
                survival=sum(o['post_ok'] for o in exited) / n,               # odejście i brak dziury po odejściu (na wszystkie ścieżki)
                survival_given_exit=sum(o['post_ok'] for o in exited) / max(1, len(exited)),
                no_hole=sum(o['clean'] for o in out) / n,
                hole_p50=float(np.median(holes)) if holes else 0.0,
                max_cd_p90=float(np.percentile([o['max_cd'] for o in out], 90)),
                ruin_share=sum(o['ruin'] for o in out) / n,
                # w jakim wieku zaczyna się ruina: późna (po 85 l.) to inne ryzyko niż w wieku 60 lat
                ruin_age_p50=float(np.median(ra)) if (ra := [o['ruin_age'] for o in out if o['ruin_age']]) else None,
                ruin_po_85=(sum(1 for x in ra if x >= 85) / len(ra)) if ra else None,
                # oszczędności (płynne, minus dług konsumpcyjny) w wieku 85 lat: ile kapitału zostaje niewykorzystane
                osz85_p50=float(np.median(o85)) if (o85 := [o['osz85'] for o in out if o['osz85'] is not None]) else None,
                osz85_p10=float(np.percentile(o85, 10)) if o85 else None,
                cd_at_exit_share=sum(o['cd_exit'] > 0 for o in exited) / max(1, len(exited)),
                **({'szoki': [o['szoki'] for o in out]} if zwroc_szoki else {}))


if __name__ == '__main__':
    m = M(P()).run()
    print('zdarzenia:', m.ev)
    print('ostrzeżenia:', m.warnings)
    print('dziura:', round(m.hole), ' maks. dług konsumpcyjny:', round(m.max_cd), ' efektywny podatek:', round(m.eff_tax * 100, 1), '%')
