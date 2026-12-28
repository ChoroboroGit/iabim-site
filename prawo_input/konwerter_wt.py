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
import os
from pathlib import Path
from PIL import Image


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


def omml_to_latex(element):
    """Konwertuje OMML (Office Math) do LaTeX."""
    ns = {'m': 'http://schemas.openxmlformats.org/officeDocument/2006/math'}

    def parse_element(el):
        tag = el.tag.split('}')[-1] if '}' in el.tag else el.tag

        # Tekst matematyczny
        if tag == 't':
            return el.text or ''

        # Ułamek: m:f zawiera m:num (licznik) i m:den (mianownik)
        if tag == 'f':
            num = el.find('m:num', ns)
            den = el.find('m:den', ns)
            num_tex = parse_children(num) if num is not None else ''
            den_tex = parse_children(den) if den is not None else ''
            return f'\\frac{{{num_tex}}}{{{den_tex}}}'

        # Indeks górny: m:sSup
        if tag == 'sSup':
            base = el.find('m:e', ns)
            sup = el.find('m:sup', ns)
            base_tex = parse_children(base) if base is not None else ''
            sup_tex = parse_children(sup) if sup is not None else ''
            return f'{base_tex}^{{{sup_tex}}}'

        # Indeks dolny: m:sSub
        if tag == 'sSub':
            base = el.find('m:e', ns)
            sub = el.find('m:sub', ns)
            base_tex = parse_children(base) if base is not None else ''
            sub_tex = parse_children(sub) if sub is not None else ''
            return f'{base_tex}_{{{sub_tex}}}'

        # Delimiter (nawias) - dodaj nawiasy
        if tag == 'd':
            inner = parse_children(el)
            return f'({inner})'

        # Nawias/ramka - ignoruj, weź zawartość
        if tag in ('borderBox', 'oMath', 'oMathPara', 'e', 'num', 'den', 'sup', 'sub'):
            return parse_children(el)

        # Domyślnie - parsuj dzieci
        return parse_children(el)

    def parse_children(el):
        result = []
        for child in el:
            result.append(parse_element(child))
        return ''.join(result)

    latex = parse_element(element)
    # Zamień znaki specjalne
    latex = latex.replace('⋅', ' \\cdot ')
    latex = latex.replace('Δ', '\\Delta ')
    return latex

DOCX_PATH = Path(__file__).parent / "D20261579.docx"
OUTPUT_DIR = Path(__file__).parent.parent / "docs" / "prawo"
IMG_DIR = OUTPUT_DIR / "warunki-techniczne" / "img"

# Rozmiary obrazów per załącznik/grupa
IMG_SIZES = {
    'zal2_aks_wid': 505,  # Załącznik 2: Aksonometria, Widok
    'zal2_rys': 756,       # Załącznik 2: Rys 1,2,3
    'zal456': 545,         # Załączniki 4,5,6
    'zal11': 550,          # Załącznik 11: Rys 1,2 (500 + 10%)
    'legenda': 828,        # Załączniki 11, 12, 13: Legenda (900 - 8%)
    'default': 500        # Załącznik 3 i pozostałe
}

# Mapowanie nazw plików na grupy rozmiarów
IMG_SIZE_GROUPS = {
    'other-02': 'zal2_aks_wid', 'other-03': 'zal2_aks_wid',
    'other-04': 'zal2_aks_wid', 'other-05': 'zal2_aks_wid',
    'other-06': 'zal2_aks_wid', 'other-07': 'zal2_aks_wid',
    'rys-01': 'zal2_rys', 'rys-02': 'zal2_rys', 'rys-03': 'zal2_rys',
    'rys-01-3': 'zal456', 'rys-02-3': 'zal456', 'rys-03-3': 'zal456',
    'rys-04-2': 'zal456', 'other-08': 'zal456', 'other-09': 'zal456',
    'rys-01-5': 'zal11', 'rys-02-5': 'zal11',  # Załącznik 11: Rys 1,2
    'rys-01-6': 'legenda',  # Załącznik 12: Legenda
    'other-11': 'legenda',  # Załącznik 11: Legenda
    'other-12': 'legenda',  # Załącznik 13: Legenda
}

# Obrazy bez autocrop (wzory matematyczne, schematy)
IMG_NO_AUTOCROP = ['other-10']  # Załącznik 7: wzór a=...

# Justowanie obrazów w układzie 2-kolumnowym per załącznik
# Wartości: 'left', 'center', 'right'
IMG_ALIGN = {
    '2': 'center',   # Załącznik 2: Aksonometria/Widok - środek
    '3': 'left',     # Załącznik 3: lewa
    '4': 'left',     # Załącznik 4: lewa
    '5': 'left',     # Załącznik 5: lewa
    '6': 'left',     # Załącznik 6: lewa
    '11': 'left',    # Załącznik 11: lewa (jak 3,4,5)
    '12': 'left',    # Załącznik 12: lewa (jak 3,4,5,11)
    'default': 'left'
}


def autocrop_whitespace(img, margin=8, threshold=250):
    """Przycina białe marginesy z obrazu, zachowując margines."""
    if img.mode != 'RGB':
        img = img.convert('RGB')
    pixels = img.load()
    width, height = img.size
    left, top, right, bottom = width, height, 0, 0
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]
            if r < threshold or g < threshold or b < threshold:
                left = min(left, x)
                top = min(top, y)
                right = max(right, x)
                bottom = max(bottom, y)
    left = max(0, left - margin)
    top = max(0, top - margin)
    right = min(width, right + margin)
    bottom = min(height, bottom + margin)
    if right > left and bottom > top:
        return img.crop((left, top, right, bottom))
    return img


def extract_and_convert_images(doc, img_dir):
    """
    Ekstrahuje obrazy z DOCX, konwertuje do WebP i zwraca mapowanie embed_id -> filename.
    """
    img_dir = Path(img_dir)
    img_dir.mkdir(parents=True, exist_ok=True)

    # Mapuj embed_id na dane obrazu
    embed_to_image = {}
    for rel_id, rel in doc.part.rels.items():
        if 'image' in rel.reltype:
            embed_to_image[rel_id] = rel.target_part

    # Zbierz elementy z kontekstem dla nazewnictwa
    elements = []
    for element in doc.element.body:
        if element.tag.endswith('p'):
            drawings = element.findall('.//' + qn('w:drawing'))
            blips = element.findall('.//' + qn('a:blip'))
            texts = element.findall('.//' + qn('w:t'))
            text = ''.join(t.text or '' for t in texts).strip()

            embed_ids = []
            for blip in blips:
                embed = blip.get(qn('r:embed'))
                if embed:
                    embed_ids.append(embed)

            elements.append({
                'text': text,
                'has_img': len(drawings) > 0,
                'embed_ids': embed_ids
            })

    # Ekstrahuj obrazy z sensownym nazewnictwem
    embed_to_filename = {}
    used_names = set()
    img_counter = 0

    for i, el in enumerate(elements):
        if el['has_img'] and el['embed_ids']:
            prev_text = elements[i-1]['text'] if i > 0 else ''

            # Znajdz Rys. w nastepnych elementach
            rys_num = None
            for j in range(1, 5):
                if i+j < len(elements):
                    next_text = elements[i+j]['text']
                    match = re.match(r'Rys\.\s*(\d+)', next_text)
                    if match:
                        rys_num = match.group(1).zfill(2)
                        break

            # Okresl nazwe
            if 'Aksonometria' in prev_text and rys_num:
                name_base = f'rys-{rys_num}-aksonometria'
            elif 'Widok' in prev_text and rys_num:
                name_base = f'rys-{rys_num}-widok'
            elif rys_num:
                name_base = f'rys-{rys_num}'
            else:
                img_counter += 1
                name_base = f'other-{str(img_counter).zfill(2)}'

            # Unikaj duplikatow
            final_name = name_base
            counter = 1
            while final_name in used_names:
                counter += 1
                final_name = f'{name_base}-{counter}'
            used_names.add(final_name)

            # Zapisz i konwertuj obraz
            for embed_id in el['embed_ids']:
                if embed_id in embed_to_image:
                    img_part = embed_to_image[embed_id]
                    webp_filename = f'{final_name}.webp'
                    webp_path = img_dir / webp_filename

                    # Konwertuj do WebP z crop i resize
                    try:
                        from io import BytesIO
                        img = Image.open(BytesIO(img_part.blob))
                        # Konwertuj z białym tłem (dla przezroczystych wzorów)
                        if img.mode == 'RGBA':
                            bg = Image.new('RGB', img.size, (255, 255, 255))
                            bg.paste(img, mask=img.split()[3])
                            img = bg
                        elif img.mode == 'P':
                            img = img.convert('RGBA')
                            bg = Image.new('RGB', img.size, (255, 255, 255))
                            bg.paste(img, mask=img.split()[3])
                            img = bg
                        elif img.mode != 'RGB':
                            img = img.convert('RGB')

                        # Crop białych marginesów (pomiń wzory matematyczne)
                        if final_name not in IMG_NO_AUTOCROP:
                            img = autocrop_whitespace(img)

                        # Resize do docelowej szerokości
                        group = IMG_SIZE_GROUPS.get(final_name, 'default')
                        target_w = IMG_SIZES.get(group, IMG_SIZES['default'])
                        w, h = img.size
                        new_h = int(h * target_w / w)
                        img = img.resize((target_w, new_h), Image.LANCZOS)

                        img.save(webp_path, 'WEBP', quality=85, method=6)
                        embed_to_filename[embed_id] = webp_filename
                    except Exception as e:
                        print(f"    Błąd konwersji obrazu: {e}")

    return embed_to_filename


def get_table_with_spans(table):
    """
    Pobiera dane z tabeli DOCX z obsługą scalonych komórek (colspan/rowspan).
    Zwraca listę wierszy, gdzie każda komórka to dict: {text, colspan, rowspan, skip}
    """
    rows_data = []
    # Mapa do śledzenia vMerge: {col_idx: remaining_rows}
    vmerge_map = {}

    for row_idx, row in enumerate(table.rows):
        row_data = []
        col_idx = 0
        processed_tcs = set()  # Śledzenie już przetworzonych komórek XML

        for cell in row.cells:
            tc = cell._tc
            # Pomiń duplikaty (python-docx zwraca tę samą komórkę wielokrotnie dla colspan)
            if id(tc) in processed_tcs:
                continue
            processed_tcs.add(id(tc))

            # Pomiń kolumny zajęte przez vMerge z poprzednich wierszy
            while col_idx in vmerge_map and vmerge_map[col_idx] > 0:
                row_data.append({'text': '', 'colspan': 1, 'rowspan': 1, 'skip': True})
                vmerge_map[col_idx] -= 1
                if vmerge_map[col_idx] == 0:
                    del vmerge_map[col_idx]
                col_idx += 1

            cell_text = cell.text.strip()
            # Jeśli tekst to tylko cyfry (Lp.) - usuń wszystkie whitespace
            cell_text_no_ws = ''.join(cell_text.split())
            if cell_text_no_ws.isdigit():
                cell_text = cell_text_no_ws
            tcPr = tc.find(qn('w:tcPr'))

            # Sprawdź gridSpan (colspan)
            colspan = 1
            if tcPr is not None:
                gridSpan = tcPr.find(qn('w:gridSpan'))
                if gridSpan is not None:
                    colspan = int(gridSpan.get(qn('w:val'), 1))

            # Sprawdź vMerge (rowspan)
            rowspan = 1
            is_vmerge_continue = False
            if tcPr is not None:
                vMerge = tcPr.find(qn('w:vMerge'))
                if vMerge is not None:
                    val = vMerge.get(qn('w:val'), '')
                    if val == 'restart':
                        # Początek scalenia - policz ile wierszy
                        rowspan = 1
                        for future_row_idx in range(row_idx + 1, len(table.rows)):
                            future_cell = None
                            future_col = 0
                            for fc in table.rows[future_row_idx].cells:
                                if future_col == col_idx:
                                    future_cell = fc
                                    break
                                fc_tc = fc._tc
                                fc_tcPr = fc_tc.find(qn('w:tcPr'))
                                fc_gridSpan = 1
                                if fc_tcPr is not None:
                                    gs = fc_tcPr.find(qn('w:gridSpan'))
                                    if gs is not None:
                                        fc_gridSpan = int(gs.get(qn('w:val'), 1))
                                future_col += fc_gridSpan

                            if future_cell is None:
                                break
                            fc_tc = future_cell._tc
                            fc_tcPr = fc_tc.find(qn('w:tcPr'))
                            if fc_tcPr is not None:
                                fc_vMerge = fc_tcPr.find(qn('w:vMerge'))
                                if fc_vMerge is not None and fc_vMerge.get(qn('w:val'), '') != 'restart':
                                    rowspan += 1
                                else:
                                    break
                            else:
                                break
                        # Zapisz do mapy vmerge
                        if rowspan > 1:
                            vmerge_map[col_idx] = rowspan - 1
                    else:
                        # Kontynuacja scalenia - pomiń tę komórkę
                        is_vmerge_continue = True

            if is_vmerge_continue:
                row_data.append({'text': '', 'colspan': colspan, 'rowspan': 1, 'skip': True})
            else:
                row_data.append({'text': cell_text, 'colspan': colspan, 'rowspan': rowspan, 'skip': False})

            col_idx += colspan

        # Uzupełnij pozostałe vmerge na końcu wiersza
        while col_idx in vmerge_map and vmerge_map[col_idx] > 0:
            row_data.append({'text': '', 'colspan': 1, 'rowspan': 1, 'skip': True})
            vmerge_map[col_idx] -= 1
            if vmerge_map[col_idx] == 0:
                del vmerge_map[col_idx]
            col_idx += 1

        rows_data.append(row_data)

    return rows_data


def get_merged_cell_text(table):
    """Stara funkcja - zachowana dla kompatybilności, używa nowej implementacji"""
    table_data = get_table_with_spans(table)
    # Konwertuj na prosty format (lista list tekstów) - bez colspan/rowspan
    simple_rows = []
    for row in table_data:
        simple_row = [cell['text'] for cell in row if not cell['skip']]
        if simple_row:
            simple_rows.append(simple_row)
    return simple_rows


def extract_range(doc, start_par: int, end_par: int, embed_to_filename=None):
    """Ekstrahuje zawartość od § start do § end"""
    in_range = False
    content = []
    current_par_num = None
    ustep_counter = 0
    punkt_counter = 0
    expecting_points = False  # Flaga: po dwukropku oczekujemy podpunktów
    previous_text = ""
    embed_to_filename = embed_to_filename or {}

    # Obsługa wielopoziomowych list w załącznikach
    in_zalacznik = False
    zal_level_counters = [0, 0, 0, 0]  # Liczniki dla poziomów L0, L1, L2, L3
    zal_prev_level = -1
    zal_colon_level = -1  # Poziom na którym był dwukropek (dla podpunktów)

    for element in doc.element.body:
        if element.tag.endswith('p'):
            para = Paragraph(element, doc)
            text = para.text.strip()

            # Sprawdź czy paragraf zawiera obraz
            if in_range:
                blips = element.findall('.//' + qn('a:blip'))
                for blip in blips:
                    embed_id = blip.get(qn('r:embed'))
                    if embed_id and embed_id in embed_to_filename:
                        content.append(('IMG', embed_to_filename[embed_id]))

                # Sprawdź czy paragraf zawiera równanie OMML
                omath = element.find('.//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMathPara')
                if omath is None:
                    omath = element.find('.//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath')
                if omath is not None:
                    latex = omml_to_latex(omath)
                    if latex.strip():
                        content.append(('MATH', latex))

            # Szukaj początku zakresu
            if not in_range and (text.startswith(f"§ {start_par}.") or text.startswith(f"§ {start_par} ")):
                in_range = True

            # Szukaj końca zakresu
            if in_range and (text.startswith(f"§ {end_par}.") or text.startswith(f"§ {end_par} ")):
                break

            if in_range and text:
                style = para.style.name if para.style else ""

                # Wykryj wejście do załącznika
                zal_match = re.match(r'^Załącznik\s+nr\s+(\d+)\s*$', text)
                if zal_match:
                    in_zalacznik = True
                    zal_level_counters = [0, 0, 0, 0]  # Reset liczników
                    zal_prev_level = -1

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

                # Sprawdź czy paragraf jest częścią listy numerowanej
                is_list, level = get_list_info(para)

                # Sprawdź czy ma już numer w tekście
                # Numer wielopoziomowy: 1.2.3. lub 2.3.4. (w załącznikach)
                has_multilevel = re.match(r'^(\d+)\.(\d+)(?:\.(\d+))?(?:\.(\d+))?\.\s+', text)
                has_ustep = re.match(r'^(\d+)\.\s+', text)
                has_punkt = re.match(r'^(\d+)\)\s+', text)
                has_litera = re.match(r'^([a-z])\)\s+', text)

                # Numer wielopoziomowy w tekście - synchronizuj liczniki (w załącznikach)
                if has_multilevel and in_zalacznik:
                    zal_level_counters[0] = int(has_multilevel.group(1))
                    zal_level_counters[1] = int(has_multilevel.group(2))
                    zal_level_counters[2] = int(has_multilevel.group(3)) if has_multilevel.group(3) else 0
                    zal_level_counters[3] = int(has_multilevel.group(4)) if has_multilevel.group(4) else 0
                    # Zapamiętaj poziom listy (dla śledzenia dwukropków)
                    if is_list:
                        zal_prev_level = level
                    content.append(('P', style, text))
                    previous_text = text
                    continue

                # Ustęp z numerem w tekście - zamyka listę podpunktów
                if has_ustep:
                    ustep_counter = int(has_ustep.group(1))
                    punkt_counter = 0
                    expecting_points = False
                    # W załącznikach: synchronizuj licznik główny z numerem w tekście
                    if in_zalacznik:
                        zal_level_counters[0] = int(has_ustep.group(1))
                        zal_level_counters[1] = 0
                        zal_level_counters[2] = 0
                        zal_level_counters[3] = 0
                    content.append(('P', style, text))
                    previous_text = text
                    continue

                # Punkt lub litera już w tekście
                if has_punkt or has_litera:
                    content.append(('P', style, text))
                    previous_text = text
                    continue

                # W załącznikach: wielopoziomowa numeracja na podstawie poziomów listy
                if is_list and in_zalacznik:
                    # Sprawdź czy poprzedni tekst kończył się dwukropkiem
                    if previous_text.rstrip().endswith(':'):
                        expecting_points = True
                        zal_colon_level = zal_prev_level  # Zapamiętaj poziom elementu z dwukropkiem
                        punkt_counter = 0

                    # Podpunkty po dwukropku - na innym poziomie niż element z dwukropkiem
                    # (może być wyższy LUB niższy, zależnie od struktury DOCX)
                    if expecting_points and level != zal_colon_level:
                        punkt_counter += 1
                        text = f'{punkt_counter}) {text}'
                    else:
                        # Wyłącz tryb podpunktów gdy wracamy do tego samego poziomu
                        expecting_points = False
                        # Aktualizuj liczniki na podstawie poziomu
                        if level == 0:
                            zal_level_counters[0] += 1
                            zal_level_counters[1] = 0
                            zal_level_counters[2] = 0
                            zal_level_counters[3] = 0
                            text = f'{zal_level_counters[0]}. {text}'
                        elif level == 1:
                            zal_level_counters[1] += 1
                            zal_level_counters[2] = 0
                            zal_level_counters[3] = 0
                            text = f'{zal_level_counters[0]}.{zal_level_counters[1]}. {text}'
                        elif level == 2:
                            zal_level_counters[2] += 1
                            zal_level_counters[3] = 0
                            text = f'{zal_level_counters[0]}.{zal_level_counters[1]}.{zal_level_counters[2]}. {text}'
                        elif level >= 3:
                            zal_level_counters[3] += 1
                            text = f'{zal_level_counters[0]}.{zal_level_counters[1]}.{zal_level_counters[2]}.{zal_level_counters[3]}. {text}'
                    # Zapamiętaj poziom listy (dla śledzenia dwukropków)
                    zal_prev_level = level

                elif is_list and current_par_num:
                    # Poza załącznikami: obecna logika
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
            table_data = get_table_with_spans(table)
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

    # Załącznik nr X
    match = re.match(r'^Załącznik\s+nr\s+(\d+)\s*$', text)
    if match:
        return ('zalacznik', match.group(1), text)

    return ('tekst', None, text)


def add_paragraph_links(text: str, par_to_dzial: dict = None, current_dzial: str = None) -> str:
    """Zamienia odwołania do paragrafów na linki z dokładnym wskazaniem ustępu/punktu"""

    def build_link(m):
        par_num = m.group(1)
        ust_match = m.group(2)  # " ust. X" lub None
        pkt_match = m.group(3)  # " pkt X" lub None

        # Buduj href z dokładnym ID
        anchor = f"par-{par_num}"
        if ust_match:
            ust_num = re.search(r'\d+', ust_match).group()
            anchor += f"-ust-{ust_num}"
        if pkt_match:
            pkt_num = re.search(r'\d+', pkt_match).group()
            anchor += f"-pkt-{pkt_num}"

        # Sprawdź czy link międzyplikowy
        if par_to_dzial and current_dzial:
            target_dzial = par_to_dzial.get(par_num)
            if target_dzial and target_dzial != current_dzial:
                # Link do innego działu (względny z ../)
                href = f"../dzial-{target_dzial}/#{anchor}"
            else:
                href = f"#{anchor}"
        else:
            href = f"#{anchor}"

        # Buduj tekst wyświetlany
        display = f"§&nbsp;{par_num}"
        if ust_match:
            display += ust_match
        if pkt_match:
            display += pkt_match

        return f'<a href="{href}" class="ref-paragraf">{display}</a>'

    text = re.sub(
        r'§\s*(\d+)(\s+ust\.\s*\d+)?(\s+pkt\s*\d+)?',
        build_link,
        text
    )
    return text


# Mapowanie numeru rzymskiego na arabski
ROMAN_TO_ARAB = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6,
                 'VII': 7, 'VIII': 8, 'IX': 9, 'X': 10, 'XI': 11, 'XII': 12, 'XIII': 13}


def build_par_to_dzial_map(content: list) -> dict:
    """Buduje mapowanie paragraf -> numer działu (rzymski)"""
    par_map = {}
    current_dzial = None

    for item in content:
        if item[0] != 'P':
            continue
        text = item[2]
        par_type, num, _ = classify_paragraph(text)

        if par_type == 'dzial':
            current_dzial = num
        elif par_type == 'paragraf' and current_dzial:
            par_map[num] = current_dzial
        elif par_type == 'paragraf' and not current_dzial:
            par_map[num] = 'I'  # Paragrafy przed pierwszym działem -> DZIAŁ I

    return par_map


def split_content_by_dzial(content: list) -> dict:
    """Dzieli content na słownik {numer_dzialu: [content]}"""
    dzialy = {}
    current_dzial = None
    current_content = []

    for item in content:
        if item[0] == 'P':
            par_type, num, _ = classify_paragraph(item[2])
            if par_type == 'dzial':
                # Zapisz poprzedni dział
                if current_dzial:
                    dzialy[current_dzial] = current_content
                elif current_content:
                    # Paragrafy przed pierwszym działem -> DZIAŁ I
                    dzialy['I'] = current_content
                current_dzial = num
                current_content = [item]
                continue

        current_content.append(item)

    # Zapisz ostatni dział
    if current_dzial:
        dzialy[current_dzial] = current_content

    return dzialy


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

        elif par_type == 'zalacznik':
            # Załącznik - traktuj jak rozdział
            tytul = ""
            if i + 1 < len(content) and content[i + 1][0] == 'P':
                next_text = content[i + 1][2]
                next_type, _, _ = classify_paragraph(next_text)
                if next_type == 'tekst':
                    tytul = next_text
            current_rozdzial = {'num': f'zal-{num}', 'tytul': tytul, 'paragrafy': [], 'is_zalacznik': True, 'zal_num': num}
            if current_dzial:
                current_dzial['rozdzialy'].append(current_rozdzial)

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
    """Generuje HTML - zwijane menu z details/summary"""
    toc = []
    toc.append('    <div class="toc-lista">')

    for dzial in hierarchy:
        if dzial['num']:
            dzial_id = f"dzial-{dzial['num']}"
            dzial_label = f"DZIAŁ {dzial['num']}"
            if dzial['tytul']:
                dzial_label += f" – {dzial['tytul']}"

            # Sprawdź czy dział ma rozdziały
            has_rozdzialy = any(r['num'] for r in dzial['rozdzialy'])

            # Jeśli brak rozdziałów - prosty link bez rozwijania
            if not has_rozdzialy:
                toc.append(f'      <div class="toc-dzial toc-simple">')
                toc.append(f'        <a href="#{dzial_id}">{dzial_label}</a>')
                toc.append(f'      </div>')
            else:
                toc.append(f'      <details class="toc-dzial">')
                toc.append(f'        <summary><a href="#{dzial_id}">{dzial_label}</a></summary>')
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
                toc.append(f'      </details>')

    toc.append('    </div>')
    return '\n'.join(toc)


def content_to_html(content: list, title: str = "Warunki Techniczne",
                    par_to_dzial: dict = None, current_dzial_num: str = None,
                    include_toc: bool = True) -> str:
    """Konwertuje zawartość do HTML zgodnego ze stylem strony"""

    html = []

    if include_toc:
        # Buduj hierarchię dla spisu treści
        hierarchy = build_toc_hierarchy(content)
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

    current_par = None
    current_dzial = current_dzial_num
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
            text_linked = add_paragraph_links(text_escaped, par_to_dzial, current_dzial)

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
                # Usuń kropkę po numerze paragrafu i zbuduj link
                par_match = re.match(r'^§\s*(\d+)\.\s*(.*)$', text)
                if par_match:
                    par_content = par_match.group(2)
                    # Sprawdź czy treść zaczyna się od numeru ustępu
                    if par_content and not re.match(r'^\d+\.\s+', par_content):
                        # Paragraf bez punktacji - numer w osobnej linii
                        html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}"><a href="#par-{num}" class="ref-paragraf">§&nbsp;{num}</a></h3>')
                        par_content_linked = add_paragraph_links(escape_html(par_content), par_to_dzial, current_dzial)
                        html.append(f'    <p class="prawo-paragraf-tresc">{par_content_linked}</p>')
                    elif par_content:
                        par_content_linked = add_paragraph_links(escape_html(par_content), par_to_dzial, current_dzial)
                        html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}"><a href="#par-{num}" class="ref-paragraf">§&nbsp;{num}</a> {par_content_linked}</h3>')
                    else:
                        html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}"><a href="#par-{num}" class="ref-paragraf">§&nbsp;{num}</a></h3>')
                else:
                    html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}">{text_linked}</h3>')

            elif par_type == 'ustep':
                ust_id = f'par-{current_par}-ust-{num}' if current_par else f'ust-{num}'
                html.append(f'    <p class="prawo-ustep" id="{ust_id}" data-ust="{num}">{text_linked}</p>')

            elif par_type == 'punkt':
                pkt_id = f'par-{current_par}-pkt-{num}' if current_par else f'pkt-{num}'
                html.append(f'    <p class="prawo-punkt" id="{pkt_id}" data-pkt="{num}">{text_linked}</p>')

            elif par_type == 'litera':
                lit_id = f'par-{current_par}-lit-{num}' if current_par else f'lit-{num}'
                html.append(f'    <p class="prawo-litera" id="{lit_id}" data-lit="{num}">{text_linked}</p>')

            elif par_type == 'tiret':
                html.append(f'    <p class="prawo-tiret">{text_linked}</p>')

            else:
                html.append(f'    <p class="prawo-tekst">{text_linked}</p>')

        elif item[0] == 'IMG':
            img_filename = item[1]
            html.append(f'    <figure class="prawo-rysunek">')
            html.append(f'      <img src="../img/{img_filename}" alt="{img_filename}" loading="lazy">')
            html.append(f'    </figure>')

        elif item[0] == 'MATH':
            latex = item[1]
            html.append(f'    <p class="prawo-wzor">$${latex}$$</p>')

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
                if cell.get('skip', False):
                    continue
                cell_text = cell.get('text', '') if isinstance(cell, dict) else cell
                cell_escaped = escape_html(cell_text).replace('\n', ' ')
                colspan = cell.get('colspan', 1) if isinstance(cell, dict) else 1
                rowspan = cell.get('rowspan', 1) if isinstance(cell, dict) else 1
                attrs = ''
                if colspan > 1:
                    attrs += f' colspan="{colspan}"'
                if rowspan > 1:
                    attrs += f' rowspan="{rowspan}"'
                html.append(f'            <th{attrs}>{cell_escaped}</th>')
            html.append('          </tr>')
            html.append('        </thead>')

            # Pozostałe wiersze
            html.append('        <tbody>')
            for row in table_data[1:]:
                html.append('          <tr>')
                for cell in row:
                    if cell.get('skip', False):
                        continue
                    cell_text = cell.get('text', '') if isinstance(cell, dict) else cell
                    cell_escaped = escape_html(cell_text).replace('\n', ' ')
                    colspan = cell.get('colspan', 1) if isinstance(cell, dict) else 1
                    rowspan = cell.get('rowspan', 1) if isinstance(cell, dict) else 1
                    attrs = ''
                    if colspan > 1:
                        attrs += f' colspan="{colspan}"'
                    if rowspan > 1:
                        attrs += f' rowspan="{rowspan}"'
                    html.append(f'            <td{attrs}>{cell_escaped}</td>')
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


def get_dzial_keywords(dzial_num: str, dzial_tytul: str, hierarchy: list) -> str:
    """Generuje słowa kluczowe dla działu na podstawie rozdziałów"""
    for dzial in hierarchy:
        if dzial['num'] == dzial_num:
            rozdzialy = [r['tytul'] for r in dzial['rozdzialy'] if r['num'] and r['tytul']]
            if rozdzialy:
                # Skróć do max 3 rozdziałów
                keywords = ', '.join(rozdzialy[:3])
                if len(rozdzialy) > 3:
                    keywords += ' i inne'
                return keywords
    return dzial_tytul


def get_dzial_par_range(dzial_num: str, hierarchy: list) -> str:
    """Zwraca zakres paragrafów dla działu"""
    for dzial in hierarchy:
        if dzial['num'] == dzial_num:
            all_pars = []
            for r in dzial['rozdzialy']:
                all_pars.extend(r['paragrafy'])
            if all_pars:
                return f"§ {min(map(int, all_pars))}-{max(map(int, all_pars))}"
    return ""


def generate_dzial_wrapper(html_content: str, dzial_num: str, dzial_tytul: str, hierarchy: list,
                           prev_dzial: dict = None, next_dzial: dict = None) -> str:
    """Generuje plik Markdown dla pojedynczego działu z bocznym TOC i nawigacją"""

    # Generuj TOC dla nawigacji między działami
    toc_html = generate_toc_html_for_nav(hierarchy, dzial_num)

    # SEO: lepszy tytuł i opis
    keywords = get_dzial_keywords(dzial_num, dzial_tytul, hierarchy)
    par_range = get_dzial_par_range(dzial_num, hierarchy)

    seo_title = f"DZIAŁ {dzial_num} Warunki Techniczne 2026 – {dzial_tytul}"
    seo_desc = f"Warunki Techniczne 2026 DZIAŁ {dzial_num}: {keywords}. Przepisy {par_range}."

    # Nawigacja między działami
    nav_html = []
    nav_html.append('<div class="prawo-nav-buttons">')

    if prev_dzial:
        prev_num = prev_dzial['num']
        prev_tytul = prev_dzial['tytul']
        nav_html.append(f'  <a href="../dzial-{prev_num}/" class="prawo-nav-btn prawo-nav-prev">')
        nav_html.append(f'    <span class="nav-arrow">←</span>')
        nav_html.append(f'    <span class="nav-label">Poprzedni</span>')
        nav_html.append(f'    <span class="nav-title">Dział {prev_num}. {prev_tytul}</span>')
        nav_html.append(f'  </a>')
    else:
        nav_html.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')

    if next_dzial:
        next_num = next_dzial['num']
        next_tytul = next_dzial['tytul']
        nav_html.append(f'  <a href="../dzial-{next_num}/" class="prawo-nav-btn prawo-nav-next">')
        nav_html.append(f'    <span class="nav-label">Następny</span>')
        nav_html.append(f'    <span class="nav-title">Dział {next_num}. {next_tytul}</span>')
        nav_html.append(f'    <span class="nav-arrow">→</span>')
        nav_html.append(f'  </a>')
    else:
        nav_html.append('  <span class="prawo-nav-btn prawo-nav-disabled"></span>')

    nav_html.append('</div>')
    nav_str = '\n'.join(nav_html)

    return f'''---
title: "{seo_title}"
description: "{seo_desc}"
---

<a href="../" class="prawo-powrot">← Powrót do spisu</a>

<div class="prawo-dokument">
  <div class="prawo-toc" id="prawo-toc">
    <h4>Spis treści</h4>
{toc_html}
  </div>

  <article class="prawo-tresc">
    <h1 class="prawo-dzial-header">DZIAŁ {dzial_num}</h1>
    <p class="prawo-dzial-tytul">{dzial_tytul}</p>

{html_content}
  </article>
</div>

{nav_str}
'''


def generate_toc_html_for_nav(hierarchy: list, current_dzial: str) -> str:
    """Generuje TOC nawigacyjny dla strony działu - z rozdziałami dla aktualnego działu"""
    toc = []
    toc.append('    <div class="toc-lista">')

    for dzial in hierarchy:
        if dzial['num']:
            dzial_label = f"DZIAŁ {dzial['num']}"
            if dzial['tytul']:
                dzial_label += f" – {dzial['tytul']}"

            is_current = dzial['num'] == current_dzial
            has_rozdzialy = any(r['num'] or r.get('is_zalacznik') for r in dzial['rozdzialy'])

            if is_current and has_rozdzialy:
                # Aktualny dział z rozdziałami - rozwijane details
                toc.append(f'      <details class="toc-dzial toc-current" open>')
                toc.append(f'        <summary><a href="#">{dzial_label}</a></summary>')
                toc.append(f'        <ul>')

                for rozdzial in dzial['rozdzialy']:
                    if rozdzial.get('is_zalacznik'):
                        # Załącznik
                        zal_num = rozdzial['zal_num']
                        zal_id = f"zalacznik-{zal_num}"
                        zal_label = f"Załącznik nr {zal_num}"
                        if rozdzial['tytul']:
                            zal_label += f" – {rozdzial['tytul']}"
                        toc.append(f'          <li class="toc-zalacznik"><a href="#{zal_id}">{zal_label}</a></li>')
                    elif rozdzial['num']:
                        rozdzial_id = f"rozdzial-{dzial['num']}-{rozdzial['num']}"
                        rozdzial_label = f"Rozdział {rozdzial['num']}"
                        if rozdzial['tytul']:
                            rozdzial_label += f" – {rozdzial['tytul']}"
                        toc.append(f'          <li class="toc-rozdzial"><a href="#{rozdzial_id}">{rozdzial_label}</a></li>')

                toc.append(f'        </ul>')
                toc.append(f'      </details>')
            elif is_current:
                # Aktualny dział bez rozdziałów
                toc.append(f'      <div class="toc-dzial toc-simple toc-current">')
                toc.append(f'        <a href="#">{dzial_label}</a>')
                toc.append(f'      </div>')
            else:
                # Inny dział - link względny z ../
                toc.append(f'      <div class="toc-dzial toc-simple">')
                toc.append(f'        <a href="../dzial-{dzial["num"]}/">{dzial_label}</a>')
                toc.append(f'      </div>')

    toc.append('    </div>')
    return '\n'.join(toc)


def generate_index_page(hierarchy: list) -> str:
    """Generuje stronę główną WT z TOC po lewej (jak PB)"""
    toc = []
    toc.append('    <div class="toc-lista">')

    for dzial in hierarchy:
        if dzial['num']:
            dzial_label = f"DZIAŁ {dzial['num']}"
            if dzial['tytul']:
                dzial_label += f" – {dzial['tytul']}"

            href = f"dzial-{dzial['num']}/"
            toc.append(f'      <div class="toc-rozdzial toc-simple">')
            toc.append(f'        <a href="{href}">{dzial_label}</a>')
            toc.append(f'      </div>')

    toc.append('    </div>')

    return f'''---
hide:
  - navigation
search:
  boost: 2
title: "Warunki Techniczne 2026 – Rozporządzenie w sprawie warunków technicznych budynków"
description: "Warunki Techniczne 2026 – pełny tekst rozporządzenia § 1-395. Przepisy ogólne, zabudowa działki, budynki, instalacje, bezpieczeństwo pożarowe, higiena, oszczędność energii."
---

<a href="../" class="prawo-powrot">← Powrót</a>

<div class="prawo-dokument">
  <div class="prawo-toc" id="prawo-toc">
    <h4>Spis treści</h4>
{chr(10).join(toc)}
  </div>

  <article class="prawo-tresc">
    <h1 class="prawo-dzial-header">Warunki Techniczne 2026</h1>
    <p class="prawo-meta">
    Rozporządzenie Ministra Rozwoju i Technologii z dnia 20 listopada 2026 r.<br>
    w sprawie warunków technicznych, jakim powinny odpowiadać budynki i ich usytuowanie<br>
    <strong>Dz.U. 2026 poz. 1579</strong><br>
    <em>§ 1–395 (13 Działów)</em>
    </p>

    <div class="prawo-zrodlo">
      <h4>Informacja o źródle i aktualności przepisów</h4>
      <p>Treść aktu prawnego udostępniono w celach informacyjnych i edukacyjnych.</p>
      <p><strong>Źródło:</strong> Dziennik Ustaw Rzeczypospolitej Polskiej / <a href="https://isap.sejm.gov.pl/isap.nsf/DocDetails.xsp?id=WDU20260001579" target="_blank" rel="noopener">ISAP</a> / <a href="https://api.sejm.gov.pl/eli/acts/DU/2026/1579/text.pdf" target="_blank" rel="noopener">ELI</a></p>
      <p><strong>Link do publikacji urzędowej:</strong> <a href="https://api.sejm.gov.pl/eli/acts/DU/2026/1579/text.pdf" target="_blank" rel="noopener">https://api.sejm.gov.pl/eli/acts/DU/2026/1579/text.pdf</a></p>
      <p><strong>Stan prawny:</strong> Dz.U. 2026 poz. 1579 – obowiązuje od 1 kwietnia 2027 r.</p>
      <p><strong>Data ostatniej weryfikacji:</strong> 28.12.2026</p>
      <p class="prawo-disclaimer-note">Publikowany tekst oraz materiały informacyjne nie zastępują oficjalnego tekstu aktu prawnego ogłoszonego w Dzienniku Ustaw. W przypadku stosowania przepisów należy zweryfikować ich aktualne brzmienie, obowiązywanie oraz przepisy przejściowe w oficjalnym publikatorze.</p>
      <p class="prawo-disclaimer-note">Komentarz architektoniczny stanowi opracowanie informacyjne i nie jest indywidualną opinią prawną ani ekspertyzą dotyczącą konkretnej inwestycji.</p>
    </div>
  </article>
</div>
'''


def content_to_html_dzial(content: list, par_to_dzial: dict, current_dzial: str) -> str:
    """Konwertuje zawartość działu do HTML (bez wrapper i TOC)"""
    html = []

    current_par = None
    current_zalacznik = None
    skip_next = False
    skip_indices = set()  # Indeksy do pominięcia (przetworzone w układzie 2-kolumnowym)

    for i, item in enumerate(content):
        if i in skip_indices:
            continue
        if skip_next:
            skip_next = False
            continue

        if item[0] == 'P':
            style, text = item[1], item[2]
            text_escaped = escape_html(text)
            text_linked = add_paragraph_links(text_escaped, par_to_dzial, current_dzial)

            par_type, num, _ = classify_paragraph(text)

            # Pomijamy nagłówek działu - jest w wrapperze
            if par_type == 'dzial':
                # Sprawdź czy następny element to tytuł - też pomiń
                if i + 1 < len(content) and content[i + 1][0] == 'P':
                    next_text = content[i + 1][2]
                    next_type, _, _ = classify_paragraph(next_text)
                    if next_type == 'tekst':
                        skip_next = True
                continue

            if par_type == 'rozdzial':
                rozdzial_id = f"rozdzial-{current_dzial}-{num}"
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
                par_match = re.match(r'^§\s*(\d+)\.\s*(.*)$', text)
                if par_match:
                    par_content = par_match.group(2)
                    # Sprawdź czy treść zaczyna się od numeru ustępu (np. "1. Treść...")
                    if par_content and not re.match(r'^\d+\.\s+', par_content):
                        # Paragraf bez punktacji - numer w osobnej linii, treść poniżej
                        html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}"><a href="#par-{num}" class="ref-paragraf">§&nbsp;{num}</a></h3>')
                        par_content_linked = add_paragraph_links(escape_html(par_content), par_to_dzial, current_dzial)
                        html.append(f'    <p class="prawo-paragraf-tresc">{par_content_linked}</p>')
                    elif par_content:
                        # Paragraf z ustępem w tej samej linii - zachowaj obecne zachowanie
                        par_content_linked = add_paragraph_links(escape_html(par_content), par_to_dzial, current_dzial)
                        html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}"><a href="#par-{num}" class="ref-paragraf">§&nbsp;{num}</a> {par_content_linked}</h3>')
                    else:
                        # Paragraf z samym numerem
                        html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}"><a href="#par-{num}" class="ref-paragraf">§&nbsp;{num}</a></h3>')
                else:
                    html.append(f'    <h3 id="par-{num}" class="prawo-paragraf" data-par="{num}">{text_linked}</h3>')

            elif par_type == 'ustep':
                ust_id = f'par-{current_par}-ust-{num}' if current_par else f'ust-{num}'
                html.append(f'    <p class="prawo-ustep" id="{ust_id}" data-ust="{num}">{text_linked}</p>')

            elif par_type == 'punkt':
                pkt_id = f'par-{current_par}-pkt-{num}' if current_par else f'pkt-{num}'
                html.append(f'    <p class="prawo-punkt" id="{pkt_id}" data-pkt="{num}">{text_linked}</p>')

            elif par_type == 'litera':
                lit_id = f'par-{current_par}-lit-{num}' if current_par else f'lit-{num}'
                html.append(f'    <p class="prawo-litera" id="{lit_id}" data-lit="{num}">{text_linked}</p>')

            elif par_type == 'tiret':
                html.append(f'    <p class="prawo-tiret">{text_linked}</p>')

            elif par_type == 'zalacznik':
                current_zalacznik = num
                zal_id = f'zalacznik-{num}'
                html.append(f'    <h2 id="{zal_id}" class="prawo-zalacznik" data-zalacznik="{num}">Załącznik nr {num}</h2>')
                # Sprawdź czy następny element to tytuł załącznika
                if i + 1 < len(content) and content[i + 1][0] == 'P':
                    next_text = content[i + 1][2]
                    next_type, _, _ = classify_paragraph(next_text)
                    if next_type == 'tekst':
                        tytul_escaped = escape_html(next_text)
                        html.append(f'    <p class="prawo-zalacznik-tytul">{tytul_escaped}</p>')
                        skip_next = True

            elif par_type != 'tekst' or not skip_next:
                # Specjalna obsługa dla Załącznika 2 - układ 2-kolumnowy
                if current_zalacznik in ['2', '12'] and text.strip() == 'Aksonometria:':
                    # Szukaj sekwencji: Aksonometria -> IMG -> Widok -> IMG -> IMG(rys)
                    if i + 5 < len(content):
                        # Sprawdź czy mamy pełną sekwencję
                        has_sequence = (
                            content[i + 1][0] == 'IMG' and
                            content[i + 2][0] == 'P' and 'Widok' in content[i + 2][2] and
                            content[i + 3][0] == 'IMG' and
                            content[i + 4][0] == 'IMG'
                        )
                        if has_sequence:
                            img1 = content[i + 1][1]  # Aksonometria
                            img2 = content[i + 3][1]  # Widok
                            img3 = content[i + 4][1]  # Rys
                            html.append('    <div class="prawo-2col">')
                            html.append('      <div class="prawo-2col-row">')
                            html.append('        <div class="prawo-2col-left">')
                            html.append(f'          <p class="prawo-tekst">Aksonometria:</p>')
                            html.append(f'          <img src="../img/{img1}" alt="Aksonometria" loading="lazy">')
                            html.append(f'          <p class="prawo-tekst">Widok:</p>')
                            html.append(f'          <img src="../img/{img2}" alt="Widok" loading="lazy">')
                            html.append('        </div>')
                            html.append('        <div class="prawo-2col-right">')
                            html.append(f'          <img src="../img/{img3}" alt="Rys" loading="lazy">')
                            html.append('        </div>')
                            html.append('      </div>')
                            html.append('    </div>')
                            # Pomiń przetworzone elementy
                            skip_indices.update([i + 1, i + 2, i + 3, i + 4])
                            continue
                html.append(f'    <p class="prawo-tekst">{text_linked}</p>')

        elif item[0] == 'IMG':
            if i in skip_indices:
                continue
            img_filename = item[1]

            # Układ 2-kolumnowy dla Załączników 3, 4, 5 - parowanie obrazków
            # Specjalna obsługa załącznika 12: Rys.1 + Rys.2 (lewa) + Legenda (prawa, większa)
            if current_zalacznik == '12':
                # Szukaj sekwencji: IMG1 -> Rys.1 -> IMG2 -> Rys.2 -> IMG3 (Legenda)
                if i + 4 < len(content):
                    img1 = img_filename
                    next_items = []
                    for j in range(1, 6):
                        if i + j < len(content):
                            next_items.append(content[i + j])

                    # Sprawdź wzorzec: P(Rys.1) -> IMG -> P(Rys.2) -> IMG(Legenda)
                    if (len(next_items) >= 4 and
                        next_items[0][0] == 'P' and next_items[0][2].startswith('Rys.') and
                        next_items[1][0] == 'IMG' and
                        next_items[2][0] == 'P' and next_items[2][2].startswith('Rys.') and
                        next_items[3][0] == 'IMG'):

                        rys1_caption = next_items[0][2]
                        img2 = next_items[1][1]
                        rys2_caption = next_items[2][2]
                        img_legenda = next_items[3][1]

                        html.append('    <div class="prawo-2col">')
                        html.append('      <div class="prawo-2col-row">')
                        # Lewa kolumna: Rys.1 + Rys.2 pod sobą
                        html.append('        <div class="prawo-2col-left">')
                        html.append(f'          <img src="../img/{img1}" alt="{img1}" loading="lazy">')
                        rys1_escaped = escape_html(rys1_caption)
                        rys1_linked = add_paragraph_links(rys1_escaped, par_to_dzial, current_dzial)
                        html.append(f'          <p class="prawo-tekst">{rys1_linked}</p>')
                        html.append(f'          <img src="../img/{img2}" alt="{img2}" loading="lazy">')
                        rys2_escaped = escape_html(rys2_caption)
                        rys2_linked = add_paragraph_links(rys2_escaped, par_to_dzial, current_dzial)
                        html.append(f'          <p class="prawo-tekst">{rys2_linked}</p>')
                        html.append('        </div>')
                        # Prawa kolumna: Legenda (obraz większy)
                        html.append('        <div class="prawo-2col-right prawo-2col-legenda">')
                        html.append(f'          <img src="../img/{img_legenda}" alt="Legenda" loading="lazy">')
                        html.append('        </div>')
                        html.append('      </div>')
                        html.append('    </div>')
                        skip_indices.update([i + 1, i + 2, i + 3, i + 4])
                        continue

            # Specjalna obsługa załącznika 13: Rys.1+Rys.2 (lewa) + Rys.3+Legenda (prawa)
            if current_zalacznik == '13':
                # Szukaj sekwencji: IMG1 -> Rys.1 -> IMG2 -> Rys.2 -> IMG3 -> Rys.3 -> IMG4(Legenda)
                if i + 6 < len(content):
                    img1 = img_filename
                    next_items = []
                    for j in range(1, 8):
                        if i + j < len(content):
                            next_items.append(content[i + j])

                    # Sprawdź wzorzec
                    if (len(next_items) >= 6 and
                        next_items[0][0] == 'P' and next_items[0][2].startswith('Rys.') and
                        next_items[1][0] == 'IMG' and
                        next_items[2][0] == 'P' and next_items[2][2].startswith('Rys.') and
                        next_items[3][0] == 'IMG' and
                        next_items[4][0] == 'P' and next_items[4][2].startswith('Rys.') and
                        next_items[5][0] == 'IMG'):

                        rys1_caption = next_items[0][2]
                        img2 = next_items[1][1]
                        rys2_caption = next_items[2][2]
                        img3 = next_items[3][1]
                        rys3_caption = next_items[4][2]
                        img_legenda = next_items[5][1]

                        html.append('    <div class="prawo-2col">')
                        html.append('      <div class="prawo-2col-row">')
                        # Lewa kolumna: Rys.1 + Rys.2 pod sobą
                        html.append('        <div class="prawo-2col-left">')
                        html.append(f'          <img src="../img/{img1}" alt="{img1}" loading="lazy">')
                        rys1_escaped = escape_html(rys1_caption)
                        rys1_linked = add_paragraph_links(rys1_escaped, par_to_dzial, current_dzial)
                        html.append(f'          <p class="prawo-tekst">{rys1_linked}</p>')
                        html.append(f'          <img src="../img/{img2}" alt="{img2}" loading="lazy">')
                        rys2_escaped = escape_html(rys2_caption)
                        rys2_linked = add_paragraph_links(rys2_escaped, par_to_dzial, current_dzial)
                        html.append(f'          <p class="prawo-tekst">{rys2_linked}</p>')
                        html.append('        </div>')
                        # Prawa kolumna: Rys.3 + Legenda (większa)
                        html.append('        <div class="prawo-2col-right">')
                        html.append(f'          <img src="../img/{img3}" alt="{img3}" loading="lazy">')
                        rys3_escaped = escape_html(rys3_caption)
                        rys3_linked = add_paragraph_links(rys3_escaped, par_to_dzial, current_dzial)
                        html.append(f'          <p class="prawo-tekst">{rys3_linked}</p>')
                        html.append(f'          <img src="../img/{img_legenda}" alt="Legenda" loading="lazy" class="prawo-legenda-img">')
                        html.append('        </div>')
                        html.append('      </div>')
                        html.append('    </div>')
                        skip_indices.update([i + 1, i + 2, i + 3, i + 4, i + 5, i + 6])
                        continue

            if current_zalacznik in ['3', '4', '5']:
                # Zbierz dane dla pierwszego obrazka (IMG -> Rys. -> opis)
                img1 = img_filename
                rys1_caption = None
                rys1_desc = None
                next_skip = []

                # Sprawdź następne elementy dla pierwszego obrazka
                offset = 1
                if i + offset < len(content) and content[i + offset][0] == 'P':
                    next_text = content[i + offset][2]
                    if next_text.startswith('Rys.'):
                        rys1_caption = next_text
                        next_skip.append(i + offset)
                        offset += 1
                        # Sprawdź opis
                        if i + offset < len(content) and content[i + offset][0] == 'P':
                            desc_text = content[i + offset][2]
                            if not desc_text.startswith('Rys.') and not desc_text.startswith('Załącznik'):
                                par_type, _, _ = classify_paragraph(desc_text)
                                if par_type == 'tekst':
                                    rys1_desc = desc_text
                                    next_skip.append(i + offset)
                                    offset += 1

                # Sprawdź czy jest drugi obrazek do sparowania
                img2 = None
                rys2_caption = None
                rys2_desc = None

                if i + offset < len(content) and content[i + offset][0] == 'IMG':
                    img2 = content[i + offset][1]
                    next_skip.append(i + offset)
                    offset += 1
                    # Sprawdź Rys. dla drugiego obrazka
                    if i + offset < len(content) and content[i + offset][0] == 'P':
                        next_text = content[i + offset][2]
                        if next_text.startswith('Rys.'):
                            rys2_caption = next_text
                            next_skip.append(i + offset)
                            offset += 1
                            # Sprawdź opis
                            if i + offset < len(content) and content[i + offset][0] == 'P':
                                desc_text = content[i + offset][2]
                                if not desc_text.startswith('Rys.') and not desc_text.startswith('Załącznik'):
                                    par_type, _, _ = classify_paragraph(desc_text)
                                    if par_type == 'tekst':
                                        rys2_desc = desc_text
                                        next_skip.append(i + offset)

                if rys1_caption:
                    # Pobierz justowanie dla tego załącznika
                    align = IMG_ALIGN.get(current_zalacznik, IMG_ALIGN['default'])
                    if align == 'left':
                        img_style = 'margin-left:0;margin-right:auto;'
                    elif align == 'right':
                        img_style = 'margin-left:auto;margin-right:0;'
                    else:
                        img_style = 'margin-left:auto;margin-right:auto;'

                    html.append('    <div class="prawo-2col">')
                    html.append('      <div class="prawo-2col-row">')
                    # Lewa kolumna: obrazek + opis pod spodem
                    html.append('        <div class="prawo-2col-left">')
                    html.append(f'          <img src="../img/{img1}" alt="{img1}" loading="lazy" style="{img_style}">')
                    # Caption i opis razem - bez bold
                    rys1_escaped = escape_html(rys1_caption)
                    rys1_linked = add_paragraph_links(rys1_escaped, par_to_dzial, current_dzial)
                    html.append(f'          <p class="prawo-tekst">{rys1_linked}</p>')
                    # Dodaj opis z osobnego akapitu jeśli jest
                    if rys1_desc:
                        rys1_desc_escaped = escape_html(rys1_desc)
                        rys1_desc_linked = add_paragraph_links(rys1_desc_escaped, par_to_dzial, current_dzial)
                        html.append(f'          <p class="prawo-tekst">{rys1_desc_linked}</p>')
                    html.append('        </div>')
                    # Prawa kolumna: obrazek + opis pod spodem (jeśli jest para)
                    if img2 and rys2_caption:
                        html.append('        <div class="prawo-2col-right">')
                        html.append(f'          <img src="../img/{img2}" alt="{img2}" loading="lazy" style="{img_style}">')
                        rys2_escaped = escape_html(rys2_caption)
                        rys2_linked = add_paragraph_links(rys2_escaped, par_to_dzial, current_dzial)
                        html.append(f'          <p class="prawo-tekst">{rys2_linked}</p>')
                        if rys2_desc:
                            rys2_desc_escaped = escape_html(rys2_desc)
                            rys2_desc_linked = add_paragraph_links(rys2_desc_escaped, par_to_dzial, current_dzial)
                            html.append(f'          <p class="prawo-tekst">{rys2_desc_linked}</p>')
                        html.append('        </div>')
                    html.append('      </div>')
                    html.append('    </div>')
                    skip_indices.update(next_skip)
                    continue

            # Domyślny rendering obrazu
            html.append(f'    <figure class="prawo-rysunek">')
            html.append(f'      <img src="../img/{img_filename}" alt="{img_filename}" loading="lazy">')
            html.append(f'    </figure>')

        elif item[0] == 'MATH':
            latex = item[1]
            html.append(f'    <p class="prawo-wzor">$${latex}$$</p>')

        elif item[0] == 'T':
            table_data = item[1]
            if not table_data:
                continue

            html.append('    <div class="prawo-tabela-wrapper">')
            html.append('      <table class="prawo-tabela">')
            html.append('        <thead>')
            html.append('          <tr>')
            for cell in table_data[0]:
                if cell.get('skip', False):
                    continue
                cell_text = cell.get('text', '') if isinstance(cell, dict) else cell
                cell_escaped = escape_html(cell_text).replace('\n', ' ')
                colspan = cell.get('colspan', 1) if isinstance(cell, dict) else 1
                rowspan = cell.get('rowspan', 1) if isinstance(cell, dict) else 1
                attrs = ''
                if colspan > 1:
                    attrs += f' colspan="{colspan}"'
                if rowspan > 1:
                    attrs += f' rowspan="{rowspan}"'
                html.append(f'            <th{attrs}>{cell_escaped}</th>')
            html.append('          </tr>')
            html.append('        </thead>')
            html.append('        <tbody>')
            for row in table_data[1:]:
                html.append('          <tr>')
                for cell in row:
                    if cell.get('skip', False):
                        continue
                    cell_text = cell.get('text', '') if isinstance(cell, dict) else cell
                    cell_escaped = escape_html(cell_text).replace('\n', ' ')
                    colspan = cell.get('colspan', 1) if isinstance(cell, dict) else 1
                    rowspan = cell.get('rowspan', 1) if isinstance(cell, dict) else 1
                    attrs = ''
                    if colspan > 1:
                        attrs += f' colspan="{colspan}"'
                    if rowspan > 1:
                        attrs += f' rowspan="{rowspan}"'
                    html.append(f'            <td{attrs}>{cell_escaped}</td>')
                html.append('          </tr>')
            html.append('        </tbody>')
            html.append('      </table>')
            html.append('    </div>')

    return '\n'.join(html)


def main():
    print("=" * 60)
    print("KONWERTER WT 2026 - PODZIAŁ NA DZIAŁY")
    print("=" * 60)

    # Utwórz katalog wyjściowy
    wt_dir = OUTPUT_DIR / "warunki-techniczne"
    wt_dir.mkdir(parents=True, exist_ok=True)

    # Wczytaj dokument
    print(f"\n1. Wczytywanie: {DOCX_PATH}")
    doc = Document(DOCX_PATH)

    # Ekstrahuj i konwertuj obrazy
    print("2. Ekstrakcja obrazów...")
    embed_to_filename = extract_and_convert_images(doc, IMG_DIR)
    print(f"   Wyekstrahowano {len(embed_to_filename)} obrazów do WebP")

    # Ekstrahuj zakres
    print("3. Ekstrakcja § 1-395...")
    content = extract_range(doc, 1, 400, embed_to_filename)
    print(f"   Wyekstrahowano {len(content)} elementów")

    # Buduj hierarchię i mapowanie
    print("4. Budowanie struktury...")
    hierarchy = build_toc_hierarchy(content)
    par_to_dzial = build_par_to_dzial_map(content)
    dzialy = split_content_by_dzial(content)

    print(f"   Znaleziono {len(dzialy)} działów")
    print(f"   Mapowanie: {len(par_to_dzial)} paragrafów")

    # Generuj stronę główną
    print("5. Generowanie strony głównej...")
    index_content = generate_index_page(hierarchy)
    index_path = wt_dir / "index.md"
    index_path.write_text(index_content, encoding='utf-8')
    print(f"   Zapisano: {index_path}")

    # Generuj strony działów
    print("6. Generowanie stron działów...")

    # Lista działów z numerami (w kolejności)
    dzialy_list = [d for d in hierarchy if d['num']]

    for dzial_num, dzial_content in dzialy.items():
        # Znajdź tytuł działu oraz poprzedni/następny
        dzial_tytul = ""
        prev_dzial = None
        next_dzial = None

        for idx, d in enumerate(dzialy_list):
            if d['num'] == dzial_num:
                dzial_tytul = d['tytul']
                if idx > 0:
                    prev_dzial = dzialy_list[idx - 1]
                if idx < len(dzialy_list) - 1:
                    next_dzial = dzialy_list[idx + 1]
                break

        # Generuj HTML
        html_content = content_to_html_dzial(dzial_content, par_to_dzial, dzial_num)
        md_content = generate_dzial_wrapper(html_content, dzial_num, dzial_tytul, hierarchy,
                                            prev_dzial, next_dzial)

        # Zapisz
        md_path = wt_dir / f"dzial-{dzial_num}.md"
        md_path.write_text(md_content, encoding='utf-8')
        print(f"   Zapisano: dzial-{dzial_num}.md")

    print("\n" + "=" * 60)
    print("GOTOWE!")
    print("=" * 60)
    print(f"\nPliki wygenerowane w: {wt_dir}")
    print(f"Utworzono {len(dzialy) + 1} plików (index + {len(dzialy)} działów)")


if __name__ == "__main__":
    main()
