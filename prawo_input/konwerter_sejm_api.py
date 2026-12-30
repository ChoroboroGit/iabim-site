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
from datetime import date
from bs4 import BeautifulSoup, NavigableString
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional, Dict

# PDF support
try:
    import pdfplumber
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False

API_BASE = "https://api.sejm.gov.pl/eli/acts"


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
class AktPrawny:
    """Metadane aktu prawnego."""
    eli: str
    tytul: str
    typ: str
    data_ogloszenia: str
    status: str
    rozdzialy: List[Rozdzial]
    zalaczniki: List[Dict]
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
        'dyrektywy', 'Niniejsza ustawa', 'rozporządzenia'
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

    Zwraca: (numer_bazowy, indeks_gorny, numer_przypisu)
    """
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

    # Wzorce do rozpoznawania struktury (z Unicode superscripts)
    wzorzec_rozdzial = re.compile(r'^Rozdział\s+(\d+[¹²³⁴⁵⁶⁷⁸⁹⁰a-z]*)\s*$', re.MULTILINE)
    # Tytuł może zaczynać się od litery lub nawiasu (uchylony)
    wzorzec_tytul_rozdzialu = re.compile(r'^(\([^)]+\)|[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż\s,\-\.]+)$')
    # Wzorzec oddziału z opcjonalnym linkiem do przypisu
    wzorzec_oddzial = re.compile(r'^Oddział\s+(\d+[¹²³⁴⁵⁶⁷⁸⁹⁰a-z]*)(\s*<sup>.*?</sup>)?\s*$', re.MULTILINE)
    wzorzec_tytul_oddzialu = re.compile(r'^(\([^)]+\)|[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż\s,\-\.]+)$')
    # Rozszerzony wzorzec artykułu - łapie też numery z indeksami i przypisami
    wzorzec_artykul = re.compile(r'^Art\.\s*(\d+(?:\d+)?\.?\d*\)?)\s*(.*)', re.MULTILINE)
    wzorzec_ustep = re.compile(r'^(\d+[a-z]?)\.\s+(.*)')
    wzorzec_punkt = re.compile(r'^(\d+[a-z]?)\)\s+(.*)')
    wzorzec_litera = re.compile(r'^([a-z])\)\s+(.*)')
    wzorzec_naglowek_du = re.compile(r'^Dziennik Ustaw\s+[–-]\s+\d+\s+[–-]\s+Poz\.\s+\d+', re.MULTILINE)

    # Usuń nagłówki stron (Dziennik Ustaw – X – Poz. Y)
    tekst = wzorzec_naglowek_du.sub('', tekst)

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
                current_paragrafy.append(f'<p class="prawo-paragraf-tresc">{tresc}</p>')

            i += 1
            continue

        # Ustęp
        match_ust = wzorzec_ustep.match(linia)
        if match_ust and current_rozdzial and current_paragrafy:
            numer = match_ust.group(1)
            tresc = match_ust.group(2).strip()
            current_paragrafy.append(f'<p class="prawo-ustep" data-ust="{numer}">{numer}. {tresc}</p>')
            i += 1
            continue

        # Punkt
        match_pkt = wzorzec_punkt.match(linia)
        if match_pkt and current_rozdzial and current_paragrafy:
            numer = match_pkt.group(1)
            tresc = match_pkt.group(2).strip()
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
    # Obsługuje: §1, §2a, Art. 1, 1., 1), a), b)
    match = re.match(r'^(§\s*\d+[a-z]?\.?|Art\.?\s*\d+[a-z]?\.?|\d+[a-z]?[\.\)]|[a-z]\))', tekst)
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

    # Podjednostki (ustępy, punkty, litery)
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

    return '\n'.join(filter(None, linie))


def parsuj_rozdzial(chapter_div, numer_rozdzialu: str) -> Rozdzial:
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

    # Slug do nazwy pliku
    slug = f"rozdzial-{numer_rozdzialu}".lower()

    # Zbierz przypisy z całego rozdziału
    przypisy = wyciagnij_przypisy(chapter_div)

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


def parsuj_akt(html: str, metadane: dict) -> AktPrawny:
    """Parsuje cały akt prawny."""
    soup = BeautifulSoup(html, 'html.parser')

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

    # Parsuj rozdziały - szukaj div z id="chpt_X" (tylko bezpośrednie, nie zagnieżdżone)
    chpt_pattern = re.compile(r'^chpt_(\d+)$')
    for chpt in main_content.find_all('div', id=chpt_pattern):
        chpt_id = chpt.get('id', '')
        match = chpt_pattern.match(chpt_id)
        numer = match.group(1) if match else str(len(rozdzialy) + 1)
        rozdzial = parsuj_rozdzial(chpt, numer)
        rozdzialy.append(rozdzial)

    # Parsuj załączniki (nr 1, 2, itd.)
    for part in soup.find_all('section', id=re.compile(r'^part_[3-9]|part_\d{2,}')):
        h2 = part.find('h2')
        if h2:
            tytul = wyczysc_tekst(h2.get_text())
            if 'Załącznik nr' in tytul:
                # Pobierz treść załącznika
                tresc = html_do_markdown(part)
                zalaczniki.append({
                    'tytul': tytul,
                    'tresc': tresc,
                    'id': part.get('id', '')
                })

    return AktPrawny(
        eli=metadane.get('ELI', ''),
        tytul=metadane.get('title', ''),
        typ=metadane.get('type', ''),
        data_ogloszenia=metadane.get('announcementDate', ''),
        status=metadane.get('status', ''),
        rozdzialy=rozdzialy,
        zalaczniki=zalaczniki
    )


def generuj_toc(wszystkie_elementy: List, aktualny_slug: str) -> str:
    """Generuje HTML spisu treści (rozdziały + załączniki) z oddziałami."""
    linie = ['<div class="toc-lista">']

    for el in wszystkie_elementy:
        # Obsługa rozdziałów (Rozdzial) i załączników (dict)
        if hasattr(el, 'slug'):
            slug = el.slug
            tytul = f"{el.numer} – {el.tytul}"
            oddzialy = getattr(el, 'oddzialy', None)
        else:
            slug = el.get('slug', '')
            tytul = el.get('tytul', '')
            oddzialy = None

        is_current = slug == aktualny_slug
        href = "#" if is_current else f"../{slug}/"

        # Jeśli to aktualny rozdział i ma oddziały - użyj <details>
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

    # Liczba rozdziałów/artykułów
    liczba_rozdzialow = len(akt.rozdzialy)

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

    # Rozdziały jako divy
    for r in akt.rozdzialy:
        linie.append(f'      <div class="toc-rozdzial toc-simple">')
        linie.append(f'        <a href="{r.slug}/">{r.numer} – {r.tytul}</a>')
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
        f'    <h1 class="prawo-dzial-header">{krotki_tytul.capitalize()}</h1>',
        f'    <p class="prawo-meta">',
        f'    {akt.typ} z dnia {akt.data_ogloszenia}<br>',
        f'    <strong>{dziennik}</strong><br>',
        f'    <em>{liczba_rozdzialow} Rozdziałów</em>',
        f'    </p>',
    ])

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
    linie.append('  </article>')
    linie.append('</div>')

    return '\n'.join(linie)


def zapisz_akt(akt: AktPrawny, katalog_wyjsciowy: Path):
    """Zapisuje akt do struktury katalogów."""
    katalog_wyjsciowy.mkdir(parents=True, exist_ok=True)

    # Utwórz wspólną listę elementów (rozdziały + załączniki) dla nawigacji
    wszystkie_elementy = list(akt.rozdzialy)
    for i, z in enumerate(akt.zalaczniki, 1):
        wszystkie_elementy.append({
            'slug': f'zalacznik-{i}',
            'tytul': f"Załącznik nr {i}",
            'numer': f'Załącznik nr {i}'
        })

    # Index
    index_path = katalog_wyjsciowy / 'index.md'
    index_path.write_text(generuj_index(akt, katalog_wyjsciowy.name), encoding='utf-8')
    print(f"[OK] Zapisano: {index_path}")

    # Rozdziały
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
        zal_idx = len(akt.rozdzialy) + i - 1  # Indeks w pełnej liście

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
            f'# Załącznik nr {i}',
            f'## {z["tytul"].replace(f"Załącznik nr {i}", "").strip(" -")}' if z["tytul"] else '',
            '',
            '<div class="prawo-dokument">',
            '  <div class="prawo-toc" id="prawo-toc">',
            '    <h4>Spis treści</h4>',
            generuj_toc(wszystkie_elementy, zal_slug),
            '  </div>',
            '',
            '  <article class="prawo-tresc">',
            f'    <p class="prawo-tekst"><em>Ze względu na złożoność formatowania (tabele, schematy) treść załącznika dostępna jest w oficjalnym dokumencie PDF.</em></p>',
            f'    <p class="prawo-tekst"><strong><a href="https://api.sejm.gov.pl/eli/acts/{akt.eli}/text.pdf" target="_blank" rel="noopener">Pobierz pełny tekst aktu (PDF) →</a></strong></p>',
            '  </article>',
            '</div>',
            '',
            generuj_nawigacje(wszystkie_elementy, zal_idx),
        ]

        zal_path = zal_dir / 'index.md'
        zal_path.write_text('\n'.join(zal_content), encoding='utf-8')
        print(f"[OK] Zapisano: {zal_path}")


def main():
    parser = argparse.ArgumentParser(
        description='Konwerter aktów prawnych z API Sejmu do markdown',
        epilog='Przykłady:\n'
               '  python konwerter_sejm_api.py DU/2022/1679 -o projekt-budowlany\n'
               '  python konwerter_sejm_api.py DU/2025/24 -o prawo_autorskie --refresh\n',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('eli', help='Identyfikator ELI aktu (np. DU/2022/1679 lub DU/2025/24)')
    parser.add_argument('--output', '-o', required=True, help='Nazwa katalogu wyjściowego')
    parser.add_argument('--base-dir', '-b', default='../docs/prawo',
                        help='Bazowy katalog (domyślnie: ../docs/prawo)')
    parser.add_argument('--refresh', '-r', action='store_true',
                        help='Użyj PDF zamiast HTML (dla aktów bez textHTML)')
    parser.add_argument('--debug', action='store_true', help='Tryb debugowania')

    args = parser.parse_args()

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

    katalog = Path(args.base_dir) / args.output
    print(f"Zapisywanie do: {katalog}")
    zapisz_akt(akt, katalog)

    print(f"\n[OK] Konwersja zakonczona!")
    print(f"  Rozdziały: {len(akt.rozdzialy)}")
    print(f"  Załączniki: {len(akt.zalaczniki)}")
    if meta_rozszerzone.zrodlo_pdf:
        print(f"  Źródło: PDF")
    if meta_rozszerzone.akt_pierwotny:
        print(f"  Akt pierwotny: {meta_rozszerzone.akt_pierwotny.get('eli', '')}")
    if meta_rozszerzone.nowelizacje_po_tj:
        print(f"  [!] Uwaga: {len(meta_rozszerzone.nowelizacje_po_tj)} nowelizacji po tym tekście jednolitym")


if __name__ == '__main__':
    main()