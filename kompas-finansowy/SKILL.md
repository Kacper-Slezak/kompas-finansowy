---
name: kompas-finansowy
description: Uniwersalny planer finansowy dla każdego w Polsce - FIRE i wcześniejsza emerytura, emerytura z ZUS, nadpłata kredytu vs inwestowanie, etat vs działalność, IKE/IKZE/OKI, zakup mieszkania lub domu, dzieci, ścieżki kariery w dowolnym zawodzie, Monte Carlo i ryzyko. Użyj przy pytaniach o niezależność finansową, emeryturę, oszczędzanie, kredyt hipoteczny, zmianę pracy lub formy zatrudnienia, dla singla, pary lub rodziny.
---

# Kompas finansowy – planer FIRE dla Polski

Miesięczna symulacja przepływów pieniężnych w realnych złotówkach z polskimi podatkami, kontami, ZUS i kredytem, dla dowolnej osoby: każdego zawodu i formy zatrudnienia, singla, pary, rodziny, w dowolnym wieku. Wynik to scenariusze z prawdopodobieństwem, a nie jedna liczba. Model jest narzędziem do myślenia, nie poradą inwestycyjną (KNF: doradztwo wymaga licencji) – zawsze to zaznacz.

## Zasady nienaruszalne
- **Nie zmyślaj danych osoby.** Każda liczba ma etykietę `[dane]`, `[szacunek: uzasadnienie]`, `[źródło: URL, data]` albo `[założenie]`; braki trafiają do notatki jako pytania.
- **Nie zakładaj zawodu, branży ani stylu życia.** Skill nie ma domyślnego zawodu: widełki płac, typowe tempo awansów, sens działalności czy certyfikatów sprawdzasz dla zawodu osoby (WebSearch: raporty płacowe, ogłoszenia, GUS) i podajesz jako `widelki={poziom: (p10, p50, p90)}`. `dochody.WIDELKI['it_devops']` to tylko przykład formatu. Koszt dziecka, podróże, hobby, pomoc domowa, auta, ślub, pomoc rodzicom, cena domu to wybory osoby: wartości domyślne (`STYL_ZYCIA`) są przykładem, przed liczeniem `analizy.py pytania` i wywiad. Gdy wynik wymaga zmiany takiej wartości, nie zmieniaj jej po cichu – pokaż wariant i zapytaj.
- **Plan ma być elastyczny jak życie.** Wydatki odkładalne (auto) nie wypadają w czasie urlopu macierzyńskiego ani utraty dochodu (`car_flex`); na emeryturze potrzeby maleją (`decline_age`); koszty zdrowia rosną głównie z wiekiem (`health_creep_ages`); po śmierci partnera koszty gospodarstwa maleją, a emerytura liczy się jako renta wdowia (`partner_death`).
- **Ścieżka dochodu bez skoków.** Awanse zgodne z typową ścieżką w zawodzie osoby i jej oceną; `pytania` flaguje wzrost netto powyżej 15% rocznie – taki skok wymaga potwierdzenia (awans, zmiana pracy).
- **Próg przeżycia Monte Carlo to decyzja osoby**, nie stała modelu: pokaż `analizy.py progi` (ile lat pracy kosztuje każdy próg i ile kapitału zostaje niewykorzystane) i zapisz wybór w `PROG`.
- **Majątek pokazuj z rozbiciem**: oszczędności (płynne) osobno od nieruchomości i z liczbą lat wydatków (`analizy.py majatek`). „Majątek razem” z domem sugeruje bogactwo, którego nie da się wydać.
- Przepisy, limity, stawki rynkowe i kursy tylko ze źródła sprawdzonego WebSearch w roku liczenia (`references/przepisy.md` to punkt wyjścia).
- **Liczy kod, nie głowa, i kod pisze tabele.** Tabele do notatki generuje `analizy.py raport` – nie przepisuj liczb ręcznie. Po zmianie kodu `python3 tests/run_tests.py` – wszystko musi przejść, nowy błąd = nowy test.
- Profil osoby trzymaj **poza folderem skilla**, z `WYMAGA_SILNIKA = '10.0'` (stara kopia skilla zgłosi błąd zamiast liczyć bez nowych parametrów).
- Nie raportuj samego `survival`: zawsze z `no_hole`, `ruin_share` i `max_cd_p90`.

## Wybór trybu
| Pytanie | Co zrobić |
|---|---|
| Jedno konkretne (nadpłacać czy inwestować? działalność czy etat? czy kurs/certyfikat się opłaci? ile netto z oferty? ile emerytury z ZUS?) | krótki wywiad tylko o potrzebne dane → `analizy.py breakeven` albo funkcja z `dochody.py` (`netto_uop`, `netto_b2b`, `emerytura_zus`) → odpowiedź w czacie z liczbami i warunkiem |
| „Kiedy mogę przestać pracować?”, pełny plan | pełny przebieg poniżej |
| Wybór drogi zawodowej | profil + `SCIEZKI` → `analizy.py kariera --n 200`; niepewność terminu awansów → `MC` w profilu |
| „Czy stać mnie na dom za X?” | `analizy.py dom --profil P [--scenariusz S]`: testy na złotówki, dźwignie, pakiet, MC. Nigdy nie kończ na „dom nie przechodzi” – pokaż, co go odblokowuje i ile to kosztuje w latach pracy |
| „Co jeśli...” (utrata pracy, dziecko, choroba, śmierć partnera, dom) | `ZYCIE`/`WARIANTY` → `zycie`, `tornado` |
| Co ustalić z osobą przed liczeniem | `analizy.py pytania --profil P` |
| Ile ryzyka przyjąć | `analizy.py progi --profil P` (tabela progów przeżycia) |
| Odporność planu | `ryzyko`, `sweep` |
| Tabele do notatki / sprawdzenie starej notatki | `analizy.py raport --profil P --plik T.md [--progi]`; `analizy.py kontrola --profil P --notatka N.md` |

## Pełny przebieg
1. **Kontekst.** Sprawdź, czy osoba ma notatki, vault, CV albo projekt z danymi i poprzednią prognozą – przeczytaj je, nie pytaj o to, co tam jest. Wypisz sprzeczności między źródłami.
2. **Wywiad – interaktywnie, nie pisaniem.** Osoba ma klikać, nie wypisywać liczb: suwaki z wartością odniesienia, przyciski wyboru, pola wyboru. Jedno źródło pytań: `scripts/wywiad.py` (pytania nie zakładają zawodu ani stylu życia; wartości startowe to punkty odniesienia).
   - **Narzędzie pytań z suwakami dostępne** (karty z `kind: number`): `python3 wywiad.py karty [--odpowiedzi odp.json]` daje kolejne karty (po 4 pytania) gotowe do zadania; zadaj jedną-dwie karty, odczytaj odpowiedzi (`wywiad.odczytaj`), dopisz do `odp.json` i wywołaj `karty` ponownie – pytania warunkowe (zakup, partner, dzieci) pojawiają się dopiero po odpowiedzi, od której zależą. Zanim zapytasz, pomiń to, co już wiesz z notatek osoby (wpisz do `odp.json`).
   - **Brak takiego narzędzia, ale jest widżet lub strona** (np. czat z widżetami HTML, artefakt): `python3 wywiad.py formularz --plik formularz.html` – jeden formularz z suwakami i polami wyboru; przycisk „Wyślij” w czacie z widżetami odsyła odpowiedzi jako wiadomość (JSON), gdzie indziej pokazuje JSON do skopiowania.
   - **Tylko tekst:** pytania z karty jako lista z wartościami odniesienia; „ok” = przyjmij wszystkie.
   - Z odpowiedzi: `python3 wywiad.py profil --odpowiedzi odp.json --plik ~/fire/profil_<imie>.py` – gotowy profil z etykietami (`[dane: wywiad]` / `[założenie]`). Potem dopytaj tylko o to, czego formularz nie obejmuje (własna ścieżka awansów, nietypowe dochody, pomoc rodzicom, szczegóły kredytu), i popraw profil.
   Zakres wywiadu (karty `wywiad.py` + dopytanie):
   - **Dane:** daty urodzenia (obu osób), stan kont i długów (gotówka, zwykły rachunek z ceną zakupu, IKE, IKZE, OKI, PPK, kredyty, karty), dochód brutto i forma zatrudnienia teraz i w planie, wspólne finanse i ślub, dzieci, mieszkanie/dom/najem, nadpłata vs inwestowanie. **Emerytura z ZUS:** stan konta i subkonta z PUE ZUS (informacja o stanie konta) i staż; gdy osoba go nie zna – `dochody.szacuj_kapital_zus(lata, średnie brutto)` z etykietą `[szacunek]` i prośbą o sprawdzenie.
   - **Koszty stylu życia:** szkic profilu → `analizy.py pytania` → pytanie o każdą pozycję (koszt dziecka i do kiedy na utrzymaniu, pomoc przy mieszkaniu dziecka, podróże w każdej fazie, hobby, pomoc domowa, auta, ubezpieczenia, pomoc rodzicom, standard życia i jego spadek na starość, dom). Dopytanie też suwakiem albo wyborem: wartość odniesienia ze źródła jako wartość startowa, osoba ją przesuwa. Bez odpowiedzi: wartość odniesienia z `[założenie – niepotwierdzone]`, wariant ±30%, pytanie w „Czego brakuje”.
   - **Kariera:** zawód, stanowisko, poziom i staż dziś; kiedy realnie kolejny poziom (osoba zna swoją firmę lepiej niż widełki); widełki rynkowe jej zawodu i miasta z WebSearch; plany (zmiana pracy, działalność, specjalizacja, przerwa) i prawdopodobieństwo każdej ścieżki → `SCIEZKI`, `FALLBACK`; niepewność terminu awansów i poziomu płac → `MC = dict(awans_opoznienie={0: p0, 12: p12, 24: p24}, dochod_sd=0.1)`.
   - **Opcje symulacji:** próg przeżycia (tabela `progi`), zmienność 12–18%, spadek wydatków na emeryturze, koszty zdrowia według wieku, elastyczne zakupy, guardrails, glidepath, część oszczędności przed zakupem mieszkania na emeryturę (`flat_fund_share`), scenariusze życiowe (utrata pracy, choroba, śmierć partnera z polisą i bez), warianty ±30%. Lista w `analizy.py pytania`.
3. **Profil.** Wygeneruj go z wywiadu (`wywiad.py profil`) albo skopiuj `przyklady/profil_szablon.py` (singiel) lub `przyklady/profil_rodzina.py` (para/rodzina) do folderu osoby jako `profil_<imie>.py` (szablon sam znajduje najnowszą wersję skilla; `FIRE_SKILL_SCRIPTS` wymusza konkretną). Dochody z brutto funkcjami `dochody.py`, stawka krańcowa PIT w `pitK/pitG`, emerytura `pensK/pensG` z `dochody.emerytura_zus` (przy wcześniejszym odejściu `do_roku` = rok końca pracy, drugi przebieg). Uzupełnij `ZRODLA`, `SCENARIUSZE` (ostrożny / realistyczny / ambitny / pakiet dźwigni), `WARIANTY`, `ZYCIE`, `SCIEZKI`, `PROG`, `MC`.
4. **Liczenie** (z katalogu `scripts/`; `wszystko` zaczyna od ostrzeżenia, gdy zostały niepotwierdzone koszty albo skoki dochodu):
   - `python3 analizy.py wszystko --profil P` – prognoza, scenariusze z MC, majątek z rozbiciem, tornado, życie, kariera, ryzyko, dom;
   - `python3 analizy.py progi --profil P` – progi przeżycia → osoba wybiera → `PROG`; `sweep` daje `rd` dla wybranego progu → wpisz do `BAZA` i przelicz;
   - `python3 analizy.py kariera --profil P --n 200`; `breakeven --brutto X --forma ryczalt12`.
5. **Diagnoza.** Ostrzeżenia z `M.warnings`; ruina = ścieżka nieważna; dom oblany → `analizy.py dom`; nadmiar kapitału (`nadmiar`) → rozmowa o progu i guardrails, nie cichy wybór.
6. **Wykresy:** `python3 wykresy.py KATALOG --profil P --prefiks <prefiks>` (scenariusze, majątek z rozbiciem, płynność, dźwignie, kariera, przepływy); obejrzyj PNG.
7. **Checklista** `references/checklista.md` – każdy punkt: uwzględniony / pominięty / do sprawdzenia.
8. **Notatka i zapis** wg `references/raport.md`: tabele z `analizy.py raport --plik`, Ty piszesz streszczenie, wnioski, założenia i pytania. Po zapisie `kontrola` na gotowej notatce.
9. **Odpowiedź:** główny wniosek z warunkiem, kilka liczb (oszczędności osobno od nieruchomości), wybrany próg przeżycia, niepotwierdzone koszty, pytania, gdzie zapisano.

## Pliki
- `scripts/fire_pl_engine.py` – silnik v10.1 (API i parametry: `references/silnik.md`; `STYL_ZYCIA` – parametry do wywiadu)
- `scripts/dochody.py` – brutto → netto, widełki dowolnego zawodu, ścieżki awansów, emerytura z ZUS ze składek
- `scripts/wywiad.py` – interaktywny wywiad: karty z suwakami i wyborami, formularz HTML, profil z odpowiedzi
- `scripts/profil.py`, `scripts/analizy.py`, `scripts/wykresy.py` – profil i analizy dla dowolnej osoby
- `przyklady/` – dwa syntetyczne profile-wzory (bez zawodu i danych osobowych)
- `tests/` – 92 testy + 8 niezależnych weryfikacji wzorów (`run_tests.py`)
- `references/` – `silnik.md`, `przepisy.md`, `checklista.md`, `raport.md`

Wymagania: Python 3.10+, numpy, matplotlib (do wykresów).
