# Polskie przepisy i domyślne koszty (stan sprawdzony 2026-12-03, ZUS i renta wdowia 2026-12-13)

Każdą liczbę z tej listy, która wpływa na wynik, weryfikuj WebSearch w roku liczenia i podawaj ze źródłem. Wartości z pamięci oznaczaj jako niezweryfikowane.

## Podatki i konta
- Belka 19% od zysku nominalnego, przy sprzedaży.
- IKE: limit 3× prognozowane przeciętne wynagrodzenie – 2027: **30 099 zł** (podstawa 10 033 zł). Wypłata po 60 bez podatku; wcześniejszy zwrot = 19% od zysku (model ostrożnie: po zwrocie koniec wpłat – sprawdź u prowadzącego).
- IKZE: 1,2× (2027: **12 039,60 zł**), przy działalności 1,8× (**18 059,40 zł**). Zwrot podatku wg **krańcowej** stawki: skala 12/32%, liniowy 19%, ryczałt wg stawki (12%, 8,5%). Wypłata po 65: 10% od całości; wcześniej tylko całość wg skali.
- OKI: zwolnienie z Belki do salda 100 tys. zł nominalnie na osobę; od nadwyżki podatek od wartości aktywów, płatny także przy stracie – 0,85% w 2027 r., od 2028 r. 19% stopy referencyjnej NBP z 31 października roku poprzedniego (min. 0,1%). Ścieżkę roczną aktualizuj co roku.
- PIT skala: 12% do 120 tys. zł podstawy, 32% wyżej, kwota zmniejszająca 3 600 zł. Ulga dla młodych do 26 r.ż.: PIT 0 do 85 528 zł przychodu rocznie – po jej wyczerpaniu przy ~15 tys. zł brutto część dochodu wpada w 32%.
- Składki pracownika: 13,71% (emerytalna, rentowa, chorobowa), zdrowotna 9% od podstawy po ZUS, PPK 2%.
- Umowa zlecenie: KUP 20% przychodu po składkach; uczeń/student < 26 bez ZUS.
- Działalność nierejestrowana: od 2026 r. limit kwartalny 225% minimalnego wynagrodzenia (2027: 11 137,50 zł przy minimalnej 4 950 zł).
- B2B: składka zdrowotna na ryczałcie progowa (60/100/180% przeciętnego wynagrodzenia, progi 60 tys. i 300 tys. zł przychodu) – podawaj jawnie; roczne rozliczenie w maju; księgowość 150–350 zł/mies.; przestoje ~1 mies./rok.
- Ulga prorodzinna: tylko na skali (UoP albo działalność na zasadach ogólnych); do 18 r.ż., do 25 przy nauce; przy 1 dziecku próg dochodu 112 tys. zł (małżonkowie).
- 800+ (nieindeksowane w modelu); danina solidarnościowa 4% powyżej 1 mln zł dochodu (poza modelem).
- Darowizny przed ślubem: grupa III, zwolnienie 5 733 zł na 5 lat – wspólne finanse przed ślubem → ostrzeżenie.

## ZUS, NFZ, świadczenia
- Emerytura z ZUS (system zdefiniowanej składki): (kapitał + subkonto) / średnie dalsze trwanie życia w miesiącach. Składka emerytalna 19,52% podstawy (12,22% konto, 7,3% subkonto), roczny limit podstawy 30 × prognozowane przeciętne wynagrodzenie (2027: 300 990 zł); działalność: podstawa min. 60% prognozowanego przeciętnego (2027: 6 019,80 zł) – stąd dużo niższa emerytura niż z etatu przy tym samym dochodzie. Tablica GUS z 25.03.2026 (obowiązuje 1.04.2026–31.03.2027): 60 lat – 268,9 mies., 65 lat – 222,7 mies.; co rok ok. +2 mies. [stat.gov.pl]. Liczy `dochody.emerytura_zus`; stan konta – PUE ZUS.
- **Etapy ZUS działalności 2027** (obwieszczenie z 3.11.2026; fakturownia.pl, norman.finance, firmove.pl – sprawdzone 2026-12-14): ulga na start 6 pełnych miesięcy (bez społecznych, zdrowotna obowiązkowa) → preferencyjny ZUS 24 miesiące od podstawy 1 485 zł (469,85 zł z chorobowym, 433,47 zł bez) → duży ZUS od 6 019,80 zł (2 052,15 zł z chorobowym, 1 904,66 zł bez). Mały ZUS Plus (od dochodu, do 36 mies.) poza modelem. Minimalna zdrowotna (skala, liniowy) 445,50 zł od lutego 2027; liniowy 4,9% dochodu. Liczy `dochody.netto_b2b(etap_zus=...)`, `sciezka_b2b`.
- **Ryczałt 14%**: usługi w zakresie opieki zdrowotnej (PKWiU dział 86 – lekarze, dentyści, pielęgniarki, fizjoterapeuci), architekci i inżynierowie (`ryczalt14`).
- **Zasiłek macierzyński**: 81,5% podstawy przez cały okres albo 100% przez 6 mies. i 70% dalej; podstawa = wynagrodzenie (etat) albo podstawa składek (działalność) minus 13,71%. Na działalności tylko z dobrowolnym chorobowym (90 dni przed porodem); przy uldze na start albo bez chorobowego świadczenie rodzicielskie 1 000 zł przez 52 tygodnie. Kontrolnie 2026: preferencyjny 1 013,97 zł, duży ZUS 3 974,85 zł (ifirma.pl). Liczy `dochody.zasilek_macierzynski`.
- **Wykończenie mieszkania 2026**: ok. 1 000–2 500 zł/m² (kb.pl), pod klucz 1 800–3 500 zł/m² (muratordom.pl).
- **Ceny mieszkań realnie**: indeks Eurostatu dla Polski 2015 = 100 → 215 (pierwotny) i 232 (wtórny) w 2026 r., czyli realnie ok. 3% rocznie w ostatniej dekadzie, ale 2008–2023 bywały okresy realnych spadków (−11% od szczytu 2021 do I kw. 2023) – domyślnie 1%, warianty 0% i 3%.
- Najniższa emerytura od 1.03.2026: 1 978,49 zł brutto, przy stażu 25 lat (mężczyźni) / 20 lat (kobiety) [Monitor Polski 2026 poz. 220].
- Renta wdowia: 100% jednego świadczenia + 15% drugiego, **od 1.01.2027 r. 25%**; renta rodzinna dla jednej osoby to 85% świadczenia zmarłego; łącznie najwyżej 3 × najniższa emerytura (5 935,47 zł od 03.2026) [zus.pl, gov.pl].
- Dobrowolne NFZ ≈ 850 zł/mies., gdy nikt nie pracuje i nikt nie ma emerytury (współmałżonek może być zgłoszony); praca dorywcza nie zwalnia z NFZ.
- Zasiłek macierzyński: UoP 100%/81,5%; B2B standardowy ≈ 3 400 zł netto; podwyższenie podstawy przed ciążą – ryzyko kontroli ZUS; przerwa między zasiłkami krótsza niż 3 miesiące nie zmienia podstawy (szczegóły B2B do weryfikacji).

## Kredyt i nieruchomości
- Rekomendacja S: DSTI 40% (dochód do średniej regionu) / 50% powyżej; wkład min. 20% (LTV 80%). Bank liczy B2B ostrożniej, zwykle po 12–24 mies. działalności.
- Zakup: PCC/notariusz/prowizja ≈ 3,5% ceny domu na rynku wtórnym; wyposażenie i ogród osobno; sprzedaż: prowizja ~3% + odświeżenie.
- Utrzymanie domu ~3 500 zł/mies. (media + fundusz remontowy) + duże remonty co 15–25 lat.

## Koszty i benchmarki
- Opieka 85+: 6,5–9,5 tys. zł na osobę/mies. (model: `care85` × `care85_prob`).
- Koszt dziecka (Centrum im. Adama Smitha 2026): średnio 1 716 zł/mies., 371 tys. zł do 18 lat; drugie dziecko ok. 80%, trzecie ok. 60% kosztu pierwszego (efekt skali). To punkt odniesienia do pytania, nie wartość za osobę.
- Zdrowie realnie drożeje szybciej niż CPI (GUS: usługi medyczne ~5% przy inflacji 3%; stomatologia ~9% r/r) – wariant `health_creep` 1–2%.
- Użytkowanie mieszkania i nośniki energii drożeją szybciej niż CPI (GUS 2026: kategoria +4,3% r/r przy CPI 2,1–3,0%) – wariant `fees_creep` 1–2% (czynsz, media, najem, utrzymanie domu; wpływa też na próg odejścia i test domu).
- Zmienność portfela: domyślne 12% to dolna granica; MSCI ACWI 10-letnie odch. std. ~14–17% (z kryzysem 2008–09).
- SWR: Morningstar 3,9% (30 lat), ERN 3,25–3,5% dla 50–60 lat; wydatki emerytalne spadają ~1–2%/rok, wyraźniej po 75 i 85.
- Kursy walut tylko z tabeli NBP z datą.
