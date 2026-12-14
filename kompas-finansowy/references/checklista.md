# Checklista recenzenta i lekcje z audytów

Każdy punkt w notatce: uwzględniony / świadomie pominięty / do sprawdzenia.

## Dane wejściowe
- [ ] Stan kont i długów na start (`init_*`, z bazą kosztową T i IKE). Bez tego model startuje od zera.
- [ ] Daty urodzenia obu osób (emerytura i NFZ partnera od jego wieku).
- [ ] Forma opodatkowania każdej osoby w czasie (`taxK/taxG`) i **krańcowa** stawka PIT (`pitK/pitG`) przy uldze dla młodych.
- [ ] Dochód netto liczony z brutto przez `dochody.py`, nie wpisany z głowy; ścieżka p10/p50/p90, nie jedna linia.
- [ ] Każda liczba z etykietą: `[dane]`, `[szacunek]`, `[źródło: URL, data]`, `[założenie]`. Brak danych → „do sprawdzenia”, nie zmyślona wartość.
- [ ] Sprzeczne źródła (np. dwie notatki z różnymi datami/kwotami) wypisane, z decyzją i uzasadnieniem.
- [ ] **Koszty stylu życia ustalone z osobą** (`analizy.py pytania` bez pozycji „DOMYŚLNA SILNIKA”); każda niepotwierdzona pozycja ma etykietę `[założenie – niepotwierdzone]`, wariant ±30% i pytanie w notatce. Lekcja z 12.2026: domyślne koszty rodziny (dziecko 2 200–2 800 zł, podróże 20–40 tys. zł) przy realnym dochodzie dały dług w latach małych dzieci, a model po cichu je obniżył – decyzję o stylu życia podejmuje osoba.
- [ ] **Elastyczność planu:** zakupy aut i inne odkładalne wydatki nie wypadają w czasie urlopu macierzyńskiego ani utraty dochodu (`car_flex`, `M.car_moves`); spadek wydatków na emeryturze ustalony z osobą (`decline_age`). Lekcja z 12.2026: stałe wydatki do 100 lat i próg przy rd = 0% dawały kilka milionów zł niewydanego majątku w wieku 85 lat.
- [ ] **Kariera z rynku, po korekcie:** poziomy, pensje i staż na poziomie z WebSearch dla zawodu i miasta (`{p}_rynek`, każde źródło z typem: mediana / gus / ogłoszenia / deklaracja / forum); relacje z forów i ankiet obniżone i rozciągnięte w czasie (`sciezka_z_rynku`); własne deklaracje osoby tylko, gdy sama je poda.
- [ ] **Ścieżka dochodu bez skoków** – poziom stanowiska w czasie potwierdzony; `pytania` nie flaguje wzrostu netto > 15% rocznie albo osoba potwierdziła skok (awans, zmiana pracy). Lekcja z 12.2026: płaca poziomu, który w tym zawodzie osiąga się po 5–8 latach, wpisana po 2 latach pracy.
- [ ] **Zawód osoby, nie domyślny:** widełki i tempo awansów z WebSearch dla jej zawodu i miasta (`widelki=`), ze źródłem i datą; przykład `it_devops` nie służy do wniosków dla innych zawodów.
- [ ] **Emerytura z ZUS policzona** (`dochody.emerytura_zus`): kapitał z PUE ZUS albo `szacuj_kapital_zus` z etykietą `[szacunek]`; przy wcześniejszym odejściu składki tylko do roku odejścia; działalność = składki od podstawy minimalnej; staż do najniższej emerytury (20/25 lat). Lekcja z 12.2026: emerytura wpisana z głowy różniła się od wyliczonej ze składek kilkukrotnie.

- [ ] **Próg przeżycia wybrany przez osobę** (`analizy.py progi` pokazany, `PROG` w profilu); majątek w notatce z rozbiciem na oszczędności i nieruchomość (`majatek`); ostrzeżenie `nadmiar` omówione. Lekcja z 12.2026: „3 mln zł w wieku 45 lat” to w większości dom, a próg 88% zostawiał kilka milionów niewydanych w wieku 85 lat.

- [ ] **Scenariusz testowy 01 (12.2026) – lekcje:** (1) gotowe „+8% / +15% co 3 lata” dawały junior → mid +63% w 2 lata i 14 → 30 tys. zł przychodu w 10 lat – awanse tylko z potwierdzonym terminem i kwotą; (2) partner pojawił się dopiero w trakcie rozmowy – pytaj o niego na początku; (3) przyjęto koszty w czasie nauki bez pytania – pytaj, z czego osoba żyje w nauce; (4) mieszkanie kupione bez wkładu (brak pokryty długiem) – test wkładu `flat_max_postpone`; (5) cena mieszkania nie rosła do zakupu – `flat_price_year`; (6) te same podróże w każdej fazie życia – podróże w fazach; (7) urlop macierzyński tylko dla partnera – `rodzi`, zasiłek z etapu ZUS.
- [ ] **Założenia pokazane przed liczeniem** (`wywiad.py zalozenia`), zaznaczone do zmiany – dopytane.
- [ ] **Mieszkanie:** cena z tego, co osoba zna (`cena_sposob`: metraż / pokoje / kwota), oszacowane wielkości w założeniach; metraż i pokoje pasują do planowanej liczby dzieci; parking i wykończenie (1 000–2 500 zł/m²) doliczone; cena w cenach dzisiejszych z `flat_price_year`; warianty wzrostu cen 0% / 3%.

## Poprawność modelu
- [ ] Brak nadpłat i inwestycji z pustego konta; kolejność wpłat jak w `silnik.md`.
- [ ] Najem liczony do dnia zakupu mieszkania; `single_cost` zastępuje najem tylko przed wspólnymi finansami.
- [ ] Każdy brak gotówki = dług konsumpcyjny z odsetkami; raportuj `hole`, `max_cd`, `ruin_at`. Ścieżka z ruiną jest nieważna – nie wyciągaj z niej wniosków o wieku odejścia.
- [ ] Rezerwa liczona z kosztów powtarzalnych (bez wydatków jednorazowych).
- [ ] Kredyty w nominale z dnia zakupu; przeszacowanie stóp w MC.
- [ ] Dom: LTV, DSTI ze średniego dochodu z 12 mies., test budżetu; gdy oblany – podaj z `ev['dom_test']`, który warunek i o ile tańszy dom / wyższy dochód przechodzi.
- [ ] Próg odejścia po podatku odroczonym i długach + test pomostowy do 60 i 65 r.ż.
- [ ] OKI z podatkiem od nadwyżki (ścieżka roczna), IKZE wg formy, ulga prorodzinna wg formy i progu.

## Metodologia (lekcje z misji)
- [ ] **Sweep `rd` obowiązkowy.** Przy odejściu ~45 r.ż. (horyzont ~55 lat) nawet 1,5% bywa za mało – przeżycie 78% i ruina 19%; dopiero 0,5% dało 90%. Nie przyjmuj wartości domyślnej.
- [ ] **Tornado na dwóch horyzontach** (10 i ~34 lata). Glidepath i `rd` działają dopiero przy wychodzeniu z pracy – na 10 latach wyglądają na zerowe.
- [ ] Wariant opóźniający odejście ma wyższy majątek w długim horyzoncie tylko przez dłuższą pracę – czytaj razem ze zmianą miesiąca odejścia.
- [ ] **EV ścieżek kariery** = p × sukces + (1 − p) × (ścieżka zapasowa − koszt nauki). Obok EV zawsze gałąź prawdopodobniejsza (mediana się przeżywa, EV nagradza ogon). Ryzyko mierz MC (`ruin_share`), nie stosunkiem EV/rozrzut – ten algebraicznie redukuje się do p.
- [ ] p każdej ścieżki z uzasadnieniem (wymagania, staż, konkurencja), nie z nadziei.
- [ ] B2B porównuj z etatem **po** księgowości, przestojach, urlopie i chorobowym; emerytura i zdolność kredytowa osobno.
- [ ] Ryzyko kolejności zwrotów: ta sama średnia, zła dekada tuż po odejściu – największy trwały ubytek. Brak dziury przy wieloletnim zamrożeniu indeksacji to cięcie standardu, nie odporność.
- [ ] Zmienność 12% to dolna granica; pokaż MC przy 15–18%.
- [ ] Dwa założenia naraz (siatka) – nie sumują się liniowo; jedna liczba „FIRE w wieku X” nie jest prognozą.
- [ ] Niezabezpieczony kurs PLN zwykle łagodzi globalne spadki (złoty słabnie w awersji do ryzyka), ale nie przy szoku lokalnym.
- [ ] Po każdej zmianie kodu lub danych: wszystkie wyniki przeliczone **jednym** kodem (rozjazdy między plikami wyników to typowy błąd).
- [ ] **Kontrola notatki:** `analizy.py kontrola --notatka X.md` przelicza liczby od nowa; brak liczby = notatka nieaktualna. Zaokrąglenie „1,3 mln” jest za zgrubne (różne wartości dają ten sam napis).

## Ryzyka życiowe i dźwignie
- [ ] Utrata pracy, wypalenie, choroba, dziecko, rozwód, śmierć partnera (`partner_death` z polisą i bez – koszty gospodarstwa maleją, renta wdowia), wsparcie rodziców, przeprowadzka – jako `ZYCIE`.
- [ ] Dzieci: do kiedy na utrzymaniu (`kid_until`), pomoc przy mieszkaniu (`kid_flat_help`) – ustalone z osobą.
- [ ] Niepewność kariery w Monte Carlo (`MC`: `awans_opoznienie`, `dochod_sd`), gdy termin awansów jest niepewny.
- [ ] Opieka 85+, outsourcing przy małych dzieciach, ortodoncja, ubezpieczenia od niezdolności do pracy i na życie, `health_creep`, `fees_creep` (inflacja kategorii przesuwa datę odejścia – zawsze pokaż wariant).
- [ ] Dźwignie: downsizing, najem vs mieszkanie przejściowe, FIRE bez domu, IKZE vs nadpłata, kontrakt zagraniczny (z ryzykiem kursowym), leasing sprzętu do działalności, fundusz dziecka w portfelu rodziców, rozdzielność majątkowa przy działalności.
