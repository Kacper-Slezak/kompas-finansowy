"""Testy regresyjne silnika (audyt v8). Uruchom: python3 tests/test_engine.py  (albo pytest tests/)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from fire_pl_engine import P, M, mpay, monte_carlo, refund_rate, _przesun_sciezke, __version__

# prosty profil syntetyczny: singiel, bez nieruchomości, bez dzieci, bez rynków i inflacji
BASE = dict(partner=False, buy_flat=False, buy_house=False, births=(), wedding=((2030, 1), 0), parents=(),
            outsourcing=(2030, 2030, 0), insurance=(2030, 2030, 0), car_buys=(), car_run=0, infl=0.0, ret=0.0,
            safe_ret=0.0, bond_ret=0.0, ter=0.0, cd_rate=0.0, rent=3000, rent_from=(2027, 1), b2b_health_may=0,
            incK={2027: 15000}, taxK={2027: 'uop'}, trav=dict(couple=0, small=0, school=0, cycle=0, go=0, slow=0, nogo=0))


def test_conservation_of_money():
    m = M(P(**BASE)).run(log=True)
    tot = lambda r: r['R'] + r['F'] + r['T'] + r['IKE'] + r['IKZE'] + r['OKI'] - r['cd']
    prev = BASE.get('init_R', 0.0)
    for r in m.L[:600]:
        assert abs(tot(r) - prev - (r['inc'] - r['cost'])) < 0.01, (r['y'], tot(r) - prev, r['inc'] - r['cost'])
        prev = tot(r)


def test_zero_interest_loan():
    assert abs(mpay(500_000, 0.0, 240) - 2083.33) < 0.01
    M(P(flat_rate=0.0, house_rate=0.0)).run()          # bez ZeroDivisionError


def test_flat_loan_inflation_consistency():
    p = P(flat_buy=(2032, 1), flat_rate=0.0, overpay=False)
    m = M(p).run(log=True)
    r = next(x for x in m.L if x['m'] == m.BUY)
    kredyt = p['flat_loan']                                   # bez liczb zahardkodowanych z DEFAULTS
    pay_real = kredyt / (12 * p['flat_years'])
    assert abs(r['debt'] - (kredyt - pay_real)) < 1.0, r['debt']   # realnie = kwota z parametru minus 1 rata


def test_pre_start_events_no_negative_indexing():
    a = M(P(**BASE))
    b = M(P(**dict(BASE, wedding=((2025, 9), 60000), births=((2025, 3),))))
    assert a.EXTRA[-24:] == b.EXTRA[-24:]
    assert a.KIDS[-24:] == b.KIDS[-24:]
    assert any('przed start_year' in w for w in b.warnings)


def test_fire_without_house():
    m = M(P(**dict(BASE, incK={2027: 40000}, ret=0.04))).run()
    assert 'K_koniec' in m.ev, m.ev


def test_hole_blocks_mc_survival():
    kw = dict(BASE, incK={2027: 16000}, ret=0.04, shocks=((M(P(**BASE)).mi(2027, 7), 30, 'K', 0.0),), cd_rate=0.10)
    m = M(P(**kw)).run()
    assert m.hole > 0 and m.max_cd > 0
    assert m.cd_end < m.max_cd                      # dług spłacany z nadwyżek
    assert m.cd_at_exit in (None, 0.0) or m.cd_at_exit < 1.0   # odejście dopiero po spłacie długu (dług jest pasywem)
    mc = monte_carlo(kw, n=20, job_loss_p=0.0, bear_job_loss_p=0.0, burnout_p=0.0)
    assert mc['no_hole'] == 0.0 and mc['cd_at_exit_share'] == 0.0


def test_ikze_refund_matches_tax_regime():
    assert abs(10_000 * refund_rate('ryczalt12', 20000) - 1200) < 1e-9
    assert abs(10_000 * refund_rate('liniowy', 20000) - 1900) < 1e-9
    m = M(P(**dict(BASE, taxK={2027: 'ryczalt12'}, incK={2027: 60000}, limits_growth=0.0))).run(log=True)
    apr = next(x for x in m.L if x['y'] == 2028 and x['m'] % 12 == 3)
    assert abs(apr['inc'] - 60000 - 18059.4 * 0.12) < 1.0, apr['inc']


def test_oki_asset_tax_above_cap():
    m = M(P(**dict(BASE, init_OKI=300000, incK={2027: 60000}))).run(log=True)
    oki12 = m.L[11]['OKI']
    assert abs((300000 - oki12) - 1700) < 15, 300000 - oki12


def test_partner_pension_uses_partner_age():
    p = P(partner_birth=(2012, 3), pensG_age=60, pensK=0, pensG=2000)
    m = M(p)
    start = next(i for i in range(m.N) if m.pens(i) > 0)
    # emerytura partnerki startuje wg JEJ wieku, nie wieku osoby K (liczone z parametrow)
    assert m.page(start) == 60
    assert m.age(start) == 60 + (2012 - p['birth_year']) - (1 if 3 < p['birth_month'] else 0), m.age(start)


def test_unknown_parameter_raises_error():
    try:
        P(house_prcie=1_000_000)
    except ValueError as e:
        assert 'house_price' in str(e)
    else:
        raise AssertionError('brak wyjątku')


# --- dodatkowe
def test_overlapping_births_maternity_counted_once():
    p = P(births=((2035, 7), (2036, 3)), maternity='uop')
    m = M(p)
    mm = m.mi(2036, 4)
    from fire_pl_engine import lk
    oczekiwane = lk(p['incG'], 2036, 4) * p['mat_uop_factor']   # z parametrow, nie z liczby wpisanej recznie
    assert abs(m.her(mm) - oczekiwane) < 1e-6, (m.her(mm), oczekiwane)


def test_house_abandoned_not_bought_at_98():
    m = M(P(incK={2027: 6000}, incG={2033: 5000})).run()
    assert 'dom' not in m.ev and 'dom_porzucony' in m.ev


def test_eff_tax_bounded_and_reno_lump():
    m = M(P(flat_reno_months=0)).run()
    assert 0 <= m.eff_tax <= 0.32
    assert any('jednorazowo' in w for w in m.warnings)


def test_rent_as_dict_passes_validation():
    """`rent` moze byc slownikiem {rok: kwota} (tak dziala rent_at) - P() nie moze tego odrzucac."""
    kw = dict(BASE, buy_flat=False, rent={(2027, 1): 1000, (2029, 10): 2500}, rent_from=(2027, 1))
    m = M(P(**kw)).run(log=True)
    assert abs(m.rent_at(m.mi(2027, 5)) - 1000) < 1e-9
    assert abs(m.rent_at(m.mi(2030, 1)) - 2500) < 1e-9
    try:
        P(**dict(kw, rent={(2027, 1): -5}))
    except ValueError as e:
        assert 'rent' in str(e)
    else:
        raise AssertionError('ujemny najem w slowniku powinien byc odrzucony')


def test_rent_charged_before_flat_purchase():
    """Najem musi byc liczony od rent_from do dnia zakupu mieszkania (P0: byl pomijany przy buy_flat=True)."""
    kw = dict(BASE, buy_flat=True, flat_buy=(2030, 1), flat_price=600000, flat_loan=480000,
              flat_cash_need=150000, flat_aid=0, flat_reno=0, flat_reno_months=0, flat_fees=0,
              flat_rate=0.0, move_cost=0, overpay=False,
              rent={(2027, 1): 1000, (2028, 10): 2500}, rent_from=(2027, 1))
    m = M(P(**kw)).run(log=True)
    base = M(P(**dict(kw, rent=0))).run(log=True)
    r27 = next(x for x in m.L if x['y'] == 2027 and x['m'] % 12 == 0)
    b27 = next(x for x in base.L if x['y'] == 2027 and x['m'] % 12 == 0)
    assert abs((r27['cost'] - b27['cost']) - 1000) < 1e-6, (r27['cost'], b27['cost'])
    r29 = next(x for x in m.L if x['y'] == 2029 and x['m'] % 12 == 0)
    b29 = next(x for x in base.L if x['y'] == 2029 and x['m'] % 12 == 0)
    assert abs((r29['cost'] - b29['cost']) - 2500) < 1e-6, (r29['cost'], b29['cost'])
    # po zakupie najmu nie ma, jest rata i czynsz
    r31 = next(x for x in m.L if x['y'] == 2031 and x['m'] % 12 == 0)
    assert abs(r31['cost'] - (b29['cost'] + 480000 / 360)) < 1.0, r31['cost']


def test_consumer_debt_ruin_is_flagged_and_bounded():
    """Dlug konsumpcyjny nie moze rosnac bez granic: po progu cd_ruin_months scenariusz jest ruina."""
    kw = dict(BASE, incK={2027: 3000}, rent=6000, rent_from=(2027, 1), cd_rate=0.10, ret=0.0)
    m = M(P(**kw)).run()
    assert m.ruin_at is not None and 'ruina' in m.ev
    assert any('Ruina' in w for w in m.warnings)
    assert m.max_cd < 400_000, m.max_cd            # cd zamrozony na progu ruiny
    assert m.hole > m.max_cd                       # braki po ruinie licza sie dalej w `hole`
    bez = M(P(**dict(kw, cd_ruin_months=0))).run()
    assert bez.ruin_at is None and bez.max_cd > m.max_cd   # wylaczony prog = stare zachowanie
    mc = monte_carlo(kw, n=10, job_loss_p=0.0, bear_job_loss_p=0.0, burnout_p=0.0)
    assert mc['ruin_share'] == 1.0


def test_reserve_target_ignores_one_off_costs():
    """Cel rezerwy liczy sie z kosztow powtarzalnych. Rozlozony remont (5 tys./mies. przez 2 lata)
    nie moze podniesc rezerwy o 6 x 5 tys. zl, bo to nie jest koszt stalego zycia."""
    rec = 3000 + 4500 + 1500 + 700 + 500          # rent + life + hobby + irregular + health w BASE
    kw = dict(BASE, incK={2027: 30000}, reserve_months=6, buy_flat=True, flat_buy=(2028, 1),
              flat_price=500000, flat_loan=0, flat_cash_need=100000, flat_aid=0, flat_fees=0,
              flat_reno=120000, flat_reno_months=24, move_cost=0, overpay=False,
              car_buys=((2031, 40000),), car_run=0, wedding=((2032, 6), 60000))
    m = M(P(**kw)).run(log=True)
    for r in m.L:
        assert r['R'] <= 6 * rec + 1.0, (r['y'], r['m'] % 12 + 1, r['R'])
    # remont faktycznie trwa i obciaza budzet, czyli test nie jest pusty
    reno_m = next(x for x in m.L if x['y'] == 2029 and (x['m'] % 12) == 0)
    assert abs(reno_m['cost'] - (rec - 3000 + 120000 / 24)) < 1.0, reno_m['cost']   # bez najmu, z remontem


def test_reserve_bucket_earns_safe_return():
    """Rezerwa lezy na koncie oszczednosciowym, wiec rosnie jak fundusz celowy (byla bez zwrotu)."""
    kw = dict(BASE, incK={2027: 0}, init_R=100000.0, safe_ret=0.12, reserve_months=0,
              life=0, hobby=0, irregular=0, health=0, rent=0, nfz=0)
    m = M(P(**kw)).run(log=True)
    assert abs(m.L[0]['R'] - 101000) < 1.0, m.L[0]['R']      # 12%/rok = 1%/mies.
    assert abs(m.L[11]['R'] - 100000 * 1.01 ** 12) < 1.0, m.L[11]['R']


def test_ikze_refund_marginal_rate_override():
    """Zwrot z IKZE wg jawnej stawki kranowej, nie wg przyblizenia z dochodu netto.
    Przy uldze dla mlodych netto > 7 500 zl/mies., ale podstawa jest pod progiem 120 tys. zl,
    wiec stawka to 12%, a nie 32% - stare przyblizenie zawyzalo zwrot o 20 pkt proc."""
    kw = dict(BASE, incK={2027: 25000}, taxK={2027: 'uop'}, reserve_months=0, ike=0, oki_cap=0, limits_growth=0.0)
    stare = M(P(**kw)).run(log=True)
    nowe = M(P(**dict(kw, pitK={2027: 0.12}))).run(log=True)
    kwi_s = next(x for x in stare.L if x['y'] == 2028 and x['m'] % 12 == 3)
    kwi_n = next(x for x in nowe.L if x['y'] == 2028 and x['m'] % 12 == 3)
    limit = P(**kw)['ikze_uop']
    assert abs((kwi_s['inc'] - 25000) - limit * 0.32) < 1.0, kwi_s['inc']
    assert abs((kwi_n['inc'] - 25000) - limit * 0.12) < 1.0, kwi_n['inc']
    assert kwi_s['inc'] - kwi_n['inc'] > 2000          # roznica ~2,4 tys. zl rocznie
    try:
        P(pitK={2027: 0.9})
    except ValueError as e:
        assert 'pitK' in str(e)
    else:
        raise AssertionError('brak wyjatku dla stawki poza zakresem')


def test_extra_flows_jednorazowe_i_okresowe():
    """Ogolny kanal wydatkow: wpis jednorazowy (liczony jako LUMP) i okresowy (koszt stalego zycia)."""
    kw = dict(BASE, incK={2027: 15000}, reserve_months=6,
              extra_flows=(((2029, 6), 20000), (2030, 2033, 500), (2035, 2036, -1000)))
    m = M(P(**kw)).run(log=True)
    b = M(P(**dict(kw, extra_flows=()))).run(log=True)
    jedn = next(x for x in m.L if x['y'] == 2029 and x['m'] % 12 == 5)
    jedn_b = next(x for x in b.L if x['y'] == 2029 and x['m'] % 12 == 5)
    assert abs((jedn['cost'] - jedn_b['cost']) - 20000) < 1e-6
    # wpis jednorazowy nie podnosi CELU rezerwy (stary kod zrobilby z 61 tys. limit 181 tys.)
    assert jedn['R'] <= 6 * (jedn['cost'] - 20000) + 1.0, jedn['R']
    okres = next(x for x in m.L if x['y'] == 2031 and x['m'] % 12 == 0)
    okres_b = next(x for x in b.L if x['y'] == 2031 and x['m'] % 12 == 0)
    assert abs((okres['cost'] - okres_b['cost']) - 500) < 1e-6
    assert okres['R'] > okres_b['R']                   # okresowy podnosi cel rezerwy (6 x 500)
    ujemny = next(x for x in m.L if x['y'] == 2035 and x['m'] % 12 == 0)
    ujemny_b = next(x for x in b.L if x['y'] == 2035 and x['m'] % 12 == 0)
    assert abs((ujemny['cost'] - ujemny_b['cost']) + 1000) < 1e-6   # ujemna kwota = przychod
    for zly in (((2029, 6),), (2030, 500), ((2030, 1, 2), 5)):
        try:
            P(extra_flows=(zly,))
        except ValueError as e:
            assert 'extra_flows' in str(e)
        else:
            raise AssertionError(f'brak wyjatku dla {zly!r}')


def test_need_w_latach_najmu_uzywa_najmu():
    """Kapital potrzebny (NEED) w miesiacach przed zakupem musi liczyc najem, nie czynsz
    wlasnego mieszkania. Wczesniej zwracal flat_fees i zanizal NEED w latach najmu."""
    kw = dict(BASE, buy_flat=True, flat_buy=(2032, 1), flat_fees=1000,
              rent={(2027, 1): 3000}, rent_from=(2027, 1))
    m = M(P(**kw))
    assert abs(m.housing_retired(m.mi(2028, 1)) - 3000) < 1e-9     # najem przed zakupem
    assert abs(m.housing_retired(m.mi(2033, 1)) - 1000) < 1e-9     # czynsz po zakupie
    tani = M(P(**dict(kw, rent={(2027, 1): 500})))
    assert m.NEED[0] > tani.NEED[0], (m.NEED[0], tani.NEED[0])     # drozszy najem = wiekszy NEED
    # przed rent_from nie ma kosztu mieszkaniowego, gdy mieszkanie bedzie kupione
    pozniej = M(P(**dict(kw, rent_from=(2029, 1))))
    assert pozniej.housing_retired(pozniej.mi(2028, 1)) == 0.0


def test_dom_test_mowi_ktory_warunek_oblal():
    """Gdy dom nie przechodzi testu zdolnosci, model musi powiedziec, czego zabraklo -
    sam komunikat "dom porzucony" nie pozwala podjac zadnej decyzji."""
    kw = dict(partner=False, buy_flat=False, buy_house=True, house=(2040, 7),
              house_price=5_000_000, house_price_year=2037, incK={2027: 30000},
              births=(), wedding=((2030, 1), 0), car_buys=(), rent=2000, rent_from=(2027, 1),
              house_max_postpone=4,          # v9.3: niezalezne od domyslnych kosztow stylu zycia
              trav=dict(couple=0, small=0, school=0, cycle=0, go=0, slow=0, nogo=0))
    m = M(P(**kw)).run()
    assert m.ev.get("dom") is None and m.ev.get("dom_porzucony") is not None
    t = m.ev.get("dom_test")
    assert t is not None, "brak diagnostyki testu zdolnosci"
    assert t["oblany"] in ("wklad", "rata/DSTI", "budzet")
    assert t["oblany"] == "rata/DSTI", t      # 5 mln zl przy 30 tys. netto: rata przebija DSTI
    assert t["rata"] > t["limit_raty"]
    # a gdy dom jest tani, test przechodzi i diagnostyki nie ma wcale
    m2 = M(P(**dict(kw, house_price=300_000))).run()
    assert m2.ev.get("dom") is not None

def test_oki_tax_jako_sciezka_roczna():
    """Podatek od aktywow OKI nie jest stala: 0,85% w 2027 r., od 2028 r. 19% stopy referencyjnej
    NBP (min. 0,1%). Silnik musi przyjmowac slownik {rok: stawka} i realnie go stosowac."""
    kw = dict(partner=False, buy_flat=False, buy_house=False, births=(), car_buys=(), car_run=0,
              wedding=((2030, 1), 0), parents=(), outsourcing=(2030, 2030, 0),
              insurance=(2030, 2030, 0), incK={2027: 40000}, taxK={2027: 'uop'},
              rent=2000, rent_from=(2027, 1), infl=0.0, ret=0.0, safe_ret=0.0, bond_ret=0.0,
              ter=0.0, init_OKI=400000.0,
              trav=dict(couple=0, small=0, school=0, cycle=0, go=0, slow=0, nogo=0))
    niski = M(P(**dict(kw, oki_tax={2027: 0.0085, 2028: 0.001}))).run(log=True)
    wysoki = M(P(**dict(kw, oki_tax={2027: 0.0085, 2028: 0.01}))).run(log=True)
    a = next(x for x in niski.L if x['y'] == 2035)
    b = next(x for x in wysoki.L if x['y'] == 2035)
    assert a['OKI'] > b['OKI'], (a['OKI'], b['OKI'])        # wyzsza stawka = mniej na koncie
    # pierwszy rok ma te sama stawke w obu przebiegach, wiec musi dac ten sam stan
    a0 = next(x for x in niski.L if x['y'] == 2027 and x['m'] % 12 == 11)
    b0 = next(x for x in wysoki.L if x['y'] == 2027 and x['m'] % 12 == 11)
    assert abs(a0['OKI'] - b0['OKI']) < 1e-6
    # stala liczba nadal dziala (zgodnosc wstecz) i poza zakresem leci blad
    M(P(**dict(kw, oki_tax=0.0085))).run()
    for zla in (0.5, -0.01, {2027: 0.9}):
        try:
            P(oki_tax=zla)
        except ValueError:
            pass
        else:
            raise AssertionError(f'brak wyjatku dla oki_tax={zla!r}')

def test_guardrail_zamraza_indeksacje_wydatkow():
    """Regula Guytona-Klingera: w roku, w ktorym portfel jest ponizej 80% szczytu, indeksacja
    wydatkow sie nie nalicza i NIE nadrabia pozniej. Sam guardrail tnie tylko podroze i hobby,
    wiec bez zamrozenia reszta kosztow rosnie dalej, jakby nic sie nie stalo."""
    kw = dict(partner=False, buy_flat=False, buy_house=False, births=(), car_buys=(), car_run=0,
              wedding=((2030, 1), 0), parents=(), outsourcing=(2030, 2030, 0),
              insurance=(2030, 2030, 0), incK={2027: 30000}, taxK={2027: 'uop'},
              rent=2000, rent_from=(2027, 1), infl=0.0, ret=0.03, safe_ret=0.0, bond_ret=0.0,
              ter=0.0, creep=0.02, creep_from=2027, creep_until=2090, rd=0.01,
              extra_flows=(((2060, 1), 2_000_000),),      # szok po odejsciu: portfel pod 80% szczytu
              trav=dict(couple=12000, small=0, school=0, cycle=12000, go=12000, slow=6000, nogo=3000))
    bez = M(P(**dict(kw, freeze_indexation=False))).run(log=True)
    ze_ = M(P(**dict(kw, freeze_indexation=True))).run(log=True)
    assert bez.frozen == 0 and ze_.frozen > 0, (bez.frozen, ze_.frozen)
    assert bez.ev['K_koniec'] == ze_.ev['K_koniec']        # szok jest po odejsciu, wiec data ta sama
    m80 = lambda r: next(x for x in r.rows if x['y'] == 2080)['net_total']
    assert m80(ze_) > m80(bez), (m80(ze_), m80(bez))       # zamrozona indeksacja = nizsze wydatki
    # bez szoku guardrail nie dziala, wiec oba przebiegi musza byc identyczne
    a = M(P(**dict(kw, extra_flows=(), freeze_indexation=False))).run(log=True)
    b = M(P(**dict(kw, extra_flows=(), freeze_indexation=True))).run(log=True)
    assert b.frozen == 0 and abs(m80(a) - m80(b)) < 1e-6

def test_health_creep_podnosi_koszty_zdrowia_i_opieki():
    """Koszty zdrowia rosna w Polsce szybciej niz reszta koszyka (GUS: przy CPI 3% uslugi medyczne
    ok. 5%). `health_creep` to realny nadmiar ponad inflacje; 0 zachowuje stare zachowanie."""
    kw = dict(partner=False, buy_flat=False, buy_house=False, births=(), car_buys=(), car_run=0,
              wedding=((2030, 1), 0), parents=(), outsourcing=(2030, 2030, 0),
              insurance=(2030, 2030, 0), incK={2027: 20000}, taxK={2027: 'uop'},
              rent=2000, rent_from=(2027, 1), infl=0.0, ret=0.0, safe_ret=0.0, bond_ret=0.0,
              ter=0.0, creep=0.0, health=1000, care85=0,
              trav=dict(couple=0, small=0, school=0, cycle=0, go=0, slow=0, nogo=0))
    a = M(P(**dict(kw, health_creep=0.0))).run(log=True)
    b = M(P(**dict(kw, health_creep=0.02, health_creep_from=2027))).run(log=True)
    r = lambda m, y: next(x for x in m.L if x['y'] == y and x['m'] % 12 == 0)['cost']
    assert abs(r(a, 2027) - r(b, 2027)) < 1e-6              # rok bazowy bez zmiany
    assert abs((r(b, 2037) - r(a, 2037)) - 1000 * (1.02 ** 10 - 1)) < 1.0, (r(a, 2037), r(b, 2037))
    assert r(b, 2047) > r(b, 2037) > r(b, 2027)
    for zla in (0.6, -0.9):
        try:
            P(health_creep=zla)
        except ValueError:
            pass
        else:
            raise AssertionError(f'brak wyjatku dla health_creep={zla}')

def test_kolejnosc_zwrotow_zmienia_wynik_przy_tej_samej_sredniej():
    """Ryzyko kolejnosci zwrotow (sequence risk). Dwie sciezki o IDENTYCZNYM zwrocie
    geometrycznym, roznice tylko w kolejnosci, musza dac rozny majatek koncowy - inaczej
    silnik nie modeluje najwazniejszego ryzyka wczesnej emerytury. Sprawdza tez, ze
    wstrzykiwanie sciezek przez M(p, rets=..., brets=...) dziala."""
    import numpy as np
    kw = dict(BASE, incK={2027: 15000}, ter=0.0, infl=0.0)
    p = P(**kw)
    n = M(p).N
    dobry, zly = (1.08) ** (1 / 12) - 1, (0.94) ** (1 / 12) - 1
    wczesnie = np.full(n, dobry); wczesnie[:120] = zly          # zla dekada na starcie
    pozno = np.full(n, dobry); pozno[-120:] = zly               # zla dekada na koncu
    zera = np.zeros(n)
    g = lambda r: (1 + r).prod()
    assert abs(g(wczesnie) - g(pozno)) < 1e-6, 'sciezki maja miec ten sam zwrot geometryczny'
    a = M(P(**kw), rets=wczesnie, brets=zera).run()
    b = M(P(**kw), rets=pozno, brets=zera).run()
    ka = next(x['net_total'] for x in a.rows if x['y'] == 2060)
    kb = next(x['net_total'] for x in b.rows if x['y'] == 2060)
    assert abs(ka - kb) > 0.01 * max(ka, kb), (ka, kb)          # roznica realna, nie zaokraglenie
    # Kierunek roznicy NIE jest uniwersalny i test go nie przesadza: zalezy od tego, kiedy
    # wplaty i wyplaty trafiaja w zla dekade oraz od tego, ze zly start opoznia odejscie z
    # pracy (wiecej lat wplat). Tu zla dekada na starcie wypada gorzej; w profilu Kacpra
    # (profil/ryzyko.py) gorsza jest dekada tuz po odejsciu. Istotne jest, ze wynik zalezy
    # od kolejnosci, a nie tylko od sredniej.
    # sanity: bez wstrzykniecia silnik uzywa p['ret']
    c = M(P(**dict(kw, ret=0.0))).run()
    assert next(x['net_total'] for x in c.rows if x['y'] == 2060) > 0


def test_fees_creep_podnosi_czynsz_najem_i_utrzymanie():
    """Uzytkowanie mieszkania i nosniki energii drozeja szybciej niz caly koszyk (GUS: III 2026
    kategoria +4,3% r/r przy CPI 3,0%). `fees_creep` to realny nadmiar ponad inflacje i musi
    dotyczyc zarowno najmu, jak i czynszu wlasnego mieszkania oraz utrzymania domu."""
    kw = dict(BASE, rent=2000, rent_from=(2027, 1), buy_flat=False, health=0, life=0, hobby=0,
              irregular=0, nfz=0, care85=0, care85_prob=0.0)
    a = M(P(**dict(kw, fees_creep=0.0))).run(log=True)
    b = M(P(**dict(kw, fees_creep=0.02, fees_creep_from=2027))).run(log=True)
    r = lambda m, y: next(x for x in m.L if x['y'] == y and x['m'] % 12 == 0)['cost']
    assert abs(r(a, 2027) - r(b, 2027)) < 1e-6                      # rok bazowy bez zmiany
    assert abs((r(b, 2037) - r(a, 2037)) - 2000 * (1.02 ** 10 - 1)) < 1.0, (r(a, 2037), r(b, 2037))
    # To samo dla wlasnego mieszkania. Testowane przez housing_retired, bo w koszcie calkowitym
    # efekt mieszalby sie z przesunieciem daty odejscia (wyzsze koszty = pozniejsze odejscie =
    # inna faza w tym samym roku). housing_retired zasila tez NEED, czyli prog odejscia.
    kw2 = dict(kw, buy_flat=True, flat_buy=(2029, 10), flat_fees=1000, flat_reno=0,
               flat_reno_months=0)
    c = M(P(**dict(kw2, fees_creep=0.0)))
    d = M(P(**dict(kw2, fees_creep=0.02, fees_creep_from=2027)))
    c.run(); d.run()
    mc = c.mi(2039, 6)
    assert abs(c.housing_retired(mc) - 1000) < 1e-6, c.housing_retired(mc)
    assert abs(d.housing_retired(mc) - 1000 * 1.02 ** 12) < 1e-6, d.housing_retired(mc)
    # w latach najmu (przed zakupem) rosnie najem, nie czynsz
    mr = c.mi(2028, 6)
    assert abs(d.housing_retired(mr) - 2000 * 1.02) < 1e-6, d.housing_retired(mr)
    for zla in (0.6, -0.9):
        try:
            P(fees_creep=zla)
        except ValueError:
            pass
        else:
            raise AssertionError(f'brak wyjatku dla fees_creep={zla}')


def test_house_budget_test_ignores_one_off_costs():
    """Test budzetu domu porownuje rate z kosztami POWTARZALNYMI. Zakup auta wypada w lipcu, tak jak
    test domu, wiec wczesniej jednorazowe 150 tys. zl w tym miesiacu oblewalo test 'budzet' i
    przesuwalo dom o rok - nawet gdy dom byl kupowany w calosci za gotowke (iteracja 40 misji)."""
    kw = dict(BASE, buy_house=True, house=(2040, 7), house_price=900000, house_price_year=2037,
              incK={2027: 22000})
    a = M(P(**kw)).run()
    for jednorazowy in (dict(car_buys=((2040, 150000),)), dict(extra_flows=(((2040, 7), 150000),))):
        b = M(P(**dict(kw, **jednorazowy))).run()
        assert b.ev.get('dom', (0, 0))[1] == a.ev['dom'][1] == 2040, (jednorazowy, a.ev.get('dom'), b.ev.get('dom'), b.ev.get('dom_test'))
        assert 'dom_przesuniety' not in b.ev, b.ev.get('dom_test')


def test_v94_auto_przesuwa_sie_poza_urlop_i_utrate_dochodu():
    """Auto da się odłożyć: zakup w czasie urlopu macierzyńskiego albo utraty dochodu przesuwa się na
    pierwszy miesiąc po tym okresie; jednorazowa sprzedaż (kwota ujemna) się nie przesuwa."""
    base = dict(births=((2030, 7),), car_buys=((2030, 30000), (2040, -5000)), shocks=())
    m = M(P(**base))
    assert m.CARS[m.mi(2030, 7)] < 30000 and m.CARS[m.mi(2031, 7)] >= 30000
    assert m.car_moves == [(2030, (2031, 7))]
    m2 = M(P(**dict(base, car_flex=False)))
    assert m2.CARS[m2.mi(2030, 7)] >= 30000 and m2.car_moves == []
    m3 = M(P(**dict(base, births=(), car_buys=((2032, 30000),), shocks=((M(P()).mi(2032, 1), 12, 'K', 0.0),))))
    assert m3.car_moves == [(2032, (2033, 1))]


def test_v94_spadek_wydatkow_na_emeryturze():
    """decline_age: koszty życia, hobby i nieregularne maleją o decline_rate rocznie od wskazanego wieku,
    nie niżej niż decline_floor; zdrowie i opieka się nie zmieniają."""
    kw = dict(partner=False, births=(), car_buys=(), car_run=0, outsourcing=(2030, 2030, 0), insurance=(2030, 2030, 0),
              parents=(), trav=dict(couple=0, small=0, school=0, cycle=0, go=0, slow=0, nogo=0), creep=0.0)
    a = M(P(**kw)); b = M(P(**dict(kw, decline_age=60, decline_rate=0.02, decline_floor=0.8)))
    m70 = a.mi(2070, 7)                       # urodzony 2000 -> 70 lat
    zl = (P(**kw)['life'] + P(**kw)['hobby'] + P(**kw)['irregular'])
    assert abs((a.other(m70, 0) - b.other(m70, 0)) - zl * (1 - 0.98 ** 10)) < 1
    m80 = a.mi(2080, 7)
    assert b.decline(m80) == 0.8              # podłoga
    assert b.decline(a.mi(2055, 7)) == 1.0


def test_v10_smierc_partnera_obniza_koszty_i_liczy_rente_wdowia():
    """partner_death: dochód partnera znika, koszty gospodarstwa maleją do death_cost_share,
    podróże do death_trav_share, jedno auto, emerytura jako renta wdowia z limitem, wypłata polisy."""
    kw = dict(partner_start=(2027, 1), births=(), parents=(), car_buys=(), creep=0.0, wedding=((2027, 1), 0),
              car_two_from=(2027, 1), car_run=1000)
    a = M(P(**kw)); d = M(P(**dict(kw, partner_death=(2050, 1), partner_death_payout=500000)))
    m = a.mi(2051, 7)
    assert a.her(m) > 0 and d.her(m) == 0
    assert d.CARS[m] == 1000 and a.CARS[m] == 2000
    assert d.other(m, 0) < a.other(m, 0) * 0.8
    assert abs(d.travel(m, 0) - a.travel(m, 0) * 0.6) < 1e-6
    assert d.EXTRA[d.DEATH] - a.EXTRA[d.DEATH] == -500000 and d.LUMP[d.DEATH] == -500000
    # renta wdowia: K 3 000, zmarła 2 000 -> renta rodzinna 1 700; 3 000 + 25% x 1 700 = 3 425
    p = dict(kw, partner_death=(2050, 1), pensK=3000, pensG=2000)
    w = M(P(**p)); m70 = w.mi(2070, 7)
    assert abs(w.pens(m70) - 3425) < 1e-6, w.pens(m70)
    w2 = M(P(**dict(p, pensK=5800, pensG=5000)))             # limit 3x najniższa emerytura
    assert abs(w2.pens(m70) - 5935) < 1e-6, w2.pens(m70)
    w3 = M(P(**dict(p, pensK=7000, pensG=1000)))             # własna wyższa niż limit - zostaje własna
    assert w3.pens(m70) == 7000
    try:
        P(partner=False, partner_death=(2050, 1))
    except ValueError:
        pass
    else:
        raise AssertionError('partner_death bez partnera powinien dać błąd')


def test_v10_koszty_zdrowia_zalezne_od_wieku():
    """health_creep_ages: brak wzrostu przed 50. r.ż., wzrost po nim; zastępuje stałe health_creep."""
    kw = dict(BASE, health_creep=0.05, health_creep_ages=((0, 0.0), (50, 0.02)))
    m = M(P(**kw))                                            # urodzony 2000
    assert m.health_creep(m.mi(2049, 7)) == 1.0
    assert abs(m.health_creep(m.mi(2061, 7)) - 1.02 ** 11) < 1e-9     # lata 2050-2060
    stala = M(P(**dict(BASE, health_creep=0.02)))
    assert stala.health_creep(stala.mi(2049, 7)) > 1.4


def test_v10_dzieci_do_kiedy_i_pomoc_przy_mieszkaniu():
    kw = dict(BASE, births=((2030, 1),), kid_until=20, kid_flat_help=(25, 100000))
    m = M(P(**kw)); b = m.B[0]
    assert m.KIDS[b + 12 * 20 - 1] > 0 and m.KIDS[b + 12 * 20 + 1] == 0
    assert m.LUMP[b + 12 * 25] == 100000 and m.KIDS[b + 12 * 25] == 100000
    m24 = M(P(**dict(kw, kid_until=24, kid_flat_help=None)))
    assert m24.KIDS[b + 12 * 22] > 0


def test_v10_czesc_nadwyzki_przed_zakupem_na_emeryture():
    kw = dict(BASE, buy_flat=True, flat_buy=(2032, 1), rent_from=(2027, 1), reserve_months=0)
    a = M(P(**kw)).run(log=True); b = M(P(**dict(kw, flat_fund_share=0.5))).run(log=True)
    ra = next(x for x in a.L if x['m'] == a.BUY - 1); rb = next(x for x in b.L if x['m'] == b.BUY - 1)
    assert rb['F'] < ra['F'] * 0.6 and rb['IKE'] + rb['IKZE'] > 0 and ra['IKE'] + ra['IKZE'] == 0


def test_v10_limity_rosna_z_placami():
    kw = dict(BASE, incK={2027: 40000}, reserve_months=0, ikze_uop=0, ikze_b2b=0, oki_cap=0)
    a = M(P(**dict(kw, limits_growth=0.0))).run(log=True); b = M(P(**dict(kw, limits_growth=0.02))).run(log=True)
    ike = lambda m, y: sum(1 for _ in [0]) and next(x for x in m.L if x['y'] == y and x['m'] % 12 == 11)['IKE']
    przyrost = lambda m: ike(m, 2037) - ike(m, 2036)
    assert abs(przyrost(a) - 30099) < 1 and abs(przyrost(b) - 30099 * 1.02 ** 10) < 1


def test_v10_awanse_losowane_w_monte_carlo():
    """awans_opoznienie przesuwa zmiany ścieżki dochodu; późniejsze awanse = późniejsze odejście."""
    d = _przesun_sciezke({2027: 10000, 2030: 15000, (2033, 7): 20000}, 12, 2027)
    assert d == {2027: 10000, (2031, 1): 15000, (2034, 7): 20000}
    kw = dict(partner=False, births=(), car_buys=(), parents=(), incK={2027: 10000, 2030: 16000, 2034: 22000},
              buy_house=False, rd=0.01)
    a = monte_carlo(kw, n=40, seed=3)
    b = monte_carlo(kw, n=40, seed=3, awans_opoznienie={36: 1.0})
    assert b['p50'] >= a['p50']
    try:
        monte_carlo(kw, n=2, awans_opoznienie={0: 0.5})
    except ValueError:
        pass
    else:
        raise AssertionError('prawdopodobieństwa muszą sumować się do 1')
    c = monte_carlo(kw, n=40, seed=3, dochod_sd=0.15)
    assert c['p90'] - c['p10'] >= a['p90'] - a['p10']
    assert __version__ >= '10.0'


def test_v11_cena_mieszkania_rosnie_do_zakupu():
    """flat_price_year: cena, kredyt i gotówka rosną o prop_growth od roku cen do zakupu (jak dom)."""
    kw = dict(BASE, buy_flat=True, flat_buy=(2032, 6), flat_price=600000, flat_loan=480000, flat_cash_need=140000,
              prop_growth=0.02, rent_from=(2027, 1))
    a = M(P(**kw)); b = M(P(**dict(kw, flat_price_year=2027)))
    assert a.FG == 1.0 and abs(b.FG - 1.02 ** 5) < 1e-9
    assert abs(b.flat_value(b.BUY) - 600000 * 1.02 ** 5) < 1e-6
    ra = a.run(log=True); rb = b.run(log=True)
    dl = lambda m: next(r['debt'] for r in m.rows if r['y'] == 2032)
    assert dl(rb) > dl(ra) * 1.08


def test_v11_rodzi_osoba_glowna_i_zasilek_kwotowy():
    kw = dict(BASE, incK={2027: 15000}, births=((2030, 1),), rodzi='K', maternity=1044.0,
              after_birth_months=0)
    m = M(P(**kw)); b = m.B[0]
    assert m.kac(b + 3) == 1044.0 and m.kac(b + 13) == 15000
    u = M(P(**dict(kw, maternity='uop')))
    assert abs(u.kac(b + 3) - 15000 * 0.6) < 1e-6
    g = M(P(**dict(kw, rodzi='G')))                        # bez partnera: brak urlopu, ostrzeżenie
    assert g.kac(b + 3) == 15000 and any("rodzi='K'" in w for w in g.warnings)
    try:
        P(**dict(kw, maternity='abc'))
    except ValueError:
        pass
    else:
        raise AssertionError('nieznana forma maternity')


def test_v11_ryczalt14_i_skladniki_kosztow():
    from fire_pl_engine import refund_rate
    assert refund_rate('ryczalt14', 20000) == 0.14
    m = M(P(**dict(BASE, taxK={2027: 'ryczalt14'}))).run(log=True)
    for r in m.rows[:5]:
        assert abs(sum(r['skl'].values()) - r['cost']) <= 6, (r['y'], r['skl'], r['cost'])


def test_v11_pozne_lata_i_zdrowie_po_65_parametrami():
    kw = dict(BASE, life=4000, hobby=200, health=1500)
    m = M(P(**kw)); m80 = m.mi(2081, 6)                   # ur. 2000 -> 81 lat
    s = M(P(**dict(kw, late_life=((75, 1.0, 1.0),))))
    assert s.other(m80, 3) > m.other(m80, 3)
    # dawniej hobby 800 zł od 75 lat nawet przy hobby 200 zł - teraz mnożnik
    assert M(P(**dict(kw, late_life=((75, 1.0, 0.55),)))).other(m80, 3) < s.other(m80, 3)
    h = M(P(**kw)); assert h.p['health_65'] is None      # zdrowie po 65: max(health, 900) = 1500, nie 900


def test_v11_mc_utrata_pracy_dopiero_od_startu_pracy_i_niepewnosc_partnera():
    kw = dict(BASE, incK={2027: 0, 2031: 12000}, buy_flat=False, buy_house=False)
    mc = monte_carlo(kw, n=20, seed=2, job_loss_p=1.0, bear_job_loss_p=1.0, burnout_p=0.0, zwroc_szoki=True)
    start = M(P(**kw)).mi(2031, 1)
    assert all(sz[0] >= start for path in mc['szoki'] for sz in path if sz[2] == 'K')
    assert 'ruin_age_p50' in mc and 'ruin_po_85' in mc
    kwp = dict(partner_start=(2027, 1), births=(), parents=(), car_buys=(), wedding=((2027, 1), 0),
               incG={2027: 0, (2031, 7): 14000}, buy_house=False)
    a = monte_carlo(kwp, n=30, seed=4)
    b = monte_carlo(kwp, n=30, seed=4, awans_opoznienie_G={36: 1.0})
    assert b['p50'] >= a['p50']


if __name__ == '__main__':
    fails = 0
    for name, f in sorted(globals().items()):
        if name.startswith('test_') and callable(f):
            try: f(); print('OK  ', name)
            except Exception as e: fails += 1; print('FAIL', name, '->', repr(e))
    print('wynik:', 'wszystkie OK' if not fails else f'{fails} błędów'); sys.exit(1 if fails else 0)
