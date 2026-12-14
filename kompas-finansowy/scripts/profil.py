"""profil.py - wczytywanie profilu osoby z dowolnego pliku .py albo .json (poza folderem skilla).

Profil to zwykły moduł Pythona (albo JSON z tymi samymi kluczami):
    BAZA        = {...}  nadpisania parametrów P() - dane osoby (obowiązkowe)
    SCENARIUSZE = {nazwa: {...}}  np. ostrożny / realistyczny / ambitny / pakiet (opcjonalne)
    WARIANTY    = {nazwa: {...}}  jedno założenie naraz - do tornada (opcjonalne)
    ZYCIE       = {nazwa: {...}}  scenariusze życiowe: utrata pracy, dziecko, przeprowadzka... (opcjonalne)
    SCIEZKI     = {klucz: dict(nazwa, p, koszt_nauki, nauka_mies, uzasadnienie, ryzyko, kw)} (opcjonalne)
    FALLBACK    = klucz ścieżki, która zostaje przy porażce innej ścieżki (opcjonalne)
    DOM_DZWIGNIE = {nazwa: {...}}  własne dźwignie do analizy domu (opcjonalne)
    ZRODLA      = {parametr: '[dane: ...] / [szacunek: ...] / [założenie]'} etykiety źródeł (zalecane)
    PROG        = próg przeżycia Monte Carlo wybrany przez osobę, np. 0.85 (opcjonalne, domyślnie 0.88)
    MC          = {...} dodatkowe opcje Monte Carlo: awans_opoznienie, dochod_sd, vol (opcjonalne)
    WYMAGA_SILNIKA = '11.0'  minimalna wersja silnika; starszy silnik -> czytelny błąd (zalecane)
    OPISY_SCENARIUSZY = {nazwa: 'co zakłada'} - opis do raportu (v11, zalecane)
    SKOKI       = [{kto, rok, wzrost}] skoki dochodu wykryte przy budowie ścieżki (wywiad.py) - blokują liczenie
    POTWIERDZONE_SKOKI = {rok: 'powód'} albo {('G', rok): 'powód'} - skoki potwierdzone przez osobę
    ZALOZENIA   = [{tekst, ...}] założenia pokazane osobie przed liczeniem (wywiad.py)

Wzór: przyklady/profil_szablon.py. Profil z danymi osobowymi NIGDY nie trafia do folderu skilla.
"""
import importlib.util
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fire_pl_engine import __version__ as WERSJA_SILNIKA      # noqa: E402

KLUCZE = ('BAZA', 'SCENARIUSZE', 'WARIANTY', 'ZYCIE', 'SCIEZKI', 'FALLBACK', 'ZRODLA', 'DOM_DZWIGNIE',
          'PROG', 'MC', 'WYMAGA_SILNIKA', 'OPISY_SCENARIUSZY', 'SKOKI', 'POTWIERDZONE_SKOKI', 'ZALOZENIA',
          'BRUTTO', 'ODPOWIEDZI')
PROG_DOMYSLNY = 0.88


def _wersja(v):
    return tuple(int(x) for x in str(v).split('.') if x.isdigit())


def sprawdz_wersje(wymaga, zrodlo=''):
    """Profil zbudowany pod nowszy silnik nie może liczyć się na starszym - parametry by nie istniały
    albo, gorzej, liczyły się inaczej. Zwraca None albo rzuca SystemExit z instrukcją."""
    if wymaga and _wersja(WERSJA_SILNIKA) < _wersja(wymaga):
        raise SystemExit(f"Profil {zrodlo} wymaga silnika {wymaga}, a ten skill ma {WERSJA_SILNIKA} "
                         f"({os.path.dirname(os.path.abspath(__file__))}). Zaktualizuj skill albo wskaż nowszy "
                         "przez zmienną FIRE_SKILL_SCRIPTS.")


class Profil:
    def __init__(s, d, zrodlo):
        s.BAZA = dict(d.get('BAZA', {}))
        s.SCENARIUSZE = dict(d.get('SCENARIUSZE') or {'realistyczny': {}})
        s.WARIANTY = dict(d.get('WARIANTY', {}))
        s.ZYCIE = dict(d.get('ZYCIE', {}))
        s.SCIEZKI = dict(d.get('SCIEZKI', {}))
        s.FALLBACK = d.get('FALLBACK') or (next(iter(s.SCIEZKI)) if s.SCIEZKI else None)
        s.ZRODLA = dict(d.get('ZRODLA', {}))
        s.DOM_DZWIGNIE = dict(d.get('DOM_DZWIGNIE', {}))
        s.PROG = float(d.get('PROG') or PROG_DOMYSLNY)
        s.MC = dict(d.get('MC') or {})
        s.WYMAGA_SILNIKA = d.get('WYMAGA_SILNIKA')
        s.OPISY_SCENARIUSZY = dict(d.get('OPISY_SCENARIUSZY') or {})
        s.SKOKI = d.get('SKOKI')                       # None = profil ręczny (skoki liczone z incK/incG)
        s.POTWIERDZONE_SKOKI = dict(d.get('POTWIERDZONE_SKOKI') or {})
        s.ZALOZENIA = list(d.get('ZALOZENIA') or [])
        s.BRUTTO = dict(d.get('BRUTTO') or {})
        s.zrodlo = zrodlo
        sprawdz_wersje(s.WYMAGA_SILNIKA, zrodlo)

    def __repr__(s):
        return (f"Profil({s.zrodlo}: {len(s.BAZA)} parametrów, {len(s.SCENARIUSZE)} scenariuszy, "
                f"{len(s.WARIANTY)} wariantów, {len(s.ZYCIE)} życiowych, {len(s.SCIEZKI)} ścieżek)")


def _tuple(o):
    """JSON nie ma krotek ani kluczy liczbowych - odtwarza je dla parametrów silnika."""
    if isinstance(o, list):
        return tuple(_tuple(x) for x in o)
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            kk = k
            if isinstance(k, str) and k.lstrip('-').isdigit(): kk = int(k)
            elif isinstance(k, str) and ',' in k and all(p.strip().isdigit() for p in k.split(',')):
                kk = tuple(int(p) for p in k.split(','))
            out[kk] = _tuple(v)
        return out
    return o


def wczytaj(sciezka=None):
    """Profil z pliku .py lub .json. Bez ścieżki -> profil przykładowy (same wartości domyślne P())."""
    if not sciezka:
        return Profil({}, 'profil przykładowy (DEFAULTS)')
    sciezka = os.path.abspath(os.path.expanduser(sciezka))
    if sciezka.endswith('.json'):
        with open(sciezka, encoding='utf-8') as f:
            d = _tuple(json.load(f))
        return Profil(d, sciezka)
    spec = importlib.util.spec_from_file_location('profil_osoby', sciezka)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return Profil({k: getattr(mod, k) for k in KLUCZE if hasattr(mod, k)}, sciezka)
