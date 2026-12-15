---
name: kompas-finansowy
description: Uniwersalny planer finansowy dla każdego w Polsce - FIRE i wcześniejsza emerytura, emerytura z ZUS, nadpłata kredytu vs inwestowanie, etat vs działalność, IKE/IKZE/OKI, zakup mieszkania lub domu, dzieci, ścieżki kariery w dowolnym zawodzie, Monte Carlo i ryzyko. Użyj przy pytaniach o niezależność finansową, emeryturę, oszczędzanie, kredyt hipoteczny, zmianę pracy lub formy zatrudnienia, dla singla, pary lub rodziny.
---

# Kompas finansowy – planer FIRE dla Polski

Miesięczna symulacja przepływów pieniężnych w realnych złotówkach z polskimi podatkami, kontami, ZUS i kredytem, dla dowolnej osoby: każdego zawodu i formy zatrudnienia, singla, pary, rodziny, w dowolnym wieku. Wynik to scenariusze z prawdopodobieństwem, a nie jedna liczba. Model jest narzędziem do myślenia, nie poradą inwestycyjną (KNF: doradztwo wymaga licencji) – zawsze to zaznacz.

## Zasady nienaruszalne
- **Nie zmyślaj danych osoby.** Każda liczba ma etykietę `[dane]`, `[szacunek: uzasadnienie]`, `[źródło: URL, data]` albo `[założenie]`; braki trafiają do notatki jako pytania.
- **Nie zakładaj zawodu, branży ani stylu życia.** Widełki płac i tempo awansów sprawdzasz dla zawodu i miasta osoby (WebSearch: raporty płacowe, GUS, ogłoszenia) – `dochody.WIDELKI['it_devops']` to tylko wzór formatu. Ogłoszenia i benchmarki portali to stawki ofert, nie mediany wypłat: `zrodlo='ogloszenia'` obniża je o 10%. Koszty dziecka, podróże, hobby, auta, ślub, cena domu to wybory osoby; wartość domyślna to punkt odniesienia, nie odpowiedź.
- **Ścieżka dochodu z rynku, nie z marzeń.** Domyślnie (`{p}_awanse = 'rynek'`) awanse liczysz z danych dla zawodu i miasta osoby: po pytaniu o zawód wyszukaj (WebSearch) typowe poziomy, pensję na każdym poziomie i staż, od którego ludzie go osiągają – raporty płacowe, GUS, ogłoszenia, a także relacje ludzi (fora, Reddit, ankiety portali). Zapisz je w odpowiedziach jako `k_rynek` / `g_rynek` = `{"zrodla": "nazwy i data", "poziomy": [{"nazwa": "mid", "lata": 3, "brutto": 16000, "zrodlo": "forum"}]}`; `zrodlo` to `mediana`, `gus`, `ogloszenia`, `deklaracja` (ankiety) albo `forum`. Kod sam obniża przechwałki: kwoty z forów −20%, z ankiet −15%, z ogłoszeń −10%, a lata do poziomu wydłuża ×1,4 / ×1,3 / ×1,2 (`dochody.sciezka_z_rynku`). Osoba niczego nie musi potwierdzać. Może zamiast tego podać własne terminy i kwoty (`wlasne`) albo wybrać `bez` (tylko +1% realnie rocznie). Bez danych rynku wywiad ostrzega i liczy bez awansów. Skok > 15% realnie rocznie z **własnych** deklaracji **blokuje liczenie**, dopóki osoba go nie potwierdzi (`POTWIERDZONE_SKOKI = {rok: 'powód'}`); skoki z rynku są już skorygowane i nie blokują.
- **Najpierw założenia, potem liczby.** Przed liczeniem pokaż osobie listę „przyjmuję X” (`wywiad.py zalozenia`) jako kartę do potwierdzenia – nie dopiero w notatce.
- **Plan elastyczny jak życie.** Auto nie wypada w czasie urlopu macierzyńskiego ani utraty pracy (`car_flex`); zakup mieszkania przesuwa się, gdy brakuje wkładu (`flat_max_postpone`), a bez wkładu plan zostaje przy najmie (bank nie da kredytu bez wkładu); na starość potrzeby maleją (`decline_age`, `late_life`); zdrowie drożeje z wiekiem (`health_creep_ages`); po śmierci partnera koszty maleją, emerytura to renta wdowia (`partner_death`).
- **Próg przeżycia Monte Carlo to decyzja osoby** (`analizy.py progi`), zapisany w `PROG`. Pokazuj też wiek ruiny: ruina w wieku 95 lat to inne ryzyko niż w wieku 30 lat.
- **Majątek z rozbiciem**: oszczędności osobno od nieruchomości, z liczbą lat wydatków.
- Przepisy, limity i stawki tylko ze źródła sprawdzonego WebSearch w roku liczenia (`references/przepisy.md` to punkt wyjścia).
- **Liczy kod i kod pisze tabele** (`analizy.py raport`) – liczb nie przepisuje się ręcznie. Po zmianie kodu `python3 tests/run_tests.py` – wszystko musi przejść, nowy błąd = nowy test.
- Profil osoby **poza folderem skilla**, z `WYMAGA_SILNIKA = '11.0'`.
- Nie raportuj samego `survival`: zawsze z `no_hole`, `ruin_share` (i wiekiem ruiny) oraz `max_cd_p90`.

## Wybór trybu
| Pytanie | Co zrobić |
|---|---|
| Jedno konkretne (ile netto z oferty? działalność czy etat? ile zasiłku macierzyńskiego? ile emerytury z ZUS? nadpłacać czy inwestować?) | dopytaj tylko o potrzebne dane → funkcja z `dochody.py` (`netto_uop`, `netto_b2b` z `etap_zus`, `sciezka_b2b`, `zasilek_macierzynski`, `emerytura_zus`) albo `analizy.py breakeven` → odpowiedź w czacie z liczbami i warunkiem |
| „Kiedy mogę przestać pracować?”, pełny plan | pełny przebieg poniżej |
| Wybór drogi zawodowej | profil + `SCIEZKI` → `analizy.py kariera --n 200` |
| „Czy stać mnie na mieszkanie / dom za X?” | `analizy.py dom` (dom) albo zdarzenia `mieszkanie_test` / `mieszkanie_porzucone` w przebiegu; zawsze pokaż, co odblokowuje zakup i ile to kosztuje w latach pracy |
| „Co jeśli...” | `ZYCIE` / `WARIANTY` → `zycie`, `tornado` (kolumna „zakupy” pokazuje, czy wariant zmienia decyzję o zakupie) |
| Ile ryzyka przyjąć | `analizy.py progi` |
| Tabele do notatki / kontrola starej notatki | `analizy.py raport --plik T.md [--progi]`; `analizy.py kontrola --notatka N.md` |

## Pełny przebieg
1. **Kontekst.** Jeśli osoba ma notatki, vault albo projekt z danymi i wcześniejszą prognozą, a pozwala z nich korzystać – przeczytaj je i nie pytaj o to, co tam jest; odpowiedzi z nich wpisz do `odp.json`. Wypisz sprzeczności między źródłami.
2. **Wywiad interaktywny** (`scripts/wywiad.py`; osoba klika, nie pisze):
   - Pierwsza karta to **tryb**: *ogólny* (kilka kart, reszta jako jawne założenia) albo *dokładny* (osie czasu obu osób, staż, zmiana formy zatrudnienia, wydatki i podróże w fazach, mieszkanie krok po kroku).
   - `python3 wywiad.py karty --odpowiedzi odp.json --ile 2` → zadaj 1–2 karty narzędziem pytań (suwaki `kind: number` z wartością startową, wybory, pola wyboru), odczytaj (`wywiad.odczytaj`), dopisz do `odp.json`, powtórz. Pytania warunkowe (partner, nauka, zakup, dzieci) pojawiają się po odpowiedzi, od której zależą.
   - **Partner od razu**, gdy plan obejmuje parę: etap (praca / nauka), zawód, forma, kwota z oferty, start pracy, awanse.
   - **Dane rynku przed liczeniem:** gdy awanse są „z rynku”, po poznaniu zawodu wyszukaj ścieżkę płac i dopisz `k_rynek` / `g_rynek` do pliku odpowiedzi (format wyżej). Pokaż osobie w jednym zdaniu, jaką ścieżkę przyjmujesz po korekcie.
   - **Rodzina:** kto bierze urlop i czy dzielicie go (druga osoba bierze końcówkę 12 miesięcy); osoba na działalności może podnieść podstawę ZUS rok przed porodem – pokaż zasiłek i dopłatę składek. Wsparcie rodziny w czasie pracy i pomoc rodzicom na starość to osobne pytania.
   - **Cena mieszkania z tego, co osoba wie:** metraż i cena za m², liczba pokoi i cena za m² (metraż typowy) albo cena całkowita (metraż szacowany tylko do czynszu). Nie dopytuj o wielkości, których osoba nie zna.
   - Przed suwakami pensji i ceny za m² sprawdź WebSearch medianę widełek zawodu i ceny w lokalizacji osoby – podaj je w treści pytania jako punkt odniesienia.
   - Bez narzędzia pytań: `python3 wywiad.py formularz --plik f.html` (suwaki, wybory, pytania warunkowe na bieżąco, motyw jasny/ciemny; „Wyślij” odsyła JSON przez `sendPrompt`). Tylko tekst: lista z wartościami odniesienia, „ok” = przyjmij.
3. **Założenia przed liczeniem.** `python3 wywiad.py zalozenia --odpowiedzi odp.json` → karty „Które z tych założeń zmienić?” (pola wyboru, po 4). Zaznaczone dopytaj (suwakiem), uwagi (skok dochodu, za mało pokoi) omów.
4. **Profil.** `python3 wywiad.py profil --odpowiedzi odp.json --plik ~/fire/profil_<imie>.py` – gotowy profil: ścieżki dochodu z etapami ZUS i stażem, zasiłek macierzyński z etapu ZUS, cena mieszkania w cenach dzisiejszych (`flat_price_year`), podróże w fazach, `OPISY_SCENARIUSZY`, `ZALOZENIA`, `SKOKI`, `MC` dla obu osób; `ZRODLA` z kluczami parametrów silnika. Szablony ręczne: `przyklady/profil_szablon.py`, `przyklady/profil_rodzina.py`.
5. **Liczenie** (z `scripts/`): `analizy.py progi --profil P` → osoba wybiera próg → `PROG`; `analizy.py wszystko --profil P`; `analizy.py raport --profil P --plik tabele.md --progi`. Niepotwierdzony skok dochodu zatrzyma liczenie – wróć do osoby (`--mimo-skokow` tylko do podglądu).
6. **Diagnoza.** Ostrzeżenia z modelu; ruina wcześnie (zakup ponad siły) ≠ ruina późno (koszty opieki); brak wkładu → co odblokowuje zakup; nadmiar kapitału → rozmowa o progu i guardrails.
7. **Wykresy:** `python3 wykresy.py KATALOG --profil P --prefiks <prefiks>`; obejrzyj PNG.
8. **Checklista** `references/checklista.md`, potem **notatka** wg `references/raport.md`: tabele z `raport` (scenariusze z opisem założeń, najważniejsze liczby, majątek z rozbiciem, koszty w fazach, dźwignie z kolumną zakupów, życie, ryzyko, rok po roku, założenia, „skąd te liczby”, co model uwzględnia, słowniczek) + Twoje streszczenie, wnioski i pytania. Po zapisie `kontrola`.
9. **Odpowiedź:** główny wniosek z warunkiem, kilka liczb (oszczędności osobno od nieruchomości), próg przeżycia, założenia do potwierdzenia, gdzie zapisano.

## Pliki
- `scripts/fire_pl_engine.py` – silnik v11.0 (parametry: `references/silnik.md`)
- `scripts/dochody.py` – brutto → netto (etat, zlecenie, działalność: ryczałt 8,5/12/14%, liniowy, skala; etapy ZUS), widełki dowolnego zawodu, ścieżka awansów, zasiłek macierzyński, emerytura z ZUS
- `scripts/wywiad.py` – wywiad: tryby, karty z suwakami, formularz HTML, założenia, profil z odpowiedzi
- `scripts/profil.py`, `scripts/analizy.py`, `scripts/wykresy.py` – profil, analizy, raport, wykresy
- `przyklady/` – syntetyczne profile-wzory; `tests/` – 115 testów + 8 weryfikacji wzorów, scenariusz testowy 01
- `references/` – `silnik.md`, `przepisy.md`, `checklista.md`, `raport.md`

Wymagania: Python 3.10+, numpy, matplotlib (do wykresów).
