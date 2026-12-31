#!/usr/bin/env python3
"""
Konwerter aktów prawnych z API Sejmu (ELI) do struktury markdown.
Pobiera tekst jednolity i generuje pliki zgodne z formatem serwisu.

Użycie:
    python konwerter_sejm_api.py DU/2022/1679 --output projekt-budowlany
"""

import requests
import re
import os
import json
import argparse
import unicodedata
from datetime import date
from bs4 import BeautifulSoup, NavigableString
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional, Dict


def normalize_polish(text: str) -> str:
    """Zamienia polskie znaki diakrytyczne na ASCII (ą→a, ż→z, itd.)."""
    # Mapowanie polskich znaków
    polish_map = {
        'ą': 'a', 'ć': 'c', 'ę': 'e', 'ł': 'l', 'ń': 'n',
        'ó': 'o', 'ś': 's', 'ź': 'z', 'ż': 'z',
        'Ą': 'A', 'Ć': 'C', 'Ę': 'E', 'Ł': 'L', 'Ń': 'N',
        'Ó': 'O', 'Ś': 'S', 'Ź': 'Z', 'Ż': 'Z',
    }
    for pl, ascii_char in polish_map.items():
        text = text.replace(pl, ascii_char)
    return text


def tytul_do_slug_global(tytul: str) -> str:
    """Konwertuje tytuł na slug URL-friendly (bez polskich znaków)."""
    slug = normalize_polish(tytul.lower())
    slug = re.sub(r'[^\w\s-]', '', slug)
    slug = re.sub(r'\s+', '-', slug.strip())
    return slug

# PDF support
try:
    import pdfplumber
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False

API_BASE = "https://api.sejm.gov.pl/eli/acts"


def ekstrakcja_krotki_tytul(tytul: str, typ: str = "") -> str:
    """
    Ekstrahuje krótki, komunikatywny tytuł z pełnego tytułu aktu prawnego.

    Przykłady:
    - "Ustawa z dnia 7 lipca 1994 r. - Prawo budowlane" → "Prawo budowlane"
    - "Ustawa o prawie autorskim i prawach pokrewnych" → "Prawo autorskie i prawa pokrewne"
    - "Rozporządzenie w sprawie warunków technicznych..." → "Warunki techniczne..."
    - "Obwieszczenie w sprawie ogłoszenia jednolitego tekstu rozporządzenia
       w sprawie ogólnych przepisów BHP" → "Ogólne przepisy bezpieczeństwa i higieny pracy"
    """
    # Słownik znanych transformacji (dopełniacz → mianownik/forma komunikatywna)
    ZNANE_TYULY = {
        'prawie autorskim': 'Prawo autorskie i prawa pokrewne',
        'planowaniu i zagospodarowaniu przestrzennym': 'Planowanie i zagospodarowanie przestrzenne',
        'warunków technicznych, jakim powinny odpowiadać budynki': 'Warunki techniczne budynków',
        'ogólnych przepisów bezpieczeństwa i higieny pracy': 'Ogólne przepisy BHP',
        'szczegółowego zakresu i formy projektu budowlanego': 'Zakres i forma projektu budowlanego',
        'ochronie praw lokatorów': 'Ochrona praw lokatorów',
        'gospodarce nieruchomościami': 'Gospodarka nieruchomościami',
        'własności lokali': 'Własność lokali',
        'księgach wieczystych i hipotece': 'Księgi wieczyste i hipoteka',
        'ochronie zabytków': 'Ochrona zabytków',
        'drogach publicznych': 'Drogi publiczne',
        'udostępnianiu informacji o środowisku': 'Udostępnianie informacji o środowisku',
        'ochronie przyrody': 'Ochrona przyrody',
        'ochronie środowiska': 'Ochrona środowiska',
        'prawie ochrony środowiska': 'Prawo ochrony środowiska',
        'prawie wodnym': 'Prawo wodne',
        'prawie energetycznym': 'Prawo energetyczne',
        'prawie geodezyjnym i kartograficznym': 'Prawo geodezyjne i kartograficzne',
        'odpadach': 'Odpady',
        'charakterystyce energetycznej budynków': 'Charakterystyka energetyczna budynków',
        'odnawialnych źródłach energii': 'Odnawialne źródła energii',
        'efektywności energetycznej': 'Efektywność energetyczna',
        'wyrobach budowlanych': 'Wyroby budowlane',
        'ochrony przeciwpożarowej budynków': 'Ochrona przeciwpożarowa budynków',
        'ustalania geotechnicznych warunków posadawiania': 'Geotechniczne warunki posadawiania',
    }

    if not tytul:
        return "Bez tytułu"

    tytul_roboczy = tytul.strip()

    # 1. Usuń prefiks daty "z dnia X r." lub "z dnia X roku"
    tytul_roboczy = re.sub(r'z dnia \d{1,2} \w+ \d{4} r\.?\s*', '', tytul_roboczy)

    # 2. Szukaj nazwy własnej po myślniku (np. "- Prawo budowlane", "– Kodeks cywilny")
    match = re.search(r'[-–]\s*(.+?)(?:\d\)|$)', tytul_roboczy)
    if match:
        nazwa = match.group(1).strip()
        if len(nazwa) > 5 and len(nazwa) < 100:
            return nazwa.rstrip('.')

    # 3. Dla obwieszczeń o tekście jednolitym - szukaj ustawy/rozporządzenia wewnątrz
    if 'jednolitego tekstu' in tytul_roboczy.lower():
        # Szukaj "ustawy o {czym}" lub "ustawy - {nazwa}"
        match = re.search(r'ustawy\s+[-–]\s*(.+?)(?:\d\)|$)', tytul_roboczy, re.IGNORECASE)
        if match:
            return match.group(1).strip().rstrip('.')

        match = re.search(r'ustawy\s+o\s+(.+?)(?:\d\)|$)', tytul_roboczy, re.IGNORECASE)
        if match:
            temat = match.group(1).strip()
            temat = re.sub(r'\s*\(Dz\.?\s*U\..*$', '', temat)
            # Transformacje znanych tytułów
            if 'prawie autorskim' in temat.lower():
                return "Prawo autorskie i prawa pokrewne"
            if 'planowaniu i zagospodarowaniu' in temat.lower():
                return "Planowanie i zagospodarowanie przestrzenne"
            return temat.capitalize().rstrip('.')

        # Szukaj "rozporządzenia w sprawie {czego}"
        match = re.search(r'rozporządzenia.*?w sprawie\s+(.+?)(?:\d\)|$)', tytul_roboczy, re.IGNORECASE)
        if match:
            temat = match.group(1).strip()
            temat = re.sub(r'\s*\(Dz\.?\s*U\..*$', '', temat)
            # Sprawdź znane transformacje
            temat_lower = temat.lower()
            for klucz, wartosc in ZNANE_TYULY.items():
                if klucz in temat_lower:
                    return wartosc
            return temat.capitalize().rstrip('.')

    # 4. "o {czym}" → wyciągnij i przekształć
    match = re.match(r'^(?:Ustawa\s+)?o\s+(.+)', tytul_roboczy, re.IGNORECASE)
    if match:
        temat = match.group(1).strip()
        temat = re.sub(r'\s*\(Dz\.?\s*U\..*$', '', temat)
        temat = re.sub(r'\d\)$', '', temat).strip()
        if 'prawie autorskim' in temat.lower():
            return "Prawo autorskie i prawa pokrewne"
        if 'planowaniu i zagospodarowaniu' in temat.lower():
            return "Planowanie i zagospodarowanie przestrzenne"
        return temat.capitalize().rstrip('.')

    # 5. "w sprawie {czego}" → wyciągnij
    match = re.search(r'w sprawie\s+(.+?)(?:\d\)|$)', tytul_roboczy, re.IGNORECASE)
    if match:
        temat = match.group(1).strip()
        temat = re.sub(r'\s*\(Dz\.?\s*U\..*$', '', temat)
        # Pomiń "ogłoszenia jednolitego tekstu"
        if 'ogłoszenia jednolitego' not in temat.lower():
            # Sprawdź czy mamy znaną transformację
            temat_lower = temat.lower()
            for klucz, wartosc in ZNANE_TYULY.items():
                if klucz in temat_lower:
                    return wartosc
            return temat.capitalize().rstrip('.')

    # 6. Fallback - pierwsze 60 znaków
    return tytul_roboczy[:60].rstrip('.') + ('...' if len(tytul_roboczy) > 60 else '')


def _zastosuj_znane_transformacje(temat: str, znane: dict) -> str:
    """Pomocnicza funkcja do stosowania znanych transformacji tytułów."""
    temat_lower = temat.lower()
    for klucz, wartosc in znane.items():
        if klucz in temat_lower:
            return wartosc
    return None


@dataclass
class MetadaneRozszerzone:
    """Rozszerzone metadane aktu z historią zmian."""
    akt_pierwotny: Optional[Dict] = None  # ELI i tytuł aktu pierwotnego
    teksty_jednolite: List[Dict] = field(default_factory=list)  # Lista t.j.
    nowelizacje: List[Dict] = field(default_factory=list)  # Lista nowelizacji
    nowelizacje_po_tj: List[Dict] = field(default_factory=list)  # Nowelizacje po tekście jednolitym
    zrodlo_pdf: bool = False  # Czy źródłem jest PDF


@dataclass
class Oddzial:
    """Reprezentuje oddział (subchapter) w rozdziale."""
    numer: str
    tytul: str
    slug: str  # Kotwica: oddzial-1-autorskie-prawa-osobiste


@dataclass
class Rozdzial:
    """Reprezentuje rozdział/dział aktu prawnego."""
    numer: str
    tytul: str
    slug: str
    paragrafy: List[str]  # Lista paragrafów jako HTML
    oddzialy: List[Oddzial] = None  # Lista oddziałów (jeśli są)
    przypisy: Dict[str, str] = None  # Słownik: numer przypisu -> treść


@dataclass
class Dzial:
    """Reprezentuje dział (branch/division) aktu prawnego."""
    numer: str           # "III", "IV"
    tytul: str           # "Pomieszczenia pracy"
    slug: str            # "dzial-iii"
    rozdzialy: List[Rozdzial] = None   # Rozdziały wewnątrz (jeśli są)
    paragrafy: List[str] = None        # Paragrafy bezpośrednie (jeśli brak rozdziałów)
    oddzialy: List[Oddzial] = None     # Oddziały (jeśli są)
    przypisy: Dict[str, str] = None


@dataclass
class AktPrawny:
    """Metadane aktu prawnego."""
    eli: str
    tytul: str
    typ: str
    data_ogloszenia: str
    status: str
    rozdzialy: List[Rozdzial]
    zalaczniki: List[Dict]
    dzialy: List[Dzial] = None  # Główna struktura dla aktów z działami
    paragrafy_bezposrednie: List[str] = None  # Dla aktów bez rozdziałów (np. krótkie rozporządzenia)
    tytul_pelny_html: str = None  # Pełny tytuł z HTML (w tym przypisy <sup>)
    przypisy: Dict[str, str] = None  # Przypisy globalne (z całego dokumentu, w tym tytułu)
    meta_rozszerzone: Optional[MetadaneRozszerzone] = None


def pobierz_metadane(eli: str) -> dict:
    """Pobiera metadane aktu z API."""
    url = f"{API_BASE}/{eli}"
    response = requests.get(url, headers={"Accept": "application/json"})
    response.raise_for_status()
    return response.json()


def pobierz_html(eli: str) -> str:
    """Pobiera tekst HTML aktu z API."""
    url = f"{API_BASE}/{eli}/text.html"
    response = requests.get(url)
    response.raise_for_status()
    return response.text


def pobierz_pdf(eli: str, output_path: Path) -> Path:
    """Pobiera PDF aktu z API."""
    url = f"{API_BASE}/{eli}/text.pdf"
    response = requests.get(url)
    response.raise_for_status()
    output_path.write_bytes(response.content)
    return output_path


def pobierz_metadane_rozszerzone(metadane: dict) -> MetadaneRozszerzone:
    """Pobiera rozszerzone metadane z powiązaniami między aktami."""
    meta = MetadaneRozszerzone()
    refs = metadane.get('references', {})

    # Sprawdź czy to tekst jednolity - znajdź akt pierwotny
    tj_dla_aktu = refs.get('Tekst jednolity dla aktu', [])
    if tj_dla_aktu:
        akt_pierw_eli = tj_dla_aktu[0].get('id', '')
        if akt_pierw_eli:
            try:
                akt_pierw_meta = pobierz_metadane(akt_pierw_eli)
                meta.akt_pierwotny = {
                    'eli': akt_pierw_eli,
                    'tytul': akt_pierw_meta.get('title', ''),
                    'data': akt_pierw_meta.get('announcementDate', ''),
                    'typ': akt_pierw_meta.get('type', '')
                }

                # Pobierz listę tekstów jednolitych z aktu pierwotnego
                refs_pierw = akt_pierw_meta.get('references', {})
                for tj in refs_pierw.get('Inf. o tekście jednolitym', []):
                    meta.teksty_jednolite.append(tj)

                # Pobierz listę nowelizacji z aktu pierwotnego
                for nowel in refs_pierw.get('Akty zmieniające', []):
                    meta.nowelizacje.append(nowel)
            except Exception as e:
                print(f"  [WARN] Nie udało się pobrać metadanych aktu pierwotnego: {e}")

    # Nowelizacje po tekście jednolitym (dla aktualnego aktu)
    for nowel in refs.get('Nowelizacje po tekście jednolitym', []):
        meta.nowelizacje_po_tj.append(nowel)

    return meta


# =============================================================================
# FUNKCJE DO ROZDZIELANIA PUNKTÓW (przeniesione z konwerter_pb.py)
# =============================================================================

def rozpoznaj_typ_jednostki(text: str) -> tuple:
    """Rozpoznaje typ jednostki redakcyjnej z tekstu.

    Zwraca: (typ, numer, tekst) gdzie typ to:
    - 'artykul', 'ustep', 'punkt', 'punkt_literkowy', 'litera', 'tiret', 'tekst'
    """
    text = text.strip()

    # Artykuł: Art. 1., Art. 5a.
    match = re.match(r'^Art\.\s+(\d+[a-z]?)\.\s*$', text)
    if match:
        return ('artykul', match.group(1), text)

    # Artykuł z treścią: Art. 1. Treść...
    match = re.match(r'^Art\.\s+(\d+[a-z]?)\.\s+(.+)', text)
    if match:
        return ('artykul', match.group(1), text)

    # Ustęp: 2. Treść...
    match = re.match(r'^(\d+)\.\s+(.+)', text)
    if match:
        return ('ustep', match.group(1), text)

    # Punkt z literą: 2a) Treść..., 12b) Treść...
    match = re.match(r'^(\d+[a-z])\)\s*(.+)', text)
    if match:
        return ('punkt_literkowy', match.group(1), text)

    # Punkt: 1) Treść...
    match = re.match(r'^(\d+)\)\s*(.+)', text)
    if match:
        return ('punkt', match.group(1), text)

    # Litera: a) Treść...
    match = re.match(r'^([a-z])\)\s*(.+)', text)
    if match:
        return ('litera', match.group(1), text)

    # Tiret
    if text.startswith('–') or text.startswith('-'):
        return ('tiret', None, text)

    return ('tekst', None, text)


def rozdziel_polaczone_punkty(tekst: str) -> List[str]:
    """Rozdziela połączone punkty w jednej linii na osobne elementy.

    Obsługuje wzorce:
    - "1) tekst; 2) tekst" -> ["1) tekst;", "2) tekst"]
    - "1) tekst. 2) tekst" -> ["1) tekst.", "2) tekst"]
    - "2a) tekst; 2b) tekst" -> ["2a) tekst;", "2b) tekst"]
    """
    # Wzorzec: ; X) lub . X) lub ; Xa) gdzie X to cyfra
    if not re.search(r'[;.]\s*\d+[a-z]?\)\s+', tekst):
        return [tekst]

    # Rozdziel zachowując separator przy poprzednim elemencie
    # (?<=[;.]) - lookbehind po ; lub .
    # \s* - opcjonalne spacje
    # (?=\d+[a-z]?\)\s+) - lookahead przed punktem
    parts = re.split(r'(?<=[;.])\s*(?=\d+[a-z]?\)\s+)', tekst)
    return [p.strip() for p in parts if p.strip()]


def przetworz_przypisy_w_tekscie(tekst: str, przypisy_dict: Dict[str, str]) -> str:
    """Przetwarza wzorce przypisów w tekście na linki HTML.

    Obsługuje wzorce z konwerter_pb.py:
    - Wzorzec A: X)) -> X) z przypisem (podwójne zamknięcie)
    - Wzorzec B: )X) -> ) z przypisem X (np. "2b)2)" -> "2b)[2]")
    - Wzorzec C: X.Y) -> X. z przypisem Y (np. "8.10) Treść")
    - Wzorzec F: słowoX) -> słowo (usuń X) jeśli już dodany)
    """
    if not przypisy_dict:
        return tekst

    used_footnotes = set()

    # Wzorzec B: )X) -> ) z przypisem X (np. "2b)2)" -> "2b)[2]")
    def replace_manual_fn(m):
        prefix = m.group(1)  # ")"
        fn_num = m.group(2)  # numer przypisu
        if fn_num in przypisy_dict and fn_num not in used_footnotes:
            used_footnotes.add(fn_num)
            return f'{prefix}<sup class="fn-ref"><a href="#fn-{fn_num}">[{fn_num}]</a></sup>'
        return prefix  # Usuń X) jeśli przypis nieznany lub już użyty

    tekst = re.sub(r'(\))(\d+)\)', replace_manual_fn, tekst)

    # Wzorzec C: X.Y) na początku tekstu -> X. z przypisem Y
    def replace_ustep_fn(m):
        ustep_num = m.group(1)
        fn_num = m.group(2)
        rest = m.group(3)
        if fn_num in przypisy_dict and fn_num not in used_footnotes:
            used_footnotes.add(fn_num)
            return f'{ustep_num}. {rest}<sup class="fn-ref"><a href="#fn-{fn_num}">[{fn_num}]</a></sup>'
        return f'{ustep_num}. {rest}'

    tekst = re.sub(r'^(\d+)\.(\d+)\)\s*(.*)$', replace_ustep_fn, tekst)

    # Wzorzec D: X. )Y) -> X. [Y]
    def replace_ustep_paren_fn(m):
        ustep_num = m.group(1)
        fn_num = m.group(2)
        rest = m.group(3)
        if fn_num in przypisy_dict and fn_num not in used_footnotes:
            used_footnotes.add(fn_num)
            return f'{ustep_num}. {rest}<sup class="fn-ref"><a href="#fn-{fn_num}">[{fn_num}]</a></sup>'
        return f'{ustep_num}. {rest}'

    tekst = re.sub(r'^(\d+)\.\s*\)(\d+)\)\s*(.*)$', replace_ustep_paren_fn, tekst)

    # Wzorzec E: X. ) -> X. (usuń zbędne ) po ustępie)
    tekst = re.sub(r'^(\d+)\.\s*\)\s+', r'\1. ', tekst)

    # Usuń podwójne )) przy punktach - np. "3))" -> "3)"
    tekst = re.sub(r'(\d+)\)\)', r'\1)', tekst)

    return tekst


def rozdziel_i_przetworz_punkty(tekst: str, przypisy_dict: Dict[str, str] = None) -> List[Dict]:
    """Główna funkcja - rozdziela tekst na jednostki i przetwarza przypisy.

    Zwraca listę słowników: [{'typ': 'punkt', 'numer': '1', 'tekst': '...', 'html': '...'}]
    """
    wynik = []

    # Najpierw podziel połączone punkty
    czesci = rozdziel_polaczone_punkty(tekst)

    for czesc in czesci:
        # Przetwórz przypisy
        if przypisy_dict:
            czesc = przetworz_przypisy_w_tekscie(czesc, przypisy_dict)

        # Rozpoznaj typ
        typ, numer, tekst_full = rozpoznaj_typ_jednostki(czesc)

        # Generuj HTML
        if typ == 'artykul':
            html = f'<p id="art-{numer}" class="prawo-artykul" data-art="{numer}"><a href="#art-{numer}" class="ref-artykul">Art. {numer}.</a></p>'
        elif typ == 'ustep':
            html = f'<p class="prawo-ustep" data-ust="{numer}">{tekst_full}</p>'
        elif typ in ('punkt', 'punkt_literkowy'):
            html = f'<p class="prawo-punkt" data-pkt="{numer}">{tekst_full}</p>'
        elif typ == 'litera':
            html = f'<p class="prawo-litera" data-lit="{numer}">{tekst_full}</p>'
        elif typ == 'tiret':
            html = f'<p class="prawo-tiret">{tekst_full}</p>'
        else:
            html = f'<p class="prawo-tekst">{tekst_full}</p>'

        wynik.append({
            'typ': typ,
            'numer': numer,
            'tekst': tekst_full,
            'html': html
        })

    return wynik


def parsuj_pdf(pdf_path: Path) -> tuple:
    """Parsuje PDF i zwraca tekst oraz słownik przypisów."""
    if not PDF_SUPPORT:
        raise ImportError("Brak biblioteki pdfplumber. Zainstaluj: pip install pdfplumber")

    pelny_tekst = []
    wszystkie_przypisy = {}

    # Frazy charakterystyczne dla przypisów (odróżnienie od punktów artykułów)
    frazy_przypis = [
        'W brzmieniu', 'w brzmieniu', 'Dodany przez', 'dodany przez',
        'Ze zmianą', 'ze zmianą', 'Uchylony', 'uchylony',
        'ustawy z dnia', 'ustawy, o której mowa', 'odnośniku',
        'dyrektywy', 'Niniejsza ustawa', 'rozporządzenia',
        'Zmiany tekstu jednolitego', 'zmiany tekstu jednolitego'
    ]

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            tekst = page.extract_text()
            if not tekst:
                continue

            lines = tekst.split('\n')
            tekst_strony = []
            i = 0

            while i < len(lines):
                line = lines[i].strip()

                # Sprawdź czy to przypis (numer + nawias + fraza charakterystyczna)
                match = re.match(r'^(\d+)\)\s+(.+)', line)
                if match:
                    numer = match.group(1)
                    tresc = match.group(2)

                    # Czy zawiera frazę charakterystyczną dla przypisu?
                    jest_przypisem = any(fraza in tresc for fraza in frazy_przypis)

                    if jest_przypisem:
                        # Zbierz wieloliniowy przypis
                        pelna_tresc = tresc
                        j = i + 1
                        while j < len(lines):
                            next_line = lines[j].strip()
                            # Koniec przypisu gdy nowa linia zaczyna się od numeru) lub jest pusta
                            if re.match(r'^\d+\)', next_line) or not next_line:
                                break
                            # Kontynuacja przypisu
                            pelna_tresc += ' ' + next_line
                            j += 1

                        wszystkie_przypisy[numer] = pelna_tresc.strip()
                        i = j
                        continue

                tekst_strony.append(line)
                i += 1

            pelny_tekst.append('\n'.join(tekst_strony))

    # Połącz tekst
    tekst_polaczony = '\n'.join(pelny_tekst)

    # Napraw dzielenie wyrazów (myślniki na końcu linii)
    # "kartogra-\nficzne" -> "kartograficzne"
    tekst_polaczony = re.sub(r'-\s*\n\s*', '', tekst_polaczony)

    return tekst_polaczony, wszystkie_przypisy


def parsuj_numer_artykulu(raw_numer: str) -> tuple:
    """
    Parsuje numer artykułu z PDF, wykrywając indeksy górne i przypisy.

    Przykłady:
    - "15" -> ("15", None, None)  # zwykły artykuł
    - "151" -> ("15", "1", None)  # Art. 15¹
    - "1519)" -> ("15", "1", "9")  # Art. 15¹ z przypisem 9
    - "3510" -> ("35", "10", None)  # Art. 35¹⁰
    - "100" -> ("100", None, None)  # prawdziwy Art. 100
    - "5¹" -> ("5", "1", None)  # Art. 5¹ (z Unicode superscript)

    Zwraca: (numer_bazowy, indeks_gorny, numer_przypisu)
    """
    # Mapowanie Unicode superscripts na zwykłe cyfry
    indeksy_do_cyfr = {'¹': '1', '²': '2', '³': '3', '⁴': '4', '⁵': '5',
                       '⁶': '6', '⁷': '7', '⁸': '8', '⁹': '9', '⁰': '0'}

    # Usuń kropkę na końcu (przed sprawdzeniem Unicode)
    raw_numer = raw_numer.rstrip('.')

    # Obsługa HTML (np. "5<sup class='fn-ref'><a href='#fn-1'>[1]</a></sup>")
    # Wyciągnij numer bazowy i numer przypisu z HTML
    match_html = re.match(r'^(\d+[a-z]*)(<sup.*?\[(\d+)\].*?</sup>)$', raw_numer)
    if match_html:
        base = match_html.group(1)
        przypis_nr = match_html.group(3)  # numer z [X]
        # Zwracamy numer przypisu - formatuj_artykul_html go użyje
        return (base, None, przypis_nr)

    # Sprawdź czy numer zawiera Unicode superscripts (np. "5¹", "5²")
    match_unicode = re.match(r'^(\d+[a-z]*)([¹²³⁴⁵⁶⁷⁸⁹⁰]+)$', raw_numer)
    if match_unicode:
        base = match_unicode.group(1)
        indeks_unicode = match_unicode.group(2)
        indeks = ''.join(indeksy_do_cyfr.get(c, c) for c in indeks_unicode)
        return (base, indeks, None)

    # Usuń końcowy nawias z przypisem np. "9)" -> wyciągnij "9"
    przypis = None
    match_przypis = re.search(r'(\d+)\)\s*$', raw_numer)
    if match_przypis:
        przypis = match_przypis.group(1)
        raw_numer = raw_numer[:match_przypis.start()]

    # Usuń kropkę na końcu
    raw_numer = raw_numer.rstrip('.')

    # Prawdziwe artykuły 100-129 (w prawie autorskim)
    if raw_numer.isdigit():
        num = int(raw_numer)
        if 100 <= num <= 129:
            return (raw_numer, None, przypis)

    # Dla liczb 3-cyfrowych: sprawdź czy to base + indeks
    # np. 151 -> 15 + 1, 191 -> 19 + 1
    if raw_numer.isdigit() and len(raw_numer) == 3:
        base = raw_numer[:2]
        indeks = raw_numer[2]
        # Sprawdź czy base jest sensowny (1-99)
        if 1 <= int(base) <= 99:
            return (base, indeks, przypis)

    # Dla liczb 4-cyfrowych: base (2 cyfry) + indeks (2 cyfry)
    # np. 3510 -> 35 + 10, 9915 -> 99 + 15
    if raw_numer.isdigit() and len(raw_numer) == 4:
        base = raw_numer[:2]
        indeks = raw_numer[2:]
        if 1 <= int(base) <= 99:
            return (base, indeks, przypis)

    # Dla liczb 5-cyfrowych: base (2 cyfry) + indeks (3 cyfry) - mało prawdopodobne
    # lub base (3 cyfry) + indeks (2 cyfry)
    if raw_numer.isdigit() and len(raw_numer) == 5:
        # Sprawdź czy base 100-129 + indeks 2 cyfry
        base = raw_numer[:3]
        indeks = raw_numer[3:]
        if 100 <= int(base) <= 129:
            return (base, indeks, przypis)

    # Domyślnie: zwróć jako jest
    return (raw_numer, None, przypis)


def formatuj_artykul_html(numer_base: str, indeks: str, przypis: str) -> tuple:
    """
    Formatuje artykuł do HTML z indeksem górnym i przypisem.

    Zwraca: (tekst_wyswietlany, html_przypisu)
    """
    # Konwertuj indeks na indeks górny Unicode
    indeksy_gorne = {'0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴',
                     '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹'}

    tekst = f"Art. {numer_base}"
    if indeks:
        indeks_unicode = ''.join(indeksy_gorne.get(c, c) for c in indeks)
        tekst += indeks_unicode
    tekst += "."

    html_przypis = ""
    if przypis:
        html_przypis = f'<sup class="fn-ref"><a href="#fn-{przypis}">[{przypis}]</a></sup>'

    return (tekst, html_przypis)


def parsuj_strukture_z_tekstu(tekst: str, przypisy_globalne: Dict[str, str] = None) -> List[Rozdzial]:
    """Parsuje strukturę aktu (rozdziały, artykuły) z czystego tekstu PDF."""
    rozdzialy = []
    current_rozdzial = None
    current_paragrafy = []
    current_oddzialy = []
    current_oddz = None

    # Konwersja indeksów górnych na Unicode (12¹, 12², etc.)
    indeksy_gorne = {'1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵',
                     '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹', '0': '⁰'}

    # Wydzielenie nagłówków oddziałów na osobne linie (mogą być sklejone z treścią poprzedniego artykułu)
    # "stosuje się. Oddział 3 2 38)" → "stosuje się.\nOddział 3 2 38)"
    tekst = re.sub(r'(\.\s*)Oddział\s+(\d)', r'\1\nOddział \2', tekst)

    # ==========================================================================
    # ROZDZIELANIE POŁĄCZONYCH JEDNOSTEK NA OSOBNE LINIE
    # ==========================================================================
    # Wzorzec: po ; lub : lub . wstawiamy newline przed numerem punktu
    # "tekst: 1) tekst" → "tekst:\n1) tekst" (Art. 3 - definicje)
    # "tekst; 2) tekst" → "tekst;\n2) tekst"
    # "tekst; 2a) tekst" → "tekst;\n2a) tekst"
    tekst = re.sub(r':\s*(\d+[a-z]?\))', r':\n\1', tekst)  # po dwukropku
    tekst = re.sub(r';\s*(\d+[a-z]?\))', r';\n\1', tekst)  # po średniku

    # Rozdzielanie ustępów sklejonych z poprzednim tekstem
    # "...ust. 2. 7.10) W przypadku" → "...ust. 2.\n7.10) W przypadku"
    # "...ust. 2. 7.<sup>..." → "...ust. 2.\n7.<sup>..."
    # Wzorzec: ". X." gdzie X to numer ustępu (1-9 lub z literą)
    # Po numerze może być: przypis (10) lub <sup>), lub tekst zaczynający się wielką literą
    # (?<!Art) - nie rozdzielaj "Art. 1." (artykułów!)
    tekst = re.sub(r'(?<!Art)(\.\s+)(\d+[a-z]?\.)(\s*(?:\d+\)|<sup)|\s+[A-ZĄĆĘŁŃÓŚŹŻ])', r'\1\n\2\3', tekst)

    # Rozdzielanie numeru ustępu od przypisu (gdy sklejone bez spacji)
    # "7.10) W przypadku" → "7. 10) W przypadku" (spacja przed przypisem)
    # Dzięki temu wzorzec ustępu ^(\d+[a-z]*)\.\s+(.*) dopasuje
    tekst = re.sub(r'^(\d+[a-z]?\.)(\d+\))', r'\1 \2', tekst, flags=re.MULTILINE)

    # Wzorzec: liczba z literą po średniku na nową linię
    # "2b)2) budynku" → "2b) <sup>[2]</sup> budynku" - rozdzielamy punkt od przypisu
    # Wykryj pattern X)Y) gdzie X to punkt a Y to przypis
    def rozdziel_punkt_przypis(m):
        punkt = m.group(1)  # np. "2b"
        przypis = m.group(2)  # np. "2"
        tekst_po = m.group(3)  # reszta tekstu
        # Tworzymy pełny HTML dla przypisu
        ref_html = f'<sup class="fn-ref"><a href="#fn-{przypis}">[{przypis}]</a></sup>'
        return f'\n{punkt}) {ref_html} {tekst_po}'

    # Wzorzec: na początku linii lub po spacji/; mamy X)Y) gdzie X to numer punktu, Y to przypis
    tekst = re.sub(r'(?:^|[;\s])(\d+[a-z]?)\)(\d+)\)\s*([^\n])', rozdziel_punkt_przypis, tekst, flags=re.MULTILINE)

    # Podziel punkty które są po średniku bez spacji
    # "jednorodzinnym; 2b) budynku" → "jednorodzinnym;\n2b) budynku"
    # (?<!poz) - nie rozdzielaj "poz. 188)" bo to odniesienie do Dz.U.
    # Nie rozdzielaj jeśli numer jest znanym przypisem (np. "ust. 2.10)" gdzie 10 to przypis)
    def rozdziel_jesli_nie_przypis(m):
        znak = m.group(1)  # ; lub .
        numer_z_nawiasem = m.group(2)  # np. "10) "
        numer = re.match(r'(\d+)', numer_z_nawiasem).group(1)
        # Jeśli to znany przypis, nie rozdzielaj
        if przypisy_globalne and numer in przypisy_globalne:
            return m.group(0)  # bez zmian
        return f'{znak}\n{numer_z_nawiasem}'

    tekst = re.sub(r'(?<!poz)([;.])\s*(\d+[a-z]?\)\s+)', rozdziel_jesli_nie_przypis, tekst)

    def zamien_rozdzial(match):
        base = match.group(1)
        indeks = match.group(2)
        indeks_unicode = ''.join(indeksy_gorne.get(c, c) for c in indeks)
        return f'Rozdział {base}{indeks_unicode}\n'

    # Normalizacja numerów rozdziałów z indeksami (121 → 12¹, 122 → 12²)
    # Tylko dla 3-cyfrowych numerów gdzie base to 2 cyfry (np. 121, 122, ale nie 101)
    tekst = re.sub(r'Rozdział\s+(\d{2})([1-9])\s*\n', zamien_rozdzial, tekst)

    # Normalizacja numerów oddziałów z indeksami (31 → 3¹, 61 → 6¹, 62 → 6²)
    # Obsługuje też przypadki z przypisami: "Oddział 3 2 38)" → "Oddział 3² [38]"
    def zamien_oddzial(match):
        base = match.group(1)
        indeks = match.group(2)
        przypis = match.group(3) if match.lastindex >= 3 else None
        indeks_unicode = ''.join(indeksy_gorne.get(c, c) for c in indeks)
        if przypis:
            return f'Oddział {base}{indeks_unicode} <sup><a href="#fn-{przypis}" id="ref-{przypis}">[{przypis}]</a></sup>\n'
        return f'Oddział {base}{indeks_unicode}\n'

    # Dla oddziałów z przypisami i tytułem: "Oddział 3 2 38) Tytuł" lub "Oddział 32 38) Tytuł"
    def zamien_oddzial_z_tytulem(match):
        base = match.group(1)
        indeks = match.group(2)
        przypis = match.group(3)
        tytul = match.group(4).strip() if match.lastindex >= 4 and match.group(4) else ''
        indeks_unicode = ''.join(indeksy_gorne.get(c, c) for c in indeks)
        ref = f' <sup><a href="#fn-{przypis}" id="ref-{przypis}">[{przypis}]</a></sup>'
        if tytul:
            return f'Oddział {base}{indeks_unicode}{ref}\n{tytul}'
        return f'Oddział {base}{indeks_unicode}{ref}'  # bez \n - regex nie konsumuje newline

    # [ \t]* zamiast \s* aby nie konsumować newline
    tekst = re.sub(r'Oddział\s+([1-9])\s*([1-9])\s*(\d+)\)[ \t]*([^\n]+)?', zamien_oddzial_z_tytulem, tekst)
    # Dla 2-cyfrowych numerów oddziałów bez przypisu (31 → 3¹, ale nie 10, 11, 12...)
    tekst = re.sub(r'Oddział\s+([1-9])([1-9])\s*\n', zamien_oddzial, tekst)

    # Mapowanie Unicode superscripts na zwykłe cyfry (do slug)
    indeksy_do_cyfr = {'¹': '1', '²': '2', '³': '3', '⁴': '4', '⁵': '5',
                       '⁶': '6', '⁷': '7', '⁸': '8', '⁹': '9', '⁰': '0'}

    # Konwersja [X] w artykułach na linki do przypisów
    # PDF zawiera Art. 5[1]. (uchylony) gdzie [1] to przypis
    def zamien_art_przypis(match):
        numer = match.group(1)
        przypis = match.group(2)
        ref_html = f'<sup class="fn-ref"><a href="#fn-{przypis}">[{przypis}]</a></sup>'
        return f'Art. {numer}{ref_html}'

    # Art. 5[1] → Art. 5<sup>[1]</sup>
    tekst = re.sub(r'Art\.\s*(\d+[a-z]*)\[(\d+)\]', zamien_art_przypis, tekst)

    # Wzorce do rozpoznawania struktury (z Unicode superscripts)
    wzorzec_rozdzial = re.compile(r'^Rozdział\s+(\d+[¹²³⁴⁵⁶⁷⁸⁹⁰a-z]*)\s*$', re.MULTILINE)
    # Tytuł może zaczynać się od litery lub nawiasu (uchylony)
    wzorzec_tytul_rozdzialu = re.compile(r'^(\([^)]+\)|[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż\s,\-\.]+)$')
    # Wzorzec oddziału z opcjonalnym linkiem do przypisu
    wzorzec_oddzial = re.compile(r'^Oddział\s+(\d+[¹²³⁴⁵⁶⁷⁸⁹⁰a-z]*)(\s*<sup>.*?</sup>)?\s*$', re.MULTILINE)
    wzorzec_tytul_oddzialu = re.compile(r'^(\([^)]+\)|[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż\s,\-\.]+)$')
    # Rozszerzony wzorzec artykułu - łapie też zakresy (9-13), litery (8a, 37ea), indeksy i przypisy HTML
    # Obsługuje: Art. 5, Art. 5a, Art. 5<sup>...</sup>, Art. 9-13, Art. 37ea
    wzorzec_artykul = re.compile(r'^Art\.\s*(\d+[a-z]*(?:<sup[^>]*>.*?</sup>)?(?:[–-]\d+[a-z]*)?\.?)\s*(.*)', re.MULTILINE)
    wzorzec_ustep = re.compile(r'^(\d+[a-z]*)\.\s+(.*)')  # [a-z]* - może być wiele liter (4ea, 4eb)
    wzorzec_punkt = re.compile(r'^(\d+[a-z]*)\)\s+(.*)')  # [a-z]* - może być wiele liter (2ea, 3ab)
    wzorzec_litera = re.compile(r'^([a-z])\)\s+(.*)')
    wzorzec_naglowek_du = re.compile(r'^Dziennik Ustaw\s+[–-]\s+\d+\s+[–-]\s+Poz\.\s+\d+', re.MULTILINE)

    # Usuń nagłówki stron (Dziennik Ustaw – X – Poz. Y)
    tekst = wzorzec_naglowek_du.sub('', tekst)

    # Usuwanie treści przypisów (na dole stron PDF) - WYŁĄCZONE
    # Te linie zawierają informacje o zmianach (np. "14) Zmiany tekstu jednolitego...")
    # Mogą być przydatne dla użytkownika, więc nie usuwamy ich automatycznie

    # Konwertuj znaczniki przypisów N) na format HTML (tylko dla znanych przypisów)
    # UWAGA: Musi być PO rozdzieleniu punktów na osobne linie, aby nie zamienić punktów na przypisy
    # Po rozdzieleniu, punkty są na początku linii i nie pasują do wzorca (wymaga znaku przed numerem)
    if przypisy_globalne:
        def zamien_przypis(match):
            przed = match.group(1)  # znak przed przypisem (., spacja, litera)
            numer = match.group(2)
            if numer in przypisy_globalne:
                return f'{przed}<sup class="fn-ref"><a href="#fn-{numer}">[{numer}]</a></sup>'
            return match.group(0)  # Nie zmieniaj jeśli to nie jest znany przypis

        # Wzorzec: znak (nie cyfra, nie newline) + numer + )
        # Łapie: ".26)", " 20)", ")26)" ale nie "126)" ani "\n1)" na początku linii
        # Po rozdzieleniu punktów, numery punktów są na początku linii i nie pasują
        # Używamy [ \t] zamiast \s aby nie łapać newline
        # (?<!poz\.) - nie łap "poz. 43)" bo to odniesienie do Dz.U., nie przypis
        tekst = re.sub(r'(?<!poz\.)([.)\t a-zA-Ząćęłńóśźż])(\d{1,3})\)', zamien_przypis, tekst)

    linie = tekst.split('\n')
    i = 0

    def tytul_do_slug(tytul: str) -> str:
        slug = tytul.lower()
        slug = slug.replace('oddział', 'oddzial')
        slug = re.sub(r'[^\w\s-]', '', slug)
        slug = re.sub(r'\s+', '-', slug.strip())
        return slug

    def zapisz_rozdzial():
        nonlocal current_rozdzial, current_paragrafy, current_oddzialy
        if current_rozdzial:
            current_rozdzial.paragrafy = current_paragrafy
            current_rozdzial.oddzialy = current_oddzialy if current_oddzialy else None

            # Znajdź przypisy użyte w tym rozdziale
            if przypisy_globalne:
                uzyte_przypisy = {}
                # Szukaj odnośników do przypisów w treści rozdziału
                tresc_rozdzialu = '\n'.join(current_paragrafy)
                for numer in przypisy_globalne.keys():
                    # Szukaj wzorca [numer] lub fn-numer
                    if f'[{numer}]' in tresc_rozdzialu or f'fn-{numer}' in tresc_rozdzialu:
                        uzyte_przypisy[numer] = przypisy_globalne[numer]
                current_rozdzial.przypisy = uzyte_przypisy if uzyte_przypisy else None

            rozdzialy.append(current_rozdzial)
            current_paragrafy = []
            current_oddzialy = []

    while i < len(linie):
        linia = linie[i].strip()

        # Nowy rozdział
        match_rozdzial = wzorzec_rozdzial.match(linia)
        if match_rozdzial:
            zapisz_rozdzial()
            numer = match_rozdzial.group(1)
            # Następna linia to tytuł
            tytul = ""
            if i + 1 < len(linie):
                nastepna = linie[i + 1].strip()
                if wzorzec_tytul_rozdzialu.match(nastepna):
                    tytul = nastepna
                    i += 1

            # Slug bez Unicode (12¹ -> 12-1)
            numer_slug = numer
            for uc, digit in indeksy_do_cyfr.items():
                if uc in numer_slug:
                    numer_slug = numer_slug.replace(uc, f'-{digit}')

            current_rozdzial = Rozdzial(
                numer=f"Rozdział {numer}",
                tytul=tytul,
                slug=f"rozdzial-{numer_slug}".lower(),
                paragrafy=[],
                oddzialy=None,
                przypisy={}
            )
            i += 1
            continue

        # Nowy oddział
        match_oddzial = wzorzec_oddzial.match(linia)
        if match_oddzial and current_rozdzial:
            numer = match_oddzial.group(1)
            przypis_html = match_oddzial.group(2) if match_oddzial.lastindex >= 2 and match_oddzial.group(2) else ""
            tytul = ""
            if i + 1 < len(linie):
                nastepna = linie[i + 1].strip()
                if wzorzec_tytul_oddzialu.match(nastepna):
                    tytul = nastepna
                    i += 1

            # Slug bez Unicode (3¹ -> 3-1)
            numer_slug = numer
            for uc, digit in indeksy_do_cyfr.items():
                if uc in numer_slug:
                    numer_slug = numer_slug.replace(uc, f'-{digit}')

            # Pełny tytuł z numerem i linkiem przypisu
            oddz_tytul_pelny = f"Oddział {numer}{przypis_html} {tytul}".strip()
            oddz_slug = tytul_do_slug(f"Oddział {numer} {tytul}".strip())  # slug bez HTML
            current_oddzialy.append(Oddzial(numer=numer, tytul=tytul, slug=oddz_slug))
            current_paragrafy.append(f'<h3 id="{oddz_slug}" class="prawo-oddzial">{oddz_tytul_pelny}</h3>')
            i += 1
            continue

        # Artykuł
        match_art = wzorzec_artykul.match(linia)
        if match_art and current_rozdzial:
            raw_numer = match_art.group(1)
            tresc = match_art.group(2).strip()

            # Parsuj numer z indeksami i przypisami
            numer_base, indeks, przypis = parsuj_numer_artykulu(raw_numer)
            tekst_art, html_przypis = formatuj_artykul_html(numer_base, indeks, przypis)

            # ID dla kotwicy (bez indeksów Unicode)
            if indeks:
                art_id = f"arti-{numer_base}-{indeks}"
                data_art = f"{numer_base}.{indeks}"
            else:
                art_id = f"arti-{numer_base}"
                data_art = numer_base

            html_art = f'<p id="{art_id}" class="prawo-paragraf prawo-artykul" data-art="{data_art}"><a href="#{art_id}" class="ref-paragraf">{tekst_art}</a>{html_przypis}</p>'
            current_paragrafy.append(html_art)

            if tresc:
                # Sprawdź czy treść zawiera połączone punkty - jeśli tak, rozdziel
                if re.search(r'[;.]\s*\d+[a-z]?\)\s+', tresc) or re.search(r'^\d+[a-z]?\)\s+', tresc):
                    jednostki = rozdziel_i_przetworz_punkty(tresc, przypisy_globalne)
                    for j in jednostki:
                        current_paragrafy.append(j['html'])
                else:
                    current_paragrafy.append(f'<p class="prawo-paragraf-tresc">{tresc}</p>')

            i += 1
            continue

        # Ustęp - sprawdź czy zawiera połączone punkty
        match_ust = wzorzec_ustep.match(linia)
        if match_ust and current_rozdzial and current_paragrafy:
            numer = match_ust.group(1)
            tresc = match_ust.group(2).strip()
            # Sprawdź czy treść ustępu zawiera połączone punkty
            if re.search(r'[;.]\s*\d+[a-z]?\)\s+', tresc):
                # Dodaj nagłówek ustępu, potem rozdziel resztę
                # Znajdź tekst przed pierwszym punktem
                split_match = re.match(r'^(.*?)\s*(\d+[a-z]?\).*)$', tresc)
                if split_match:
                    intro = split_match.group(1).strip()
                    punkty_text = split_match.group(2)
                    if intro:
                        current_paragrafy.append(f'<p class="prawo-ustep" data-ust="{numer}">{numer}. {intro}</p>')
                    else:
                        current_paragrafy.append(f'<p class="prawo-ustep" data-ust="{numer}">{numer}.</p>')
                    # Rozdziel połączone punkty
                    jednostki = rozdziel_i_przetworz_punkty(punkty_text, przypisy_globalne)
                    for j in jednostki:
                        current_paragrafy.append(j['html'])
                else:
                    current_paragrafy.append(f'<p class="prawo-ustep" data-ust="{numer}">{numer}. {tresc}</p>')
            else:
                current_paragrafy.append(f'<p class="prawo-ustep" data-ust="{numer}">{numer}. {tresc}</p>')
            i += 1
            continue

        # Punkt - sprawdź czy zawiera więcej połączonych punktów
        match_pkt = wzorzec_punkt.match(linia)
        if match_pkt and current_rozdzial and current_paragrafy:
            numer = match_pkt.group(1)
            tresc = match_pkt.group(2).strip()
            # Sprawdź czy są kolejne punkty w tej samej linii
            if re.search(r'[;.]\s*\d+[a-z]?\)\s+', tresc):
                # Pełny tekst do rozdzielenia (z obecnym punktem)
                pelny_tekst = f'{numer}) {tresc}'
                jednostki = rozdziel_i_przetworz_punkty(pelny_tekst, przypisy_globalne)
                for j in jednostki:
                    current_paragrafy.append(j['html'])
            else:
                current_paragrafy.append(f'<p class="prawo-punkt" data-pkt="{numer}">{numer}) {tresc}</p>')
            i += 1
            continue

        # Litera
        match_lit = wzorzec_litera.match(linia)
        if match_lit and current_rozdzial and current_paragrafy:
            litera = match_lit.group(1)
            tresc = match_lit.group(2).strip()
            current_paragrafy.append(f'<p class="prawo-litera" data-lit="{litera}">{litera}) {tresc}</p>')
            i += 1
            continue

        # Kontynuacja poprzedniej treści (linia bez specjalnego wzorca)
        if linia and current_rozdzial and current_paragrafy:
            # Dołącz do ostatniego paragrafu jeśli to kontynuacja
            if not any([match_rozdzial, match_oddzial, match_art, match_ust, match_pkt, match_lit]):
                # Sprawdź czy linia zawiera punkty - jeśli tak, rozdziel zamiast łączyć
                if re.search(r'^\d+[a-z]?\)\s+', linia):
                    jednostki = rozdziel_i_przetworz_punkty(linia, przypisy_globalne)
                    for j in jednostki:
                        current_paragrafy.append(j['html'])
                else:
                    # To jest kontynuacja poprzedniej linii
                    ostatni = current_paragrafy[-1]
                    if '</p>' in ostatni:
                        # Dołącz tekst przed zamknięciem tagu
                        current_paragrafy[-1] = ostatni.replace('</p>', f' {linia}</p>')

        i += 1

    # Zapisz ostatni rozdział
    zapisz_rozdzial()

    return rozdzialy


def wyczysc_tekst(tekst: str) -> str:
    """Czyści tekst z nadmiarowych spacji i znaków."""
    tekst = re.sub(r'\s+', ' ', tekst)
    tekst = tekst.replace('\xa0', ' ')
    return tekst.strip()


def html_do_markdown(element, poziom: int = 0) -> str:
    """Konwertuje element HTML na markdown z obsługą przypisów."""
    if isinstance(element, NavigableString):
        return wyczysc_tekst(str(element))

    if element.name is None:
        return ''

    # Pomijamy ukryte elementy
    if 'xHidden' in element.get('class', []):
        return ''

    wynik = []

    for child in element.children:
        if isinstance(child, NavigableString):
            tekst = wyczysc_tekst(str(child))
            if tekst:
                wynik.append(tekst)
        elif child.name == 'a':
            classes = child.get('class', [])
            if 'gloss-link' in classes:
                # Przypis - konwertuj na format <sup class="fn-ref">
                sup = child.find('sup')
                if sup:
                    numer_raw = wyczysc_tekst(sup.get_text())
                    match = re.match(r'(\d+)\)?', numer_raw)
                    if match:
                        numer = match.group(1)
                        wynik.append(f'<sup class="fn-ref"><a href="#fn-{numer}">[{numer}]</a></sup>')
            else:
                # Zwykły link
                tekst = wyczysc_tekst(child.get_text())
                if tekst:
                    wynik.append(tekst)
        elif child.name == 'sup':
            # Samodzielne sup (bez gloss-link) - pomijamy
            pass
        elif child.name == 'span':
            # Pomijaj tooltip-text (treść przypisu już wyciągnięta osobno)
            if 'tooltip-text' not in child.get('class', []):
                wynik.append(html_do_markdown(child, poziom))
        elif child.name in ['div', 'p']:
            wynik.append(html_do_markdown(child, poziom))
        else:
            wynik.append(html_do_markdown(child, poziom))

    return ' '.join(filter(None, wynik))


def wyciagnij_numer_jednostki(h3_element) -> tuple:
    """Wyciąga czysty numer jednostki (§X, Art.X, 1., 1), a) itp.) oraz przypisy z h3.
    Zwraca tuple: (numer, lista_przypisow_html)"""
    if not h3_element:
        return "", []

    przypisy_html = []

    # Wyciągnij przypisy z h3 przed usunięciem
    for gloss in h3_element.find_all('a', class_='gloss-link'):
        sup = gloss.find('sup')
        if sup:
            numer_raw = wyczysc_tekst(sup.get_text())
            match = re.match(r'(\d+)\)?', numer_raw)
            if match:
                numer_przypisu = match.group(1)
                przypisy_html.append(f'<sup class="fn-ref"><a href="#fn-{numer_przypisu}">[{numer_przypisu}]</a></sup>')

    # Zrób głęboką kopię żeby nie modyfikować oryginału (potrzebny do przypisów)
    from bs4 import BeautifulSoup as BS
    h3_copy = BS(str(h3_element), 'html.parser')

    # Usuń wszystkie <a class="gloss-link"> (odnośniki/przypisy)
    for gloss in h3_copy.find_all('a', class_='gloss-link'):
        gloss.decompose()

    # Szukaj elementu <b> który zawiera numer
    b_elem = h3_copy.find('b')
    if b_elem:
        tekst = wyczysc_tekst(b_elem.get_text())
    else:
        tekst = wyczysc_tekst(h3_copy.get_text())

    # Wyciągnij tylko numer za pomocą regex
    # Obsługuje: §1, §2a, Art. 1, Art. 9-13, Art. 37ea, 1., 1), a), b)
    match = re.match(r'^(§\s*\d+[a-z]*\.?|Art\.?\s*\d+[a-z]*(?:[–-]\d+[a-z]*)?\.?|\d+[a-z]*[\.\)]|[a-z]\))', tekst)
    if match:
        return match.group(1), przypisy_html

    return tekst, przypisy_html


def wyciagnij_przypisy(element) -> Dict[str, str]:
    """Wyciąga przypisy z elementu HTML. Zwraca słownik: numer -> treść."""
    przypisy = {}

    for gloss in element.find_all('a', class_='gloss-link'):
        # Numer przypisu z <sup>
        sup = gloss.find('sup')
        if not sup:
            continue

        numer_raw = wyczysc_tekst(sup.get_text())
        # Wyciągnij sam numer (np. "3)" -> "3")
        match = re.match(r'(\d+)\)?', numer_raw)
        if not match:
            continue
        numer = match.group(1)

        # Treść przypisu z <span class="pro-gloss-inner">
        inner = gloss.find('span', class_='pro-gloss-inner')
        if inner:
            tresc = wyczysc_tekst(inner.get_text())
            if numer not in przypisy:  # Nie nadpisuj (te same przypisy mogą się powtarzać)
                przypisy[numer] = tresc

    return przypisy



def parsuj_paragraf(unit_div, typ_jednostki: str = "para") -> str:
    """Parsuje pojedynczy paragraf/artykuł do markdown."""
    linie = []

    # Pobierz numer jednostki (bez odnośników) wraz z przypisami
    h3 = unit_div.find('h3')
    numer, przypisy_h3 = wyciagnij_numer_jednostki(h3)
    przypis_html = ''.join(przypisy_h3)  # Połącz wszystkie przypisy z h3

    # ID dla kotwicy
    data_id = unit_div.get('data-id', '')
    unit_id = f"{typ_jednostki}-{data_id}" if data_id else ""

    # Treść główna
    inner = unit_div.find('div', class_='unit-inner')
    if not inner:
        return ""

    # Tekst bezpośredni
    tekst_div = inner.find('div', attrs={'data-template': 'xText'}, recursive=False)
    tekst = html_do_markdown(tekst_div) if tekst_div else ""

    # Generuj nagłówek jednostki (nawet jeśli nie ma tekstu - może mieć tylko podjednostki)
    if numer:
        if typ_jednostki == "para":
            linie.append(f'<p id="{unit_id}" class="prawo-paragraf" data-par="{data_id}"><a href="#{unit_id}" class="ref-paragraf">{numer}</a>{przypis_html}</p>')
            if tekst:
                linie.append(f'<p class="prawo-paragraf-tresc">{tekst}</p>')
        elif typ_jednostki == "arti":
            # Artykuł (dla ustaw)
            linie.append(f'<p id="{unit_id}" class="prawo-paragraf prawo-artykul" data-art="{data_id}"><a href="#{unit_id}" class="ref-paragraf">{numer}</a>{przypis_html}</p>')
            if tekst:
                linie.append(f'<p class="prawo-paragraf-tresc">{tekst}</p>')
        elif typ_jednostki == "pass":
            linie.append(f'<p class="prawo-ustep" id="{unit_id}" data-ust="{data_id}">{numer}{przypis_html} {tekst}</p>')
        elif typ_jednostki == "pint":
            linie.append(f'<p class="prawo-punkt" id="{unit_id}" data-pkt="{data_id}">{numer}{przypis_html} {tekst}</p>')
        elif typ_jednostki == "lett":
            linie.append(f'<p class="prawo-litera" id="{unit_id}" data-lit="{data_id}">{numer}{przypis_html} {tekst}</p>')

    # Podjednostki (ustępy, punkty, litery, tabele)
    for sub_unit in inner.find_all('div', class_=re.compile(r'^unit\s'), recursive=False):
        classes = sub_unit.get('class', [])
        if 'unit_pass' in classes:
            linie.append(parsuj_paragraf(sub_unit, "pass"))
        elif 'unit_pint' in classes:
            linie.append(parsuj_paragraf(sub_unit, "pint"))
        elif 'unit_lett' in classes:
            linie.append(parsuj_paragraf(sub_unit, "lett"))
        elif 'unit_para' in classes:
            linie.append(parsuj_paragraf(sub_unit, "para"))
        elif 'unit_arti' in classes:
            linie.append(parsuj_paragraf(sub_unit, "arti"))
        elif 'unit_none' in classes:
            # Tabele i inne elementy - zachowaj HTML
            # Wyciągnij tytuł (h3) jeśli jest
            h3_tab = sub_unit.find('h3')
            if h3_tab:
                tytul_tab = wyczysc_tekst(h3_tab.get_text())
                # ID dla kotwicy (z id elementu)
                tab_id = sub_unit.get('id', '')
                slug_tabeli = f"tabela-{tab_id}" if tab_id else ""
                if slug_tabeli:
                    linie.append(f'<p class="prawo-tabela-tytul" id="{slug_tabeli}"><strong>{tytul_tab}</strong></p>')
                else:
                    linie.append(f'<p class="prawo-tabela-tytul"><strong>{tytul_tab}</strong></p>')
            # Znajdź tylko tabele z danymi (border="1"), nie wrappery (border="0")
            for table in sub_unit.find_all('table', attrs={'border': '1'}, recursive=True):
                # Wyczyść atrybuty i dodaj klasę prawo-tabela
                table['class'] = 'prawo-tabela'
                for attr in ['border', 'cellpadding', 'cellspacing', 'width', 'style']:
                    if attr in table.attrs:
                        del table.attrs[attr]
                # Wyczyść style z komórek
                for td in table.find_all(['td', 'th']):
                    for attr in ['style', 'width', 'valign', 'align', 'nowrap']:
                        if attr in td.attrs:
                            del td.attrs[attr]
                for tr in table.find_all('tr'):
                    for attr in ['style']:
                        if attr in tr.attrs:
                            del tr.attrs[attr]
                # Zawiń w wrapper
                linie.append(f'<div class="prawo-tabela-wrapper">\n{str(table)}\n</div>')

    return '\n'.join(filter(None, linie))


def parsuj_rozdzial(chapter_div, numer_rozdzialu: str, pelne_id: str = None, przypisy_globalne: Dict[str, str] = None) -> Rozdzial:
    """Parsuje div rozdziału."""
    # Tytuł rozdziału - szukaj w h3 wewnątrz chapter
    h3 = chapter_div.find('h3')
    tytul_pelny = wyczysc_tekst(h3.get_text()) if h3 else f"Rozdział {numer_rozdzialu}"

    # Wyodrębnij numer i tytuł
    match = re.match(r'(Rozdział\s+\d+[a-z]?)\s*[-–]?\s*(.*)', tytul_pelny, re.IGNORECASE)
    if match:
        numer = match.group(1)
        tytul = match.group(2) or ""
    else:
        numer = f"Rozdział {numer_rozdzialu}"
        tytul = tytul_pelny

    # Obsługa rozdziałów uchylonych - sprawdź czy jest bezpośredni tekst "(uchylony)"
    # w unit-inner bez artykułów (np. Rozdział 2a, 4a)
    if not tytul:
        unit_inner = chapter_div.find('div', class_='unit-inner')
        if unit_inner:
            xtext = unit_inner.find('div', attrs={'data-template': 'xText'}, recursive=False)
            if xtext:
                tresc = wyczysc_tekst(xtext.get_text())
                if tresc and '(uchylon' in tresc.lower():
                    tytul = tresc  # np. "(uchylony)"

    # Slug do nazwy pliku - użyj pełnego ID jeśli podano (dla unikalności)
    if pelne_id and '-' in pelne_id:
        # np. bran_III-chpt_1 -> rozdzial-bran_iii-chpt_1
        slug = f"rozdzial-{pelne_id}".lower().replace('_', '-')
    else:
        slug = f"rozdzial-{numer_rozdzialu}".lower()

    # Zbierz przypisy z całego rozdziału + globalne (z tytułu dokumentu)
    przypisy = {}
    if przypisy_globalne:
        przypisy.update(przypisy_globalne)
    przypisy_lokalne = wyciagnij_przypisy(chapter_div)
    przypisy.update(przypisy_lokalne)  # Lokalne nadpisują globalne jeśli są duplikaty

    # Paragrafy/Artykuły i oddziały
    paragrafy = []
    oddzialy = []

    def tytul_do_slug(tytul: str) -> str:
        """Konwertuje tytuł oddziału na slug dla kotwicy."""
        # "Oddział 1 Autorskie prawa osobiste" -> "oddzial-1-autorskie-prawa-osobiste"
        slug = tytul.lower()
        slug = slug.replace('oddział', 'oddzial')
        slug = re.sub(r'[^\w\s-]', '', slug)
        slug = re.sub(r'\s+', '-', slug.strip())
        return slug

    # Szukaj oddziałów i artykułów/paragrafów bezpośrednich
    for unit in chapter_div.find_all('div', class_=re.compile(r'unit_para|unit_arti|unit_schp')):
        classes = unit.get('class', [])

        # Oddział (subchapter) - dodaj nagłówek z kotwicą
        if 'unit_schp' in classes:
            h3 = unit.find('h3')
            if h3:
                oddz_tytul = wyczysc_tekst(h3.get_text())
                oddz_slug = tytul_do_slug(oddz_tytul)

                # Wyciągnij numer i tytuł oddziału
                match = re.match(r'Oddział\s+(\d+[a-z]?)\s*(.*)', oddz_tytul, re.IGNORECASE)
                if match:
                    oddz_numer = match.group(1)
                    oddz_nazwa = match.group(2).strip()
                else:
                    oddz_numer = ""
                    oddz_nazwa = oddz_tytul

                # Dodaj do listy oddziałów
                oddzialy.append(Oddzial(numer=oddz_numer, tytul=oddz_nazwa, slug=oddz_slug))

                # Nagłówek z kotwicą w treści
                paragrafy.append(f'<h3 id="{oddz_slug}" class="prawo-oddzial">{oddz_tytul}</h3>')

            # Artykuły wewnątrz oddziału
            for sub_unit in unit.find_all('div', class_=re.compile(r'unit_para|unit_arti'), recursive=True):
                sub_classes = sub_unit.get('class', [])
                if 'unit_arti' in sub_classes:
                    typ = "arti"
                elif 'unit_para' in sub_classes:
                    typ = "para"
                else:
                    continue
                p = parsuj_paragraf(sub_unit, typ)
                if p:
                    paragrafy.append(p)
        # Artykuł/paragraf bezpośredni (nie w oddziale)
        elif 'unit_arti' in classes or 'unit_para' in classes:
            # Sprawdź czy nie jest wewnątrz oddziału (żeby nie dublować)
            parent = unit.find_parent('div', class_='unit_schp')
            if parent:
                continue  # Już obsłużone przez oddział
            if 'unit_arti' in classes:
                typ = "arti"
            else:
                typ = "para"
            p = parsuj_paragraf(unit, typ)
            if p:
                paragrafy.append(p)

    return Rozdzial(numer=numer, tytul=tytul, slug=slug, paragrafy=paragrafy, oddzialy=oddzialy if oddzialy else None, przypisy=przypisy)


def parsuj_dzial(bran_div, numer_dzialu: str, przypisy_globalne: Dict[str, str] = None) -> Dzial:
    """Parsuje div działu (unit_bran)."""
    # Tytuł działu - szukaj w h3
    h3 = bran_div.find('h3', recursive=False) or bran_div.find('h3')
    tytul_pelny = wyczysc_tekst(h3.get_text()) if h3 else f"Dział {numer_dzialu}"

    # Wyodrębnij numer i tytuł (np. "Dział III Pomieszczenia pracy")
    match = re.match(r'(Dział\s+[IVXLCDM]+)\s*[-–]?\s*(.*)', tytul_pelny, re.IGNORECASE)
    if match:
        numer = match.group(1)
        tytul = match.group(2) or ""
    else:
        numer = f"Dział {numer_dzialu}"
        tytul = tytul_pelny

    # Slug do nazwy pliku
    slug = f"dzial-{numer_dzialu}".lower()

    # Zbierz przypisy z całego działu
    przypisy = wyciagnij_przypisy(bran_div)

    # Sprawdź czy dział ma rozdziały (unit_chpt) czy bezpośrednie paragrafy
    rozdzialy = []
    paragrafy = []
    oddzialy = []

    # Szukaj rozdziałów - mogą być zagnieżdżone głębiej w strukturze DOM
    chpt_divs = bran_div.find_all('div', class_=re.compile(r'unit_chpt'))

    if chpt_divs:
        # Dział ma rozdziały wewnątrz
        chpt_pattern = re.compile(r'chpt_(\d+[a-z]*)$')
        for chpt in chpt_divs:
            chpt_id = chpt.get('id', '')
            match_chpt = chpt_pattern.search(chpt_id)
            chpt_numer = match_chpt.group(1) if match_chpt else str(len(rozdzialy) + 1)
            rozdzial = parsuj_rozdzial(chpt, chpt_numer, chpt_id, przypisy_globalne)
            rozdzialy.append(rozdzial)
    else:
        # Dział ma bezpośrednie paragrafy (bez rozdziałów)
        def tytul_do_slug(tytul: str) -> str:
            slug = tytul.lower()
            slug = slug.replace('oddział', 'oddzial')
            slug = re.sub(r'[^\w\s-]', '', slug)
            slug = re.sub(r'\s+', '-', slug.strip())
            return slug

        for unit in bran_div.find_all('div', class_=re.compile(r'unit_para|unit_arti|unit_schp')):
            classes = unit.get('class', [])

            # Oddział (subchapter)
            if 'unit_schp' in classes:
                h3_oddz = unit.find('h3')
                if h3_oddz:
                    oddz_tytul = wyczysc_tekst(h3_oddz.get_text())
                    oddz_slug = tytul_do_slug(oddz_tytul)

                    match_oddz = re.match(r'Oddział\s+(\d+[a-z]?)\s*(.*)', oddz_tytul, re.IGNORECASE)
                    if match_oddz:
                        oddz_numer = match_oddz.group(1)
                        oddz_nazwa = match_oddz.group(2).strip()
                    else:
                        oddz_numer = ""
                        oddz_nazwa = oddz_tytul

                    oddzialy.append(Oddzial(numer=oddz_numer, tytul=oddz_nazwa, slug=oddz_slug))
                    paragrafy.append(f'<h3 id="{oddz_slug}" class="prawo-oddzial">{oddz_tytul}</h3>')

                # Artykuły wewnątrz oddziału
                for sub_unit in unit.find_all('div', class_=re.compile(r'unit_para|unit_arti'), recursive=True):
                    sub_classes = sub_unit.get('class', [])
                    if 'unit_arti' in sub_classes:
                        typ = "arti"
                    elif 'unit_para' in sub_classes:
                        typ = "para"
                    else:
                        continue
                    p = parsuj_paragraf(sub_unit, typ)
                    if p:
                        paragrafy.append(p)

            # Artykuł/paragraf bezpośredni
            elif 'unit_arti' in classes or 'unit_para' in classes:
                parent = unit.find_parent('div', class_='unit_schp')
                if parent:
                    continue
                if 'unit_arti' in classes:
                    typ = "arti"
                else:
                    typ = "para"
                p = parsuj_paragraf(unit, typ)
                if p:
                    paragrafy.append(p)

    return Dzial(
        numer=numer,
        tytul=tytul,
        slug=slug,
        rozdzialy=rozdzialy if rozdzialy else None,
        paragrafy=paragrafy if paragrafy else None,
        oddzialy=oddzialy if oddzialy else None,
        przypisy=przypisy
    )


def parsuj_akt(html: str, metadane: dict) -> AktPrawny:
    """Parsuje cały akt prawny."""
    soup = BeautifulSoup(html, 'html.parser')

    # GLOBALNE PRZYPISY - wyciągnij ze WSZYSTKICH sekcji dokumentu (w tym tytułu)
    przypisy_globalne = wyciagnij_przypisy(soup)
    if przypisy_globalne:
        print(f"  Przypisy globalne: {list(przypisy_globalne.keys())}")

    rozdzialy = []
    zalaczniki = []

    # Znajdź załącznik z treścią rozporządzenia (dla obwieszczeń o tekście jednolitym)
    # Zazwyczaj jest to part_2 (Załącznik - Rozporządzenie...)
    main_content = None

    for section in soup.find_all('section'):
        section_id = section.get('id', '')
        h2 = section.find('h2')
        tytul = wyczysc_tekst(h2.get_text()) if h2 else ""

        # Szukamy sekcji z rozdziałami
        if 'Załącznik' in tytul and 'Rozporządzenie' in tytul:
            main_content = section
            break
        elif section_id == 'part_2':
            main_content = section

    if main_content is None:
        main_content = soup

    # Wyciągnij pełny tytuł z HTML (w tym przypisy <sup>)
    tytul_pelny_html = None
    h2_tytul = main_content.find('h2', class_='part')
    if h2_tytul:
        # Konwertuj przypisy na format HTML z linkami
        for gloss in h2_tytul.find_all('a', class_='gloss-link'):
            sup = gloss.find('sup')
            if sup:
                numer = re.search(r'(\d+)', sup.get_text())
                if numer:
                    nr = numer.group(1)
                    # Zamień na prosty link do przypisu
                    new_sup = soup.new_tag('sup', attrs={'class': 'fn-ref'})
                    new_a = soup.new_tag('a', href=f'#fn-{nr}')
                    new_a.string = f'[{nr}]'
                    new_sup.append(new_a)
                    gloss.replace_with(new_sup)
        tytul_pelny_html = str(h2_tytul.decode_contents()).strip()
        # Wyczyść nadmiarowe spacje i nbsp
        tytul_pelny_html = re.sub(r'\s+', ' ', tytul_pelny_html)
        tytul_pelny_html = tytul_pelny_html.replace('&nbsp;', ' ').strip()

    # Sprawdź czy są działy (unit_bran) - wielopoziomowa struktura
    dzialy = []
    bran_divs = main_content.find_all('div', class_=re.compile(r'unit_bran'), recursive=False)
    # Jeśli nie znaleziono bezpośrednio, szukaj głębiej (np. w unit-inner)
    if not bran_divs:
        bran_divs = main_content.find_all('div', class_=re.compile(r'unit_bran'))

    if bran_divs:
        # Akt ma strukturę z działami
        bran_pattern = re.compile(r'bran_([IVXLCDM]+)', re.IGNORECASE)
        for bran in bran_divs:
            bran_id = bran.get('id', '')
            match_bran = bran_pattern.search(bran_id)
            numer_dzialu = match_bran.group(1) if match_bran else str(len(dzialy) + 1)
            dzial = parsuj_dzial(bran, numer_dzialu, przypisy_globalne)
            dzialy.append(dzial)

    # Parsuj rozdziały bezpośrednio (jeśli brak działów)
    # Obsługuje zarówno id="chpt_1" jak i id="bran_III-chpt_1"
    if not dzialy:
        chpt_pattern = re.compile(r'chpt_(\d+[a-z]*)$')
        for chpt in main_content.find_all('div', class_=re.compile(r'unit_chpt')):
            chpt_id = chpt.get('id', '')
            match = chpt_pattern.search(chpt_id)
            numer = match.group(1) if match else str(len(rozdzialy) + 1)
            rozdzial = parsuj_rozdzial(chpt, numer, chpt_id, przypisy_globalne)
            rozdzialy.append(rozdzial)

    # Jeśli brak działów i rozdziałów - szukaj bezpośrednich paragrafów/artykułów
    # Dla takich aktów tworzymy rozdziały = None, a paragrafy przechowujemy w specjalny sposób
    paragrafy_bezposrednie = []
    if not dzialy and not rozdzialy:
        for para in main_content.find_all('div', class_=re.compile(r'unit_para|unit_arti')):
            # Sprawdź czy nie jest wewnątrz załącznika
            parent_section = para.find_parent('section')
            if parent_section and parent_section.get('id', '').startswith('part_'):
                section_id = parent_section.get('id', '')
                # Pomiń załączniki (part_3 i wyżej)
                if re.match(r'part_[3-9]|part_\d{2,}', section_id):
                    continue

            typ = "arti" if 'unit_arti' in para.get('class', []) else "para"
            p = parsuj_paragraf(para, typ)
            if p:
                paragrafy_bezposrednie.append(p)

    # Parsuj załączniki (nr 1, 2, itd.)
    for part in soup.find_all('section', id=re.compile(r'^part_[3-9]|part_\d{2,}')):
        h2 = part.find('h2')
        if h2:
            # Wyciągnij tytuł z przypisami (jak dla jednostek)
            tytul_raw = wyczysc_tekst(h2.get_text())
            if 'Załącznik nr' in tytul_raw:
                # Wyciągnij przypisy z h2 i rozdziel na: numer vs tytuł
                przypisy_numeru_html = []
                przypisy_tytulu_html = []
                for gloss in h2.find_all('a', class_='gloss-link'):
                    sup = gloss.find('sup')
                    inner = gloss.find('span', class_='pro-gloss-inner')
                    if sup:
                        numer_raw = wyczysc_tekst(sup.get_text())
                        match = re.match(r'(\d+)\)?', numer_raw)
                        if match:
                            numer_przypisu = match.group(1)
                            przypis_html = f'<sup class="fn-ref"><a href="#fn-{numer_przypisu}">[{numer_przypisu}]</a></sup>'
                            # Sprawdź treść przypisu - czy dotyczy numeru czy tytułu
                            tresc_przypisu = wyczysc_tekst(inner.get_text()) if inner else ""
                            # Przypis dotyczy numeru gdy: Oznaczenie, numeracja, lub Dodany (cały załącznik)
                            if 'Oznaczenie' in tresc_przypisu or 'numerac' in tresc_przypisu.lower() or 'Dodany przez' in tresc_przypisu:
                                przypisy_numeru_html.append(przypis_html)
                            else:
                                przypisy_tytulu_html.append(przypis_html)

                # Wyciągnij czysty tytuł (bez tekstu przypisów)
                from bs4 import BeautifulSoup as BS
                h2_copy = BS(str(h2), 'html.parser')
                for gloss in h2_copy.find_all('a', class_='gloss-link'):
                    gloss.decompose()
                tytul = wyczysc_tekst(h2_copy.get_text())
                # Pobierz treść załącznika - parsuj strukturę z klasami CSS
                tresc_linie = []
                rozdzialy_wewnetrzne = []  # Lista rozdziałów wewnątrz załącznika
                tabele_wewnetrzne = []  # Lista tabel wewnątrz załącznika

                # Szukaj tabel w załączniku (unit_none z tytułem "Tabela")
                for unit_none in part.find_all('div', class_=re.compile(r'unit_none')):
                    h3_tab = unit_none.find('h3')
                    if h3_tab:
                        tytul_tab = wyczysc_tekst(h3_tab.get_text())
                        if 'Tabela' in tytul_tab:
                            # Wyciągnij numer tabeli z ID lub tytułu
                            tab_id = unit_none.get('id', '')
                            slug_tabeli = f"tabela-{tab_id}" if tab_id else f"tabela-{len(tabele_wewnetrzne)+1}"
                            tabele_wewnetrzne.append({
                                'slug': slug_tabeli,
                                'tytul': tytul_tab
                            })

                # Szukaj rozdziałów w załączniku
                for chpt in part.find_all('div', class_=re.compile(r'unit_chpt')):
                    # Tytuł rozdziału (bez tekstu przypisów)
                    h3 = chpt.find('h3')
                    if h3:
                        # Wyciągnij przypisy z h3
                        przypisy_rozdzialu_html = []
                        for gloss in h3.find_all('a', class_='gloss-link'):
                            sup = gloss.find('sup')
                            if sup:
                                numer_raw = wyczysc_tekst(sup.get_text())
                                match_num = re.match(r'(\d+)\)?', numer_raw)
                                if match_num:
                                    numer_przypisu = match_num.group(1)
                                    przypisy_rozdzialu_html.append(f'<sup class="fn-ref"><a href="#fn-{numer_przypisu}">[{numer_przypisu}]</a></sup>')

                        # Wyciągnij czysty tytuł (bez tekstu przypisów)
                        from bs4 import BeautifulSoup as BS
                        h3_copy = BS(str(h3), 'html.parser')
                        for gloss in h3_copy.find_all('a', class_='gloss-link'):
                            gloss.decompose()
                        tytul_rozdzialu = wyczysc_tekst(h3_copy.get_text())

                        # ID dla kotwicy
                        chpt_id = chpt.get('id', '')
                        slug_rozdzialu = f"rozdzial-{chpt_id}" if chpt_id else f"rozdzial-{len(rozdzialy_wewnetrzne)+1}"

                        # Zapisz do listy rozdziałów wewnętrznych (bez przypisów w TOC)
                        rozdzialy_wewnetrzne.append({
                            'slug': slug_rozdzialu,
                            'tytul': tytul_rozdzialu
                        })

                        # W treści dodaj tytuł z przypisami
                        przypis_html = ''.join(przypisy_rozdzialu_html)
                        tresc_linie.append(f'<h3 class="prawo-rozdzial-tytul" id="{slug_rozdzialu}">{tytul_rozdzialu}{przypis_html}</h3>')

                    # Paragrafy w rozdziale (w unit-inner)
                    inner = chpt.find('div', class_='unit-inner')
                    if inner:
                        for para in inner.find_all('div', class_=re.compile(r'unit_para|unit_arti'), recursive=False):
                            typ = "arti" if 'unit_arti' in para.get('class', []) else "para"
                            tresc_linie.append(parsuj_paragraf(para, typ))

                # Jeśli nie ma rozdziałów, szukaj paragrafów bezpośrednio
                if not tresc_linie:
                    for para in part.find_all('div', class_=re.compile(r'unit_para|unit_arti')):
                        typ = "arti" if 'unit_arti' in para.get('class', []) else "para"
                        tresc_linie.append(parsuj_paragraf(para, typ))

                tresc = '\n'.join(filter(None, tresc_linie))

                # Wyciągnij numer i podtytuł osobno
                # Format: "Załącznik nr 3 - Wymagania dla pomieszczeń..."
                match_tytul = re.match(r'(Załącznik\s+nr\s+\d+)\s*[-–—]\s*(.*)', tytul)
                if match_tytul:
                    numer_zal = match_tytul.group(1)
                    podtytul_zal = match_tytul.group(2).strip()
                else:
                    numer_zal = tytul
                    podtytul_zal = ""

                # Wyciągnij wszystkie przypisy z załącznika
                przypisy_zal = wyciagnij_przypisy(part)

                zalaczniki.append({
                    'tytul': tytul,
                    'numer': numer_zal,
                    'podtytul': podtytul_zal,
                    'przypisy_numeru_html': ''.join(przypisy_numeru_html),
                    'przypisy_tytulu_html': ''.join(przypisy_tytulu_html),
                    'przypisy': przypisy_zal,
                    'rozdzialy': rozdzialy_wewnetrzne,
                    'tabele': tabele_wewnetrzne,
                    'tresc': tresc,
                    'id': part.get('id', '')
                })

    # Wyciągnij przypisy dla aktów z bezpośrednimi paragrafami
    # Pobieramy z całego soup (nie tylko main_content), żeby złapać też przypisy z tytułu
    przypisy_bezposrednie = None
    if paragrafy_bezposrednie:
        przypisy_bezposrednie = wyciagnij_przypisy(soup)

    return AktPrawny(
        eli=metadane.get('ELI', ''),
        tytul=metadane.get('title', ''),
        typ=metadane.get('type', ''),
        data_ogloszenia=metadane.get('announcementDate', ''),
        status=metadane.get('status', ''),
        rozdzialy=rozdzialy,
        zalaczniki=zalaczniki,
        dzialy=dzialy if dzialy else None,
        paragrafy_bezposrednie=paragrafy_bezposrednie if paragrafy_bezposrednie else None,
        tytul_pelny_html=tytul_pelny_html,
        przypisy=przypisy_globalne if przypisy_globalne else None
    )


def zbuduj_mape_artykulow(akt) -> Dict[str, tuple]:
    """Buduje mapę numer_artykulu -> (slug_rozdzialu, pełne_id).

    Skanuje wszystkie rozdziały i wyciąga numery artykułów z paragrafów.
    Obsługuje formaty: Art. 1, Art. 1a, Art. 9-13, Art. 67d
    """
    mapa = {}

    # Wzorzec wyciągający ID artykułu z HTML paragrafu
    # Format: data-art="arti_67a" lub data-art="67a"
    wzorzec_art = re.compile(r'data-art="(arti_)?(\d+[a-z]*(?:[–-]\d+[a-z]*)?)"')

    for rozdzial in akt.rozdzialy:
        for paragraf in rozdzial.paragrafy:
            for match in wzorzec_art.finditer(paragraf):
                prefix = match.group(1) or ""  # "arti_" lub ""
                numer = match.group(2)  # "67a", "1", "9-13"
                # Zapisz: numer -> (slug, pełne_id)
                pelne_id = f"arti-{prefix}{numer}"
                if numer not in mapa:
                    mapa[numer] = (rozdzial.slug, pelne_id)

    return mapa


def linkuj_artykuly(tekst: str, mapa_artykulow: Dict[str, tuple], aktualny_slug: str) -> str:
    """Zamienia odwołania do artykułów na linki wewnętrzne.

    Obsługuje odwołania typu:
    - art. 67d, art. 67d ust. 1, art. 67d ust. 1 pkt 2 lit. a
    - Art. 1, Art. 1a, Art. 9–13 ust. 2
    Link prowadzi do artykułu (całe odwołanie jako tekst linku).
    """
    # Wzorzec: "art." + numer + opcjonalne ust./pkt/lit.
    # Łapie: art. 67d ust. 1 pkt 2 lit. a, Art. 15, art. 9-13 ust. 2
    wzorzec = re.compile(
        r'(art\.?\s*)(\d+[a-z]*(?:[–-]\d+[a-z]*)?)'
        r'((?:\s+ust\.?\s*\d+[a-z]?)?)'
        r'((?:\s+pkt\s*\d+[a-z]?)?)'
        r'((?:\s+lit\.?\s*[a-z])?)',
        re.IGNORECASE
    )

    def zamien(match):
        prefix = match.group(1)  # "art. " lub "Art. "
        numer = match.group(2)   # "67d", "1a", "9-13"
        ust = match.group(3) or ""  # " ust. 1" lub ""
        pkt = match.group(4) or ""  # " pkt 2" lub ""
        lit = match.group(5) or ""  # " lit. a" lub ""

        # Pełne odwołanie do wyświetlenia
        pelne_odwolanie = f"{numer}{ust}{pkt}{lit}"

        # Sprawdź czy mamy ten artykuł w mapie
        if numer in mapa_artykulow:
            slug, pelne_id = mapa_artykulow[numer]
            # Jeśli to ten sam rozdział - link do kotwicy
            if slug == aktualny_slug:
                return f'{prefix}<a href="#{pelne_id}" class="prawo-ref-art">{pelne_odwolanie}</a>'
            else:
                # Link do innego rozdziału
                return f'{prefix}<a href="../{slug}/#{pelne_id}" class="prawo-ref-art">{pelne_odwolanie}</a>'
        return match.group(0)  # Nie zmieniaj jeśli nie znaleziono

    return wzorzec.sub(zamien, tekst)


def zbuduj_mape_paragrafow(akt) -> Dict[str, tuple]:
    """Buduje mapę numer_paragrafu -> (slug_rozdzialu, pełne_id).

    Skanuje wszystkie rozdziały i wyciąga numery paragrafów.
    Obsługuje formaty: § 1, § 19, § 23a
    """
    mapa = {}

    # Wzorzec wyciągający ID paragrafu z HTML
    # Format: data-par="para_1" lub id="para-para_1"
    wzorzec_par = re.compile(r'data-par="para_(\d+[a-z]*)"')

    def skanuj_paragrafy(paragrafy_html: List[str], slug: str):
        for paragraf in paragrafy_html:
            for match in wzorzec_par.finditer(paragraf):
                numer = match.group(1)  # "1", "19", "23a"
                pelne_id = f"para-para_{numer}"
                if numer not in mapa:
                    mapa[numer] = (slug, pelne_id)

    # Skanuj rozdziały bezpośrednie
    if akt.rozdzialy:
        for rozdzial in akt.rozdzialy:
            skanuj_paragrafy(rozdzial.paragrafy, rozdzial.slug)

    # Skanuj działy z rozdziałami
    if akt.dzialy:
        for dzial in akt.dzialy:
            if dzial.rozdzialy:
                for rozdzial in dzial.rozdzialy:
                    skanuj_paragrafy(rozdzial.paragrafy, f"{dzial.slug}/{rozdzial.slug}")
            elif dzial.paragrafy:
                skanuj_paragrafy(dzial.paragrafy, dzial.slug)

    return mapa


def linkuj_paragrafy(tekst: str, mapa_paragrafow: Dict[str, tuple], aktualny_slug: str) -> str:
    """Zamienia odwołania do paragrafów na linki wewnętrzne.

    Obsługuje odwołania typu:
    - § 19, § 23, § 24 i § 25 ust. 1
    - § 27 ust. 1 i 2, § 28 ust. 1

    BEZPIECZNE LINKOWANIE (podejście C):
    - NIE linkuje gdy tekst zawiera odwołania do zewnętrznych aktów
    - Frazy wykluczające: "przepisach techniczno-budowlanych", "rozporządzenia Ministra",
      "należy rozumieć przez to określenia zawarte w §" itp.
    """
    # Frazy wskazujące na odwołanie do ZEWNĘTRZNEGO aktu - nie linkuj w takich paragrafach
    frazy_zewnetrzne = [
        'przepisach techniczno-budowlanych',
        'przepisów techniczno-budowlanych',
        'rozporządzenia Ministra',
        'rozporządzeniu Ministra',
        'należy rozumieć przez to określenia zawarte w §',
        'należy przez to rozumieć określenia zawarte w §',
        'należy rozumieć przez to określenie zawarte w §',
        'należy przez to rozumieć określenie zawarte w §',
        'w rozumieniu przepisów',
        'o których mowa w przepisach',
    ]

    # Sprawdź czy tekst zawiera frazy zewnętrzne - jeśli tak, nie linkuj wcale
    tekst_lower = tekst.lower()
    for fraza in frazy_zewnetrzne:
        if fraza.lower() in tekst_lower:
            return tekst  # Nie linkuj - to odwołanie do zewnętrznego aktu

    # Wzorzec: "§" + numer + opcjonalne ust./pkt/lit.
    # Negative lookbehind: nie matchuj jeśli poprzedza "ref-paragraf">"
    wzorzec = re.compile(
        r'(?<!ref-paragraf">)(§\s*)(\d+[a-z]*)'
        r'((?:\s+ust\.?\s*\d+[a-z]?)?)'
        r'((?:\s+pkt\s*\d+[a-z]?)?)'
        r'((?:\s+lit\.?\s*[a-z])?)',
        re.IGNORECASE
    )

    def zamien(match):
        prefix = match.group(1)  # "§ " lub "§"
        numer = match.group(2)   # "19", "23a"
        ust = match.group(3) or ""
        pkt = match.group(4) or ""
        lit = match.group(5) or ""

        # Pełne odwołanie do wyświetlenia
        pelne_odwolanie = f"{numer}{ust}{pkt}{lit}"

        # Sprawdź czy mamy ten paragraf w mapie
        if numer in mapa_paragrafow:
            slug, pelne_id = mapa_paragrafow[numer]
            # Jeśli to ten sam rozdział - link do kotwicy
            if slug == aktualny_slug:
                return f'{prefix}<a href="#{pelne_id}" class="prawo-ref-par">{pelne_odwolanie}</a>'
            else:
                # Link do innego rozdziału
                return f'{prefix}<a href="../{slug}/#{pelne_id}" class="prawo-ref-par">{pelne_odwolanie}</a>'
        return match.group(0)  # Nie zmieniaj jeśli nie znaleziono

    return wzorzec.sub(zamien, tekst)


def generuj_toc(wszystkie_elementy: List, aktualny_slug: str) -> str:
    """Generuje HTML spisu treści (działy/rozdziały + załączniki) z oddziałami/rozdziałami wewnętrznymi."""
    linie = ['<div class="toc-lista">']

    # Sprawdź głębokość aktualnego sluga (np. dzial-iii/rozdzial-1)
    aktualny_parts = aktualny_slug.split('/') if aktualny_slug else []
    aktualny_dzial_slug = aktualny_parts[0] if aktualny_parts else ""
    aktualny_rozdzial_slug = aktualny_parts[1] if len(aktualny_parts) > 1 else ""

    for el in wszystkie_elementy:
        # Obsługa działów (Dzial), rozdziałów (Rozdzial) i załączników (dict)
        if isinstance(el, Dzial):
            # Dział
            slug = el.slug
            tytul = f"{el.numer} – {el.tytul}"
            is_current_dzial = slug == aktualny_dzial_slug
            is_exact_current = slug == aktualny_slug

            if el.rozdzialy:
                # Dział z rozdziałami - rozwijany
                is_open = "open" if is_current_dzial else ""
                current_cls = "toc-current" if is_exact_current else ""
                linie.append(f'      <details class="toc-dzial {current_cls}" {is_open}>')

                # Oblicz względną ścieżkę
                if aktualny_rozdzial_slug:
                    # Jesteśmy w rozdziale - wróć o 2 poziomy
                    href = f"../../{slug}/" if not is_exact_current else "#"
                else:
                    href = f"../{slug}/" if not is_exact_current else "#"

                linie.append(f'        <summary><a href="{href}">{tytul}</a></summary>')
                linie.append('        <div class="toc-rozdzialy">')
                for r in el.rozdzialy:
                    r_is_current = aktualny_rozdzial_slug == r.slug and is_current_dzial
                    r_current_cls = "toc-current" if r_is_current else ""
                    if aktualny_rozdzial_slug:
                        r_href = f"../../{slug}/{r.slug}/" if not r_is_current else "#"
                    else:
                        r_href = f"../{slug}/{r.slug}/" if not r_is_current else "#"
                    linie.append(f'          <div class="toc-rozdzial toc-simple {r_current_cls}">')
                    linie.append(f'            <a href="{r_href}">{r.numer} – {r.tytul}</a>')
                    linie.append('          </div>')
                linie.append('        </div>')
                linie.append('      </details>')
            else:
                # Dział bez rozdziałów - prosty link lub z oddziałami
                is_current = slug == aktualny_slug
                # Względna ścieżka zależy od głębokości
                if aktualny_rozdzial_slug:
                    href = "#" if is_current else f"../../{slug}/"
                else:
                    href = "#" if is_current else f"../{slug}/"
                oddzialy = getattr(el, 'oddzialy', None)

                if is_current and oddzialy:
                    linie.append(f'      <details class="toc-dzial toc-current" open>')
                    linie.append(f'        <summary><a href="#">{tytul}</a></summary>')
                    linie.append('        <ul>')
                    for oddz in oddzialy:
                        oddz_tytul = f"Oddział {oddz.numer} – {oddz.tytul}" if oddz.numer else oddz.tytul
                        linie.append(f'          <li class="toc-rozdzial"><a href="#{oddz.slug}">{oddz_tytul}</a></li>')
                    linie.append('        </ul>')
                    linie.append('      </details>')
                else:
                    current = "toc-current" if is_current else ""
                    linie.append(f'      <div class="toc-rozdzial toc-simple {current}">')
                    linie.append(f'        <a href="{href}">{tytul}</a>')
                    linie.append('      </div>')

        elif hasattr(el, 'slug'):
            # Rozdział (obiekt Rozdzial) - bez działów
            slug = el.slug
            tytul = f"{el.numer} – {el.tytul}"
            oddzialy = getattr(el, 'oddzialy', None)
            is_current = slug == aktualny_slug
            href = "#" if is_current else f"../{slug}/"

            if is_current and oddzialy:
                linie.append(f'      <details class="toc-dzial toc-current" open>')
                linie.append(f'        <summary><a href="#">{tytul}</a></summary>')
                linie.append('        <ul>')
                for oddz in oddzialy:
                    oddz_tytul = f"Oddział {oddz.numer} – {oddz.tytul}" if oddz.numer else oddz.tytul
                    linie.append(f'          <li class="toc-rozdzial"><a href="#{oddz.slug}">{oddz_tytul}</a></li>')
                linie.append('        </ul>')
                linie.append('      </details>')
            else:
                current = "toc-current" if is_current else ""
                linie.append(f'      <div class="toc-rozdzial toc-simple {current}">')
                linie.append(f'        <a href="{href}">{tytul}</a>')
                linie.append('      </div>')
        else:
            # Załącznik (dict)
            slug = el.get('slug', '')
            numer = el.get('numer', '')
            podtytul = el.get('tytul', '')
            tytul = f"{numer}<br><small>{podtytul}</small>" if podtytul else numer
            rozdzialy_wewn = el.get('rozdzialy', [])
            tabele_wewn = el.get('tabele', [])
            is_current = slug == aktualny_slug
            # Względna ścieżka zależy od głębokości
            if aktualny_rozdzial_slug:
                href = "#" if is_current else f"../../{slug}/"
            else:
                href = "#" if is_current else f"../{slug}/"

            if is_current and (rozdzialy_wewn or tabele_wewn):
                linie.append(f'      <details class="toc-dzial toc-current" open>')
                linie.append(f'        <summary><a href="#">{tytul}</a></summary>')
                linie.append('        <ul>')
                for rozdz in rozdzialy_wewn:
                    linie.append(f'          <li class="toc-rozdzial"><a href="#{rozdz["slug"]}">{rozdz["tytul"]}</a></li>')
                for tab in tabele_wewn:
                    linie.append(f'          <li class="toc-rozdzial toc-tabela"><a href="#{tab["slug"]}">{tab["tytul"]}</a></li>')
                linie.append('        </ul>')
                linie.append('      </details>')
            else:
                current = "toc-current" if is_current else ""
                linie.append(f'      <div class="toc-rozdzial toc-simple {current}">')
                linie.append(f'        <a href="{href}">{tytul}</a>')
                linie.append('      </div>')

    linie.append('    </div>')
    return '\n'.join(linie)


def generuj_sekcje_przypisow(przypisy: Dict[str, str]) -> str:
    """Generuje HTML sekcji przypisów."""
    if not przypisy:
        return ''

    # Sortuj przypisy po numerze
    posortowane = sorted(przypisy.items(), key=lambda x: int(x[0]))

    linie = [
        '',
        '    <hr class="prawo-przypisy-hr">',
        '    <div class="prawo-przypisy">',
        '      <p class="prawo-przypisy-tytul">Przypisy</p>',
    ]

    for numer, tresc in posortowane:
        linie.append(f'      <p class="prawo-przypis" id="fn-{numer}"><sup>[{numer}]</sup> {tresc}</p>')

    linie.append('    </div>')
    return '\n'.join(linie)


def generuj_nawigacje(wszystkie_elementy: List, idx: int) -> str:
    """Generuje nawigację prev/next w formacie prawo-nav-buttons."""
    nav = ['<div class="prawo-nav-buttons">']

    if idx > 0:
        prev = wszystkie_elementy[idx - 1]
        if hasattr(prev, 'numer'):
            prev_title = f"{prev.numer}. {prev.tytul}"
            prev_slug = prev.slug
        else:
            prev_title = prev.get('tytul', 'Poprzedni')
            prev_slug = prev.get('slug', '')
        nav.append(f'  <a href="../{prev_slug}/" class="prawo-nav-btn prawo-nav-prev">')
        nav.append('    <span class="nav-arrow">←</span>')
        nav.append('    <span class="nav-label">Poprzedni</span>')
        nav.append(f'    <span class="nav-title">{prev_title}</span>')
        nav.append('  </a>')
    else:
        nav.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')

    if idx < len(wszystkie_elementy) - 1:
        next_el = wszystkie_elementy[idx + 1]
        if hasattr(next_el, 'numer'):
            next_title = f"{next_el.numer}. {next_el.tytul}"
            next_slug = next_el.slug
        else:
            next_title = next_el.get('tytul', 'Następny')
            next_slug = next_el.get('slug', '')
        nav.append(f'  <a href="../{next_slug}/" class="prawo-nav-btn prawo-nav-next">')
        nav.append('    <span class="nav-label">Następny</span>')
        nav.append(f'    <span class="nav-title">{next_title}</span>')
        nav.append('    <span class="nav-arrow">→</span>')
        nav.append('  </a>')
    else:
        nav.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')

    nav.append('</div>')
    return '\n'.join(nav)


def generuj_markdown_rozdzialu(akt: AktPrawny, rozdzial: Rozdzial, idx: int, wszystkie_elementy: List) -> str:
    """Generuje plik markdown dla rozdziału."""
    tytul_pelny = f"{rozdzial.numer} – {rozdzial.tytul}" if rozdzial.tytul else rozdzial.numer

    linie = [
        '---',
        'hide:',
        '  - navigation',
        'search:',
        '  boost: 2',
        f'title: "{tytul_pelny}"',
        '---',
        '',
        '<a href="../" class="prawo-powrot">← Powrót do spisu</a>',
        '',
        f'# {rozdzial.numer}',
    ]

    if rozdzial.tytul:
        linie.append(f'## {rozdzial.tytul}')

    linie.extend([
        '',
        '<div class="prawo-dokument">',
        '  <div class="prawo-toc" id="prawo-toc">',
        '    <h4>Spis treści</h4>',
        generuj_toc(wszystkie_elementy, rozdzial.slug),
        '  </div>',
        '',
        '  <article class="prawo-tresc">',
    ])

    # Treść rozdziału
    for p in rozdzial.paragrafy:
        linie.append(f'    {p}')

    # Sekcja przypisów (jeśli są)
    if rozdzial.przypisy:
        linie.append(generuj_sekcje_przypisow(rozdzial.przypisy))

    linie.extend([
        '  </article>',
        '</div>',
        '',
        generuj_nawigacje(wszystkie_elementy, idx),
    ])

    return '\n'.join(linie)


def generuj_markdown_dzialu(akt: AktPrawny, dzial: Dzial, idx: int, wszystkie_elementy: List) -> str:
    """Generuje plik markdown dla działu (z rozdziałami lub bezpośrednimi paragrafami)."""
    tytul_pelny = f"{dzial.numer} – {dzial.tytul}" if dzial.tytul else dzial.numer

    linie = [
        '---',
        'hide:',
        '  - navigation',
        'search:',
        '  boost: 2',
        f'title: "{tytul_pelny}"',
        '---',
        '',
        '<a href="../" class="prawo-powrot">← Powrót do spisu</a>',
        '',
        f'# {dzial.numer}',
    ]

    if dzial.tytul:
        linie.append(f'## {dzial.tytul}')

    linie.extend([
        '',
        '<div class="prawo-dokument">',
        '  <div class="prawo-toc" id="prawo-toc">',
        '    <h4>Spis treści</h4>',
        generuj_toc(wszystkie_elementy, dzial.slug),
        '  </div>',
        '',
        '  <article class="prawo-tresc">',
    ])

    # Treść działu - rozdziały lub paragrafy
    if dzial.rozdzialy:
        # Dział z rozdziałami - wyświetl listę rozdziałów
        linie.append('    <div class="prawo-rozdzialy-lista">')
        for r in dzial.rozdzialy:
            tytul_link = f"{r.numer} – {r.tytul}" if r.tytul else r.numer
            linie.append(f'      <div class="prawo-rozdzial-link">')
            linie.append(f'        <a href="{r.slug}/">{tytul_link}</a>')
            linie.append(f'      </div>')
        linie.append('    </div>')
    elif dzial.paragrafy:
        # Dział z bezpośrednimi paragrafami
        for p in dzial.paragrafy:
            linie.append(f'    {p}')

    # Sekcja przypisów (jeśli są)
    if dzial.przypisy:
        linie.append(generuj_sekcje_przypisow(dzial.przypisy))

    linie.extend([
        '  </article>',
        '</div>',
        '',
        generuj_nawigacje(wszystkie_elementy, idx),
    ])

    return '\n'.join(linie)


def generuj_markdown_rozdzialu_w_dziale(akt: AktPrawny, dzial: Dzial, rozdzial: Rozdzial, idx: int, wszystkie_elementy: List) -> str:
    """Generuje plik markdown dla rozdziału wewnątrz działu."""
    tytul_pelny = f"{rozdzial.numer} – {rozdzial.tytul}" if rozdzial.tytul else rozdzial.numer

    linie = [
        '---',
        'hide:',
        '  - navigation',
        'search:',
        '  boost: 2',
        f'title: "{tytul_pelny}"',
        '---',
        '',
        '<a href="../../" class="prawo-powrot">← Powrót do spisu</a>',
        '',
        f'# {rozdzial.numer}',
    ]

    if rozdzial.tytul:
        linie.append(f'## {rozdzial.tytul}')

    linie.extend([
        '',
        '<div class="prawo-dokument">',
        '  <div class="prawo-toc" id="prawo-toc">',
        '    <h4>Spis treści</h4>',
        generuj_toc(wszystkie_elementy, f"{dzial.slug}/{rozdzial.slug}"),
        '  </div>',
        '',
        '  <article class="prawo-tresc">',
    ])

    # Treść rozdziału
    for p in rozdzial.paragrafy:
        linie.append(f'    {p}')

    # Sekcja przypisów (jeśli są)
    if rozdzial.przypisy:
        linie.append(generuj_sekcje_przypisow(rozdzial.przypisy))

    linie.extend([
        '  </article>',
        '</div>',
        '',
        # Nawigacja wewnątrz działu - prev/next to inne rozdziały w tym dziale
        generuj_nawigacje_rozdzialu_w_dziale(dzial, idx),
    ])

    return '\n'.join(linie)


def generuj_nawigacje_rozdzialu_w_dziale(dzial: Dzial, idx: int) -> str:
    """Generuje nawigację prev/next dla rozdziału wewnątrz działu."""
    linie = ['<div class="prawo-nav-buttons">']

    # Poprzedni
    if idx > 0:
        prev_r = dzial.rozdzialy[idx - 1]
        linie.append(f'  <a href="../{prev_r.slug}/" class="prawo-nav-prev">← {prev_r.numer}</a>')
    else:
        # Pierwszy rozdział - wróć do działu
        linie.append(f'  <a href="../" class="prawo-nav-prev">← {dzial.numer}</a>')

    # Następny
    if idx < len(dzial.rozdzialy) - 1:
        next_r = dzial.rozdzialy[idx + 1]
        linie.append(f'  <a href="../{next_r.slug}/" class="prawo-nav-next">{next_r.numer} →</a>')
    else:
        # Ostatni rozdział - wróć do głównego spisu
        linie.append(f'  <a href="../../" class="prawo-nav-next">Spis treści →</a>')

    linie.append('</div>')
    return '\n'.join(linie)


def generuj_index(akt: AktPrawny, nazwa_katalogu: str) -> str:
    """Generuje plik index.md dla aktu (format HTML zgodny z CSS)."""
    # Wyodrębnij krótki tytuł
    match = re.search(r'w sprawie (.+?)(?:\d\)|$)', akt.tytul)
    krotki_tytul = match.group(1).strip() if match else akt.tytul[:60]

    # Formatuj Dz.U.
    eli_parts = akt.eli.split('/')
    if len(eli_parts) == 3:
        dziennik = f"Dz.U. {eli_parts[1]} poz. {eli_parts[2]}"
    else:
        dziennik = akt.eli

    # Liczba działów/rozdziałów/paragrafów
    if akt.dzialy:
        liczba_jednostek = len(akt.dzialy)
        jednostka_tekst = "Działów"
    elif akt.rozdzialy:
        liczba_jednostek = len(akt.rozdzialy)
        jednostka_tekst = "Rozdziałów"
    elif akt.paragrafy_bezposrednie:
        liczba_jednostek = len(akt.paragrafy_bezposrednie)
        jednostka_tekst = "Paragrafów"
    else:
        liczba_jednostek = 1
        jednostka_tekst = "Rozdziałów"

    linie = [
        '---',
        'hide:',
        '  - navigation',
        'search:',
        '  boost: 2',
        f'title: "{krotki_tytul}"',
        '---',
        '',
        '<a href="../" class="prawo-powrot">← Powrót</a>',
        '',
        '<div class="prawo-dokument">',
        '  <div class="prawo-toc" id="prawo-toc">',
        '    <h4>Spis treści</h4>',
        '    <div class="toc-lista">',
    ]

    # Działy (jeśli są) - rozwijane z rozdziałami
    if akt.dzialy:
        for d in akt.dzialy:
            if d.rozdzialy:
                # Dział z rozdziałami - rozwijany
                linie.append(f'      <details class="toc-dzial">')
                linie.append(f'        <summary><a href="{d.slug}/">{d.numer} – {d.tytul}</a></summary>')
                linie.append(f'        <div class="toc-rozdzialy">')
                for r in d.rozdzialy:
                    linie.append(f'          <div class="toc-rozdzial toc-simple">')
                    linie.append(f'            <a href="{d.slug}/{r.slug}/">{r.numer} – {r.tytul}</a>')
                    linie.append(f'          </div>')
                linie.append(f'        </div>')
                linie.append(f'      </details>')
            else:
                # Dział bez rozdziałów - prosty link
                linie.append(f'      <div class="toc-rozdzial toc-simple">')
                linie.append(f'        <a href="{d.slug}/">{d.numer} – {d.tytul}</a>')
                linie.append(f'      </div>')
    elif akt.rozdzialy:
        # Rozdziały jako divy (bez działów)
        for r in akt.rozdzialy:
            tytul_link = f"{r.numer} – {r.tytul}" if r.tytul else r.numer
            linie.append(f'      <div class="toc-rozdzial toc-simple">')
            linie.append(f'        <a href="{r.slug}/">{tytul_link}</a>')
            linie.append(f'      </div>')
    elif akt.paragrafy_bezposrednie:
        # Paragrafy bezpośrednio (akt bez rozdziałów ani działów)
        for p in akt.paragrafy_bezposrednie:
            # Wyciągnij numer paragrafu z HTML
            match = re.search(r'§\s*(\d+)', p)
            if match:
                nr = match.group(1)
                linie.append(f'      <div class="toc-rozdzial toc-simple">')
                linie.append(f'        <a href="#para-para_{nr}">§ {nr}</a>')
                linie.append(f'      </div>')

    # Załączniki
    if akt.zalaczniki:
        for i, z in enumerate(akt.zalaczniki, 1):
            linie.append(f'      <div class="toc-rozdzial toc-simple">')
            linie.append(f'        <a href="zalacznik-{i}/">Załącznik nr {i}</a>')
            linie.append(f'      </div>')

    linie.extend([
        '    </div>',
        '  </div>',
        '',
        '  <article class="prawo-tresc">',
    ])

    # Tytuł z HTML (w tym przypisy) lub fallback na krótki tytuł
    if akt.tytul_pelny_html:
        linie.append(f'    <h1 class="prawo-dzial-header">{akt.tytul_pelny_html}</h1>')
    else:
        linie.append(f'    <h1 class="prawo-dzial-header">{krotki_tytul.capitalize()}</h1>')

    linie.extend([
        f'    <p class="prawo-meta">',
        f'    {akt.typ} z dnia {akt.data_ogloszenia}<br>',
        f'    <strong>{dziennik}</strong><br>',
        f'    <em>{liczba_jednostek} {jednostka_tekst}</em>',
        f'    </p>',
    ])

    # Treść paragrafów bezpośrednich (jeśli są)
    if akt.paragrafy_bezposrednie:
        linie.append('')
        for p in akt.paragrafy_bezposrednie:
            linie.append(f'    {p}')
        # Przypisy dla aktów z bezpośrednimi paragrafami
        if hasattr(akt, 'przypisy') and akt.przypisy:
            linie.append('')
            linie.append('    <hr class="prawo-przypisy-hr">')
            linie.append('    <div class="prawo-przypisy">')
            linie.append('      <p class="prawo-przypisy-tytul">Przypisy</p>')
            for numer in sorted(akt.przypisy.keys(), key=lambda x: int(x) if x.isdigit() else 0):
                linie.append(f'      <p class="prawo-przypis" id="fn-{numer}"><sup>[{numer}]</sup> {akt.przypisy[numer]}</p>')
            linie.append('    </div>')

    # Generuj link ISAP z ELI (DU/2022/1679 -> WDU20220001679)
    if len(eli_parts) == 3:
        rok = eli_parts[1]
        poz = eli_parts[2].zfill(7)  # Dopełnij zerami do 7 cyfr
        isap_id = f"WDU{rok}{poz}"
        isap_url = f"https://isap.sejm.gov.pl/isap.nsf/DocDetails.xsp?id={isap_id}"
    else:
        isap_url = None

    eli_html = f"https://api.sejm.gov.pl/eli/acts/{akt.eli}/text.html"
    eli_pdf = f"https://api.sejm.gov.pl/eli/acts/{akt.eli}/text.pdf"
    today = date.today().strftime('%d.%m.%Y')

    linie.append('')
    linie.append('    <div class="prawo-zrodlo">')
    linie.append('      <h4>Informacja o źródle i aktualności przepisów</h4>')
    linie.append('      <p>Treść aktu prawnego udostępniono w celach informacyjnych i edukacyjnych.</p>')

    # Źródło z linkami
    zrodlo_links = ["Dziennik Ustaw Rzeczypospolitej Polskiej"]
    if isap_url:
        zrodlo_links.append(f'<a href="{isap_url}" target="_blank" rel="noopener">ISAP</a>')
    zrodlo_links.append(f'<a href="{eli_html}" target="_blank" rel="noopener">ELI</a>')
    linie.append(f'      <p><strong>Źródło:</strong> {" / ".join(zrodlo_links)}</p>')

    # Link do publikacji urzędowej
    linie.append(f'      <p><strong>Link do publikacji urzędowej:</strong> <a href="{eli_pdf}" target="_blank" rel="noopener">{eli_pdf}</a></p>')

    # Stan prawny
    linie.append(f'      <p><strong>Stan prawny / wersja dokumentu:</strong> {dziennik} – {akt.status}</p>')

    # Data weryfikacji
    linie.append(f'      <p><strong>Data ostatniej weryfikacji:</strong> {today}</p>')

    # Rozszerzone metadane - historia aktu (jeśli dostępne)
    if akt.meta_rozszerzone:
        meta = akt.meta_rozszerzone

        # Akt pierwotny
        if meta.akt_pierwotny:
            ap = meta.akt_pierwotny
            ap_eli = ap.get('eli', '')
            ap_parts = ap_eli.split('/')
            if len(ap_parts) == 3:
                ap_dziennik = f"Dz.U. {ap_parts[1]} poz. {ap_parts[2]}"
            else:
                ap_dziennik = ap_eli
            linie.append(f'      <p><strong>Akt pierwotny:</strong> {ap_dziennik} – {ap.get("typ", "")} z dnia {ap.get("data", "")}</p>')

        # Teksty jednolite
        if meta.teksty_jednolite:
            tj_lista = []
            for tj in meta.teksty_jednolite[:5]:  # Ostatnie 5
                tj_eli = tj.get('id', '')
                tj_parts = tj_eli.split('/')
                if len(tj_parts) == 3:
                    tj_lista.append(f"Dz.U. {tj_parts[1]} poz. {tj_parts[2]}")
            if tj_lista:
                linie.append(f'      <p><strong>Teksty jednolite:</strong> {", ".join(tj_lista)}</p>')

        # Nowelizacje (liczba)
        if meta.nowelizacje:
            linie.append(f'      <p><strong>Liczba nowelizacji:</strong> {len(meta.nowelizacje)}</p>')

        # Nowelizacje po tekście jednolitym
        if meta.nowelizacje_po_tj:
            nowel_lista = []
            for n in meta.nowelizacje_po_tj:
                n_eli = n.get('id', '')
                n_parts = n_eli.split('/')
                if len(n_parts) == 3:
                    nowel_lista.append(f"Dz.U. {n_parts[1]} poz. {n_parts[2]}")
            if nowel_lista:
                linie.append(f'      <p><strong>Zmiany po tekście jednolitym:</strong> {", ".join(nowel_lista)}</p>')
                linie.append('      <p class="prawo-disclaimer-note" style="color: var(--md-accent-fg-color);"><strong>Uwaga:</strong> Ten tekst jednolity nie uwzględnia powyższych zmian. Sprawdź aktualne brzmienie przepisów.</p>')

        # Źródło (PDF vs HTML)
        if meta.zrodlo_pdf:
            linie.append(f'      <p><strong>Źródło treści:</strong> Konwersja z dokumentu PDF</p>')

    # Disclaimery
    linie.append('      <p class="prawo-disclaimer-note">Publikowany tekst oraz materiały informacyjne nie zastępują oficjalnego tekstu aktu prawnego ogłoszonego w Dzienniku Ustaw. W przypadku stosowania przepisów należy zweryfikować ich aktualne brzmienie, obowiązywanie oraz przepisy przejściowe w oficjalnym publikatorze.</p>')
    linie.append('      <p class="prawo-disclaimer-note">Komentarz architektoniczny stanowi opracowanie informacyjne i nie jest indywidualną opinią prawną ani ekspertyzą dotyczącą konkretnej inwestycji.</p>')

    linie.append('    </div>')

    # Przypisy globalne (z całego dokumentu, w tym tytułu) - wyświetl na index
    # Dla aktów z rozdziałami pokazujemy tylko przypis z tytułu (numer 1)
    # Dla aktów bezpośrednich - wszystkie (już obsłużone wyżej)
    if akt.przypisy and not akt.paragrafy_bezposrednie:
        # Sprawdź czy tytuł zawiera odniesienie do przypisu
        if akt.tytul_pelny_html and 'fn-' in akt.tytul_pelny_html:
            linie.append('')
            linie.append('    <hr class="prawo-przypisy-hr">')
            linie.append('    <div class="prawo-przypisy">')
            linie.append('      <p class="prawo-przypisy-tytul">Przypisy</p>')
            for numer in sorted(akt.przypisy.keys(), key=lambda x: int(x) if x.isdigit() else 0):
                # Pokaż tylko przypisy do których jest odwołanie w tytule
                if f'fn-{numer}' in akt.tytul_pelny_html:
                    linie.append(f'      <p class="prawo-przypis" id="fn-{numer}"><sup>[{numer}]</sup> {akt.przypisy[numer]}</p>')
            linie.append('    </div>')

    linie.append('  </article>')
    linie.append('</div>')

    return '\n'.join(linie)


def zapisz_akt(akt: AktPrawny, katalog_wyjsciowy: Path):
    """Zapisuje akt do struktury katalogów."""
    katalog_wyjsciowy.mkdir(parents=True, exist_ok=True)

    # Zbuduj mapy dla linkowania wewnętrznego
    mapa_artykulow = zbuduj_mape_artykulow(akt)
    mapa_paragrafow = zbuduj_mape_paragrafow(akt)
    if mapa_artykulow:
        print(f"  Mapa artykułów: {len(mapa_artykulow)} artykułów")
    if mapa_paragrafow:
        print(f"  Mapa paragrafów: {len(mapa_paragrafow)} paragrafów")

    def linkuj_wszystko(tekst: str, slug: str) -> str:
        """Linkuje artykuły i paragrafy w tekście."""
        tekst = linkuj_artykuly(tekst, mapa_artykulow, slug)
        tekst = linkuj_paragrafy(tekst, mapa_paragrafow, slug)
        return tekst

    # Przetwórz paragrafy przez linkowanie wewnętrzne
    if akt.dzialy:
        for dzial in akt.dzialy:
            if dzial.paragrafy:
                dzial.paragrafy = [
                    linkuj_wszystko(p, dzial.slug)
                    for p in dzial.paragrafy
                ]
            if dzial.rozdzialy:
                for rozdzial in dzial.rozdzialy:
                    rozdzial.paragrafy = [
                        linkuj_wszystko(p, f"{dzial.slug}/{rozdzial.slug}")
                        for p in rozdzial.paragrafy
                    ]
    elif akt.rozdzialy:
        for rozdzial in akt.rozdzialy:
            rozdzial.paragrafy = [
                linkuj_wszystko(p, rozdzial.slug)
                for p in rozdzial.paragrafy
            ]

    # Przetwórz paragrafy bezpośrednie przez linkowanie (bez zmiany ścieżek, bo wszystko na jednej stronie)
    if akt.paragrafy_bezposrednie:
        akt.paragrafy_bezposrednie = [
            linkuj_wszystko(p, "")  # Pusty slug = ta sama strona
            for p in akt.paragrafy_bezposrednie
        ]

    # Utwórz wspólną listę elementów dla nawigacji
    wszystkie_elementy = []
    if akt.dzialy:
        wszystkie_elementy = list(akt.dzialy)
    else:
        wszystkie_elementy = list(akt.rozdzialy)

    for i, z in enumerate(akt.zalaczniki, 1):
        wszystkie_elementy.append({
            'slug': f'zalacznik-{i}',
            'tytul': z.get('podtytul', ''),
            'numer': z.get('numer', f'Załącznik nr {i}'),
            'rozdzialy': z.get('rozdzialy', []),
            'tabele': z.get('tabele', [])
        })

    # Index
    index_path = katalog_wyjsciowy / 'index.md'
    index_path.write_text(generuj_index(akt, katalog_wyjsciowy.name), encoding='utf-8')
    print(f"[OK] Zapisano: {index_path}")

    # Działy (jeśli są)
    if akt.dzialy:
        for i, dzial in enumerate(akt.dzialy):
            dzial_dir = katalog_wyjsciowy / dzial.slug
            dzial_dir.mkdir(exist_ok=True)

            # Index działu
            md_path = dzial_dir / 'index.md'
            md_path.write_text(generuj_markdown_dzialu(akt, dzial, i, wszystkie_elementy), encoding='utf-8')
            print(f"[OK] Zapisano: {md_path}")

            # Rozdziały wewnątrz działu
            if dzial.rozdzialy:
                for j, rozdzial in enumerate(dzial.rozdzialy):
                    rozdzial_dir = dzial_dir / rozdzial.slug
                    rozdzial_dir.mkdir(exist_ok=True)

                    # Generuj markdown rozdziału z uwzględnieniem ścieżki względnej
                    rozdzial_md_path = rozdzial_dir / 'index.md'
                    # Użyj generuj_markdown_rozdzialu z odpowiednią ścieżką powrotu
                    rozdzial_content = generuj_markdown_rozdzialu_w_dziale(akt, dzial, rozdzial, j, wszystkie_elementy)
                    rozdzial_md_path.write_text(rozdzial_content, encoding='utf-8')
                    print(f"[OK] Zapisano: {rozdzial_md_path}")
    else:
        # Rozdziały (bez działów)
        for i, rozdzial in enumerate(akt.rozdzialy):
            rozdzial_dir = katalog_wyjsciowy / rozdzial.slug
            rozdzial_dir.mkdir(exist_ok=True)

            md_path = rozdzial_dir / 'index.md'
            md_path.write_text(generuj_markdown_rozdzialu(akt, rozdzial, i, wszystkie_elementy), encoding='utf-8')
            print(f"[OK] Zapisano: {md_path}")

    # Załączniki
    for i, z in enumerate(akt.zalaczniki, 1):
        zal_dir = katalog_wyjsciowy / f'zalacznik-{i}'
        zal_dir.mkdir(exist_ok=True)

        zal_slug = f'zalacznik-{i}'
        # Indeks w pełnej liście - zależy od struktury
        if akt.dzialy:
            zal_idx = len(akt.dzialy) + i - 1
        else:
            zal_idx = len(akt.rozdzialy) + i - 1

        # Numer z przypisem + podtytuł z przypisem
        przypisy_numeru = z.get("przypisy_numeru_html", "")
        podtytul = z.get("podtytul", "")
        przypisy_tytulu = z.get("przypisy_tytulu_html", "")

        # Sekcja przypisów
        przypisy_zal = z.get("przypisy", {})
        sekcja_przypisow = ""
        if przypisy_zal:
            sekcja_przypisow = '\n<div class="prawo-przypisy">\n'
            for numer in sorted(przypisy_zal.keys(), key=lambda x: int(x)):
                sekcja_przypisow += f'  <p class="prawo-przypis" id="fn-{numer}"><sup>[{numer}]</sup> {przypisy_zal[numer]}</p>\n'
            sekcja_przypisow += '</div>'

        zal_content = [
            '---',
            'hide:',
            '  - navigation',
            'search:',
            '  boost: 2',
            f'title: "Załącznik nr {i}"',
            '---',
            '',
            '<a href="../" class="prawo-powrot">← Powrót do spisu</a>',
            '',
            f'# Załącznik nr {i}{przypisy_numeru}',
            f'## {podtytul}{przypisy_tytulu}' if podtytul else '',
            '',
            '<div class="prawo-dokument">',
            '  <div class="prawo-toc" id="prawo-toc">',
            '    <h4>Spis treści</h4>',
            generuj_toc(wszystkie_elementy, zal_slug),
            '  </div>',
            '',
            '  <article class="prawo-tresc">',
            z["tresc"] if z.get("tresc") and z["tresc"].strip() else f'    <p class="prawo-tekst"><em>Ze względu na złożoność formatowania (tabele, schematy) treść załącznika dostępna jest w oficjalnym dokumencie PDF.</em></p>\n    <p class="prawo-tekst"><strong><a href="https://api.sejm.gov.pl/eli/acts/{akt.eli}/text.pdf" target="_blank" rel="noopener">Pobierz pełny tekst aktu (PDF) →</a></strong></p>',
            sekcja_przypisow,
            '  </article>',
            '</div>',
            '',
            generuj_nawigacje(wszystkie_elementy, zal_idx),
        ]

        zal_path = zal_dir / 'index.md'
        zal_path.write_text('\n'.join(zal_content), encoding='utf-8')
        print(f"[OK] Zapisano: {zal_path}")


def generuj_kafelki_index(base_dir: Path):
    """
    Generuje kafelki dla docs/prawo/index.md na podstawie istniejących aktów.
    Skanuje katalogi, pobiera metadane z API i generuje HTML kafelków.
    """
    # Konfiguracja aktów - ELI dla każdego katalogu
    # Można rozszerzyć o plik config.yaml w przyszłości
    AKTY_CONFIG = {
        'prawo-budowlane': 'DU/2026/524',
        'warunki-techniczne': 'DU/2019/1065',
        'projekt-budowlany': 'DU/2022/1679',
        'prawo_autorskie': 'DU/2025/24',
        'o_planowaniu_zagospodarowaniu_przestrzennym': 'DU/2024/1130',
        'bezpieczenstwo_higiena_pracy': 'DU/2003/1650',
        'ustalania-geotechnicznych-warunkow': 'DU/2012/463',
        'ochrona_przeciwpożarowa_budynków': 'DU/2023/822',
    }

    kafelki = []

    for katalog, eli in AKTY_CONFIG.items():
        katalog_path = base_dir / katalog
        if not katalog_path.exists():
            print(f"[SKIP] Brak katalogu: {katalog}")
            continue

        print(f"[INFO] Pobieram metadane: {eli}")
        try:
            meta = pobierz_metadane(eli)
        except Exception as e:
            print(f"[ERROR] Nie można pobrać {eli}: {e}")
            continue

        tytul_pelny = meta.get('title', '')
        typ = meta.get('type', '')
        data = meta.get('announcementDate', '')
        eli_str = meta.get('ELI', eli)

        # Ekstrakcja krótkiego tytułu
        tytul_krotki = ekstrakcja_krotki_tytul(tytul_pelny, typ)

        # Formatuj Dz.U.
        eli_parts = eli_str.split('/')
        if len(eli_parts) == 3:
            dziennik = f"Dz.U. {eli_parts[1]} poz. {eli_parts[2]}"
        else:
            dziennik = eli_str

        # Policz jednostki strukturalne
        zakres = policz_jednostki(katalog_path)

        # Określ typ wyświetlany
        typ_display = typ
        if 'Obwieszczenie' in typ:
            # Sprawdź czy to tekst jednolity ustawy czy rozporządzenia
            if 'ustawy' in tytul_pelny.lower():
                typ_display = 'Ustawa'
            elif 'rozporządzenia' in tytul_pelny.lower():
                typ_display = 'Rozporządzenie'

        kafelek = f'''<a href="{katalog}/" class="prawo-kafelek">
  <div class="kafelek-typ">{typ_display}</div>
  <h3>{tytul_krotki}</h3>
  <div class="kafelek-meta">
    <span class="kafelek-dziennik">{dziennik}</span>
    <span class="kafelek-data">t.j. {data}</span>
  </div>
  <div class="kafelek-zakres">{zakres}</div>
</a>'''
        kafelki.append(kafelek)
        print(f"[OK] {katalog}: {tytul_krotki}")

    return '\n\n'.join(kafelki)


def policz_jednostki(katalog: Path) -> str:
    """Liczy jednostki strukturalne w katalogu aktu."""
    rozdzialy = 0
    dzialy = 0
    artykuly = 0
    paragrafy = 0
    zalaczniki = 0

    for item in katalog.iterdir():
        if item.is_dir():
            nazwa = item.name
            if nazwa.startswith('rozdzial-'):
                rozdzialy += 1
            elif nazwa.startswith('dzial-'):
                dzialy += 1
            elif nazwa.startswith('zalacznik-'):
                zalaczniki += 1

    # Policz artykuły/paragrafy z plików
    for md_file in katalog.rglob('*.md'):
        try:
            content = md_file.read_text(encoding='utf-8')
            artykuly += len(re.findall(r'class="prawo-artykul"', content))
            paragrafy += len(re.findall(r'class="prawo-paragraf"', content))
        except:
            pass

    # Zbuduj opis
    parts = []
    if artykuly > 0:
        parts.append(f"Art. 1–{artykuly}")
    if paragrafy > 0:
        parts.append(f"§ 1–{paragrafy}")
    if dzialy > 0:
        parts.append(f"{dzialy} Działów")
    if rozdzialy > 0:
        parts.append(f"{rozdzialy} Rozdziałów")
    if zalaczniki > 0:
        parts.append(f"{zalaczniki} Załącznik{'ów' if zalaczniki > 1 else ''}")

    return ' · '.join(parts) if parts else "—"


def aktualizuj_index_prawo(base_dir: Path):
    """Aktualizuje plik docs/prawo/index.md z nowymi kafelkami."""
    index_path = base_dir / 'index.md'

    if not index_path.exists():
        print(f"[ERROR] Brak pliku: {index_path}")
        return False

    # Wczytaj istniejący plik
    content = index_path.read_text(encoding='utf-8')

    # Generuj nowe kafelki
    print("\n=== Generowanie kafelków ===")
    kafelki_html = generuj_kafelki_index(base_dir)

    # Znajdź i zamień sekcję kafelków
    # Szukamy: <div class="prawo-kafelki"> ... </div> przed <div class="prawo-zastrzezenia">
    pattern = r'(<div class="prawo-kafelki">)(.*?)(</div>\s*<div class="prawo-zastrzezenia">)'

    def replacement(match):
        return f'{match.group(1)}\n\n{kafelki_html}\n{match.group(3)}'

    new_content, count = re.subn(pattern, replacement, content, flags=re.DOTALL)

    if count == 0:
        print("[ERROR] Nie znaleziono sekcji kafelków w index.md")
        return False

    # Zapisz zaktualizowany plik
    index_path.write_text(new_content, encoding='utf-8')
    print(f"\n[OK] Zaktualizowano: {index_path}")
    return True


def main():
    parser = argparse.ArgumentParser(
        description='Konwerter aktów prawnych z API Sejmu do markdown',
        epilog='Przykłady:\n'
               '  python konwerter_sejm_api.py DU/2022/1679 -o projekt-budowlany\n'
               '  python konwerter_sejm_api.py DU/2025/24 -o prawo_autorskie --refresh\n'
               '  python konwerter_sejm_api.py --gen-index   # Generuj kafelki w index.md\n',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('eli', nargs='?', help='Identyfikator ELI aktu (np. DU/2022/1679)')
    parser.add_argument('--output', '-o', help='Nazwa katalogu wyjściowego')
    parser.add_argument('--base-dir', '-b', default='../docs/prawo',
                        help='Bazowy katalog (domyślnie: ../docs/prawo)')
    parser.add_argument('--refresh', '-r', action='store_true',
                        help='Użyj PDF zamiast HTML (dla aktów bez textHTML)')
    parser.add_argument('--debug', action='store_true', help='Tryb debugowania')
    parser.add_argument('--gen-index', action='store_true',
                        help='Generuj kafelki w docs/prawo/index.md')

    args = parser.parse_args()

    # Tryb generowania index.md
    if args.gen_index:
        base_dir = Path(args.base_dir)
        aktualizuj_index_prawo(base_dir)
        return

    # Walidacja dla trybu konwersji
    if not args.eli:
        parser.error("Podaj ELI aktu lub użyj --gen-index")
    if not args.output:
        parser.error("Podaj --output dla konwersji aktu")

    print(f"Pobieranie metadanych: {args.eli}")
    metadane = pobierz_metadane(args.eli)

    # Sprawdź dostępność HTML
    has_html = metadane.get('textHTML', False)

    # Pobierz rozszerzone metadane
    print(f"Pobieranie powiązań między aktami...")
    meta_rozszerzone = pobierz_metadane_rozszerzone(metadane)

    if args.refresh or not has_html:
        # Tryb PDF
        if not PDF_SUPPORT:
            print("[ERROR] Brak biblioteki pdfplumber. Zainstaluj: pip install pdfplumber")
            return

        print(f"Pobieranie tekstu PDF (brak HTML lub tryb --refresh)...")
        pdf_path = Path(f"temp_{args.eli.replace('/', '_')}.pdf")
        pobierz_pdf(args.eli, pdf_path)

        print(f"Ekstrakcja tekstu z PDF...")
        tekst, przypisy = parsuj_pdf(pdf_path)

        if args.debug:
            debug_path = Path(f"debug_{args.eli.replace('/', '_')}.txt")
            debug_path.write_text(tekst, encoding='utf-8')
            print(f"Debug tekst zapisany: {debug_path}")
            # Zapisz też przypisy
            if przypisy:
                przypisy_path = Path(f"debug_{args.eli.replace('/', '_')}_przypisy.txt")
                with open(przypisy_path, 'w', encoding='utf-8') as f:
                    for num, tresc in sorted(przypisy.items(), key=lambda x: int(x[0])):
                        f.write(f"[{num}] {tresc}\n\n")
                print(f"Debug przypisy zapisany: {przypisy_path} ({len(przypisy)} przypisów)")

        print(f"Parsowanie struktury z tekstu...")
        rozdzialy = parsuj_strukture_z_tekstu(tekst, przypisy)

        # Usuń tymczasowy PDF
        if not args.debug:
            pdf_path.unlink()

        meta_rozszerzone.zrodlo_pdf = True

        akt = AktPrawny(
            eli=metadane.get('ELI', ''),
            tytul=metadane.get('title', ''),
            typ=metadane.get('type', ''),
            data_ogloszenia=metadane.get('announcementDate', ''),
            status=metadane.get('status', ''),
            rozdzialy=rozdzialy,
            zalaczniki=[],  # PDF nie obsługuje załączników (na razie)
            meta_rozszerzone=meta_rozszerzone
        )

    else:
        # Tryb HTML (standardowy)
        print(f"Pobieranie tekstu HTML...")
        html = pobierz_html(args.eli)

        if args.debug:
            debug_path = Path(f"debug_{args.eli.replace('/', '_')}.html")
            debug_path.write_text(html, encoding='utf-8')
            print(f"Debug HTML zapisany: {debug_path}")

        print(f"Parsowanie aktu...")
        akt = parsuj_akt(html, metadane)
        akt.meta_rozszerzone = meta_rozszerzone

    print(f"Znaleziono {len(akt.rozdzialy)} rozdziałów, {len(akt.zalaczniki)} załączników")

    # Normalizuj nazwę katalogu (usuń polskie znaki)
    output_normalized = normalize_polish(args.output)
    if output_normalized != args.output:
        print(f"[INFO] Znormalizowano nazwe: {args.output} -> {output_normalized}")

    katalog = Path(args.base_dir) / output_normalized
    print(f"Zapisywanie do: {katalog}")
    zapisz_akt(akt, katalog)

    # Generuj kafelek HTML do dodania do index.md
    krotki_tytul = ekstrakcja_krotki_tytul(akt.tytul)
    eli_parts = akt.eli.split('/')
    dziennik = f"Dz.U. {eli_parts[1]} poz. {eli_parts[2]}" if len(eli_parts) == 3 else akt.eli

    # Policz jednostki
    if akt.dzialy:
        zakres = f"{len(akt.dzialy)} Działów"
    elif akt.rozdzialy:
        zakres = f"{len(akt.rozdzialy)} Rozdziałów"
    elif akt.paragrafy_bezposrednie:
        # Wyciągnij numery paragrafów
        numery = []
        for p in akt.paragrafy_bezposrednie:
            m = re.search(r'§\s*(\d+)', p)
            if m:
                numery.append(int(m.group(1)))
        if numery:
            zakres = f"§ {min(numery)}–{max(numery)}"
        else:
            zakres = f"{len(akt.paragrafy_bezposrednie)} Paragrafów"
    else:
        zakres = ""

    if akt.zalaczniki:
        zakres += f" · {len(akt.zalaczniki)} Załączników"

    print(f"\n[OK] Konwersja zakonczona!")
    print(f"  Rozdziały: {len(akt.rozdzialy)}")
    print(f"  Załączniki: {len(akt.zalaczniki)}")
    if meta_rozszerzone.zrodlo_pdf:
        print(f"  Źródło: PDF")
    if meta_rozszerzone.akt_pierwotny:
        print(f"  Akt pierwotny: {meta_rozszerzone.akt_pierwotny.get('eli', '')}")
    if meta_rozszerzone.nowelizacje_po_tj:
        print(f"  [!] Uwaga: {len(meta_rozszerzone.nowelizacje_po_tj)} nowelizacji po tym tekście jednolitym")

    # Automatycznie dodaj/zaktualizuj kafelek w index.md
    kafelek_html = f'''<a href="{output_normalized}/" class="prawo-kafelek">
  <div class="kafelek-typ">{akt.typ}</div>
  <h3>{krotki_tytul}</h3>
  <div class="kafelek-meta">
    <span class="kafelek-dziennik">{dziennik}</span>
    <span class="kafelek-data">{akt.data_ogloszenia}</span>
  </div>
  <div class="kafelek-zakres">{zakres}</div>
</a>'''

    index_path = Path(args.base_dir) / 'index.md'
    if index_path.exists():
        index_content = index_path.read_text(encoding='utf-8')

        # Sprawdz czy kafelek juz istnieje
        href_pattern = f'href="{output_normalized}/"'
        if href_pattern in index_content:
            # Zaktualizuj istniejacy kafelek
            pattern = rf'<a href="{output_normalized}/" class="prawo-kafelek">.*?</a>'
            index_content = re.sub(pattern, kafelek_html, index_content, flags=re.DOTALL)
            print(f"\n[OK] Zaktualizowano kafelek w index.md")
        else:
            # Dodaj nowy kafelek przed </div> prawo-kafelki
            index_content = index_content.replace(
                '</div>\n\n<div class="prawo-zastrzezenia">',
                f'\n{kafelek_html}\n</div>\n\n<div class="prawo-zastrzezenia">'
            )
            print(f"\n[OK] Dodano kafelek do index.md")

        index_path.write_text(index_content, encoding='utf-8')
    else:
        print(f"\n[KAFELEK] Skopiuj do docs/prawo/index.md:")
        print(kafelek_html)


if __name__ == '__main__':
    main()