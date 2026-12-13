"""wywiad.py - interaktywny wywiad: suwaki, wybory i pola wyboru zamiast wpisywania danych.

Jedno źródło pytań (PYTANIA) daje trzy rzeczy:
  karty(odp)               karty pytań (najwyżej 4 na kartę) w formacie narzędzia pytań z suwakami
                           (kind 'number': min, max, step, defaultValue, unit; wybór: 2-4 opcje; multiSelect)
  formularz(odp, plik)     jeden formularz HTML (suwak + pole liczby, przyciski wyboru, pola wyboru)
                           z przyciskiem „Wyślij”: w czacie z widżetami wywołuje sendPrompt(JSON),
                           gdzie indziej pokazuje JSON do skopiowania
  profil(odp, plik)        gotowy profil .py dla analizy z odpowiedzi; każda wartość ma etykietę
                           [dane: wywiad] albo [założenie] (wartość odniesienia przyjęta bez zmiany)

Użycie (z katalogu scripts/):
  python3 wywiad.py karty [--odpowiedzi odp.json]        -> JSON kart do zadania (kolejne karty zależą od odpowiedzi)
  python3 wywiad.py formularz --plik formularz.html [--odpowiedzi odp.json]
  python3 wywiad.py profil --odpowiedzi odp.json --plik ~/fire/profil_jan.py

Odpowiedzi to słownik {id pytania: wartość}; liczby jako liczby, wybór jako wartość opcji, wielokrotny
wybór jako lista. Brakujące pytania dostają wartość odniesienia i etykietę [założenie].
Pytania nie zakładają zawodu ani stylu życia: wartości domyślne to punkty odniesienia (średnie, typowe),
które osoba przesuwa suwakiem.
"""
import argparse
import datetime
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dochody import netto_uop, netto_b2b, netto_zlecenie, emerytura_zus, szacuj_kapital_zus   # noqa: E402
from fire_pl_engine import __version__ as WERSJA                                             # noqa: E402

ROK = 2027


def _o(wartosc, etykieta, opis=''):
    return dict(wartosc=wartosc, etykieta=etykieta, opis=opis)


# --------------------------------------------------------------------------- bank pytań
# typ: liczba (suwak) | wybor (jedna opcja, 2-4) | wiele (pola wyboru) | tekst
# gdy: {id: [wartości]} - pytanie tylko, gdy wcześniejsza odpowiedź jest jedną z wartości
#      ('cele' sprawdza, czy lista celów zawiera którąś z wartości)
PYTANIA = [
    # karta 1: kim jesteś i co chcesz policzyć
    dict(id='rok_urodzenia', karta='O Tobie', naglowek='Rok ur.', typ='liczba', min=1950, max=2010, step=1,
         domyslna=1995, jednostka='', pytanie='W którym roku się urodziłeś/urodziłaś?'),
    dict(id='plec', karta='O Tobie', naglowek='Płeć', typ='wybor', domyslna='M',
         opcje=[_o('M', 'Mężczyzna', 'emerytura z ZUS od 65 lat'), _o('K', 'Kobieta', 'emerytura z ZUS od 60 lat')],
         pytanie='Płeć (potrzebna tylko do wieku emerytalnego w ZUS)?'),
    dict(id='gospodarstwo', karta='O Tobie', naglowek='Kto', typ='wybor', domyslna='singiel',
         opcje=[_o('singiel', 'Sam/sama'), _o('para', 'Para bez dzieci'), _o('rodzina', 'Para z dziećmi lub w planach')],
         pytanie='Kogo obejmuje plan?'),
    dict(id='cele', karta='O Tobie', naglowek='Cele', typ='wiele', domyslna=['koniec_pracy'],
         opcje=[_o('koniec_pracy', 'Kiedy mogę przestać pracować'), _o('mieszkanie', 'Zakup mieszkania lub domu'),
                _o('dzialalnosc', 'Działalność zamiast etatu'), _o('emerytura', 'Ile dostanę z ZUS')],
         pytanie='Co chcesz policzyć? (można kilka)'),
    # karta 2: praca i dochód
    dict(id='zawod', karta='Praca', naglowek='Zawód', typ='tekst', domyslna='',
         pytanie='Zawód i miasto (do sprawdzenia widełek płac na rynku)?', placeholder='np. pielęgniarka, Gdańsk'),
    dict(id='brutto', karta='Praca', naglowek='Dochód', typ='liczba', min=3000, max=60000, step=500, domyslna=9000,
         jednostka='zł brutto/mies.', pytanie='Ile zarabiasz miesięcznie brutto (na działalności: przychód)?'),
    dict(id='forma', karta='Praca', naglowek='Umowa', typ='wybor', domyslna='uop',
         opcje=[_o('uop', 'Umowa o pracę'), _o('zlecenie', 'Umowa zlecenie'),
                _o('ryczalt12', 'Działalność, ryczałt 12%'), _o('liniowy', 'Działalność, liniowy 19%')],
         pytanie='Forma zatrudnienia?'),
    dict(id='awanse', karta='Praca', naglowek='Awanse', typ='wybor', domyslna='umiarkowane',
         opcje=[_o('brak', 'Bez awansów', 'płaca rośnie tylko z inflacją'),
                _o('umiarkowane', 'Umiarkowane', '+8% realnie co 3 lata do 45 lat'),
                _o('szybkie', 'Szybkie', '+15% realnie co 3 lata do 45 lat'),
                _o('wlasne', 'Podam swoją ścieżkę', 'kiedy i ile - dopytanie w rozmowie')],
         pytanie='Jak widzisz swoje podwyżki i awanse?'),
    # karta 3: pieniądze dziś
    dict(id='gotowka', karta='Pieniądze', naglowek='Gotówka', typ='liczba', min=0, max=1000000, step=1000, domyslna=20000,
         jednostka='zł', pytanie='Gotówka, konta oszczędnościowe, lokaty, obligacje skarbowe?'),
    dict(id='inwestycje', karta='Pieniądze', naglowek='Inwestycje', typ='liczba', min=0, max=3000000, step=5000,
         domyslna=0, jednostka='zł', pytanie='Inwestycje na zwykłym rachunku (ETF, akcje, fundusze)?'),
    dict(id='ike_ikze', karta='Pieniądze', naglowek='IKE/IKZE', typ='liczba', min=0, max=1000000, step=1000,
         domyslna=0, jednostka='zł', pytanie='Razem na IKE i IKZE (bez PPK)?'),
    dict(id='dlugi', karta='Pieniądze', naglowek='Długi', typ='liczba', min=0, max=500000, step=1000, domyslna=0,
         jednostka='zł', pytanie='Długi konsumpcyjne (karta, kredyt gotówkowy, raty) - bez hipoteki?'),
    # karta 4: mieszkanie
    dict(id='mieszkanie', karta='Mieszkanie', naglowek='Mieszkasz', typ='wybor', domyslna='najem',
         opcje=[_o('najem', 'Wynajmuję'), _o('kredyt', 'Własne z kredytem'), _o('wlasne', 'Własne bez kredytu'),
                _o('rodzice', 'U rodziców / akademik')],
         pytanie='Gdzie mieszkasz teraz?'),
    dict(id='koszt_mieszkania', karta='Mieszkanie', naglowek='Koszt', typ='liczba', min=0, max=15000, step=100,
         domyslna=2500, jednostka='zł/mies.', pytanie='Ile miesięcznie kosztuje mieszkanie (najem albo rata + czynsz + media)?'),
    dict(id='plan_zakupu', karta='Mieszkanie', naglowek='Zakup', typ='wybor', domyslna='nie',
         opcje=[_o('nie', 'Nie planuję'), _o('mieszkanie', 'Mieszkanie'), _o('dom', 'Dom'),
                _o('mieszkanie_dom', 'Najpierw mieszkanie, potem dom')],
         pytanie='Czy planujesz zakup?', gdy={'cele': ['mieszkanie']}),
    dict(id='rok_zakupu', karta='Mieszkanie', naglowek='Kiedy', typ='liczba', min=ROK, max=ROK + 20, step=1,
         domyslna=ROK + 3, jednostka='', pytanie='W którym roku zakup (pierwszy)?',
         gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom']}),
    dict(id='cena', karta='Zakup', naglowek='Cena', typ='liczba', min=150000, max=3000000, step=10000, domyslna=650000,
         jednostka='zł', pytanie='Cena mieszkania albo domu (pierwszego zakupu), dzisiejsze ceny?',
         gdy={'plan_zakupu': ['mieszkanie', 'dom', 'mieszkanie_dom']}),
    dict(id='cena_domu', karta='Zakup', naglowek='Cena domu', typ='liczba', min=300000, max=5000000, step=10000,
         domyslna=1200000, jednostka='zł', pytanie='Cena domu (drugi zakup), dzisiejsze ceny?',
         gdy={'plan_zakupu': ['mieszkanie_dom']}),
    dict(id='rok_domu', karta='Zakup', naglowek='Rok domu', typ='liczba', min=ROK + 3, max=ROK + 30, step=1,
         domyslna=ROK + 12, jednostka='', pytanie='W którym roku dom?', gdy={'plan_zakupu': ['mieszkanie_dom']}),
    # karta 5: wydatki
    dict(id='wydatki', karta='Wydatki', naglowek='Życie', typ='liczba', min=1000, max=30000, step=100, domyslna=3000,
         jednostka='zł/mies.', pytanie='Wydatki na życie bez mieszkania, auta i podróży (jedzenie, rachunki, hobby, ubrania)?'),
    dict(id='auta', karta='Wydatki', naglowek='Auto', typ='wybor', domyslna='jedno',
         opcje=[_o('brak', 'Bez auta'), _o('jedno', 'Jedno auto'), _o('dwa', 'Dwa auta')],
         pytanie='Ile aut w gospodarstwie?'),
    dict(id='podroze', karta='Wydatki', naglowek='Podróże', typ='liczba', min=0, max=80000, step=1000, domyslna=8000,
         jednostka='zł/rok', pytanie='Podróże i wakacje rocznie?'),
    dict(id='zdrowie', karta='Wydatki', naglowek='Zdrowie', typ='wybor', domyslna='1',
         opcje=[_o('0', 'Jak inflacja'), _o('1', 'Rosną z wiekiem', 'od 50 lat +1%, od 70 lat +2% realnie'),
                _o('2', 'Rosną szybko', '+1% od razu, +2% od 50 lat, +3% od 70 lat')],
         pytanie='Koszty zdrowia w przyszłości?'),
    # karta 6: rodzina
    dict(id='rok_partnera', karta='Rodzina', naglowek='Partner', typ='liczba', min=1950, max=2010, step=1,
         domyslna=1995, jednostka='', pytanie='Rok urodzenia partnera/partnerki?', gdy={'gospodarstwo': ['para', 'rodzina']}),
    dict(id='netto_partnera', karta='Rodzina', naglowek='Dochód P.', typ='liczba', min=0, max=40000, step=500,
         domyslna=6000, jednostka='zł netto/mies.', pytanie='Dochód partnera na rękę?', gdy={'gospodarstwo': ['para', 'rodzina']}),
    dict(id='dzieci', karta='Rodzina', naglowek='Dzieci', typ='tekst', domyslna='',
         pytanie='Lata urodzenia dzieci (obecnych i planowanych)?', placeholder='np. 2024, 2029', gdy={'gospodarstwo': ['rodzina']}),
    dict(id='koszt_dziecka', karta='Rodzina', naglowek='Dziecko', typ='wybor', domyslna='srednia',
         opcje=[_o('oszczednie', 'Oszczędnie', 'ok. 1 200 zł/mies.'), _o('srednia', 'Średnia krajowa', 'ok. 1 700 zł/mies.'),
                _o('wiecej', 'Więcej', 'ok. 2 500 zł/mies.')],
         pytanie='Koszt dziecka (bez 800+)?', gdy={'gospodarstwo': ['rodzina']}),
    # karta 7: emerytura i ryzyko
    dict(id='kapital_zus', karta='Emerytura', naglowek='ZUS', typ='liczba', min=0, max=1500000, step=5000, domyslna=0,
         jednostka='zł', pytanie='Kapitał + subkonto w ZUS (PUE ZUS); 0 = nie wiem, oszacuję ze stażu'),
    dict(id='staz', karta='Emerytura', naglowek='Staż', typ='liczba', min=0, max=45, step=1, domyslna=0, jednostka='lat',
         pytanie='Ile lat już pracujesz ze składkami ZUS?'),
    dict(id='wydatki_starosc', karta='Emerytura', naglowek='Starość', typ='liczba', min=55, max=85, step=1, domyslna=65,
         jednostka='lat', pytanie='Od jakiego wieku wydatki mogą maleć (mniej potrzeb, bez nowych aut)?'),
    dict(id='ryzyko', karta='Emerytura', naglowek='Ryzyko', typ='wybor', domyslna='tabela',
         opcje=[_o('0.9', 'Bardzo ostrożnie', '90% losowań bez braku pieniędzy'), _o('0.85', 'Ostrożnie', '85%'),
                _o('0.8', 'Umiarkowanie', '80% - krócej praca'), _o('tabela', 'Pokaż tabelę i zdecyduję')],
         pytanie='Ile ryzyka akceptujesz przy decyzji o końcu pracy?'),
    # karta 8: co sprawdzić
    dict(id='opcje', karta='Co sprawdzić', naglowek='Opcje', typ='wiele', domyslna=['utrata_pracy'],
         opcje=[_o('utrata_pracy', 'Utrata pracy na 6 mies.'), _o('awanse_niepewne', 'Niepewne awanse (losowane)'),
                _o('smierc_partnera', 'Śmierć partnera, z polisą i bez'), _o('wiecej_ikze', 'Część oszczędności przed zakupem na IKE/IKZE')],
         pytanie='Co dodatkowo sprawdzić? (można kilka)'),
]
INDEKS = {q['id']: q for q in PYTANIA}


def _dotyczy(q, odp):
    for k, wart in (q.get('gdy') or {}).items():
        v = odp.get(k, INDEKS[k]['domyslna'])
        if isinstance(v, (list, tuple)):
            if not any(x in v for x in wart): return False
        elif v not in wart:
            return False
        if not _dotyczy(INDEKS[k], odp): return False
    return True


def _warunki_znane(q, odp):
    """Czy odpowiedzi, od których zależy pytanie, już są (inaczej pytanie poczeka na kolejną turę kart)."""
    return all(k in odp and _warunki_znane(INDEKS[k], odp) for k in (q.get('gdy') or {}))


def pytania_dla(odp=None):
    """Pytania, które dotyczą osoby przy dotychczasowych odpowiedziach (bez już zadanych). Pytania
    warunkowe pojawiają się dopiero, gdy jest odpowiedź, od której zależą."""
    odp = odp or {}
    return [q for q in PYTANIA if q['id'] not in odp and _warunki_znane(q, odp) and _dotyczy(q, odp)]


def _karta_tool(q):
    """Pytanie w formacie narzędzia pytań (AskUserQuestion): suwak, wybór, pola wyboru, tekst."""
    d = dict(question=q['pytanie'], header=q['naglowek'][:12], multiSelect=q['typ'] == 'wiele', options=[])
    if q['typ'] == 'liczba':
        d.update(kind='number', min=q['min'], max=q['max'], step=q['step'], defaultValue=q['domyslna'])
        if q.get('jednostka'): d['unit'] = q['jednostka']
    elif q['typ'] == 'tekst':
        d.update(kind='text', placeholder=q.get('placeholder', ''))
    else:
        d['options'] = [dict(label=o['etykieta'], **({'description': o['opis']} if o['opis'] else {})) for o in q['opcje']]
    return d


def karty(odp=None):
    """Następne karty (po najwyżej 4 pytania z tej samej grupy), z mapą etykieta -> wartość do odczytu
    odpowiedzi. Zadaj pierwszą kartę, zapisz odpowiedzi, wywołaj ponownie - kolejne pytania zależą od odpowiedzi."""
    grupy = {}
    for q in pytania_dla(odp):
        grupy.setdefault(q['karta'], []).append(q)
    out = []
    for tytul, qs in grupy.items():
        for i in range(0, len(qs), 4):
            cz = qs[i:i + 4]
            out.append(dict(tytul=tytul, ids=[q['id'] for q in cz], questions=[_karta_tool(q) for q in cz],
                            mapa={q['id']: {o['etykieta']: o['wartosc'] for o in q.get('opcje', [])} for q in cz}))
    return out


def odczytaj(karta, odpowiedzi_tool):
    """Odpowiedzi z narzędzia pytań ({treść pytania: odpowiedź}) -> {id: wartość}. Etykiety opcji zamienia
    na wartości, liczby na float/int; odpowiedź spoza opcji zostaje tekstem (osoba wpisała własną)."""
    out = {}
    for qid, qt in zip(karta['ids'], karta['questions']):
        if qt['question'] not in odpowiedzi_tool: continue
        v = odpowiedzi_tool[qt['question']]; q = INDEKS[qid]; m = karta['mapa'][qid]
        if q['typ'] == 'liczba':
            try:
                x = float(str(v).replace(' ', '').replace(',', '.')); out[qid] = int(x) if x.is_integer() else x
            except ValueError:
                out[qid] = v
        elif q['typ'] == 'wiele':
            lab = v if isinstance(v, list) else [s.strip() for s in str(v).split(',')]
            out[qid] = [m.get(s, s) for s in lab if s]
        elif q['typ'] == 'wybor':
            out[qid] = m.get(v, v)
        else:
            out[qid] = v
    return out


# --------------------------------------------------------------------------- formularz HTML

_CSS = """
.ff{--bg:#fbfaf7;--card:#ffffff;--tx:#1d1d1f;--mut:#6e6e73;--ln:#e7e5e0;--ac:#257de0;--acs:rgba(37,125,224,.10);--tr:#e3e1dc}
.ff[data-theme=dark]{--bg:#141416;--card:#1c1c1f;--tx:#f2f2f0;--mut:#9a9aa0;--ln:#2c2c30;--ac:#5b9cf0;--acs:rgba(91,156,240,.16);--tr:#34343a}
.ff{background:var(--bg);color:var(--tx);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,system-ui,sans-serif;
  padding:36px 28px 44px;border-radius:18px;max-width:760px;margin:0 auto;transition:background .25s,color .25s}
.ff *{box-sizing:border-box}
.ff .top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:28px}
.ff h1{font-size:22px;font-weight:600;letter-spacing:-.01em;margin:0 0 6px}
.ff .sub{color:var(--mut);font-size:14px;margin:0;max-width:480px}
.ff .theme{display:flex;border:1px solid var(--ln);border-radius:999px;padding:3px;flex-shrink:0}
.ff .theme button{border:0;background:transparent;color:var(--mut);font:inherit;font-size:12px;padding:5px 12px;border-radius:999px;cursor:pointer}
.ff .theme button.on{background:var(--card);color:var(--tx);box-shadow:0 1px 3px rgba(0,0,0,.12)}
.ff section{background:var(--card);border:1px solid var(--ln);border-radius:14px;padding:6px 22px 8px;margin-bottom:14px}
.ff .hd{display:flex;align-items:baseline;gap:12px;padding:16px 0 6px}
.ff .nr{font:600 11px/1 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--ac);letter-spacing:.08em}
.ff h2{font-size:15px;font-weight:600;margin:0}
.ff .q{padding:16px 0;border-top:1px solid var(--ln)}
.ff .hd + .q{border-top:0}
.ff .q.off{display:none}
.ff .lab{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:12px}
.ff .lab span{font-size:14px}
.ff .val{display:flex;align-items:baseline;gap:4px;flex-shrink:0}
.ff .val input{width:96px;border:0;border-bottom:1px solid transparent;background:transparent;color:var(--tx);
  font:600 17px/1.2 inherit;font-variant-numeric:tabular-nums;text-align:right;padding:0 2px}
.ff .val input:focus{outline:0;border-bottom-color:var(--ac)}
.ff .val small{color:var(--mut);font-size:12px;white-space:nowrap}
.ff input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:4px;border-radius:4px;margin:6px 0;
  background:linear-gradient(to right,var(--ac) var(--p,0%),var(--tr) var(--p,0%));cursor:pointer}
.ff input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:18px;height:18px;border-radius:50%;background:var(--card);
  border:2px solid var(--ac);box-shadow:0 1px 4px rgba(0,0,0,.18);transition:transform .12s}
.ff input[type=range]:active::-webkit-slider-thumb{transform:scale(1.15)}
.ff input[type=range]::-moz-range-thumb{width:16px;height:16px;border-radius:50%;background:var(--card);border:2px solid var(--ac)}
.ff .rng{display:flex;justify-content:space-between;color:var(--mut);font-size:11px;font-variant-numeric:tabular-nums}
.ff .opts{display:flex;flex-wrap:wrap;gap:8px}
.ff .opts label{position:relative;cursor:pointer}
.ff .opts input{position:absolute;opacity:0;pointer-events:none}
.ff .opts span{display:inline-block;padding:7px 14px;border:1px solid var(--ln);border-radius:999px;font-size:13px;
  color:var(--tx);transition:all .15s}
.ff .opts span em{font-style:normal;color:var(--mut);font-size:12px;margin-left:6px}
.ff .opts label:hover span{border-color:var(--mut)}
.ff .opts input:checked + span{border-color:var(--ac);background:var(--acs);color:var(--ac)}
.ff .opts input[type=checkbox] + span::before{content:"";display:inline-block;width:12px;height:12px;margin-right:7px;
  border:1.5px solid var(--mut);border-radius:3px;vertical-align:-1px}
.ff .opts input[type=checkbox]:checked + span::before{background:var(--ac);border-color:var(--ac);
  box-shadow:inset 0 0 0 2px var(--card)}
.ff input.txt{width:100%;border:0;border-bottom:1px solid var(--ln);background:transparent;color:var(--tx);
  font:inherit;padding:6px 0}
.ff input.txt:focus{outline:0;border-bottom-color:var(--ac)}
.ff input.txt::placeholder{color:var(--mut)}
.ff .foot{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:22px}
.ff .foot p{color:var(--mut);font-size:12px;margin:0}
.ff .send{border:0;background:var(--ac);color:#fff;font:600 14px/1 inherit;padding:12px 22px;border-radius:10px;cursor:pointer;
  transition:transform .1s,opacity .15s}
.ff .send:hover{opacity:.92}.ff .send:active{transform:scale(.98)}
.ff .ghost{border:0;background:transparent;color:var(--mut);font:inherit;font-size:13px;cursor:pointer;text-decoration:underline;
  text-underline-offset:3px}
.ff textarea{width:100%;height:110px;margin-top:14px;font:12px/1.4 ui-monospace,monospace;display:none;background:var(--card);
  color:var(--tx);border:1px solid var(--ln);border-radius:10px;padding:10px}
.ff .ok{color:var(--ac);font-size:13px;margin-top:10px;display:none}
@media (max-width:560px){.ff{padding:24px 16px 32px}.ff section{padding:4px 16px 6px}.ff .top{flex-direction:column}}
"""


def _fmt(v, q):
    """Liczba z odstępami tysięcy (bez odstępów dla lat)."""
    if q['max'] < 3000: return str(int(v))
    return f"{int(v):,}".replace(',', ' ')


def _pole(q, wart):
    i = html.escape(q['id']); e = html.escape
    gdy = html.escape(json.dumps(q.get('gdy') or {}, ensure_ascii=False))
    t = f'<div class="q" data-id="{i}" data-typ="{q["typ"]}" data-gdy="{gdy}">'
    if q['typ'] == 'liczba':
        v = wart if wart is not None else q['domyslna']
        rok = q['max'] < 3000
        t += (f'<div class="lab"><span>{e(q["pytanie"])}</span><span class="val">'
              f'<input type="text" inputmode="numeric" value="{_fmt(v, q)}" data-rok="{int(rok)}">'
              f'<small>{e(q.get("jednostka", ""))}</small></span></div>'
              f'<input type="range" min="{q["min"]}" max="{q["max"]}" step="{q["step"]}" value="{v}">'
              f'<div class="rng"><span>{_fmt(q["min"], q)}</span><span>{_fmt(q["max"], q)}</span></div>')
    elif q['typ'] == 'tekst':
        t += (f'<div class="lab"><span>{e(q["pytanie"])}</span></div>'
              f'<input type="text" class="txt" placeholder="{e(q.get("placeholder", ""))}" value="{e(str(wart or ""))}">')
    else:
        typ = 'checkbox' if q['typ'] == 'wiele' else 'radio'
        dom = wart if wart is not None else q['domyslna']
        dom = dom if isinstance(dom, list) else [dom]
        def opcja(o):
            opis = f'<em>{e(o["opis"])}</em>' if o['opis'] else ''
            zazn = ' checked' if o['wartosc'] in dom else ''
            return (f'<label><input type="{typ}" name="{i}" value="{e(o["wartosc"])}"{zazn}>'
                    f'<span>{e(o["etykieta"])}{opis}</span></label>')
        t += f'<div class="lab"><span>{e(q["pytanie"])}</span></div><div class="opts">' + ''.join(map(opcja, q['opcje'])) + '</div>'
    return t + '</div>'


_JS = """
<script>
(function(){
const all=document.querySelectorAll('.ff');const F=(document.currentScript&&document.currentScript.previousElementSibling&&document.currentScript.previousElementSibling.classList.contains('ff'))?document.currentScript.previousElementSibling:all[all.length-1];
const fmt=(v,rok)=>rok?String(v):Number(v).toLocaleString('pl-PL').replace(/\\u202f/g,'\\u00a0');
function fill(r){const p=(r.value-r.min)/(r.max-r.min)*100;r.style.setProperty('--p',p+'%')}
F.querySelectorAll('.q[data-typ=liczba]').forEach(q=>{const r=q.querySelector('input[type=range]'),
  v=q.querySelector('.val input'),rok=v.dataset.rok==='1';fill(r);
  r.addEventListener('input',()=>{v.value=fmt(r.value,rok);fill(r);upd()});
  v.addEventListener('change',()=>{let n=Number(v.value.replace(/[^0-9]/g,''))||0;
    n=Math.min(Number(r.max),Math.max(Number(r.min),n));r.value=n;v.value=fmt(n,rok);fill(r);upd()})});
F.querySelectorAll('.opts input').forEach(x=>x.addEventListener('change',upd));
function zbierz(wszystkie){const o={};F.querySelectorAll('.q').forEach(q=>{if(!wszystkie&&q.classList.contains('off'))return;
  const id=q.dataset.id,t=q.dataset.typ;
  if(t==='liczba')o[id]=Number(q.querySelector('input[type=range]').value);
  else if(t==='tekst')o[id]=q.querySelector('input.txt').value;
  else if(t==='wiele')o[id]=[...q.querySelectorAll('input:checked')].map(x=>x.value);
  else{const c=q.querySelector('input:checked');o[id]=c?c.value:null}});return o}
function upd(){const o=zbierz(true);F.querySelectorAll('.q').forEach(q=>{const g=JSON.parse(q.dataset.gdy||'{}');
  let ok=true;for(const k in g){const v=o[k];const hit=Array.isArray(v)?v.some(x=>g[k].includes(x)):g[k].includes(v);
    const src=F.querySelector('.q[data-id="'+k+'"]');if(!hit||(src&&src.classList.contains('off')))ok=false}
  q.classList.toggle('off',!ok)});
  let n=0;F.querySelectorAll('section').forEach(s=>{const on=!!s.querySelector('.q:not(.off)');s.style.display=on?'':'none';
    if(on){n++;s.querySelector('.nr').textContent=String(n).padStart(2,'0')}})}
const dark=window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches;
function theme(t){F.dataset.theme=t;F.querySelectorAll('.theme button').forEach(b=>b.classList.toggle('on',b.dataset.t===t))}
F.querySelectorAll('.theme button').forEach(b=>b.addEventListener('click',()=>theme(b.dataset.t)));
theme(F.dataset.theme||(dark?'dark':'light'));
F.querySelector('.ghost').addEventListener('click',()=>{F.querySelectorAll('.q').forEach(q=>{
  const r=q.querySelector('input[type=range]');if(r){r.value=r.defaultValue;q.querySelector('.val input').value=
  fmt(r.value,q.querySelector('.val input').dataset.rok==='1');fill(r)}
  q.querySelectorAll('.opts input').forEach(x=>x.checked=x.defaultChecked)});upd()});
F.querySelector('.send').addEventListener('click',()=>{const j=JSON.stringify(zbierz(false));
  if(typeof sendPrompt==='function'){sendPrompt('Odpowiedzi do Kompasu finansowego (wywiad.py): '+j);
    const k=F.querySelector('.ok');k.style.display='block'}
  else{const a=F.querySelector('textarea');a.style.display='block';a.value=j;a.select();
    try{navigator.clipboard.writeText(j)}catch(e){}
    const k=F.querySelector('.ok');k.textContent='Skopiowano - wklej odpowiedzi w rozmowie.';k.style.display='block'}});
upd();
})();
</script>"""


def formularz(odp=None, plik=None, motyw=None):
    """Formularz HTML wszystkich pytań: suwaki z wartością na żywo, przyciski wyboru, pola wyboru.
    Pytania warunkowe chowają się i pokazują na bieżąco. Motyw jasny/ciemny (przełącznik; domyślnie
    wg ustawień systemu, `motyw='light'|'dark'` wymusza). Fragment bez <html>/<head>: działa jako widżet
    w czacie (przycisk wywołuje sendPrompt) i jako zwykła strona (JSON do skopiowania)."""
    odp = odp or {}
    motyw_attr = f' data-theme="{motyw}"' if motyw in ('light', 'dark') else ''
    T = [f'<style>{_CSS}</style>', f'<div class="ff"{motyw_attr}>',
         '<div class="top"><div><h1>Kompas finansowy – dane na start</h1>'
         '<p class="sub">Przesuń suwaki i zaznacz, co do Ciebie pasuje. Wartości startowe to punkty odniesienia, '
         'kwoty w dzisiejszych złotych. Resztę doprecyzujemy w rozmowie.</p></div>'
         '<div class="theme"><button data-t="light">Jasny</button><button data-t="dark">Ciemny</button></div></div>']
    karty_ = []
    for q in PYTANIA:
        if not karty_ or karty_[-1][0] != q['karta']: karty_.append((q['karta'], []))
        karty_[-1][1].append(q)
    for n, (tytul, qs) in enumerate(karty_, 1):
        T.append(f'<section><div class="hd"><span class="nr">{n:02d}</span><h2>{html.escape(tytul)}</h2></div>')
        T += [_pole(q, odp.get(q['id'])) for q in qs]
        T.append('</section>')
    T.append('<div class="foot"><button class="ghost" type="button">Przywróć wartości startowe</button>'
             '<button class="send" type="button">Wyślij odpowiedzi</button></div>'
             '<div class="ok">Wysłano – za chwilę policzę plan.</div><textarea readonly></textarea></div>')
    T.append(_JS)
    txt = '\n'.join(T)
    if plik:
        with open(plik, 'w', encoding='utf-8') as f: f.write(txt)
    return txt


# --------------------------------------------------------------------------- profil z odpowiedzi

def _netto(brutto, forma, mlody):
    if forma == 'uop': return netto_uop(brutto, ulga_mlodych=mlody)['netto']
    if forma == 'zlecenie': return netto_zlecenie(brutto, ulga_mlodych=mlody)['netto']
    return netto_b2b(brutto, forma)['netto']


def _pit(brutto, forma, mlody):
    if forma in ('uop', 'zlecenie'):
        return 0.0 if mlody and brutto * 12 <= 85528 else (0.32 if netto_uop(brutto)['podstawa_roczna'] > 120000 else 0.12)
    return {'ryczalt12': 0.12, 'liniowy': 0.19}[forma]


def _dzieci(tekst):
    out = []
    for s in str(tekst or '').replace(';', ',').split(','):
        s = s.strip()
        if s.isdigit() and 1990 <= int(s) <= 2070: out.append((int(s), 7))
    return tuple(sorted(out))


def profil(odp, plik=None, start=ROK):
    """Profil .py z odpowiedzi. Zwraca tekst; z `plik` zapisuje. Liczby pochodzą z dochody.py i
    odpowiedzi; brakujące odpowiedzi to wartości odniesienia z etykietą [założenie]."""
    zr = {}

    def g(k):
        if k in odp and odp[k] not in (None, ''):
            zr[k] = '[dane: wywiad]'; return odp[k]
        zr[k] = '[założenie: wartość odniesienia z wywiad.py]'; return INDEKS[k]['domyslna']

    rok_ur = int(g('rok_urodzenia')); plec = g('plec'); gosp = g('gospodarstwo'); forma = g('forma')
    brutto = float(g('brutto')); aw = g('awanse')
    para = gosp in ('para', 'rodzina'); wiek_em = 60 if plec == 'K' else 65
    # ścieżka brutto: awanse co 3 lata do 45 lat
    krok = {'brak': 0.0, 'umiarkowane': 0.08, 'szybkie': 0.15, 'wlasne': 0.08}.get(aw, 0.08)
    BR = {start: round(brutto)}
    y = start + 3
    while krok and y - rok_ur <= 45:
        BR[y] = round(BR[max(BR)] * (1 + krok)); y += 3
    INC = {y: round(_netto(b, forma, y - rok_ur < 26)) for y, b in BR.items()}
    PIT = {y: _pit(b, forma, y - rok_ur < 26) for y, b in BR.items()}
    tax = {'uop': 'uop', 'zlecenie': 'uop', 'ryczalt12': 'ryczalt12', 'liniowy': 'liniowy'}[forma]
    # ZUS
    kap = float(g('kapital_zus')); staz = int(g('staz'))
    if kap <= 0 and staz > 0:
        kap = szacuj_kapital_zus(staz, brutto * 0.8); zr['kapital_zus'] = '[szacunek: szacuj_kapital_zus(staż, 80% obecnego brutto)] - sprawdź w PUE ZUS'
    zf = {'uop': 'uop', 'zlecenie': 'zlecenie', 'ryczalt12': 'dzialalnosc', 'liniowy': 'dzialalnosc'}[forma]
    zus = emerytura_zus(BR, rok_ur, wiek_em, formy={start: zf}, rok_start=start, kapital_start=kap, staz_przed=staz,
                        plec=plec)
    # pieniądze
    gotowka = float(g('gotowka')); wyd = float(g('wydatki')); mieszk = g('mieszkanie'); km = float(g('koszt_mieszkania'))
    cele = g('cele'); plan = g('plan_zakupu') if 'mieszkanie' in cele else 'nie'
    if 'mieszkanie' not in cele: zr['plan_zakupu'] = '[dane: wywiad - bez zakupu]'
    R = min(gotowka, 6 * (wyd + km)); reszta = gotowka - R
    BAZA = dict(start_year=start, birth_year=rok_ur, birth_month=6, partner=para, horizon_age=100,
                incK=INC, pitK=PIT, taxK={start: tax}, pensK=round(zus['netto']), pensK_age=wiek_em,
                init_R=round(R), init_T=round(float(g('inwestycje'))), init_T_basis=0.9,
                init_IKE=round(float(g('ike_ikze'))), init_IKE_basis=0.9, init_cd=round(float(g('dlugi'))),
                wedding=((start, 1), 0), parents=(), outsourcing=(start, start, 0),
                insurance=(start, start + 30, 300 if para else 150), rd=0.01, limits_growth=0.02,
                decline_age=int(g('wydatki_starosc')))
    zr.update(init_T_basis='[założenie] cena zakupu 90% wartości', init_IKE_basis='[założenie]',
              insurance='[założenie] ubezpieczenia na życie', rd='[założenie] do kalibracji: analizy.py sweep/progi')
    # mieszkanie
    rok_zak = int(g('rok_zakupu')) if plan != 'nie' else None; cena = float(g('cena')) if plan != 'nie' else 0
    if mieszk == 'najem':
        BAZA.update(rent=km, rent_from=(start, 1))
    elif mieszk == 'rodzice':
        BAZA.update(rent={(start, 1): km}, rent_from=(start, 1))
    else:   # własne: koszt mieszkania jako stały koszt (wartość mieszkania poza majątkiem modelu)
        BAZA.update(rent=km, rent_from=(start, 1))
        zr['koszt_mieszkania'] = zr.get('koszt_mieszkania', '') + ' (własne mieszkanie: rata/czynsz jako koszt; wartość mieszkania poza modelem - dopisz ręcznie, jeśli ważna)'
    if plan in ('mieszkanie', 'mieszkanie_dom'):
        BAZA.update(buy_flat=True, flat_buy=(rok_zak, 6), flat_price=round(cena), flat_loan=round(0.8 * cena),
                    flat_cash_need=round(0.23 * cena), flat_aid=0, flat_rate=0.065, flat_years=30,
                    flat_fees=round(10 * cena / 15000 + 300), flat_reno=round(0.08 * cena), flat_reno_months=24,
                    init_F=round(reszta), flat_fund_share=0.7 if 'wiecej_ikze' in g('opcje') else 1.0)
        zr.update(flat_loan='[założenie] wkład 20% + 3% kosztów', flat_fees='[szacunek] czynsz i media wg ceny',
                  flat_reno='[założenie] wykończenie 8% ceny', flat_rate='[założenie] 6,5%')
    else:
        BAZA.update(buy_flat=False, init_T=BAZA['init_T'] + round(reszta))
    if plan in ('dom', 'mieszkanie_dom'):
        rok_d = rok_zak if plan == 'dom' else int(g('rok_domu')); cd_ = cena if plan == 'dom' else float(g('cena_domu'))
        BAZA.update(buy_house=True, house=(rok_d, 7), house_price=round(cd_), house_price_year=start,
                    house_upkeep=round(1500 + cd_ / 2000), house_furnish=round(0.08 * cd_), house_rate=0.065,
                    house_max_postpone=8)
        if plan == 'dom': BAZA['init_F'] = round(reszta)
        zr.update(house_upkeep='[założenie] 1 500 zł + 0,05% ceny', house_furnish='[założenie] 8% ceny')
    else:
        BAZA['buy_house'] = False
    # wydatki
    BAZA.update(life=round(wyd * 0.75), hobby=round(wyd * 0.15), irregular=round(wyd * 0.10),
                health=400 if para else 200, creep=0.0)
    zr.update(life='[dane: wywiad - 75% wydatków]', hobby='[dane: wywiad - 15% wydatków]',
              irregular='[dane: wywiad - 10% wydatków]', health='[założenie]', creep='[założenie] bez wzrostu standardu')
    auta = g('auta'); n_aut = {'brak': 0, 'jedno': 1, 'dwa': 2}[auta]
    if n_aut == 0:
        BAZA.update(car_run=0, car_buys=(), car_two_from=(2200, 1))
    else:
        buys = tuple((y, 40000 * n_aut) for y in range(start + 4, rok_ur + 80, 8))
        BAZA.update(car_run=800, car_buys=buys, car_two_from=(start, 1) if n_aut == 2 else (2200, 1))
        if n_aut == 2 and not para: BAZA['car_run'] = 1600
        zr.update(car_run='[założenie] 800 zł/mies. na auto', car_buys='[założenie] używane auto 40 tys. zł co 8 lat do 80 lat')
    pod = float(g('podroze'))
    BAZA['trav'] = dict(couple=pod, small=pod, school=pod, cycle=pod, go=pod, slow=round(pod * 0.6), nogo=round(pod * 0.2))
    zdr = str(g('zdrowie'))
    BAZA['health_creep_ages'] = {'0': None, '1': ((0, 0.0), (50, 0.01), (70, 0.02)),
                                 '2': ((0, 0.01), (50, 0.02), (70, 0.03))}[zdr]
    if not para:
        BAZA.update(births=())
    else:
        BAZA.update(partner_birth=(int(g('rok_partnera')), 6), partner_start=(start, 1), partner_follows=True,
                    incG={start: round(float(g('netto_partnera')))}, taxG={start: 'uop'}, maternity='uop',
                    pensG=round(emerytura_zus({start: float(g('netto_partnera')) / 0.7}, int(g('rok_partnera')),
                                              60 if plec == 'M' else 65, rok_start=start)['netto']),
                    pensG_age=60 if plec == 'M' else 65, gap=0)
        zr.update(pensG='[szacunek: emerytura_zus z netto/0,7; płeć partnera przyjęta przeciwna - popraw, jeśli inaczej]',
                  gap='[założenie] partner kończy pracę razem z osobą')
        if gosp == 'rodzina':
            ur = _dzieci(g('dzieci'))
            kc = {'oszczednie': (1200, 1100, 1200, 1600), 'srednia': (1700, 1550, 1700, 2200),
                  'wiecej': (2500, 2300, 2500, 3000)}[g('koszt_dziecka')]
            BAZA.update(births=ur, kid_cost=kc, kid_fund=0, kid_until=24)
            if not ur: zr['dzieci'] = '[brak lat urodzenia - dopytaj; profil bez dzieci]'
        else:
            BAZA['births'] = ()
    zr.update(pensK=f"[szacunek: dochody.emerytura_zus, kapitał {round(kap)} zł, staż {staz} lat; brutto {zus['brutto']}]",
              incK='[szacunek: dochody.py z brutto ' + ('i ścieżki awansów z wywiadu' if aw != 'wlasne' else
                                                     '- osoba poda własną ścieżkę: popraw BRUTTO') + ']',
              zawod=f"[dane: wywiad] {g('zawod') or 'nie podano'} - widełki do sprawdzenia WebSearch")
    ryz = str(g('ryzyko')); PROG = 0.88 if ryz == 'tabela' else float(ryz)
    opcje = g('opcje'); MC = {}
    if 'awanse_niepewne' in opcje: MC = dict(awans_opoznienie={0: 0.6, 12: 0.3, 24: 0.1}, dochod_sd=0.1)
    ZYCIE = {}
    if 'utrata_pracy' in opcje:
        ZYCIE['utrata_pracy_6m'] = dict(shocks=((36, 6, 'K', 0.0),))
    if 'smierc_partnera' in opcje and para:
        ZYCIE['smierc_partnera_po_20_latach'] = dict(partner_death=(start + 20, 6))
        ZYCIE['smierc_partnera_po_20_latach_polisa_500_tys'] = dict(partner_death=(start + 20, 6), partner_death_payout=500000)
    SCEN = {'ostrożny': dict(incK={y: round(v * 0.9) for y, v in INC.items()}, ret=0.03), 'realistyczny': {},
            'ambitny': dict(incK={y: round(v * 1.15) for y, v in INC.items()}, ret=0.05)}
    WAR = {'zwrot_3': dict(ret=0.03), 'zwrot_5': dict(ret=0.05), 'wydatki_-30%': dict(spend_mult=0.7),
           'wydatki_+30%': dict(spend_mult=1.3), 'podroze_+30%': dict(trav={k: v * 1.3 for k, v in BAZA['trav'].items()}),
           'zdrowie_+2%': dict(health_creep_ages=((0, 0.02),)), 'bez_spadku_wydatkow': dict(decline_age=None)}
    if BAZA.get('buy_house'): WAR['bez_domu'] = dict(buy_house=False)
    if BAZA.get('buy_flat'): WAR['najem_zamiast_zakupu'] = dict(buy_flat=False)
    txt = (f'"""Profil wygenerowany przez wywiad.py ({datetime.date.today().isoformat()}, silnik {WERSJA}).\n'
           'Każda wartość ma etykietę w ZRODLA. Popraw [założenie] po rozmowie i przelicz; nie trzymaj tego pliku\n'
           'w folderze skilla."""\n'
           f"WYMAGA_SILNIKA = '{WERSJA}'\n"
           f"ODPOWIEDZI = {odp!r}\n"
           f"BRUTTO = {BR!r}\n"
           f"BAZA = {BAZA!r}\n"
           f"PROG = {PROG!r}\n"
           f"MC = {MC!r}\n"
           f"SCENARIUSZE = {SCEN!r}\n"
           f"WARIANTY = {WAR!r}\n"
           f"ZYCIE = {ZYCIE!r}\n"
           f"ZRODLA = {zr!r}\n")
    if plik:
        with open(os.path.expanduser(plik), 'w', encoding='utf-8') as f: f.write(txt)
    return txt


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('tryb', choices=('karty', 'formularz', 'profil'))
    a.add_argument('--odpowiedzi'); a.add_argument('--plik'); a.add_argument('--motyw', choices=('light', 'dark'))
    x = a.parse_args(argv)
    odp = json.load(open(x.odpowiedzi, encoding='utf-8')) if x.odpowiedzi else {}
    if x.tryb == 'karty':
        print(json.dumps(karty(odp), ensure_ascii=False, indent=1))
    elif x.tryb == 'formularz':
        t = formularz(odp, x.plik, x.motyw)
        if not x.plik: print(t)
        else: print('zapisano', x.plik)
    else:
        if not x.plik: sys.exit('profil wymaga --plik')
        profil(odp, x.plik); print('zapisano', x.plik)


if __name__ == '__main__':
    main()
