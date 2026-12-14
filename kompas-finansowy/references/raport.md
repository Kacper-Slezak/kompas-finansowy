# Raport, notatka i zapis

## Gdzie zapisać (sprawdź po kolei)
1. **Osoba ma vault / repozytorium notatek z własnymi zasadami** (np. `CLAUDE.md` w katalogu notatek, Obsidian): przeczytaj je i stosuj – nazwy plików, folder finansów, frontmatter, git (pull przed push, jeden commit na zapis). Najpierw sprawdź, czy prognoza już istnieje – aktualizuj ją i dopisz wersję do historii zamiast tworzyć duplikat.
2. **Sesja ma projekt / bazę wiedzy**: zapisz tam (np. `project_write`).
3. W pozostałych przypadkach: dokument (typ Docs, jeśli dostępny) albo plik Markdown wysłany osobie, wykresy jako PNG.

Profil osoby (`profil_<imie>.py`) zapisuj obok notatki albo w jej folderze roboczym – nigdy w folderze skilla.

## Tabele z kodu
`python3 scripts/analizy.py raport --profil P --plik tabele.md [--progi] [--scenariusz S]` generuje tabele: co zakłada każdy scenariusz (`OPISY_SCENARIUSZY`), najważniejsze liczby (scenariusze × koniec pracy, 4/5, cykl, mieszkanie, dom, MC, przeżycie, bez dziury, ruina z wiekiem ruiny, dług), koszty w fazach życia (mieszkanie, dzieci, auta, podróże, życie i zdrowie), majątek w wieku 35–85 lat (oszczędności osobno od nieruchomości, lata wydatków), ostrzeżenie o niewykorzystanym kapitale, prognozę 1/2/3/5/10 lat, dźwignie z kolumną „zakupy” (czy wariant zmienia decyzję o zakupie), scenariusze życiowe, ścieżki kariery, progi przeżycia, ryzyko, rok po roku, ostrzeżenia i niepotwierdzone koszty, założenia z wywiadu, „skąd te liczby” (jedno zdanie na wynik i jego główne dźwignie), „co model uwzględnia, a czego nie” i słowniczek. Wklej je do notatki bez ręcznych poprawek; przy zmianie profilu wygeneruj od nowa. Ręcznie piszesz tylko streszczenie, wnioski, założenia ze źródłami i pytania.

## Struktura notatki
Styl bezosobowy (baza wiedzy, nie list do osoby), po polsku.
1. Frontmatter (jeśli vault go używa): `typ: research`, `status: robocze`, `data`, `tags: [finanse, fire]`.
2. Tytuł i 2–3 zdania streszczenia: główny wniosek i warunek, od którego zależy.
3. Ramka z najważniejszymi liczbami (tabela z `raport`) i zdanie o majątku: ile to oszczędności, a ile nieruchomość.
4. Wnioski (5–8 punktów, od najważniejszego).
5. Ostrzeżenia z `M.warnings` i problemy danych (sprzeczne źródła, braki).
6. Scenariusze i założenia (tabela z etykietami źródeł).
7. Prognoza 1/2/3/5/10 lat: majątek razem i najniższe saldo gotówki.
8. Lata problemowe (`sur` < 0, `cd` > 0) z przyczyną; spadki majątku finansowego przy zakupach = konwersja w nieruchomość.
9. Dźwignie (tornado na dwóch horyzontach) i scenariusze życiowe.
10. Monte Carlo, tabela progów przeżycia z wyborem osoby, ryzyko (kolejność zwrotów, zmienność, siatka).
11. Ścieżki kariery (jeśli liczone): EV, gałąź prawdopodobniejsza, ruina, uzasadnienie p.
12. Rok po roku (tabela `rows`).
13. Czego brakuje (konkretne pytania do osoby) i zadania `- [ ]`; osobno lista kosztów stylu życia i założeń kariery, których osoba nie potwierdziła (z `analizy.py pytania`), z wpływem ±30% na wynik.
14. Historia wersji, źródła (URL + data), zastrzeżenie: *model jest narzędziem do myślenia o scenariuszach, nie poradą inwestycyjną ani podatkową (doradztwo inwestycyjne wymaga licencji KNF).*

## Wykresy
`python3 scripts/wykresy.py KATALOG --profil P --prefiks <prefiks>` – paleta #257de0 #f47230 #00b894 #f2a600 #ee7fac, osie w tys./mln zł. Obejrzyj każdy PNG przed wysłaniem (nakładające się etykiety, puste osie).

## Odpowiedź w czacie
Krótko: główny wniosek z warunkiem, 3–5 liczb, co zmieniło się od poprzedniej wersji, czego brakuje (pytania), gdzie zapisano. Bez powtarzania całej notatki.

## Prywatność
- Dane osób trzecich (partner, rodzice) tylko w zakresie potrzebnym do modelu (RODO).
- Folder skilla i każdy ZIP ze skillem bez danych osobowych; wartości domyślne silnika są syntetyczne.
