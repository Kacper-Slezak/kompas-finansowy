# Historia zmian

## 11.0 (14.12.2026)

Wersja po scenariuszu testowym 01 (para: studentka stomatologii i junior SRE, mieszkanie, dom, troje dzieci). Wynik v10 (koniec pracy ok. 55 lat) był zbyt optymistyczny; v11 usuwa przyczyny.

**Ścieżka dochodu**
- Usunięte gotowe opcje „+8% / +15% realnie co 3 lata”. Ścieżka powstaje z obecnej pensji (albo kwoty z oferty) i awansów z terminem i kwotą potwierdzonymi przez osobę (`dochody.sciezka_awansow`); „nie wiem” = bez awansów, +1% realnie rocznie, większa niepewność w Monte Carlo.
- Niepotwierdzony skok dochodu (> 15% realnie rocznie) **blokuje** liczenie w `analizy.py` (`POTWIERDZONE_SKOKI`, `--mimo-skokow`).
- Widełki z ogłoszeń i benchmarków portali obniżane o 10% (`zrodlo='ogloszenia'`); scenariusz ostrożny = start i awanse 2 lata później i o 10% niżej.
- Niepewność dochodu partnera w Monte Carlo (`awans_opoznienie_G`, `dochod_sd_G`); utrata pracy losowana dopiero od startu pracy.

**Wywiad**
- Tryb ogólny albo dokładny; partner od początku (etap, zawód, forma, kwota z oferty, start pracy); oś czasu każdej osoby (nauka i z czego żyje, staż, start pracy, przejście na działalność); mieszkanie teraz (rodzice / akademik / najem / własne), do kiedy, co potem, wspólne finanse od; zakup: metraż, pokoje, cena za m², wykończenie, parking, pomoc rodziny; ślub; wydatki i podróże w fazach.
- Karta założeń przed liczeniem (`wywiad.py zalozenia`): co przyjęto bez odpowiedzi i uwagi (skok dochodu, za mało pokoi na liczbę dzieci).
- `ZRODLA` z kluczami parametrów silnika (np. `trav`, nie `podroze`).

**Silnik**
- Test wkładu przy mieszkaniu: brak gotówki przesuwa zakup o rok (`flat_max_postpone`), potem plan zostaje przy najmie – wcześniej brak pokrywał dług konsumpcyjny.
- Cena mieszkania w cenach z roku startu rośnie do zakupu (`flat_price_year`), tak jak dom.
- Urlop macierzyński osoby głównej (`rodzi='K'`), zasiłek jako kwota (`maternity=...`) z `dochody.zasilek_macierzynski` (etat, działalność: ulga na start → świadczenie rodzicielskie 1 000 zł, preferencyjny, duży ZUS).
- Ryczałt 14% (usługi medyczne, architekci) w silniku i w `netto_b2b`; etapy ZUS działalności 2027 (`etap_zus`, `sciezka_b2b`); składka zdrowotna liniowego 4,9%.
- Późne lata i guardrail jako parametry (`late_life`, `health_65`, `guardrail_trigger`, `guardrail_cut`) zamiast sztywnych kwot (hobby 800 zł od 75 lat, zdrowie 900 zł od 65 lat).
- Składniki kosztów w wierszach rocznych (`skl`), wiek ruiny w Monte Carlo (`ruin_age_p50`, `ruin_po_85`).

**Raport i analizy**
- Opisy scenariuszy, koszty w fazach, kolumna „zakupy” w dźwigniach (wariant zmieniający decyzję o zakupie zmienia wiek odejścia), mieszkanie w najważniejszych liczbach, wiek ruiny, założenia z wywiadu, „skąd te liczby”, „co model uwzględnia, a czego nie”, słowniczek.
- Warianty wzrostu cen nieruchomości (0% / 3%) i opłat mieszkaniowych (+1%), wariant „mieszkanie +1 pokój”.
- Poprawka: siatka „zwrot × zdrowie” w `ryzyko` nie reagowała na zdrowie przy kosztach zależnych od wieku.

Zgodność: profile z v10 liczą się dalej (nowe parametry mają wartości zgodne wstecz poza `flat_max_postpone=5`, `late_life` i składką zdrowotną liniowego); profil z `WYMAGA_SILNIKA = '11.0'` na starszym silniku zgłasza błąd.

## 10.1 (13.12.2026)
Interaktywny wywiad (`wywiad.py`: karty z suwakami, formularz HTML, profil z odpowiedzi), nowa nazwa `kompas-finansowy`, poprawka testu domu po śmierci partnera.

## 10.0 (13.12.2026)
Skill niezależny od zawodu, emerytura z ZUS ze składek, śmierć partnera z rentą wdowią, koszty zdrowia według wieku, dzieci (do kiedy, pomoc przy mieszkaniu), majątek z rozbiciem, progi przeżycia, raport z kodu.
