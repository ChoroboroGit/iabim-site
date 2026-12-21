"""
Konwerter Warunków Technicznych: DOCX → HTML dla MkDocs
Wersja: 1.0 - próbka § 238-245
"""

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import re
from pathlib import Path


def get_list_info(paragraph):
    """Pobiera info o liście numerowanej DOCX: (is_list, indent_level)"""
    pPr = paragraph._element.find(qn('w:pPr'))
    if pPr is not None:
        numPr = pPr.find(qn('w:numPr'))
        if numPr is not None:
            ilvl = numPr.find(qn('w:ilvl'))
            level = int(ilvl.get(qn('w:val'))) if ilvl is not None else 0
            return (True, level)
    return (False, -1)

DOCX_PATH = Path(__file__).parent / "D20261579.docx"
OUTPUT_DIR = Path(__file__).parent.parent / "docs" / "prawo"


def get_merged_cell_text(table):
    """Pobiera tekst z tabeli z obsługą połączonych komórek"""
    rows_data = []

    for row_idx, row in enumerate(table.rows):
        row_data = []
        for cell_idx, cell in enumerate(row.cells):
            # Sprawdź czy to nie jest komórka już przetworzona (część merge)
            cell_text = cell.text.strip()

            # Unikaj duplikatów z połączonych komórek
            if row_data and row_data[-1] == cell_text:
                continue

            row_data.append(cell_text)

        # Pomiń zduplikowane wiersze (nagłówki wielowierszowe)
        if rows_data and row_data == rows_data[-1]:
            continue

        rows_data.append(row_data)

    return rows_data


def extract_range(doc, start_par: int, end_par: int):
    """Ekstrahuje zawartość od § start do § end"""
    in_range = False
    content = []
    current_par_num = None
    ustep_counter = 0
    punkt_counter = 0
    expecting_points = False  # Flaga: po dwukropku oczekujemy podpunktów
    previous_text = ""

    for element in doc.element.body:
        if element.tag.endswith('p'):
            para = Paragraph(element, doc)
            text = para.text.strip()

            # Szukaj początku zakresu
            if not in_range and (text.startswith(f"§ {start_par}.") or text.startswith(f"§ {start_par} ")):
                in_range = True

            # Szukaj końca zakresu
            if in_range and (text.startswith(f"§ {end_par}.") or text.startswith(f"§ {end_par} ")):
                break

            if in_range and text:
                style = para.style.name if para.style else ""

                # Sprawdź czy to nowy paragraf: § X. 1. Treść...
                par_match = re.match(r'^§\s*(\d+)\.\s*(\d+)\.\s*(.+)', text)
                if par_match:
                    par_num = par_match.group(1)
                    ust_num = par_match.group(2)
                    ust_text = par_match.group(3)
                    current_par_num = par_num
                    ustep_counter = int(ust_num)
                    punkt_counter = 0
                    expecting_points = False

                    # Rozdziel: najpierw sam paragraf, potem ustęp
                    content.append(('P', style, f'§ {par_num}.'))
                    content.append(('P', style, f'{ust_num}. {ust_text}'))
                    previous_text = ust_text
                    continue

                # Sprawdź czy to paragraf bez ustępu: § X. Treść...
                par_match = re.match(r'^§\s*(\d+)\.\s*(.+)', text)
                if par_match and not re.match(r'^\d+\.', par_match.group(2)):
                    par_num = par_match.group(1)
                    current_par_num = par_num
                    ustep_counter = 0
                    punkt_counter = 0
                    expecting_points = False
                    content.append(('P', style, text))
                    previous_text = text
                    continue

                # Sprawdź czy ma już numer w tekście
                has_ustep = re.match(r'^(\d+)\.\s+', text)
                has_punkt = re.match(r'^(\d+)\)\s+', text)
                has_litera = re.match(r'^([a-z])\)\s+', text)

                # Ustęp z numerem w tekście - zamyka listę podpunktów
                if has_ustep:
                    ustep_counter = int(has_ustep.group(1))
                    punkt_counter = 0
                    expecting_points = False
                    content.append(('P', style, text))
                    previous_text = text
                    continue

                # Punkt lub litera już w tekście
                if has_punkt or has_litera:
                    content.append(('P', style, text))
                    previous_text = text
                    continue

                # Sprawdź czy paragraf jest częścią listy numerowanej (brakujący numer)
                is_list, level = get_list_info(para)

                if is_list and current_par_num:
                    # Jeśli poprzedni tekst kończył się dwukropkiem - oczekujemy podpunktów
                    if previous_text.rstrip().endswith(':'):
                        expecting_points = True
                        punkt_counter = 0

                    if expecting_points:
                        # Po dwukropku - to są podpunkty (1), 2), 3)...)
                        punkt_counter += 1
                        text = f'{punkt_counter}) {text}'
                    else:
                        # Normalny ustęp
                        ustep_counter += 1
                        punkt_counter = 0
                        text = f'{ustep_counter}. {text}'

                content.append(('P', style, text))
                previous_text = text

        elif element.tag.endswith('tbl') and in_range:
            table = Table(element, doc)
            table_data = get_merged_cell_text(table)
            content.append(('T', table_data))
            # Tabela zamyka kontekst dwukropka (jest "odpowiedzią" na niego)
            expecting_points = False
            previous_text = "[TABELA]"  # Reset - tabela nie kończy się dwukropkiem

    return content


def classify_paragraph(text: str) -> tuple:
    """Klasyfikuje typ paragrafu i zwraca (typ, numer/None, treść)"""

    # DZIAŁ z numerem rzymskim: DZIAŁ I, DZIAŁ II, etc.
    match = re.match(r'^DZIAŁ\s+([IVXLCDM]+)\s*$', text)
    if match:
        return ('dzial', match.group(1), text)

    # Rozdział z numerem: Rozdział 1, Rozdział 2, etc.
    match = re.match(r'^Rozdział\s+(\d+)\s*$', text)
    if match:
        return ('rozdzial', match.group(1), text)

    # Paragraf sam (bez ustępu): § 238.
    match = re.match(r'^§\s*(\d+)\.\s*$', text)
    if match:
        return ('paragraf', match.group(1), text)

    # Paragraf z treścią (bez numeru ustępu): § 238. Treść...
    match = re.match(r'^§\s*(\d+)\.\s+(.+)', text)
    if match:
        return ('paragraf', match.group(1), text)

    # Ustęp: 2. Treść...
    match = re.match(r'^(\d+)\.\s+(.+)', text)
    if match:
        return ('ustep', match.group(1), text)

    # Punkt: 1) Treść...
    match = re.match(r'^(\d+)\)\s+(.+)', text)
    if match:
        return ('punkt', match.group(1), text)

    # Litera: a) Treść...
    match = re.match(r'^([a-z])\)\s+(.+)', text)
    if match:
        return ('litera', match.group(1), text)

    # Tiret: – Treść...
    if text.startswith('–') or text.startswith('-'):
        return ('tiret', None, text)

    return ('tekst', None, text)


def add_paragraph_links(text: str) -> str:
    """Zamienia odwołania do paragrafów na linki"""
    # § 243 ust. 3 → link
    text = re.sub(
        r'§\s*(\d+)(\s+ust\.\s*\d+)?(\s+pkt\s*\d+)?',
        lambda m: f'<a href="#par-{m.group(1)}" class="ref-paragraf">§&nbsp;{m.group(1)}{m.group(2) or ""}{m.group(3) or ""}</a>',
        text
    )
    return text


def escape_html(text: str) -> str:
    """Escape znaków HTML"""
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def build_toc_hierarchy(content: list) -> list:
    """Buduje hierarchiczną strukturę spisu treści: działy -> rozdziały -> paragrafy"""
    hierarchy = []
    current_dzial = None
    current_rozdzial = None
    orphan_paragrafy = []  # Paragrafy przed pierwszym działem

    i = 0
    while i < len(content):
        item = content[i]
        if item[0] != 'P':
            i += 1
            continue

        text = item[2]
        par_type, num, _ = classify_paragraph(text)

        if par_type == 'dzial':
            # Sprawdź czy następny element to tytuł działu
            tytul = ""
            if i + 1 < len(content) and content[i + 1][0] == 'P':
                next_text = content[i + 1][2]
                next_type, _, _ = classify_paragraph(next_text)
                if next_type == 'tekst':
                    tytul = next_text
            current_dzial = {'num': num, 'tytul': tytul, 'rozdzialy': []}
            hierarchy.append(current_dzial)
            current_rozdzial = None

        elif par_type == 'rozdzial':
            # Sprawdź czy następny element to tytuł rozdziału
            tytul = ""
            if i + 1 < len(content) and content[i + 1][0] == 'P':
                next_text = content[i + 1][2]
                next_type, _, _ = classify_paragraph(next_text)
                if next_type == 'tekst':
                    tytul = next_text
            current_rozdzial = {'num': num, 'tytul': tytul, 'paragrafy': []}
            if current_dzial:
                current_dzial['rozdzialy'].append(current_rozdzial)
            else:
                # Rozdział bez działu - dodaj do hierarchy bezpośrednio
                hierarchy.append({'num': None, 'tytul': '', 'rozdzialy': [current_rozdzial]})

        elif par_type == 'paragraf':
            if current_rozdzial:
                current_rozdzial['paragrafy'].append(num)
            elif current_dzial:
                # Paragraf bezpośrednio w dziale (bez rozdziału)
                if not current_dzial['rozdzialy'] or current_dzial['rozdzialy'][-1]['num'] is not None:
                    # Dodaj "pusty" rozdział dla paragrafów bezpośrednich
                    current_dzial['rozdzialy'].append({'num': None, 'tytul': '', 'paragrafy': []})
                current_dzial['rozdzialy'][-1]['paragrafy'].append(num)
            elif not current_dzial:
                # Paragraf przed pierwszym działem - "sierota"
                orphan_paragrafy.append(num)

        i += 1

    # Dodaj sieroty na początek jako "DZIAŁ I - Przepisy ogólne"
    if orphan_paragrafy:
        orphan_dzial = {
            'num': 'I',
            'tytul': 'Przepisy ogólne',
            'rozdzialy': [{'num': None, 'tytul': '', 'paragrafy': orphan_paragrafy}]
        }
        hierarchy.insert(0, orphan_dzial)

    return hierarchy


def generate_toc_html(hierarchy: list) -> str:
    """Generuje HTML - proste listy bez zwijania"""
    toc = []
    toc.append('    <ul class="toc-lista">')

    for dzial in hierarchy:
        if dzial['num']:
            dzial_id = f"dzial-{dzial['num']}"
            dzial_label = f"DZIAŁ {dzial['num']}"
            if dzial['tytul']:
                dzial_label += f" – {dzial['tytul']}"

            toc.append(f'      <li class="toc-dzial"><a href="#{dzial_id}">{dzial_label}</a>')
            toc.append(f'        <ul>')

            for rozdzial in dzial['rozdzialy']:
                if rozdzial['num']:
                    rozdzial_id = f"rozdzial-{dzial['num']}-{rozdzial['num']}"
                    rozdzial_label = f"Rozdział {rozdzial['num']}"
                    if rozdzial['tytul']:
                        rozdzial_label += f" – {rozdzial['tytul']}"

                    toc.append(f'          <li class="toc-rozdzial"><a href="#{rozdzial_id}">{rozdzial_label}</a></li>')
                else:
                    for par_num in rozdzial['paragrafy']:
                        toc.append(f'          <li class="toc-par"><a href="#par-{par_num}">§ {par_num}</a></li>')

            toc.append(f'        </ul>')
            toc.append(f'      </li>')

    toc.append('    </ul>')
    return '\n'.join(toc)


def content_to_html(content: list, title: str = "Warunki Techniczne") -> str:
    """Konwertuje zawartość do HTML zgodnego ze stylem strony"""

    # Buduj hierarchię dla spisu treści
    hierarchy = build_toc_hierarchy(content)
    toc_html = generate_toc_html(hierarchy)

    html = []
    html.append(f'''<div class="prawo-dokument">
  <div class="prawo-toc" id="prawo-toc">
    <h4>Spis treści</h4>
{toc_html}
  </div>

  <article class="prawo-tresc">
''')

    current_par = None
    current_dzial = None
    current_rozdzial = None
    skip_next = False  # Flaga do pomijania tytułów działów/rozdziałów
    added_dzial_I = False  # Czy dodano syntetyczny DZIAŁ I

    for i, item in enumerate(content):
        if skip_next:
            skip_next = False
            continue

        if item[0] == 'P':
            style, text = item[1], item[2]
            text_escaped = escape_html(text)
            text_linked = add_paragraph_links(text_escaped)

            par_type, num, _ = classify_paragraph(text)

            # Dodaj syntetyczny DZIAŁ I przed pierwszym paragrafem jeśli nie było żadnego działu
            if par_type == 'paragraf' and not current_dzial and not added_dzial_I:
                html.append(f'    <h1 id="dzial-I" class="prawo-dzial" data-dzial="I">DZIAŁ I</h1>')
                html.append(f'    <p class="prawo-dzial-tytul">Przepisy ogólne</p>')
                added_dzial_I = True

            if par_type == 'dzial':
                current_dzial = num
                dzial_id = f"dzial-{num}"
                # Sprawdź czy następny element to tytuł
                tytul = ""
                if i + 1 < len(content) and content[i + 1][0] == 'P':
                    next_text = content[i + 1][2]
                    next_type, _, _ = classify_paragraph(next_text)
                    if next_type == 'tekst':
                        tytul = escape_html(next_text)
                        skip_next = True
                html.append(f'    <h1 id="{dzial_id}" class="prawo-dzial" data-dzial="{num}">DZIAŁ {num}</h1>')
                if tytul:
                    html.append(f'    <p class="prawo-dzial-tytul">{tytul}</p>')

            elif par_type == 'rozdzial':
                current_rozdzial = num
                rozdzial_id = f"rozdzial-{current_dzial}-{num}" if current_dzial else f"rozdzial-{num}"
                # Sprawdź czy następny element to tytuł
                tytul = ""
                if i + 1 < len(content) and content[i + 1][0] == 'P':
                    next_text = content[i + 1][2]
                    next_type, _, _ = classify_paragraph(next_text)
                    if next_type == 'tekst':
                        tytul = escape_html(next_text)
                        skip_next = True
                html.append(f'    <h2 id="{rozdzial_id}" class="prawo-rozdzial" data-rozdzial="{num}">Rozdział {num}</h2>')
                if tytul:
                    html.append(f'    <p class="prawo-rozdzial-tytul">{tytul}</p>')

            elif par_type == 'paragraf':
                current_par = num
                html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}">{text_linked}</h3>')

            elif par_type == 'ustep':
                html.append(f'    <p class="prawo-ustep" data-ust="{num}">{text_linked}</p>')

            elif par_type == 'punkt':
                html.append(f'    <p class="prawo-punkt" data-pkt="{num}">{text_linked}</p>')

            elif par_type == 'litera':
                html.append(f'    <p class="prawo-litera" data-lit="{num}">{text_linked}</p>')

            elif par_type == 'tiret':
                html.append(f'    <p class="prawo-tiret">{text_linked}</p>')

            else:
                html.append(f'    <p class="prawo-tekst">{text_linked}</p>')

        elif item[0] == 'T':
            table_data = item[1]
            if not table_data:
                continue

            html.append('    <div class="prawo-tabela-wrapper">')
            html.append('      <table class="prawo-tabela">')

            # Pierwszy wiersz jako nagłówek
            html.append('        <thead>')
            html.append('          <tr>')
            for cell in table_data[0]:
                cell_escaped = escape_html(cell).replace('\n', '<br>')
                html.append(f'            <th>{cell_escaped}</th>')
            html.append('          </tr>')
            html.append('        </thead>')

            # Pozostałe wiersze
            html.append('        <tbody>')
            for row in table_data[1:]:
                html.append('          <tr>')
                for cell in row:
                    cell_escaped = escape_html(cell).replace('\n', '<br>')
                    html.append(f'            <td>{cell_escaped}</td>')
                html.append('          </tr>')
            html.append('        </tbody>')

            html.append('      </table>')
            html.append('    </div>')

    html.append('  </article>')
    html.append('</div>')

    return '\n'.join(html)


def generate_markdown_wrapper(html_content: str, title: str) -> str:
    """Generuje plik Markdown z osadzonym HTML"""
    return f'''---
title: "{title}"
description: "Rozporządzenie w sprawie warunków technicznych, jakim powinny odpowiadać budynki i ich usytuowanie (2026)"
---

<a href="../" class="prawo-powrot">← Powrót</a>

# Warunki Techniczne 2026

<p class="prawo-meta">
Rozporządzenie Ministra Finansów i Gospodarki z dnia 20 listopada 2026 r.<br>
<em>§ 1–245</em>
</p>

{html_content}
'''


def main():
    print("=" * 60)
    print("KONWERTER WT 2026 - § 1-245")
    print("=" * 60)

    # Utwórz katalog wyjściowy
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Wczytaj dokument
    print(f"\n1. Wczytywanie: {DOCX_PATH}")
    doc = Document(DOCX_PATH)

    # Ekstrahuj zakres
    print("2. Ekstrakcja § 1-245...")
    content = extract_range(doc, 1, 400)  # Wszystkie paragrafy
    print(f"   Wyekstrahowano {len(content)} elementów")

    # Konwertuj do HTML
    print("3. Konwersja do HTML...")
    html_content = content_to_html(content)

    # Generuj Markdown wrapper
    print("4. Generowanie strony Markdown...")
    md_content = generate_markdown_wrapper(html_content, "Warunki Techniczne 2026")

    # Zapisz plik MD
    md_path = OUTPUT_DIR / "warunki-techniczne.md"
    md_path.write_text(md_content, encoding='utf-8')
    print(f"   Zapisano: {md_path}")

    print("\n" + "=" * 60)
    print("GOTOWE!")
    print("=" * 60)
    print(f"\nPliki wygenerowane w: {OUTPUT_DIR}")
    print("\nNastępne kroki:")
    print("1. Dodaj do mkdocs.yml:")
    print("   nav:")
    print("     - Prawo: prawo/warunki-techniczne.md")
    print("2. Dodaj do extra_css:")
    print("   - prawo/prawo.css")


if __name__ == "__main__":
    main()
