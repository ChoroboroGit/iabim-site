"""
Konwerter Warunków Technicznych: DOCX → HTML dla MkDocs
Wersja: 1.0 - próbka § 238-245
"""

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn
import re
from pathlib import Path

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
    start_pattern = f"§ {start_par}"
    end_pattern = f"§ {end_par}"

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
                content.append(('P', style, text))

        elif element.tag.endswith('tbl') and in_range:
            table = Table(element, doc)
            table_data = get_merged_cell_text(table)
            content.append(('T', table_data))

    return content


def classify_paragraph(text: str) -> tuple:
    """Klasyfikuje typ paragrafu i zwraca (typ, numer/None, treść)"""

    # Rozdział
    if text.startswith('Rozdział'):
        return ('rozdzial', None, text)

    # Paragraf: § 238. 1. Treść...
    match = re.match(r'^§\s*(\d+)\.\s*(.*)', text)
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


def content_to_html(content: list, title: str = "Warunki Techniczne") -> str:
    """Konwertuje zawartość do HTML zgodnego ze stylem strony"""

    html = []
    html.append(f'''<div class="prawo-dokument">
  <div class="prawo-toc" id="prawo-toc">
    <h4>Spis treści</h4>
    <ul id="toc-list"></ul>
  </div>

  <article class="prawo-tresc">
''')

    current_par = None

    for item in content:
        if item[0] == 'P':
            style, text = item[1], item[2]
            text_escaped = escape_html(text)
            text_linked = add_paragraph_links(text_escaped)

            par_type, num, _ = classify_paragraph(text)

            if par_type == 'rozdzial':
                html.append(f'    <h2 class="prawo-rozdzial">{text_linked}</h2>')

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


def generate_css() -> str:
    """Generuje CSS dla sekcji Prawo"""
    return '''/* === SEKCJA PRAWO - Warunki Techniczne === */

.prawo-dokument {
  display: grid;
  grid-template-columns: 1fr;
  gap: 2rem;
  max-width: 100%;
}

@media screen and (min-width: 1200px) {
  .prawo-dokument {
    grid-template-columns: 250px 1fr;
  }
}

/* --- Spis treści (boczny) --- */
.prawo-toc {
  position: sticky;
  top: 4rem;
  max-height: calc(100vh - 5rem);
  overflow-y: auto;
  padding: 1rem;
  background: var(--md-code-bg-color, #f5f5f5);
  border-radius: 4px;
  font-size: 0.8rem;
}

.prawo-toc h4 {
  margin: 0 0 0.5rem 0;
  font-size: 0.85rem;
  color: var(--md-default-fg-color--light);
}

.prawo-toc ul {
  list-style: none;
  padding: 0;
  margin: 0;
}

.prawo-toc li {
  margin: 0.25rem 0;
}

.prawo-toc a {
  color: var(--md-default-fg-color--light);
  text-decoration: none;
  display: block;
  padding: 0.2rem 0;
}

.prawo-toc a:hover {
  color: var(--md-accent-fg-color);
}

@media screen and (max-width: 1199px) {
  .prawo-toc {
    position: relative;
    top: 0;
    max-height: none;
    margin-bottom: 1rem;
  }
}

/* --- Treść dokumentu --- */
.prawo-tresc {
  line-height: 1.6;
}

/* Rozdział */
.prawo-rozdzial {
  font-size: 1.1rem;
  font-weight: 600;
  color: var(--md-primary-fg-color);
  margin: 2rem 0 1rem 0;
  padding-bottom: 0.5rem;
  border-bottom: 2px solid var(--md-primary-fg-color);
}

/* Paragraf */
.prawo-paragraf {
  font-size: 1rem;
  font-weight: 600;
  color: var(--md-default-fg-color);
  margin: 1.5rem 0 0.75rem 0;
  padding: 0.5rem;
  background: var(--md-code-bg-color, #f8f8f8);
  border-left: 4px solid var(--md-primary-fg-color);
  border-radius: 0 4px 4px 0;
}

.prawo-paragraf:target {
  animation: highlight-pulse 2s ease-out;
}

@keyframes highlight-pulse {
  0% { background-color: rgba(255, 235, 59, 0.5); }
  100% { background-color: var(--md-code-bg-color, #f8f8f8); }
}

/* Ustęp */
.prawo-ustep {
  margin: 0.75rem 0 0.5rem 0;
  text-align: justify;
}

/* Punkt */
.prawo-punkt {
  margin: 0.4rem 0 0.4rem 1.5rem;
  text-align: justify;
}

/* Litera */
.prawo-litera {
  margin: 0.3rem 0 0.3rem 3rem;
  text-align: justify;
}

/* Tiret */
.prawo-tiret {
  margin: 0.2rem 0 0.2rem 4rem;
  text-align: justify;
}

/* Tekst ogólny */
.prawo-tekst {
  margin: 0.5rem 0;
  text-align: justify;
}

/* Linki do paragrafów */
.ref-paragraf {
  color: var(--md-accent-fg-color);
  text-decoration: none;
  font-weight: 500;
}

.ref-paragraf:hover {
  text-decoration: underline;
}

/* --- Tabele prawne --- */
.prawo-tabela-wrapper {
  overflow-x: auto;
  margin: 1rem 0;
}

.prawo-tabela {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
  background: white;
}

.prawo-tabela th,
.prawo-tabela td {
  border: 1px solid var(--md-default-fg-color--lightest, #ddd);
  padding: 0.5rem;
  text-align: left;
  vertical-align: top;
}

.prawo-tabela th {
  background: var(--md-primary-fg-color);
  color: white;
  font-weight: 600;
  text-align: center;
}

.prawo-tabela tr:nth-child(even) {
  background: var(--md-code-bg-color, #f9f9f9);
}

.prawo-tabela tr:hover {
  background: rgba(var(--md-accent-fg-color--transparent), 0.1);
}

/* Responsywność tabel */
@media screen and (max-width: 768px) {
  .prawo-tabela {
    font-size: 0.75rem;
  }

  .prawo-tabela th,
  .prawo-tabela td {
    padding: 0.3rem;
  }
}

/* --- Wyszukiwarka (placeholder na przyszłość) --- */
.prawo-search {
  margin-bottom: 1rem;
  padding: 0.75rem;
  background: var(--md-code-bg-color);
  border-radius: 4px;
}

.prawo-search input {
  width: 100%;
  padding: 0.5rem;
  border: 1px solid var(--md-default-fg-color--lightest);
  border-radius: 4px;
  font-size: 0.9rem;
}

.prawo-search input:focus {
  outline: none;
  border-color: var(--md-accent-fg-color);
}
'''


def generate_markdown_wrapper(html_content: str, title: str) -> str:
    """Generuje plik Markdown z osadzonym HTML"""
    return f'''---
title: "{title}"
description: "Rozporządzenie w sprawie warunków technicznych, jakim powinny odpowiadać budynki i ich usytuowanie (2026)"
---

# Warunki Techniczne 2026

<p class="prawo-meta">
Rozporządzenie Ministra Finansów i Gospodarki z dnia 20 listopada 2026 r.<br>
<em>Fragment: § 238–245 (Strefy pożarowe i oddzielenia przeciwpożarowe)</em>
</p>

{html_content}

<script>
// Automatyczne generowanie spisu treści
document.addEventListener('DOMContentLoaded', function() {{
  const tocList = document.getElementById('toc-list');
  const paragraphs = document.querySelectorAll('.prawo-paragraf');

  paragraphs.forEach(function(par) {{
    const li = document.createElement('li');
    const a = document.createElement('a');
    const parNum = par.getAttribute('data-par');
    a.href = '#par-' + parNum;
    a.textContent = '§ ' + parNum;
    li.appendChild(a);
    tocList.appendChild(li);
  }});
}});
</script>
'''


def main():
    print("=" * 60)
    print("KONWERTER WT 2026 - § 238-245")
    print("=" * 60)

    # Utwórz katalog wyjściowy
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Wczytaj dokument
    print(f"\n1. Wczytywanie: {DOCX_PATH}")
    doc = Document(DOCX_PATH)

    # Ekstrahuj zakres
    print("2. Ekstrakcja § 238-245...")
    content = extract_range(doc, 238, 246)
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

    # Generuj i zapisz CSS
    print("5. Generowanie CSS...")
    css_content = generate_css()
    css_path = OUTPUT_DIR / "prawo.css"
    css_path.write_text(css_content, encoding='utf-8')
    print(f"   Zapisano: {css_path}")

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
