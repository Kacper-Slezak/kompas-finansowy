# kompas-finansowy – uniwersalny planer FIRE dla Polski

Skill dla Claude: symulacja finansów osobistych w polskich realiach (UoP, B2B, zlecenie, IKE/IKZE/OKI, Belka, ZUS, NFZ, kredyt, Rekomendacja S, dzieci, mieszkanie, dom) z Monte Carlo, analizą ryzyka i ścieżkami kariery. Dla singla, pary i rodziny. Folder nie zawiera niczyich danych osobowych.

## Struktura
```
kompas-finansowy/
  SKILL.md                 instrukcja dla Claude (tryby, zasady, przebieg)
  references/              silnik.md, przepisy.md, checklista.md, raport.md
  scripts/                 fire_pl_engine.py (v11.0), dochody.py, wywiad.py, profil.py, analizy.py, wykresy.py
  przyklady/               profil_szablon.py (singiel), profil_rodzina.py (para z dziećmi) - syntetyczne
  tests/                   run_tests.py + 5 modułów testów
```

## Szybki start
```
cd scripts
python3 wywiad.py formularz --plik ~/fire/formularz.html     # suwaki i wybory zamiast wpisywania
python3 wywiad.py profil --odpowiedzi ~/fire/odp.json --plik ~/fire/profil_jan.py
python3 analizy.py wszystko --profil ~/fire/profil_jan.py
python3 analizy.py progi    --profil ~/fire/profil_jan.py      # osoba wybiera próg przeżycia
python3 analizy.py raport   --profil ~/fire/profil_jan.py --plik ~/fire/tabele.md
python3 wykresy.py ~/fire/wykresy --profil ~/fire/profil_jan.py
```

## Edycja i wgranie
1. Zmień pliki; `python3 tests/run_tests.py` – wszystko OK; do nowego błędu test, który nie przechodził przed poprawką.
2. Wpis w docstringu silnika (sekcja „Historia”).
3. ZIP całego folderu `kompas-finansowy` (folder na górze archiwum, bez `__pycache__`).
4. Claude: Customize → Skills → „+” → Create skill → Upload a skill.

## Pochodzenie
Silnik v9 i `dochody.py` z misji `fire-polska` (34 iteracje, 11 błędów silnika naprawionych z testami), analizy z narzędzi tej misji uogólnione na dowolny profil; v9.1: poprawka warunku ostrzeżenia o `single_cost`; v9.2: `fees_creep` (iteracja 37 misji), test budżetu domu bez wydatków jednorazowych, analiza `dom` (iteracja 40 uogólniona); v9.3: koszty stylu życia do wywiadu (`STYL_ZYCIA`, tryb `pytania`), domyślny koszt dziecka według średniej krajowej 2026, niższe podróże i pomoc domowa, ostrzeżenie o skokach dochodu; v9.4: elastyczne zakupy aut (`car_flex`), spadek wydatków na emeryturze (`decline_age`), wywiad o karierze i opcjach symulacji; v10.0: skill niezależny od zawodu (własne widełki), emerytura z ZUS ze składek, śmierć partnera z rentą wdowią i niższymi kosztami, koszty zdrowia według wieku, dzieci (do kiedy, pomoc przy mieszkaniu), część oszczędności przed zakupem na emeryturę, limity IKE/IKZE rosnące z płacami, awanse losowane w Monte Carlo, majątek z rozbiciem, tabela progów przeżycia, ostrzeżenie o niewykorzystanym kapitale, tabele do notatki z kodu (`raport`), kontrola wersji silnika; v10.1: interaktywny wywiad (`wywiad.py`: karty z suwakami, formularz HTML, profil z odpowiedzi), poprawka testu domu po śmierci partnera; nowa nazwa `kompas-finansowy` (wcześniej `fire-planer-polska`).
v11.0 (scenariusz testowy 01): wywiad w trybie ogólnym albo dokładnym (partner od początku, osie czasu, staż, zmiana formy zatrudnienia, mieszkanie krok po kroku, wydatki i podróże w fazach, karta założeń przed liczeniem), ścieżka dochodu z danych rynku dla zawodu (kwoty i tempo obniżone o przechwałki z forów i ogłoszeń) albo z własnych deklaracji zamiast „+8% / +15%”, blokada niepotwierdzonych skoków z deklaracji, cena mieszkania z metrażu, pokoi albo kwoty całkowitej, etapy ZUS działalności, ryczałt 14%, zasiłek macierzyński z etapu ZUS i dla osoby głównej, test wkładu przy mieszkaniu, cena mieszkania rosnąca do zakupu, niepewność dochodu partnera w MC, utrata pracy od startu pracy, wiek ruiny, raport z opisami scenariuszy, kosztami w fazach, „skąd te liczby”, zakresem modelu i słowniczkiem.
