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
from dataclasses import dataclass
from typing import List, Optional, Dict

API_BASE = "https://api.sejm.gov.pl/eli/acts"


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
        description='Konwerter aktów prawnych z API Sejmu do markdown'
    )
    parser.add_argument('eli', help='Identyfikator ELI aktu (np. DU/2022/1679)')
    parser.add_argument('--output', '-o', required=True, help='Nazwa katalogu wyjściowego')
    parser.add_argument('--base-dir', '-b', default='../docs/prawo',
                        help='Bazowy katalog (domyślnie: ../docs/prawo)')
    parser.add_argument('--debug', action='store_true', help='Tryb debugowania')

    args = parser.parse_args()

    print(f"Pobieranie metadanych: {args.eli}")
    metadane = pobierz_metadane(args.eli)

    print(f"Pobieranie tekstu HTML...")
    html = pobierz_html(args.eli)

    if args.debug:
        debug_path = Path(f"debug_{args.eli.replace('/', '_')}.html")
        debug_path.write_text(html, encoding='utf-8')
        print(f"Debug HTML zapisany: {debug_path}")

    print(f"Parsowanie aktu...")
    akt = parsuj_akt(html, metadane)

    print(f"Znaleziono {len(akt.rozdzialy)} rozdziałów, {len(akt.zalaczniki)} załączników")

    katalog = Path(args.base_dir) / args.output
    print(f"Zapisywanie do: {katalog}")
    zapisz_akt(akt, katalog)

    print(f"\n[OK] Konwersja zakonczona!")
    print(f"  Rozdziały: {len(akt.rozdzialy)}")
    print(f"  Załączniki: {len(akt.zalaczniki)}")


if __name__ == '__main__':
    main()