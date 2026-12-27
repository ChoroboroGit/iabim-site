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
import yaml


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
    """Wyodrębnia dane tabeli z obsługą scalania komórek"""
    rows_data = []
    for row in table.rows:
        row_data = []
        for cell in row.cells:
            tc = cell._tc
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
        rows_data.append(row_data)
    return rows_data


# Ścieżki
SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / "config" / "prawo_budowlane.yaml"
DOCX_PATH = SCRIPT_DIR / "D19940414Lj.pdf.docx"
OUTPUT_DIR = SCRIPT_DIR.parent / "docs" / "prawo" / "prawo-budowlane"


def load_config():
    """Wczytuje konfigurację YAML"""
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def extract_content(doc, start_art=None, end_art=None):
    """Ekstrakcja treści z DOCX - artykuły, ustępy, punkty, litery"""
    content = []
    in_range = start_art is None  # Jeśli brak zakresu, bierz wszystko

    ustep_counter = 0
    punkt_counter = 0
    expecting_points = False
    previous_text = ""
    current_art_num = None

    for element in doc.element.body:
        if element.tag.endswith('p'):
            para = Paragraph(element, doc)
            text = para.text.strip()

            if not text:
                continue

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
                        expecting_points = False
                        content.append(('P', style, f'Art. {art_num}.'))
                        if art_text:
                            content.append(('P', style, f'{ust_num} {art_text}'))
                            previous_text = art_text
                        else:
                            previous_text = ""
                    else:
                        # Art. X. Treść... (bez ustępu)
                        ustep_counter = 0
                        punkt_counter = 0
                        expecting_points = False
                        content.append(('P', style, text))
                        previous_text = art_text if art_text else text
                    continue

                # Sprawdź czy ma już numer w tekście
                has_ustep = re.match(r'^(\d+)\.\s+', text)
                has_punkt = re.match(r'^(\d+)\)\s+', text)
                has_litera = re.match(r'^([a-z])\)\s+', text)

                # Ustęp z numerem w tekście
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

                # Sprawdź czy paragraf jest częścią listy numerowanej
                is_list, level = get_list_info(para)

                if is_list and current_art_num:
                    # Jeśli poprzedni tekst kończył się dwukropkiem
                    if previous_text.rstrip().endswith(':'):
                        expecting_points = True
                        punkt_counter = 0

                    if expecting_points:
                        punkt_counter += 1
                        text = f'{punkt_counter}) {text}'
                    else:
                        ustep_counter += 1
                        punkt_counter = 0
                        text = f'{ustep_counter}. {text}'

                content.append(('P', style, text))
                previous_text = text

        elif element.tag.endswith('tbl') and in_range:
            table = Table(element, doc)
            table_data = get_table_with_spans(table)
            content.append(('T', table_data))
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

    # Punkt: 1) Treść...
    match = re.match(r'^(\d+)\)\s+(.+)', text)
    if match:
        return ('punkt', match.group(1), text)

    # Litera: a) Treść...
    match = re.match(r'^([a-z])\)\s+(.+)', text)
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

    for item in content:
        if item[0] == 'P':
            par_type, num, _ = classify_paragraph(item[2])
            if par_type == 'rozdzial':
                if current_rozdzial:
                    rozdzialy[current_rozdzial] = current_content
                current_rozdzial = num
                current_content = [item]
                continue

        current_content.append(item)

    if current_rozdzial:
        rozdzialy[current_rozdzial] = current_content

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
                           prev_rozdzial: dict = None, next_rozdzial: dict = None) -> str:
    """Generuje stronę MD dla pojedynczego rozdziału"""

    rozdzial_config = next((r for r in config['rozdzialy'] if r['numer'] == rozdzial_num), None)
    tytul = rozdzial_config['tytul'] if rozdzial_config else ""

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
    skip_next = False

    for i, item in enumerate(content):
        if skip_next:
            skip_next = False
            continue

        if item[0] == 'P':
            style, text = item[1], item[2]
            text_escaped = escape_html(text)
            text_linked = add_article_links(text_escaped, art_to_rozdzial, rozdzial_num)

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
                    md.append(f'    <p class="prawo-artykul-tresc">{content_linked}</p>')

            elif par_type == 'ustep':
                ust_id = f"art-{current_art}-ust-{num}" if current_art else f"ust-{num}"
                md.append(f'    <p class="prawo-ustep" id="{ust_id}" data-ust="{num}">{text_linked}</p>')

            elif par_type == 'punkt':
                pkt_id = f"art-{current_art}-pkt-{num}" if current_art else f"pkt-{num}"
                md.append(f'    <p class="prawo-punkt" id="{pkt_id}" data-pkt="{num}">{text_linked}</p>')

            elif par_type == 'litera':
                md.append(f'    <p class="prawo-litera" data-lit="{num}">{text_linked}</p>')

            elif par_type == 'tiret':
                md.append(f'    <p class="prawo-tiret">{text_linked}</p>')

            else:
                md.append(f'    <p class="prawo-tekst">{text_linked}</p>')

        elif item[0] == 'T':
            table_data = item[1]
            md.append('    <div class="prawo-tabela-wrapper">')
            md.append('      <table class="prawo-tabela">')

            for row_idx, row in enumerate(table_data):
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
        md.append(f'    <span class="nav-title">Rozdział {prev_num}</span>')
        md.append(f'  </a>')
    else:
        md.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')

    if next_rozdzial:
        next_num = next_rozdzial['numer']
        next_tytul = next_rozdzial['tytul']
        md.append(f'  <a href="../rozdzial-{next_num}/" class="prawo-nav-btn prawo-nav-next">')
        md.append(f'    <span class="nav-label">Następny</span>')
        md.append(f'    <span class="nav-title">Rozdział {next_num}</span>')
        md.append(f'    <span class="nav-arrow">→</span>')
        md.append(f'  </a>')
    else:
        md.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')
    md.append('</div>')

    return '\n'.join(md)


def generate_index_page(config: dict) -> str:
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
    md.append('    <em>Art. 1–108 (16 Rozdziałów)</em>')
    md.append('    </p>')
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

    # Generuj stronę główną
    print("6. Generowanie strony głównej...")
    index_md = generate_index_page(config)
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
            prev_rozdzial, next_rozdzial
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
