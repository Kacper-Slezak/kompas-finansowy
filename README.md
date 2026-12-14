# Kompas finansowy (skill dla Claude)

Skill, który zamienia Claude w kompas finansów osobistych w polskich realiach: pokazuje, dokąd prowadzą Twoje pieniądze i co zmienia kurs. Odpowiada na pytania typu:

- **Kiedy mogę przestać pracować** – całkiem albo częściowo (4/5 etatu, praca z przerwami)?
- **Ile dostanę emerytury z ZUS** ze swoich składek?
- **Czy stać mnie na mieszkanie albo dom** i kiedy przejdę test zdolności kredytowej?
- **Nadpłacać kredyt czy inwestować?** **Etat czy działalność?**
- **Co jeśli** stracę pracę, urodzi się dziecko, zachoruję albo umrze partner?

Liczy miesiąc po miesiącu w dzisiejszych złotych, z polskimi podatkami (PIT, ulga dla młodych, ryczałt, liniowy), kontami IKE / IKZE / OKI, podatkiem Belki, ZUS, NFZ, kredytem i Rekomendacją S. Wynik to scenariusze z prawdopodobieństwem (Monte Carlo), a nie jedna liczba.

Działa dla każdego zawodu, singla, pary i rodziny. Folder nie zawiera niczyich danych osobowych.

<p align="center">
  <img src="docs/formularz_jasny.png" width="49%" alt="Formularz startowy - motyw jasny">
  <img src="docs/formularz_ciemny.png" width="49%" alt="Formularz startowy - motyw ciemny">
</p>

## Instalacja (2 minuty)

1. **Pobierz** plik [`kompas-finansowy.zip`](kompas-finansowy.zip) (przycisk „Download raw file”) albo z zakładki [Releases](../../releases). Nie rozpakowuj go.
2. W Claude otwórz **Settings → Capabilities** i włącz **Code execution and file creation** (w nowszym układzie: *Create and edit files*). Bez tego skill nie zadziała – liczy w Pythonie.
3. Otwórz **Customize → Skills → „+” → Upload a skill** i wskaż pobrany ZIP.
4. Upewnij się, że przełącznik przy skillu **kompas-finansowy** jest włączony.

Działa na planach Free, Pro, Max, Team i Enterprise. Na darmowym planie pełny plan z symulacjami może zużyć sporą część dziennego limitu wiadomości.

**Claude Code:** skopiuj folder `kompas-finansowy/` do `~/.claude/skills/`.

## Jak zacząć

Wystarczy jedno zdanie w nowej rozmowie:

```
Użyj skilla kompas-finansowy – chcę policzyć, kiedy mogę przestać pracować.
```

Najpierw wybierasz tryb: **ogólny** (kilka kart, reszta jako jawne założenia) albo **dokładny** (osie czasu obu osób, staż, przejście na działalność, mieszkanie krok po kroku, wydatki i podróże w fazach życia). Potem Claude pokazuje karty z suwakami i przyciskami (albo formularz jak na obrazkach wyżej) – wartości startowe to punkty odniesienia, przesuwasz tylko to, co Cię nie opisuje. Przed liczeniem dostajesz listę założeń do potwierdzenia, a na końcu notatkę z tabelami.

Do jednego konkretnego pytania:

```
Użyj skilla kompas-finansowy. Ile dostanę na rękę na działalności zamiast
etatu przy 15 000 zł brutto? Dopytaj tylko o potrzebne dane.
```

## Co dostajesz

- **Główny wniosek z warunkiem**, np. „koniec pracy w wieku 58 lat, jeśli awans przyjdzie do 2030 r.”.
- **Trzy scenariusze** (ostrożny, realistyczny, ambitny) z opisem, co każdy zakłada, i z Monte Carlo: rozkład wieku odejścia, szansa, że pieniędzy wystarczy, ryzyko długu i w jakim wieku.
- **Ścieżkę dochodu bez fantazji**: awanse z danych rynku dla Twojego zawodu, z kwotami i tempem obniżonymi o przechwałki z forów i ogłoszeń; możesz też podać własne. Twój skok pensji ponad 15% rocznie bez potwierdzenia zatrzymuje liczenie.
- **Koszty w fazach życia** (start, małe dzieci, szkoła, po dzieciach, emerytura, starość) i test wkładu przy zakupie mieszkania.
- **Majątek z rozbiciem** na oszczędności i nieruchomość – „3 mln zł” z domem to nie to samo co 3 mln zł na koncie.
- **Tabelę progów ryzyka** – sam wybierasz, ile ryzyka akceptujesz, i widzisz, ile lat pracy to kosztuje.
- **Dźwignie**: co najbardziej zmienia wynik (dochód, zakup, koszty, zwrot z inwestycji, zdrowie).
- **Scenariusze życiowe**: utrata pracy, choroba, dziecko, śmierć partnera z polisą i bez.
- **Emeryturę z ZUS** liczoną ze składek (tablice GUS, najniższa emerytura, staż, renta wdowia), etapy ZUS na działalności (ulga na start, preferencyjny, duży) i zasiłek macierzyński zależny od etapu.
- Wykresy PNG i notatkę Markdown gotową do zapisania (np. w Obsidianie).

Każda liczba ma etykietę: Twoje dane, szacunek, źródło albo założenie. Skill nie decyduje za Ciebie o stylu życia – koszt dziecka, podróże czy cena domu to Twoje wybory.

## Prywatność

Skill nie przegląda Twojego komputera. Claude widzi tylko to, co podasz w rozmowie, i źródła, które sam podłączysz (pliki w rozmowie, projekt, połączone aplikacje). Obliczenia działają w odizolowanym środowisku Claude. Jeśli nie chcesz, żeby Claude zaglądał do podłączonych notatek, napisz na początku: „nie przeglądaj moich plików, pytaj o wszystko”.

## Zawartość

```
kompas-finansowy/
  SKILL.md            instrukcja dla Claude
  scripts/            silnik symulacji (v11.0), dochody i ZUS, wywiad z suwakami, analizy, wykresy
  references/         przepisy (stan na 12.2026), opis silnika, checklista, wzór notatki
  przyklady/          dwa syntetyczne profile-wzory
  tests/              110 testów + 8 niezależnych weryfikacji wzorów, scenariusz testowy 01
kompas-finansowy.zip    ten sam folder spakowany do wgrania w Claude
```

Testy: `python3 kompas-finansowy/tests/run_tests.py` (Python 3.10+, numpy, matplotlib).

## Ważne

Model jest narzędziem do myślenia o scenariuszach, **nie poradą inwestycyjną ani podatkową** (doradztwo inwestycyjne wymaga licencji KNF). Przepisy i limity zmieniają się co roku – skill każe Claude sprawdzać je w internecie przy każdym liczeniu, ale ostateczne decyzje warto skonsultować ze specjalistą.

## Historia zmian

Zobacz [CHANGELOG.md](CHANGELOG.md).

## Licencja

[MIT](LICENSE) – możesz używać, zmieniać i udostępniać dalej.
