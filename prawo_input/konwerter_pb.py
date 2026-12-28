"""
Konwerter Prawa Budowlanego: DOCX → HTML dla MkDocs
Ustawa z dnia 7 lipca 1994 r. - Prawo budowlane
"""

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn
import re
import os
from pathlib import Path
from datetime import date
from zipfile import ZipFile
from lxml import etree
import yaml


def extract_footnotes(docx_path):
    """Wyciąga przypisy z DOCX - zwraca dict {id: tekst} oraz mapowania

    UWAGA: W DOCX numeracja przypisów jest przesunięta o 2 względem PDF.
    XML[N] → PDF[N+2]. Przypisy 1-2 są hardcodowane (brak w XML).
    Niektóre przypisy w XML są połączone (zawierają "X) " w środku) - rozdzielamy.

    Zwraca: (footnotes_dict, xml_id_mapping, pdf_id_mapping)
    - footnotes_dict: {nowy_id: tekst}
    - xml_id_mapping: {xml_id: nowy_id} - mapowanie XML ID na nowe
    - pdf_id_mapping: {stary_pdf_id: nowy_id} - mapowanie starych PDF numerów na nowe
    """
    footnotes = {}
    xml_id_mapping = {}  # XML_ID -> nowy_ID
    pdf_id_mapping = {}  # stary_PDF_ID -> nowy_ID

    # 1. Wczytaj wszystkie teksty z XML do listy (w kolejności, z rozdzielonymi)
    # all_texts: lista (xml_id, old_pdf_num, tekst)
    # - xml_id: dla pierwszego tekstu z footnote (do xml_id_mapping)
    # - old_pdf_num: sekwencyjny numer PDF (do pdf_id_mapping)
    all_texts = []
    next_pdf_num = 3  # Pierwszy przypis w PDF to 3 (1-2 są hardcoded)

    with ZipFile(docx_path) as z:
        if 'word/footnotes.xml' in z.namelist():
            xml = z.read('word/footnotes.xml')
            root = etree.fromstring(xml)
            ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

            for fn in root.findall('.//w:footnote', ns):
                xml_id = fn.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}id')
                if xml_id not in ['-1', '0']:  # pomiń separatory
                    text = ''.join(fn.itertext()).strip()
                    # Usuń początkowy nawias i spacje
                    text = re.sub(r'^[\s\)]+', '', text)

                    # Rozdziel połączone przypisy (zawierające " X) " w środku)
                    first_part = True
                    while True:
                        split_match = re.search(r'\s+(\d+)\)\s+', text)
                        if split_match:
                            parts = re.split(r'\s+\d+\)\s+', text, maxsplit=1)
                            if len(parts) == 2:
                                if first_part:
                                    all_texts.append((xml_id, str(next_pdf_num), parts[0].strip()))
                                    first_part = False
                                else:
                                    all_texts.append((None, str(next_pdf_num), parts[0].strip()))
                                next_pdf_num += 1
                                text = parts[1]
                            else:
                                break
                        else:
                            if first_part:
                                all_texts.append((xml_id, str(next_pdf_num), text.strip()))
                            else:
                                all_texts.append((None, str(next_pdf_num), text.strip()))
                            next_pdf_num += 1
                            break

    # 2. Ponumeruj od 3 (1-2 są hardcoded)
    for i, (xml_id, old_pdf_num, text) in enumerate(all_texts):
        new_id = str(i + 3)
        footnotes[new_id] = text
        if xml_id:
            xml_id_mapping[xml_id] = new_id
        if old_pdf_num:
            pdf_id_mapping[old_pdf_num] = new_id

    # 2. Hardcoduj przypisy 1-4 (brak w XML lub błędne)
    # Przypis 1: dyrektywy UE
    footnotes['1'] = ("Niniejsza ustawa wdraża postanowienia następujących dyrektyw Unii Europejskiej: "
                      "1) dyrektywy Rady 92/57/EWG z dnia 24 czerwca 1992 r. w sprawie wdrożenia minimalnych wymagań "
                      "bezpieczeństwa i ochrony zdrowia na tymczasowych lub ruchomych budowach (ósma szczegółowa dyrektywa "
                      "w rozumieniu art. 16 ust. 1 dyrektywy 89/391/EWG) (Dz. Urz. WE L 245 z 26.08.1992, str. 6; "
                      "Dz. Urz. UE Polskie wydanie specjalne, rozdz. 5, t. 2, str. 71); "
                      "2) częściowo dyrektywy Parlamentu Europejskiego i Rady 2010/31/UE z dnia 19 maja 2010 r. "
                      "w sprawie charakterystyki energetycznej budynków (Dz. Urz. UE L 153 z 18.06.2010, str. 13); "
                      "3) częściowo dyrektywy Parlamentu Europejskiego i Rady (UE) 2018/2001 z dnia 11 grudnia 2018 r. "
                      "w sprawie promowania stosowania energii ze źródeł odnawialnych (Dz. Urz. UE L 328 z 21.12.2018, str. 82, z późn. zm.).")

    # Przypis 2: informacja o dodaniu przepisu
    footnotes['2'] = ("Dodany przez art. 1 pkt 1 lit. a ustawy z dnia 4 grudnia 2025 r. "
                      "o zmianie ustawy – Prawo budowlane oraz niektórych innych ustaw "
                      "(Dz. U. poz. 1847), która weszła w życie z dniem 7 stycznia 2026 r.; "
                      "wejdzie w życie z dniem 20 września 2026 r.")

    # Przypisy 3+ pochodzą z XML (XML[N] → PDF[N+2])

    return footnotes, xml_id_mapping, pdf_id_mapping


def get_paragraph_with_footnotes(paragraph, footnotes_dict):
    """Przetwarza paragraf i wstawia oznaczenia przypisów"""
    text_parts = []
    used_footnotes = []

    for child in paragraph._element:
        if child.tag.endswith('}r'):  # run
            run_text = ''
            for elem in child:
                if elem.tag.endswith('}t'):
                    run_text += elem.text if elem.text else ''
                elif elem.tag.endswith('}footnoteReference'):
                    fn_id = elem.get(qn('w:id'))
                    if fn_id and fn_id in footnotes_dict:
                        run_text += f'<sup class="fn-ref"><a href="#fn-{fn_id}">[{fn_id}]</a></sup>'
                        used_footnotes.append(fn_id)
            text_parts.append(run_text)

    return ''.join(text_parts), used_footnotes


def get_superscript_footnotes(paragraph):
    """Wykrywa przypisy oznaczone superscriptem (np. '1)', '10)') i zwraca listę ID"""
    footnote_ids = []
    runs = list(paragraph.runs)  # Konwertuj na listę raz

    for idx, run in enumerate(runs):
        if run.font.superscript:
            text = run.text.strip()
            # Wzorzec: "X)" lub "X)Y)" - wyciągnij wszystkie numery przed )
            matches = re.findall(r'(\d+)\)', text)
            for m in matches:
                if m not in footnote_ids:
                    footnote_ids.append(m)
            # Wzorzec: sam ")" - może być częścią "X)" gdzie X jest w poprzednim runie
            if text == ')' and idx > 0:
                prev_text = runs[idx - 1].text.strip()
                # Sprawdź czy poprzedni kończy się cyfrą
                num_match = re.search(r'(\d+)$', prev_text)
                if num_match:
                    fn_id = num_match.group(1)
                    if fn_id not in footnote_ids:
                        footnote_ids.append(fn_id)
    return footnote_ids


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


def get_table_with_spans(table):
    """Wyodrębnia dane tabeli z obsługą scalania komórek

    UWAGA: python-docx zwraca zduplikowane referencje do scalonych komórek.
    Np. komórka z gridSpan=4 pojawi się 4 razy w row.cells.
    Filtrujemy duplikaty po id(cell._tc).

    Pomijamy wiersze "separatorowe" z powtórzonym tytułem kolumny
    (używane w PDF dla czytelności przy drukowaniu).
    """
    rows_data = []
    for row in table.rows:
        row_data = []
        seen_cell_ids = set()  # Śledź id komórek aby pominąć duplikaty

        for cell in row.cells:
            tc = cell._tc
            cell_id = id(tc)

            # Pomiń duplikaty (scalone komórki pojawiają się wielokrotnie)
            if cell_id in seen_cell_ids:
                continue
            seen_cell_ids.add(cell_id)

            tcPr = tc.find(qn('w:tcPr'))

            colspan = 1
            rowspan = 1
            skip = False

            if tcPr is not None:
                gridSpan = tcPr.find(qn('w:gridSpan'))
                if gridSpan is not None:
                    colspan = int(gridSpan.get(qn('w:val')))

                vMerge = tcPr.find(qn('w:vMerge'))
                if vMerge is not None:
                    val = vMerge.get(qn('w:val'))
                    if val is None:
                        skip = True
                    else:
                        # Policz ile wierszy jest scalonych
                        rowspan = 1

            cell_text = cell.text.strip()
            row_data.append({
                'text': cell_text,
                'colspan': colspan,
                'rowspan': rowspan,
                'skip': skip
            })

        # Oznacz wiersze z jednostkami (puste col 0-1, col 2 zawiera "Współczynnik")
        is_unit_header = False
        if len(row_data) >= 3:
            if row_data[0]['text'] == '' and row_data[1]['text'] == '':
                if 'Współczynnik' in row_data[2]['text']:
                    is_unit_header = True
                    # Wyciągnij tylko jednostkę z tekstu (np. "kubatura w m3")
                    import re
                    match = re.search(r'\(([^)]+)\)\s*$', row_data[2]['text'])
                    if match:
                        row_data[2]['text'] = match.group(1)  # np. "kubatura w m3"

        rows_data.append({'cells': row_data, 'is_unit_header': is_unit_header})
    return rows_data


# Ścieżki
SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / "config" / "prawo_budowlane.yaml"
DOCX_PATH = SCRIPT_DIR / "Prawo budowlane_z dnia 27 marca 2026 r. (Dz. U. poz. 524) .docx"
OUTPUT_DIR = SCRIPT_DIR.parent / "docs" / "prawo" / "prawo-budowlane"


def load_config():
    """Wczytuje konfigurację YAML"""
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def get_footnote_ids(para):
    """Wyciąga ID przypisów z paragrafu - osobno XML i superscript

    Zwraca: (xml_ids, superscript_ids)
    - xml_ids: ID z footnoteReference (wymagają mapowania)
    - superscript_ids: numery z superscriptu (już są w formacie PDF, nie mapować)
    """
    xml_ids = []
    sup_ids = []

    # 1. XML footnoteReference (te trzeba mapować)
    for ref in para._element.findall('.//' + qn('w:footnoteReference')):
        fn_id = ref.get(qn('w:id'))
        if fn_id and fn_id not in xml_ids:
            xml_ids.append(fn_id)

    # 2. Superscript footnotes (np. "1)", "10)") - już w formacie PDF
    for fn_id in get_superscript_footnotes(para):
        if fn_id not in sup_ids and fn_id not in xml_ids:
            sup_ids.append(fn_id)

    return (xml_ids, sup_ids)


def extract_content(doc, start_art=None, end_art=None):
    """Ekstrakcja treści z DOCX - artykuły, ustępy, punkty, litery + przypisy"""
    content = []
    in_range = start_art is None  # Jeśli brak zakresu, bierz wszystko

    ustep_counter = 0
    punkt_counter = 0
    litera_counter = 0
    expecting_points = False
    previous_text = ""
    current_art_num = None

    for element in doc.element.body:
        if element.tag.endswith('p'):
            para = Paragraph(element, doc)
            text = para.text.strip()

            if not text:
                continue

            # Wyciągnij ID przypisów z tego paragrafu (xml_ids, sup_ids)
            fn_ids = get_footnote_ids(para)  # zwraca (xml_ids, sup_ids)

            # Sprawdź początek zakresu (Art. X)
            if start_art and not in_range:
                art_match = re.match(r'^Art\.\s+' + re.escape(start_art) + r'\.', text)
                if art_match:
                    in_range = True

            # Sprawdź koniec zakresu
            if end_art and in_range:
                # Sprawdź czy to następny artykuł PO end_art
                art_match = re.match(r'^Art\.\s+(\d+[a-z]?)\.', text)
                if art_match:
                    art_num = art_match.group(1)
                    if compare_art_nums(art_num, end_art) > 0:
                        break

            if in_range:
                style = para.style.name if para.style else ""

                # Sprawdź czy to nowy artykuł: Art. X. 1. Treść... lub Art. X. Treść...
                art_match = re.match(r'^Art\.\s+(\d+[a-z]?)\.\s*(\d+\.)?\s*(.*)', text)
                if art_match:
                    art_num = art_match.group(1)
                    ust_num = art_match.group(2)  # "1." lub None
                    art_text = art_match.group(3)
                    current_art_num = art_num

                    if ust_num:
                        # Art. X. 1. Treść...
                        ustep_counter = int(ust_num.rstrip('.'))
                        punkt_counter = 0
                        litera_counter = 0
                        expecting_points = False
                        content.append(('P', style, f'Art. {art_num}.', []))
                        if art_text:
                            content.append(('P', style, f'{ust_num} {art_text}', fn_ids))
                            previous_text = art_text
                        else:
                            previous_text = ""
                    else:
                        # Art. X. Treść... (bez ustępu)
                        ustep_counter = 0
                        punkt_counter = 0
                        litera_counter = 0
                        expecting_points = False
                        content.append(('P', style, text, fn_ids))
                        previous_text = art_text if art_text else text
                    continue

                # Sprawdź czy ma już numer w tekście
                # Ustęp: "3." lub "3a." lub "3b."
                has_ustep = re.match(r'^(\d+[a-z]?)\.\s+', text)
                has_punkt = re.match(r'^(\d+)\)\s*', text)
                has_litera = re.match(r'^([a-z])\)\s*', text)

                # Ustęp z numerem w tekście (np. "3." lub "3a.")
                if has_ustep:
                    ustep_num = has_ustep.group(1)
                    # Wyciągnij numer bazowy dla licznika
                    base_num = re.match(r'(\d+)', ustep_num)
                    if base_num:
                        ustep_counter = int(base_num.group(1))
                    punkt_counter = 0
                    litera_counter = 0
                    expecting_points = False
                    content.append(('P', style, text, fn_ids))
                    previous_text = text
                    continue

                # Punkt lub litera już w tekście
                if has_punkt or has_litera:
                    # Sprawdź czy są połączone punkty (np. "1) tekst; 2) tekst")
                    # Wzorzec: ; X) lub . X) gdzie X to cyfra
                    if re.search(r'[;.]\s*\d+\)\s+', text):
                        # Rozdziel na osobne punkty
                        parts = re.split(r'(?<=[;.])\s*(?=\d+\)\s+)', text)
                        for part in parts:
                            part = part.strip()
                            if part:
                                content.append(('P', style, part, fn_ids if part == parts[-1] else []))
                    else:
                        content.append(('P', style, text, fn_ids))
                    previous_text = text
                    continue

                # Sprawdź czy paragraf jest częścią listy numerowanej
                is_list, level = get_list_info(para)

                if is_list and current_art_num:
                    # Jeśli poprzedni tekst kończył się dwukropkiem - rozpocznij podpunkty
                    if previous_text.rstrip().endswith(':'):
                        expecting_points = True
                        litera_counter = 0  # reset tylko liter, NIE punktów

                    if expecting_points:
                        if level == 0:
                            # Punkt numeryczny: 1), 2), 3)...
                            punkt_counter += 1
                            litera_counter = 0  # reset liter przy nowym punkcie
                            text = f'{punkt_counter}) {text}'
                        else:
                            # Litera: a), b), c)... (level > 0)
                            litera_counter += 1
                            text = f'{chr(ord("a") + litera_counter - 1)}) {text}'
                    else:
                        ustep_counter += 1
                        punkt_counter = 0
                        litera_counter = 0
                        text = f'{ustep_counter}. {text}'

                content.append(('P', style, text, fn_ids))
                previous_text = text

        elif element.tag.endswith('tbl') and in_range:
            table = Table(element, doc)
            table_data = get_table_with_spans(table)
            content.append(('T', table_data, []))
            expecting_points = False
            previous_text = "[TABELA]"

    return content


def compare_art_nums(a, b):
    """Porównuje numery artykułów (np. '5a' vs '6')"""
    def parse(s):
        m = re.match(r'^(\d+)([a-z]?)$', s)
        if m:
            return (int(m.group(1)), m.group(2) or '')
        return (0, '')

    pa, pb = parse(a), parse(b)
    if pa[0] != pb[0]:
        return pa[0] - pb[0]
    if pa[1] < pb[1]:
        return -1
    if pa[1] > pb[1]:
        return 1
    return 0


def classify_paragraph(text: str) -> tuple:
    """Klasyfikuje typ paragrafu i zwraca (typ, numer/None, treść)"""

    # Rozdział: Rozdział 1, Rozdział 5a
    match = re.match(r'^Rozdział\s+(\d+[a-z]?)\s*$', text)
    if match:
        return ('rozdzial', match.group(1), text)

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

    # Punkt: 1) Treść... (z tolerancją na whitespace/taby)
    match = re.match(r'^(\d+)\)\s*(.+)', text)
    if match:
        return ('punkt', match.group(1), text)

    # Litera: a) Treść... (z tolerancją na whitespace/taby)
    match = re.match(r'^([a-z])\)\s*(.+)', text)
    if match:
        return ('litera', match.group(1), text)

    # Tiret
    if text.startswith('–') or text.startswith('-'):
        return ('tiret', None, text)

    return ('tekst', None, text)


def add_article_links(text: str, art_to_rozdzial: dict = None, current_rozdzial: str = None) -> str:
    """Zamienia odwołania do artykułów na linki"""

    def build_link(m):
        art_num = m.group(1)
        ust_match = m.group(2)
        pkt_match = m.group(3)

        anchor = f"art-{art_num}"
        if ust_match:
            ust_num = re.search(r'\d+', ust_match).group()
            anchor += f"-ust-{ust_num}"
        if pkt_match:
            pkt_num = re.search(r'\d+', pkt_match).group()
            anchor += f"-pkt-{pkt_num}"

        # Sprawdź czy link międzyplikowy
        if art_to_rozdzial and current_rozdzial:
            target_rozdzial = art_to_rozdzial.get(art_num)
            if target_rozdzial and target_rozdzial != current_rozdzial:
                href = f"../rozdzial-{target_rozdzial}/#{anchor}"
            else:
                href = f"#{anchor}"
        else:
            href = f"#{anchor}"

        display = f"art.&nbsp;{art_num}"
        if ust_match:
            display += ust_match
        if pkt_match:
            display += pkt_match

        return f'<a href="{href}" class="ref-artykul">{display}</a>'

    text = re.sub(
        r'art\.\s*(\d+[a-z]?)(\s+ust\.\s*\d+)?(\s+pkt\s*\d+)?',
        build_link,
        text,
        flags=re.IGNORECASE
    )
    return text


def escape_html(text: str) -> str:
    """Escape znaków HTML"""
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def build_art_to_rozdzial_map(content: list) -> dict:
    """Buduje mapowanie artykuł -> numer rozdziału"""
    art_map = {}
    current_rozdzial = None

    for item in content:
        if item[0] != 'P':
            continue
        text = item[2]
        par_type, num, _ = classify_paragraph(text)

        if par_type == 'rozdzial':
            current_rozdzial = num
        elif par_type == 'artykul' and current_rozdzial:
            art_map[num] = current_rozdzial

    return art_map


def split_content_by_rozdzial(content: list) -> dict:
    """Dzieli content na słownik {numer_rozdzialu: [content]}"""
    rozdzialy = {}
    current_rozdzial = None
    current_content = []
    pre_chapter_content = []  # Treść przed pierwszym rozdziałem (np. "Prawo budowlane1)")

    for item in content:
        if item[0] == 'P':
            par_type, num, _ = classify_paragraph(item[2])
            if par_type == 'rozdzial':
                if current_rozdzial:
                    rozdzialy[current_rozdzial] = current_content
                else:
                    # Zapisz treść przed pierwszym rozdziałem
                    pre_chapter_content = current_content
                current_rozdzial = num
                current_content = [item]
                continue

        current_content.append(item)

    if current_rozdzial:
        rozdzialy[current_rozdzial] = current_content

    # Dodaj tylko tytuł ustawy (Prawo budowlane1)) przed rozdziałem 1
    # Szukamy ostatnich 2-3 paragrafów przed "Rozdział 1": datę i tytuł
    if pre_chapter_content and '1' in rozdzialy:
        title_items = []
        # Szukaj od końca - "Prawo budowlane" z przypisem i poprzedzająca data
        for i in range(len(pre_chapter_content) - 1, -1, -1):
            item = pre_chapter_content[i]
            if item[0] == 'P':
                text = item[2]
                # Tytuł z przypisem: "Prawo budowlane1)" lub podobne
                if re.match(r'^Prawo budowlane\d*\)?$', text):
                    title_items.insert(0, item)
                # Data ustawy: "z dnia 7 lipca 1994 r."
                elif re.match(r'^z dnia \d+ \w+ \d{4} r\.\s*$', text):
                    title_items.insert(0, item)
                    break  # Mamy datę i tytuł, koniec
        if title_items:
            rozdzialy['1'] = title_items + rozdzialy['1']

    return rozdzialy


def build_toc_hierarchy(content: list, config: dict) -> list:
    """Buduje hierarchiczną strukturę spisu treści"""
    hierarchy = []
    rozdzial_titles = {r['numer']: r['tytul'] for r in config['rozdzialy']}

    current_rozdzial = None

    i = 0
    while i < len(content):
        item = content[i]
        if item[0] != 'P':
            i += 1
            continue

        text = item[2]
        par_type, num, _ = classify_paragraph(text)

        if par_type == 'rozdzial':
            tytul = rozdzial_titles.get(num, "")
            current_rozdzial = {
                'num': num,
                'tytul': tytul,
                'artykuly': []
            }
            hierarchy.append(current_rozdzial)

        elif par_type == 'artykul' and current_rozdzial:
            current_rozdzial['artykuly'].append(num)

        i += 1

    return hierarchy


def generate_toc_html(hierarchy: list) -> str:
    """Generuje HTML spisu treści"""
    toc = []
    toc.append('    <div class="toc-lista">')

    for rozdzial in hierarchy:
        rozdzial_id = f"rozdzial-{rozdzial['num']}"
        rozdzial_label = f"Rozdział {rozdzial['num']}"
        if rozdzial['tytul']:
            rozdzial_label += f" – {rozdzial['tytul']}"

        if rozdzial['artykuly']:
            toc.append(f'      <details class="toc-rozdzial">')
            toc.append(f'        <summary><a href="#{rozdzial_id}">{rozdzial_label}</a></summary>')
            toc.append(f'        <ul>')

            for art_num in rozdzial['artykuly']:
                toc.append(f'          <li class="toc-art"><a href="#art-{art_num}">Art. {art_num}</a></li>')

            toc.append(f'        </ul>')
            toc.append(f'      </details>')
        else:
            toc.append(f'      <div class="toc-rozdzial toc-simple">')
            toc.append(f'        <a href="#{rozdzial_id}">{rozdzial_label}</a>')
            toc.append(f'      </div>')

    toc.append('    </div>')
    return '\n'.join(toc)


def content_to_html(content: list, config: dict,
                    art_to_rozdzial: dict = None, current_rozdzial_num: str = None,
                    include_toc: bool = True) -> str:
    """Konwertuje zawartość do HTML"""

    html = []

    if include_toc:
        hierarchy = build_toc_hierarchy(content, config)
        toc_html = generate_toc_html(hierarchy)

        html.append(f'''<div class="prawo-dokument">
  <div class="prawo-toc" id="prawo-toc">
    <h4>Spis treści</h4>
{toc_html}
  </div>

  <article class="prawo-tresc">
''')
    else:
        html.append('<div class="prawo-dokument prawo-no-toc">')
        html.append('  <article class="prawo-tresc">')

    current_art = None
    current_rozdzial = current_rozdzial_num
    skip_next = False

    for i, item in enumerate(content):
        if skip_next:
            skip_next = False
            continue

        if item[0] == 'P':
            style, text = item[1], item[2]
            text_escaped = escape_html(text)
            text_linked = add_article_links(text_escaped, art_to_rozdzial, current_rozdzial)

            par_type, num, _ = classify_paragraph(text)

            if par_type == 'rozdzial':
                current_rozdzial = num
                rozdzial_id = f"rozdzial-{num}"

                # Pobierz tytuł z następnego elementu lub z config
                tytul = ""
                if i + 1 < len(content) and content[i + 1][0] == 'P':
                    next_text = content[i + 1][2]
                    next_type, _, _ = classify_paragraph(next_text)
                    if next_type == 'tekst':
                        tytul = next_text
                        skip_next = True

                html.append(f'    <h1 id="{rozdzial_id}" class="prawo-rozdzial" data-rozdzial="{num}">Rozdział {num}</h1>')
                if tytul:
                    html.append(f'    <p class="prawo-rozdzial-tytul">{escape_html(tytul)}</p>')

            elif par_type == 'artykul':
                current_art = num
                art_id = f"art-{num}"
                html.append(f'    <h2 id="{art_id}" class="prawo-artykul" data-art="{num}">{text_linked}</h2>')

            elif par_type == 'ustep':
                ust_id = f"art-{current_art}-ust-{num}" if current_art else f"ust-{num}"
                html.append(f'    <p class="prawo-ustep" id="{ust_id}" data-ust="{num}">{text_linked}</p>')

            elif par_type == 'punkt':
                pkt_id = f"art-{current_art}-pkt-{num}" if current_art else f"pkt-{num}"
                html.append(f'    <p class="prawo-punkt" id="{pkt_id}" data-pkt="{num}">{text_linked}</p>')

            elif par_type == 'litera':
                html.append(f'    <p class="prawo-litera" data-lit="{num}">{text_linked}</p>')

            elif par_type == 'tiret':
                html.append(f'    <p class="prawo-tiret">{text_linked}</p>')

            else:
                html.append(f'    <p class="prawo-tekst">{text_linked}</p>')

        elif item[0] == 'T':
            # Tabela
            table_data = item[1]
            html.append('    <div class="prawo-tabela-wrapper">')
            html.append('      <table class="prawo-tabela">')

            for row_idx, row in enumerate(table_data):
                if row_idx == 0:
                    html.append('        <thead>')
                    html.append('          <tr>')
                    for cell in row:
                        if not cell['skip']:
                            attrs = []
                            if cell['colspan'] > 1:
                                attrs.append(f'colspan="{cell["colspan"]}"')
                            if cell['rowspan'] > 1:
                                attrs.append(f'rowspan="{cell["rowspan"]}"')
                            attr_str = ' ' + ' '.join(attrs) if attrs else ''
                            html.append(f'            <th{attr_str}>{escape_html(cell["text"])}</th>')
                    html.append('          </tr>')
                    html.append('        </thead>')
                    html.append('        <tbody>')
                else:
                    html.append('          <tr>')
                    for cell in row:
                        if not cell['skip']:
                            attrs = []
                            if cell['colspan'] > 1:
                                attrs.append(f'colspan="{cell["colspan"]}"')
                            if cell['rowspan'] > 1:
                                attrs.append(f'rowspan="{cell["rowspan"]}"')
                            attr_str = ' ' + ' '.join(attrs) if attrs else ''
                            html.append(f'            <td{attr_str}>{escape_html(cell["text"])}</td>')
                    html.append('          </tr>')

            html.append('        </tbody>')
            html.append('      </table>')
            html.append('    </div>')

    html.append('  </article>')
    html.append('</div>')

    return '\n'.join(html)


def generate_rozdzial_page(rozdzial_num: str, content: list, config: dict,
                           art_to_rozdzial: dict,
                           prev_rozdzial: dict = None, next_rozdzial: dict = None,
                           footnotes_dict: dict = None,
                           xml_id_mapping: dict = None, pdf_id_mapping: dict = None) -> str:
    """Generuje stronę MD dla pojedynczego rozdziału"""

    rozdzial_config = next((r for r in config['rozdzialy'] if r['numer'] == rozdzial_num), None)
    tytul = rozdzial_config['tytul'] if rozdzial_config else ""

    # Zbieraj użyte przypisy w tym rozdziale
    used_footnotes = []

    def add_footnote_links(text, fn_ids):
        """Dodaje linki do przypisów - zarówno z footnoteReference jak i ręczne w tekście

        fn_ids może być:
        - tuple (xml_ids, sup_ids) - nowy format
        - list - stary format (traktuj jak xml_ids)
        """
        if not footnotes_dict:
            return text

        # Rozdziel źródła
        if isinstance(fn_ids, tuple) and len(fn_ids) == 2:
            xml_ids, sup_ids = fn_ids
        else:
            xml_ids = fn_ids if fn_ids else []
            sup_ids = []

        added_in_text = set()

        # 1. XML footnoteReference - mapuj przez xml_id_mapping
        for old_fn_id in xml_ids:
            fn_id = xml_id_mapping.get(old_fn_id, old_fn_id) if xml_id_mapping else old_fn_id
            if fn_id in footnotes_dict and fn_id not in added_in_text:
                # Dodaj do used_footnotes dla sekcji końcowej (bez duplikatów)
                if fn_id not in used_footnotes:
                    used_footnotes.append(fn_id)
                added_in_text.add(fn_id)
                text += f'<sup class="fn-ref"><a href="#fn-{fn_id}">[{fn_id}]</a></sup>'

        # 2. Superscript - mapuj przez pdf_id_mapping (stare PDF numery)
        for old_pdf_id in sup_ids:
            fn_id = pdf_id_mapping.get(old_pdf_id, old_pdf_id) if pdf_id_mapping else old_pdf_id
            if fn_id in footnotes_dict and fn_id not in added_in_text:
                # Dodaj do used_footnotes dla sekcji końcowej (bez duplikatów)
                if fn_id not in used_footnotes:
                    used_footnotes.append(fn_id)
                added_in_text.add(fn_id)
                text += f'<sup class="fn-ref"><a href="#fn-{fn_id}">[{fn_id}]</a></sup>'

        # 2. Wykryj ręczne numery przypisów w tekście
        # Wzorzec A: X)) -> X) z przypisem (np. "3))" gdzie drugie ) to przypis)
        def replace_double_paren(m):
            num = m.group(1)  # numer punktu (np. "3")
            # Szukamy przypisu który pasuje do kontekstu
            # Sprawdź czy następny nieużyty przypis pasuje
            for fn_id in footnotes_dict.keys():
                if fn_id not in used_footnotes and fn_id not in added_in_text:
                    used_footnotes.append(fn_id)
                    added_in_text.add(fn_id)
                    return f'{num})<sup class="fn-ref"><a href="#fn-{fn_id}">[{fn_id}]</a></sup>'
            return f'{num})'  # Usuń drugie ) jeśli przypis już dodany

        # Wzorzec B: )X) -> ) z przypisem X (np. "2b)2)" -> "2b)[2]")
        def replace_manual_fn(m):
            prefix = m.group(1)  # ")"
            fn_num = m.group(2)  # numer przypisu
            if fn_num in footnotes_dict:
                if fn_num not in used_footnotes and fn_num not in added_in_text:
                    used_footnotes.append(fn_num)
                    added_in_text.add(fn_num)
                    return f'{prefix}<sup class="fn-ref"><a href="#fn-{fn_num}">[{fn_num}]</a></sup>'
                else:
                    # Przypis już dodany przez fn_ids - usuń tylko X) z tekstu
                    return prefix
            return m.group(0)

        # Wzorzec C: X.Y) na początku tekstu -> X. z przypisem Y (np. "8.10) Treść" -> "8. Treść[10]")
        def replace_ustep_fn(m):
            ustep_num = m.group(1)  # np. "8"
            fn_num = m.group(2)     # np. "10"
            rest = m.group(3)       # reszta tekstu
            if fn_num in footnotes_dict:
                if fn_num not in used_footnotes and fn_num not in added_in_text:
                    used_footnotes.append(fn_num)
                    added_in_text.add(fn_num)
                    return f'{ustep_num}. {rest}<sup class="fn-ref"><a href="#fn-{fn_num}">[{fn_num}]</a></sup>'
                else:
                    # Przypis już dodany - usuń Y) bez dodawania linku
                    return f'{ustep_num}. {rest}'
            return f'{ustep_num}. {rest}'  # usuń Y) jeśli nie jest przypisem

        # Sprawdź wzorzec na początku: "8.10) Treść..."
        text = re.sub(r'^(\d+)\.(\d+)\)\s*(.*)$', replace_ustep_fn, text)

        # Wzorzec D: X. )Y) -> X. [Y] (ust z ręcznym przypisem po ))
        def replace_ustep_paren_fn(m):
            ustep_num = m.group(1)
            fn_num = m.group(2)
            rest = m.group(3)
            if fn_num in footnotes_dict:
                if fn_num not in used_footnotes and fn_num not in added_in_text:
                    used_footnotes.append(fn_num)
                    added_in_text.add(fn_num)
                    return f'{ustep_num}. {rest}<sup class="fn-ref"><a href="#fn-{fn_num}">[{fn_num}]</a></sup>'
                else:
                    # Przypis już dodany - usuń )Y) bez dodawania linku
                    return f'{ustep_num}. {rest}'
            return f'{ustep_num}. {rest}'

        # Wzorzec: "7. )8) Treść" lub "7.)8) Treść" -> "7. Treść[8]"
        text = re.sub(r'^(\d+)\.\s*\)(\d+)\)\s*(.*)$', replace_ustep_paren_fn, text)

        # Wzorzec E: X. ) -> X. (usuń zbędne ) po ustępie jeśli nie ma przypisu)
        text = re.sub(r'^(\d+)\.\s*\)\s+', r'\1. ', text)

        # Najpierw )X) - gdy numer przypisu jest jawny
        text = re.sub(r'(\))(\d+)\)', replace_manual_fn, text)

        # Wzorzec F: słowoX) -> słowo (usuń X) bo przypis już dodany z superscript/XML)
        # Np. "budowlane1)" -> "budowlane" (link [1] jest już dodany przez fn_ids)
        text = re.sub(r'([a-zA-ZąćęłńóśźżĄĆĘŁŃÓŚŹŻ]+)(\d+)\)', r'\1', text)

        # Usuń podwójne )) przy punktach - np. "3))" -> "3)"
        # (nadmiarowe ) pochodzi z formatowania przypisów w DOCX)
        text = re.sub(r'(\d+)\)\)', r'\1)', text)

        return text

    md = []
    md.append('---')
    md.append('hide:')
    md.append('  - navigation')
    md.append('search:')
    md.append('  boost: 2')
    md.append(f'title: "Rozdział {rozdzial_num} – {tytul}"')
    md.append('---')
    md.append('')
    md.append('<a href="../" class="prawo-powrot">← Powrót do spisu</a>')
    md.append('')
    md.append(f'# Rozdział {rozdzial_num}')
    md.append(f'## {tytul}')
    md.append('')

    # Generuj HTML z TOC dla rozdziału
    hierarchy = build_toc_hierarchy(content, config)
    toc_html = generate_toc_html(hierarchy)

    md.append('<div class="prawo-dokument">')
    md.append('  <div class="prawo-toc" id="prawo-toc">')
    md.append('    <h4>Spis treści</h4>')

    # Menu wszystkich rozdziałów (jak w WT)
    md.append('    <div class="toc-lista">')
    for r in config['rozdzialy']:
        r_num = r['numer']
        r_tytul = r['tytul']
        if r_num == rozdzial_num:
            md.append(f'      <div class="toc-rozdzial toc-simple toc-current">')
            md.append(f'        <a href="#">Rozdział {r_num} – {r_tytul}</a>')
        else:
            md.append(f'      <div class="toc-rozdzial toc-simple">')
            md.append(f'        <a href="../rozdzial-{r_num}/">Rozdział {r_num} – {r_tytul}</a>')
        md.append(f'      </div>')
    md.append('    </div>')
    md.append('  </div>')
    md.append('')
    md.append('  <article class="prawo-tresc">')

    # Treść bez TOC
    current_art = None
    skip_count = 0  # Ile elementów pominąć (dla łączenia tabel)

    for i, item in enumerate(content):
        if skip_count > 0:
            skip_count -= 1
            continue

        if item[0] == 'P':
            style, text = item[1], item[2]
            fn_ids = item[3] if len(item) > 3 else []
            text_escaped = escape_html(text)
            text_linked = add_article_links(text_escaped, art_to_rozdzial, rozdzial_num)
            text_with_fn = add_footnote_links(text_linked, fn_ids)

            par_type, num, _ = classify_paragraph(text)

            if par_type == 'rozdzial':
                # Pomiń nagłówek rozdziału (już jest w YAML)
                if i + 1 < len(content) and content[i + 1][0] == 'P':
                    next_type, _, _ = classify_paragraph(content[i + 1][2])
                    if next_type == 'tekst':
                        skip_next = True
                continue

            elif par_type == 'artykul':
                current_art = num
                art_id = f"art-{num}"
                # Wyciągnij treść artykułu (po "Art. X.")
                match = re.match(r'^Art\.\s+\d+[a-z]?\.\s*(.*)$', text, re.IGNORECASE)
                art_content = match.group(1).strip() if match else ""

                # Nagłówek artykułu
                md.append(f'    <p id="{art_id}" class="prawo-artykul" data-art="{num}"><a href="#{art_id}" class="ref-artykul">Art.&nbsp;{num}.</a></p>')

                # Treść artykułu (jeśli jest)
                if art_content:
                    content_linked = add_article_links(escape_html(art_content), art_to_rozdzial, rozdzial_num)
                    content_with_fn = add_footnote_links(content_linked, fn_ids)
                    md.append(f'    <p class="prawo-artykul-tresc">{content_with_fn}</p>')

            elif par_type == 'ustep':
                ust_id = f"art-{current_art}-ust-{num}" if current_art else f"ust-{num}"
                md.append(f'    <p class="prawo-ustep" id="{ust_id}" data-ust="{num}">{text_with_fn}</p>')

            elif par_type == 'punkt':
                pkt_id = f"art-{current_art}-pkt-{num}" if current_art else f"pkt-{num}"
                md.append(f'    <p class="prawo-punkt" id="{pkt_id}" data-pkt="{num}">{text_with_fn}</p>')

            elif par_type == 'litera':
                md.append(f'    <p class="prawo-litera" data-lit="{num}">{text_with_fn}</p>')

            elif par_type == 'tiret':
                md.append(f'    <p class="prawo-tiret">{text_with_fn}</p>')

            else:
                md.append(f'    <p class="prawo-tekst">{text_with_fn}</p>')

        elif item[0] == 'T':
            table_data = list(item[1])  # Kopia danych tabeli

            # Połącz kolejne tabele w jedną (pomiń ich nagłówki)
            next_idx = i + 1
            tables_merged = 0
            while next_idx < len(content) and content[next_idx][0] == 'T':
                next_table = content[next_idx][1]
                # Dodaj wiersze bez nagłówka (od indeksu 1)
                for row in next_table[1:]:
                    table_data.append(row)
                tables_merged += 1
                next_idx += 1
            skip_count = tables_merged  # Pomiń połączone tabele w głównej pętli

            md.append('    <div class="prawo-tabela-wrapper">')
            md.append('      <table class="prawo-tabela">')

            # Szerokości kolumn: pierwsza 70%, reszta równo
            # Oblicz rzeczywistą liczbę kolumn (uwzględniając colspan)
            if table_data:
                max_cols = 0
                for row_obj in table_data:
                    cells = row_obj['cells'] if isinstance(row_obj, dict) else row_obj
                    row_cols = sum(cell.get('colspan', 1) for cell in cells if not cell.get('skip'))
                    max_cols = max(max_cols, row_cols)

                if max_cols > 1:
                    other_width = 30 // (max_cols - 1)  # Pozostałe 30% dzielone równo
                    md.append('        <colgroup>')
                    md.append('          <col style="width: 70%">')
                    for _ in range(max_cols - 1):
                        md.append(f'          <col style="width: {other_width}%">')
                    md.append('        </colgroup>')

            for row_idx, row_obj in enumerate(table_data):
                # Obsługa nowej struktury {cells, is_unit_header} lub starej [cells]
                if isinstance(row_obj, dict):
                    row = row_obj['cells']
                    is_unit_header = row_obj.get('is_unit_header', False)
                else:
                    row = row_obj
                    is_unit_header = False

                if row_idx == 0:
                    md.append('        <thead>')
                    md.append('          <tr>')
                    for cell in row:
                        if not cell['skip']:
                            attrs = []
                            if cell['colspan'] > 1:
                                attrs.append(f'colspan="{cell["colspan"]}"')
                            attr_str = ' ' + ' '.join(attrs) if attrs else ''
                            md.append(f'            <th{attr_str}>{escape_html(cell["text"])}</th>')
                    md.append('          </tr>')
                    md.append('        </thead>')
                    md.append('        <tbody>')
                elif is_unit_header:
                    # Wiersz z jednostką - wyróżniony jako nagłówek podsekcji
                    md.append('          <tr class="tabela-jednostka">')
                    for cell in row:
                        if not cell['skip']:
                            attrs = []
                            if cell['colspan'] > 1:
                                attrs.append(f'colspan="{cell["colspan"]}"')
                            attr_str = ' ' + ' '.join(attrs) if attrs else ''
                            md.append(f'            <th{attr_str}>{escape_html(cell["text"])}</th>')
                    md.append('          </tr>')
                else:
                    md.append('          <tr>')
                    for cell in row:
                        if not cell['skip']:
                            attrs = []
                            if cell['colspan'] > 1:
                                attrs.append(f'colspan="{cell["colspan"]}"')
                            attr_str = ' ' + ' '.join(attrs) if attrs else ''
                            md.append(f'            <td{attr_str}>{escape_html(cell["text"])}</td>')
                    md.append('          </tr>')

            md.append('        </tbody>')
            md.append('      </table>')
            md.append('    </div>')

    # Sekcja przypisów na końcu rozdziału (posortowane numerycznie)
    if used_footnotes and footnotes_dict:
        md.append('')
        md.append('    <hr class="prawo-przypisy-hr">')
        md.append('    <div class="prawo-przypisy">')
        md.append('      <p class="prawo-przypisy-tytul">Przypisy</p>')
        # Sortuj numerycznie
        sorted_footnotes = sorted(set(used_footnotes), key=lambda x: int(x) if x.isdigit() else 999)
        for fn_id in sorted_footnotes:
            if fn_id in footnotes_dict:
                fn_text = escape_html(footnotes_dict[fn_id])
                md.append(f'      <p class="prawo-przypis" id="fn-{fn_id}"><sup>[{fn_id}]</sup> {fn_text}</p>')
        md.append('    </div>')

    md.append('  </article>')
    md.append('</div>')

    # Przyciski nawigacji
    md.append('')
    md.append('<div class="prawo-nav-buttons">')
    if prev_rozdzial:
        prev_num = prev_rozdzial['numer']
        prev_tytul = prev_rozdzial['tytul']
        md.append(f'  <a href="../rozdzial-{prev_num}/" class="prawo-nav-btn prawo-nav-prev">')
        md.append(f'    <span class="nav-arrow">←</span>')
        md.append(f'    <span class="nav-label">Poprzedni</span>')
        md.append(f'    <span class="nav-title">Rozdział {prev_num}. {prev_tytul}</span>')
        md.append(f'  </a>')
    else:
        md.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')

    if next_rozdzial:
        next_num = next_rozdzial['numer']
        next_tytul = next_rozdzial['tytul']
        md.append(f'  <a href="../rozdzial-{next_num}/" class="prawo-nav-btn prawo-nav-next">')
        md.append(f'    <span class="nav-label">Następny</span>')
        md.append(f'    <span class="nav-title">Rozdział {next_num}. {next_tytul}</span>')
        md.append(f'    <span class="nav-arrow">→</span>')
        md.append(f'  </a>')
    else:
        md.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')
    md.append('</div>')

    return '\n'.join(md)


def extract_metadata(doc) -> dict:
    """Wyciąga metadane z obwieszczenia (pierwsze paragrafy dokumentu)"""
    meta = {
        'dziennik': 'DZIENNIK USTAW RZECZYPOSPOLITEJ POLSKIEJ',
        'data_publikacji': '',
        'pozycja': '',
        'data_obwieszczenia': '',
        'tytul_obwieszczenia': ''
    }

    for i, para in enumerate(doc.paragraphs[:15]):
        text = para.text.strip()
        if not text:
            continue

        # Warszawa, dnia X r.
        if text.startswith('Warszawa, dnia'):
            meta['data_publikacji'] = text

        # Poz. XXX
        if text.startswith('Poz.'):
            meta['pozycja'] = text

        # z dnia X r. (data obwieszczenia)
        if text.startswith('z dnia') and 'r.' in text and i < 10:
            meta['data_obwieszczenia'] = text

        # w sprawie ogłoszenia...
        if text.startswith('w sprawie'):
            meta['tytul_obwieszczenia'] = text

    return meta


def generate_index_page(config: dict, meta: dict = None) -> str:
    """Generuje stronę główną index.md"""

    md = []
    md.append('---')
    md.append('hide:')
    md.append('  - navigation')
    md.append('search:')
    md.append('  boost: 2')
    md.append('title: "Prawo budowlane"')
    md.append('---')
    md.append('')
    md.append('<a href="../" class="prawo-powrot">← Powrót</a>')
    md.append('')
    md.append('<div class="prawo-dokument">')
    md.append('  <div class="prawo-toc" id="prawo-toc">')
    md.append('    <h4>Spis treści</h4>')
    md.append('    <div class="toc-lista">')

    for rozdzial in config['rozdzialy']:
        num = rozdzial['numer']
        tytul = rozdzial['tytul']
        md.append(f'      <div class="toc-rozdzial toc-simple">')
        md.append(f'        <a href="rozdzial-{num}/">Rozdział {num} – {tytul}</a>')
        md.append(f'      </div>')

    md.append('    </div>')
    md.append('  </div>')
    md.append('')
    md.append('  <article class="prawo-tresc">')
    md.append('    <h1 class="prawo-dzial-header">Prawo budowlane</h1>')
    md.append('    <p class="prawo-meta">')
    md.append('    Ustawa z dnia 7 lipca 1994 r.<br>')
    if meta:
        if meta.get('pozycja'):
            md.append(f'    <strong>Dz.U. {meta["pozycja"].replace("Poz.", "poz.")}</strong><br>')
        if meta.get('data_obwieszczenia'):
            md.append(f'    Tekst jednolity {meta["data_obwieszczenia"]}<br>')
    md.append('    <em>Art. 1–108 (16 Rozdziałów)</em>')
    md.append('    </p>')

    # Sekcja informacyjna o źródle - wewnątrz article
    md.append('')
    md.append('    <div class="prawo-zrodlo">')
    md.append('      <h4>Informacja o źródle i aktualności przepisów</h4>')
    md.append('      <p>Treść aktu prawnego udostępniono w celach informacyjnych i edukacyjnych.</p>')

    # Źródło z linkami
    zrodlo = config.get('zrodlo', {})
    zrodlo_links = []
    if zrodlo.get('nazwa'):
        zrodlo_links.append(zrodlo['nazwa'])
    if zrodlo.get('isap'):
        zrodlo_links.append(f'<a href="{zrodlo["isap"]}" target="_blank" rel="noopener">ISAP</a>')
    if zrodlo.get('eli'):
        zrodlo_links.append(f'<a href="{zrodlo["eli"]}" target="_blank" rel="noopener">ELI</a>')

    if zrodlo_links:
        md.append(f'      <p><strong>Źródło:</strong> {" / ".join(zrodlo_links)}</p>')

    # Link do publikacji urzędowej
    if zrodlo.get('eli'):
        md.append(f'      <p><strong>Link do publikacji urzędowej:</strong> <a href="{zrodlo["eli"]}" target="_blank" rel="noopener">{zrodlo["eli"]}</a></p>')

    # Stan prawny
    if meta and meta.get('pozycja') and meta.get('data_obwieszczenia'):
        stan = f"Dz.U. {meta['pozycja'].replace('Poz.', 'poz.')} – tekst jednolity {meta['data_obwieszczenia']}"
        md.append(f'      <p><strong>Stan prawny / wersja dokumentu:</strong> {stan}</p>')

    # Data weryfikacji (auto)
    today = date.today().strftime('%d.%m.%Y')
    md.append(f'      <p><strong>Data ostatniej weryfikacji:</strong> {today}</p>')

    md.append('      <p class="prawo-disclaimer-note">Publikowany tekst oraz materiały informacyjne nie zastępują oficjalnego tekstu aktu prawnego ogłoszonego w Dzienniku Ustaw. W przypadku stosowania przepisów należy zweryfikować ich aktualne brzmienie, obowiązywanie oraz przepisy przejściowe w oficjalnym publikatorze.</p>')
    md.append('      <p class="prawo-disclaimer-note">Komentarz architektoniczny stanowi opracowanie informacyjne i nie jest indywidualną opinią prawną ani ekspertyzą dotyczącą konkretnej inwestycji.</p>')
    md.append('    </div>')

    md.append('  </article>')
    md.append('</div>')

    return '\n'.join(md)


def main():
    print("=" * 60)
    print("KONWERTER PRAWA BUDOWLANEGO")
    print("=" * 60)
    print()

    # Wczytaj konfigurację
    print("1. Wczytywanie konfiguracji...")
    config = load_config()

    # Wczytaj dokument
    print(f"2. Wczytywanie: {DOCX_PATH}")
    doc = Document(DOCX_PATH)

    # Wyciągnij przypisy
    print("   Wyciąganie przypisów...")
    footnotes_dict, xml_id_mapping, pdf_id_mapping = extract_footnotes(DOCX_PATH)
    print(f"   Znaleziono {len(footnotes_dict)} przypisów")

    # Ekstrakcja całej treści
    print("3. Ekstrakcja treści...")
    content = extract_content(doc)
    print(f"   Wyekstrahowano {len(content)} elementów")

    # Buduj mapowanie artykuł -> rozdział
    print("4. Budowanie mapowania artykułów...")
    art_to_rozdzial = build_art_to_rozdzial_map(content)
    print(f"   Zmapowano {len(art_to_rozdzial)} artykułów")

    # Podziel na rozdziały
    print("5. Podział na rozdziały...")
    rozdzialy = split_content_by_rozdzial(content)
    print(f"   Znaleziono {len(rozdzialy)} rozdziałów")

    # Utwórz katalog wyjściowy
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Wyciągnij metadane z obwieszczenia
    meta = extract_metadata(doc)
    print(f"   Metadane: {meta.get('pozycja', '?')}, {meta.get('data_obwieszczenia', '?')}")

    # Generuj stronę główną
    print("6. Generowanie strony głównej...")
    index_md = generate_index_page(config, meta)
    index_path = OUTPUT_DIR / "index.md"
    with open(index_path, 'w', encoding='utf-8') as f:
        f.write(index_md)
    print(f"   Zapisano: {index_path}")

    # Generuj strony rozdziałów
    print("7. Generowanie stron rozdziałów...")
    rozdzial_list = config['rozdzialy']
    for i, rozdzial_config in enumerate(rozdzial_list):
        rozdzial_num = rozdzial_config['numer']
        if rozdzial_num not in rozdzialy:
            continue

        rozdzial_content = rozdzialy[rozdzial_num]

        # Poprzedni i następny rozdział
        prev_rozdzial = rozdzial_list[i - 1] if i > 0 else None
        next_rozdzial = rozdzial_list[i + 1] if i < len(rozdzial_list) - 1 else None

        rozdzial_md = generate_rozdzial_page(
            rozdzial_num, rozdzial_content, config, art_to_rozdzial,
            prev_rozdzial, next_rozdzial, footnotes_dict,
            xml_id_mapping, pdf_id_mapping
        )

        rozdzial_path = OUTPUT_DIR / f"rozdzial-{rozdzial_num}.md"
        with open(rozdzial_path, 'w', encoding='utf-8') as f:
            f.write(rozdzial_md)
        print(f"   Zapisano: rozdzial-{rozdzial_num}.md")

    print()
    print("=" * 60)
    print("GOTOWE!")
    print("=" * 60)
    print()
    print(f"Pliki wygenerowane w: {OUTPUT_DIR}")
    print(f"Utworzono {len(rozdzialy) + 1} plików (index + {len(rozdzialy)} rozdziałów)")


if __name__ == "__main__":
    main()
