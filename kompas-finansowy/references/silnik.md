# Silnik i moduły – opis techniczny

## Pliki
| Plik | Rola |
|---|---|
| `scripts/fire_pl_engine.py` | silnik v11.0 (`__version__`; `STYL_ZYCIA`: parametry stylu życia do wywiadu): `P(**kw)` parametry z walidacją, `M(p).run(log=True)` symulacja miesięczna, `monte_carlo(kw, n, awans_opoznienie=..., dochod_sd=..., awans_opoznienie_G=..., dochod_sd_G=...)` |
| `scripts/dochody.py` | brutto → netto (UoP, B2B z etapami ZUS `etap_zus`, ryczałt 8,5/12/14%, zlecenie, działalność nierejestrowana), `sciezka_b2b` (ulga na start → preferencyjny → duży ZUS), `zasilek_macierzynski`, widełki dowolnego zawodu (`widelki=`, `zrodlo=`), `sciezka_awansow` (kroki: lata + kwota, skoki), `sciezka_z_rynku` (poziomy zawodu z WebSearch → kroki po korekcie: `KOREKTA_ZRODLA` kwot, `ROZCIAGNIECIE_TERMINOW` lat), `netto_ze_sciezki`, ścieżki awansów, `emerytura_zus` (kapitał ze składek / dalsze trwanie życia GUS, najniższa emerytura, staż), `szacuj_kapital_zus` |
| `scripts/wywiad.py` | bank pytań `PYTANIA` (tryb ogólny/dokładny, osie czasu obu osób, mieszkanie krok po kroku, wydatki w fazach); `karty(odp, ile)`, `odczytaj`, `formularz(odp, plik)`, `zalozenia(odp)` + `karty_zalozen(odp)`, `profil(odp, plik)` |
| `scripts/profil.py` | wczytanie profilu osoby z `.py` albo `.json` (BAZA, SCENARIUSZE, WARIANTY, ZYCIE, SCIEZKI, FALLBACK, ZRODLA, PROG, MC, WYMAGA_SILNIKA, OPISY_SCENARIUSZY, SKOKI, POTWIERDZONE_SKOKI, ZALOZENIA, BRUTTO) i kontrola wersji silnika |
| `scripts/analizy.py` | tryby: pytania, scenariusze, prognoza, majatek, tornado, sweep, progi, zycie, kariera, breakeven, ryzyko, kontrola, dom, raport, wszystko; `skoki_profilu` + `blokada_skokow` (niepotwierdzony skok dochodu zatrzymuje liczenie, `--mimo-skokow`), `koszty_fazy` |
| `scripts/wykresy.py` | 6 wykresów PNG (scenariusze, majątek z rozbiciem, płynność, dźwignie, kariera, przepływy) |
| `przyklady/profil_szablon.py` | wzór profilu singla ze wszystkimi sekcjami i etykietami źródeł |
| `przyklady/profil_rodzina.py` | wzór profilu pary z dziećmi, domem, macierzyńskim |
| `tests/run_tests.py` | wszystkie testy: silnik, brzegowe (red team), dochody, analizy, niezależna weryfikacja 8 wzorów |

## API silnika
- `M(P(...)).run(log=True)` → `.ev` (zdarzenia: `4/5`, `cykl`, `K_koniec`, `ona_koniec`, `dom`, `dom_przesuniety`, `dom_porzucony`, `dom_test`, `mieszkanie_przesuniete`, `mieszkanie_porzucone`, `mieszkanie_test`, `mieszkanie_splacone`, `downsizing`, `dziura`, `dziura_po_odejsciu`, `ruina`), `.warnings`, `.rows` (rok: `inc`, `cost`, `sur`, `inv`, `R`, `F`, `debt`, `cd`, `prop`, `net_after_tax`, `net_total`, `phase`, `hole`; przy `log=True` także `skl` – koszty roku w kategoriach: mieszkanie, dzieci, auta, podroze, jednorazowe, zycie_i_zdrowie), `.L` (log miesięczny), `.hole`, `.max_cd`, `.cd_end`, `.ruin_at`, `.eff_tax`, `.frozen` (lata z zamrożoną indeksacją).
- `monte_carlo(kw, n=300, vol=0.12, awans_opoznienie=None, dochod_sd=0.0, ...)` → `p10/p50/p90` wieku odejścia, `exit_share`, `survival`, `survival_given_exit`, `no_hole`, `hole_p50`, `max_cd_p90`, `cd_at_exit_share`, `ruin_share`, `ruin_age_p50`, `ruin_po_85` (wiek ruiny), `osz85_p50`, `osz85_p10` (oszczędności w wieku 85 lat); `zwroc_szoki=True` zwraca wylosowane szoki (testy). Losuje zwroty akcji i obligacji, inflację z szokami, stopy kredytów, utratę pracy (4%/rok, 15% w bessie), wypalenie (25%, wiek 35–57), a opcjonalnie opóźnienie awansów (`awans_opoznienie={mies.: p}` przesuwa zmiany `incK/pitK/taxK`) i poziom dochodu (`dochod_sd`) – to samo dla partnera (`awans_opoznienie_G`, `dochod_sd_G`). Utrata pracy losuje się dopiero od pierwszego miesiąca z dochodem danej osoby (nie w latach nauki). Opcje z profilu (`MC`) podaje `analizy.mc_profil`.
- `ev['dom_test']` mówi, który warunek oblał dom (`wklad` / `rata/DSTI` / `budzet`) i z jakimi liczbami. Test budżetu porównuje ratę + utrzymanie (× `fees_creep`) + koszty życia **powtarzalne** (bez aut, ślubu i jednorazowych `extra_flows` z miesiąca testu) z `house_budget_share` × średni dochód z 12 mies. Rozkład na złotówki i dźwignie: `analizy.py dom`.

## Parametry `P()` (wszystkie kwoty realnie, zł z roku `start_year`)
Wartości domyślne to **syntetyczny profil przykładowy** (para ur. 2000) – nie służą do wniosków. Parametry stylu życia (`STYL_ZYCIA`: życie, hobby, nieregularne, zdrowie, koszt dziecka, podróże, pomoc domowa, ubezpieczenia, ślub, auta, pomoc rodzicom, standard, dom, opieka 85+) ustala się z osobą – `analizy.py pytania` wypisuje te, które profil bierze z wartości domyślnych albo ma bez etykiety `[dane]`. Od v9.3 domyślny koszt dziecka 1 700 / 1 550 / 1 700 / 2 200 zł (średnia krajowa 2026 ok. 1 716 zł), podróże 14 / 21 / 28 / 38,5 / 35 / 14 / 3,5 tys. zł, pomoc domowa 1 000 zł. Nieznany klucz → `ValueError` z podpowiedzią.

| Grupa | Parametry |
|---|---|
| Osoby | `start_year`, `birth_year/month`, `horizon_age`, `partner` (False = singiel), `partner_birth`, `partner_start`, `partner_follows` |
| Stan początkowy | `init_R`, `init_F`, `init_T` (+ `init_T_basis` = cena zakupu/wartość), `init_IKE` (+ basis), `init_IKZE`, `init_OKI`, `init_cd` |
| Dochody | `incK`, `incG` = {rok lub (rok, mies): netto}, `boost=((od, do), kwota)`, `barista=(kwota, miesiące)` |
| Podatki | `taxK`, `taxG` = {rok: `uop`/`skala_b2b`/`liniowy`/`ryczalt8_5`/`ryczalt12`/`ryczalt14`}; `pitK`, `pitG` = {rok: stawka krańcowa} (konieczne przy uldze dla młodych); `b2b_health_may`; `ulga_mult` |
| Rodzicielstwo | `births`, `rodzi` (`G` partner / `K` osoba główna), `maternity` (`uop`/`b2b_std`/`b2b_max` albo kwota zasiłku netto zł/mies. z `dochody.zasilek_macierzynski`), `kid_cost`, `kid_fund`, `kid_ortho`, `kids_study`, `kid_until` (do jakiego wieku utrzymanie, 18–30), `kid_flat_help` ((wiek dziecka, kwota) – pomoc przy mieszkaniu) |
| Konta | `reserve_months`, `overpay`, `invest_min`, `ike`, `ikze_uop`, `ikze_b2b`, `limits_growth` (realny wzrost limitów IKE/IKZE z płacami, domyślnie 2%), `oki_cap`, `oki_tax` (liczba lub {rok: stawka}), `ike_close_on_early`, `flat_fund_share` (część nadwyżki przed zakupem mieszkania na fundusz wkładu; reszta na IKZE/IKE/OKI) |
| Dług | `cd_rate` (10% realnie), `cd_ruin_months` (24; próg ruiny) |
| Mieszkanie | `buy_flat`, `flat_buy`, `flat_price`, `flat_price_year` (rok cen; cena, kredyt i gotówka rosną do zakupu o `prop_growth`), `flat_max_postpone` (test wkładu: przesunięcie o rok, potem najem; None = zakup zawsze w terminie), `flat_loan`, `flat_cash_need`, `flat_aid`, `flat_rate`, `flat_years`, `flat_fees`, `flat_reno`, `flat_reno_months`, `rent` (liczba lub {rok: czynsz}), `rent_from`, `keep_flat`, `flat_rent_net`, `study_saving`, `move_cost` |
| Dom | `buy_house`, `house`, `house_price`, `house_price_year`, `house_extra`, `house_furnish`, `house_upkeep`, `house_rate`, `house_years`, `prop_growth`, `house_dti`, `house_budget_share`, `house_min_down`, `house_target_down`, `house_max_postpone`, `house_capex`, `downsize`, `downsize_upkeep` |
| Kredyty | `rate_reset_years`, `rate_path` |
| Rynki | `infl`, `infl_path`, `ret`, `ter`, `safe_ret`, `bond_ret`, `glide` |
| Wydatki | `decline_age`, `decline_rate`, `decline_floor` (spadek wydatków na emeryturze, v9.4), `health_creep_ages` (((wiek_od, stopa), ...) – wzrost kosztów zdrowia zależny od wieku, zastępuje `health_creep`), `car_flex`, `car_flex_max` (zakup auta poza urlopem macierzyńskim i utratą dochodu, v9.4), `single_cost` + `single_living` (przed wspólnymi finansami), `life`, `hobby`, `irregular`, `health`, `health_creep`, `fees_creep`, `creep`, `creep_from/until`, `spend_mult`, `outsourcing`, `insurance`, `wedding`, `car_run`, `car_two_from`, `car_buys`, `parents`, `parents_mult`, `care85`, `care85_prob`, `trav`, `capex`, `extra_flows` |
| Emerytura | `nfz`, `pensK`, `pensG` (netto; licz `dochody.emerytura_zus`), `pensK_age`, `pensG_age` |
| Śmierć partnera | `partner_death` ((rok, mies.)), `death_cost_share` (0,67 – skala OECD), `death_trav_share` (0,6), `partner_death_payout` (polisa), `widow_share` (25% od 2027 r.), `widow_cap` (3 × najniższa emerytura) |
| Późne lata | `late_life` (((wiek_od, mnożnik życia, mnożnik hobby), ...)), `health_65` (koszt zdrowia od 65 lat; None = max(health, 900)) |
| Fazy | `rd`, `th1`, `th2`, `gap`, `guardrails`, `guardrail_trigger` (0,8 szczytu), `guardrail_cut` (30% podróży i hobby), `freeze_indexation`, `shocks=((miesiąc, liczba_mies, 'K'/'G', mnożnik),)` |

`extra_flows`: `((rok, mies), kwota)` jednorazowo albo `(rok_od, rok_do, kwota_mies)` okresowo; kwota ujemna = przychód (spadek, premia, sprzedaż).

## Mechanika (fallback, gdyby kodu zabrakło)
Pętla miesięczna w realnych zł, deflator ze ścieżki inflacji; kredyty nominalne (rata stała, przeszacowanie co N lat przy `rate_path`). Kubełki R i F po `safe_ret`, T (z bazą), IKE (z bazą), IKZE, OKI po `ret` (z glidepath: mieszanka akcji i obligacji). Wpłaty: dług konsumpcyjny → rezerwa (`reserve_months` × koszt powtarzalny) → nadpłata → (przed mieszkaniem: F) → IKZE (zwrot w kwietniu wg stawki krańcowej) → IKE → (przed domem: F) → OKI do limitu salda → T. Wypłaty: R → F → T (19% od zysku) → OKI → IKE (≥ 60 bez podatku) → IKZE (≥ 65: 10%, wcześniej 32%) → dług konsumpcyjny `cd`; po przekroczeniu `cd_ruin_months` kosztów – ruina (ścieżka nieważna). `NEED` liczony wstecz z przepływów emerytalnych netto przy realnym `rd`, przeliczany po zakupie lub porzuceniu domu. Fazy: pełny etat → 4/5 (majątek po podatku i długach ≥ `th1` × NEED) → cykl (≥ `th2`) → odejście, gdy majątek ≥ PV wydatków (z dochodem partnera przez `gap`) i test pomostowy do 60 i 65 r.ż. przechodzi. Guardrail po odejściu: portfel < 80% szczytu → podróże i hobby −30%, indeksacja zamrożona na stałe (Guyton-Klinger).

## Świadome ograniczenia
- Brak walut: kontrakt w EUR/USD wpisuj w PLN po kursie ze źródła (NBP), ryzyko kursowe jako osobny wariant (np. −15%).
- Limit OKI 100 tys. zł stały nominalnie (maleje realnie); limity IKE/IKZE rosną realnie o `limits_growth`.
- Śmierć dotyczy tylko partnera (`partner_death`); śmierć osoby K kończy model - liczy się ją jako osobny profil partnera.
- Emerytura z ZUS: jedna stopa waloryzacji dla konta i subkonta, tablica GUS 2026 z liniowym wzrostem; KRUS, służby mundurowe i emerytury pomostowe poza modelem.
- Danina solidarnościowa, spółki, najem krótkoterminowy, waloryzacja 800+ – poza modelem.
