"""SYNTETYCZNY profil rodziny (para, dwoje dzieci, mieszkanie, potem dom) - przykład użycia.

Pokazuje parametry, których singiel nie potrzebuje: partner_*, taxG, births, wedding, dom i test
zdolności, downsizing, macierzyński. Nie są to niczyje prawdziwe dane.
"""
START = 2027
WYMAGA_SILNIKA = '11.0'

BAZA = dict(
    start_year=START, birth_year=1995, birth_month=3,
    partner=True, partner_birth=(1996, 8), partner_start=(START, 1), partner_follows=False,
    wedding=((2027, 9), 50000),
    incK={2027: 12500, 2030: 15000, 2034: 17500}, taxK={2027: 'uop'},
    incG={2027: 9000, 2031: 11000, 2036: 13000}, taxG={2027: 'uop'}, maternity='uop',
    births=((2029, 4), (2032, 9)),
    init_R=40000, init_T=60000, init_T_basis=0.8, init_IKE=25000, init_IKE_basis=0.8, init_IKZE=12000,
    buy_flat=True, flat_buy=(2027, 3), flat_price=650000, flat_loan=540000, flat_cash_need=130000, flat_aid=0,
    flat_price_year=START, rodzi='G',
    flat_fees=900, flat_reno=80000, flat_reno_months=18, rent=3000, rent_from=(START, 1),
    buy_house=True, house=(2036, 7), house_price=1_000_000, house_price_year=2036,
    outsourcing=(2029, 2036, 1200), insurance=(2027, 2055, 400),
    parents=((2045, 2060, 1000),),
    car_two_from=(2029, 1),
    car_buys=((2029, 60000), (2037, 60000), (2045, 50000), (2053, 50000), (2061, 40000)),
    kid_until=24, kid_flat_help=(25, 80000),          # utrzymanie do 24 lat, pomoc przy mieszkaniu dziecka
    decline_age=65, health_creep_ages=((0, 0.0), (50, 0.01), (70, 0.02)), limits_growth=0.02,
)

SCENARIUSZE = {
    'ostrożny': dict(incK={2027: 12000, 2034: 15000}, incG={2027: 8500, 2036: 11000}, ret=0.03),
    'realistyczny': {},
    'tańszy_dom_i_downsizing': dict(house_price=800000, downsize=(75, 650000)),
    'ambitny': dict(incK={2027: 12500, 2030: 18000, 2034: 23000}, taxK={2027: 'uop', 2030: 'ryczalt12'},
                    pensK=1900, ret=0.05),
}
WARIANTY = {
    'bez_domu': dict(buy_house=False), 'dom_2040': dict(house=(2040, 7)), 'zwrot_3': dict(ret=0.03),
    'glidepath': dict(glide=True), 'mieszkanie_na_wynajem': dict(keep_flat=True),
    'oplaty_mieszkaniowe_+1%': dict(fees_creep=0.01), 'ceny_nieruchomosci_3%': dict(prop_growth=0.03),
}
OPISY_SCENARIUSZY = {
    'ostrożny': 'niższe pensje obojga, wolniejsze podwyżki, zwrot 3% realnie',
    'realistyczny': 'ścieżki incK/incG z profilu, zwrot 4% realnie',
    'tańszy_dom_i_downsizing': 'dom za 800 tys. zł, sprzedaż w wieku 75 lat',
    'ambitny': 'działalność od 2030 r., szybsze podwyżki, zwrot 5% realnie',
}
ZYCIE = {
    'utrata_pracy_K_2031': dict(shocks=((12 * (2031 - START), 6, 'K', 0.0),)),
    'trzecie_dziecko_2035': dict(births=((2029, 4), (2032, 9), (2035, 5))),
    # śmierć partnera: koszty gospodarstwa maleją, renta wdowia; z polisą i bez
    'smierc_partnera_2045': dict(partner_death=(2045, 6)),
    'smierc_partnera_2045_polisa_600_tys': dict(partner_death=(2045, 6), partner_death_payout=600000),
}
