# Projekt: Sekcja PRAWO - Warunki Techniczne

## STATUS: ETAP 3 ZAKOŃCZONY ✓

**Data:** 2026-12-21
**Ostatni etap:** Podział na 13 działów + SEO + zwijane menu

---

## Wykonane prace (Etap 1-3)

### Pliki utworzone:
| Plik | Opis |
|------|------|
| `docs/prawo/index.md` | Strona główna sekcji Prawo |
| `docs/prawo/warunki-techniczne/index.md` | Spis treści WT 2026 |
| `docs/prawo/warunki-techniczne/dzial-I.md` | DZIAŁ I – Przepisy ogólne (§ 1-9) |
| `docs/prawo/warunki-techniczne/dzial-II.md` | DZIAŁ II – Zabudowa działki (§ 10-38) |
| `docs/prawo/warunki-techniczne/dzial-III.md` | DZIAŁ III – Budynki i pomieszczenia (§ 39-113) |
| `docs/prawo/warunki-techniczne/dzial-IV.md` | DZIAŁ IV – Wyposażenie techniczne (§ 114-213) |
| `docs/prawo/warunki-techniczne/dzial-V.md` | DZIAŁ V – Bezpieczeństwo konstrukcji (§ 214-216) |
| `docs/prawo/warunki-techniczne/dzial-VI.md` | DZIAŁ VI – Bezpieczeństwo pożarowe (§ 217-319) |
| `docs/prawo/warunki-techniczne/dzial-VII.md` | DZIAŁ VII – Bezpieczeństwo użytkowania (§ 320-336) |
| `docs/prawo/warunki-techniczne/dzial-VIII.md` | DZIAŁ VIII – Higiena i zdrowie (§ 337-350) |
| `docs/prawo/warunki-techniczne/dzial-IX.md` | DZIAŁ IX – Ochrona przed hałasem (§ 351-355) |
| `docs/prawo/warunki-techniczne/dzial-X.md` | DZIAŁ X – Oszczędność energii (§ 356-357) |
| `docs/prawo/warunki-techniczne/dzial-XI.md` | DZIAŁ XI – Energia słoneczna (§ 358) |
| `docs/prawo/warunki-techniczne/dzial-XII.md` | DZIAŁ XII – Użytkowanie budynków (§ 359-392) |
| `docs/prawo/warunki-techniczne/dzial-XIII.md` | DZIAŁ XIII – Przepisy końcowe (§ 393-395) |
| `docs/prawo/prawo.css` | Style dla dokumentów prawnych |
| `prawo_input/konwerter_wt.py` | Skrypt konwersji DOCX → HTML (z podziałem na działy) |
| `prawo_input/D20261579.docx` | Źródło - Warunki Techniczne 2026 |

### Zmiany w istniejących plikach:
- `mkdocs.yml` - dodano nawigację "Prawo" i CSS
- `docs/index.md` - dodano button "Prawo" w sekcji hero
- `docs/css/extra.css` - wyłączenie animacji hero na mobile

### Przyjęte rozwiązania:
1. **Format:** HTML osadzony w Markdown (MkDocs Material)
2. **Konwersja:** Automatyczny skrypt Python (python-docx)
3. **Layout:** Spis treści fixed po lewej, treść na pełną szerokość
4. **Nawigacja:** Przycisk "Powrót" + nawigacja między działami w TOC
5. **Czcionki:** Zmniejszone (0.75rem treść, 0.7rem tabele)
6. **Podział:** 13 osobnych podstron (1 na dział) + strona główna
7. **SEO:** Unikalne tytuły i opisy dla każdego działu z keywords
8. **Zwijanie:** `<details>/<summary>` z własnym CSS (bez ikon MkDocs)

---

## Plan kolejnych etapów

### ~~Etap 2: Pełna konwersja dokumentu~~ ✓ ZAKOŃCZONY
- [x] Poprawić parser tabel (połączone komórki)
- [x] Rozpoznawanie hierarchii ustęp/punkt/litera
- [x] Konwersja całego dokumentu WT 2026 (§ 1-395)
- [x] Podział na 13 działów (osobne podstrony)

### ~~Etap 3: Nawigacja i spis treści~~ ✓ ZAKOŃCZONY
- [x] Zwijane menu TOC (`<details>/<summary>`)
- [x] Nawigacja między działami
- [x] Linki do paragrafów w innych działach (par-X-ust-Y-pkt-Z)
- [x] SEO: unikalne tytuły i opisy dla każdego działu
- [ ] Scroll spy (podświetlanie aktywnego §) - opcjonalnie

### Etap 4: Wyszukiwarka
- [ ] Własny mechanizm wyszukiwania (nie MkDocs search)
- [ ] Wyszukiwanie wielu słów (AND)
- [ ] Prezentacja kontekstu znalezionych przepisów
- [ ] Podświetlanie wyników
- [ ] Indeksowanie tytułów Działów i Rozdziałów

### Etap 5: Załączniki i rozszerzenia
- [ ] Obsługa załączników (normy, tabele - obrazy JPG)
- [ ] Linkowanie między dokumentami
- [ ] Kolejne akty prawne (Prawo budowlane, etc.)
- [ ] Schema.org dla aktów prawnych (opcjonalnie)

### Etap 6: Prawo Budowlane (NOWY)
- [ ] Plik źródłowy: `prawo_input/D19940414Lj.pdf.docx`
- [ ] Dostosować konwerter do struktury:
  - Rozdział (zamiast DZIAŁ)
  - Art. (zamiast §)
  - Ustępy/punkty - bez zmian
- [ ] Naprawić kodowanie polskich znaków w pliku DOCX
- [ ] Generować podstrony analogicznie do WT

---

## Kwestie do decyzji (następna sesja)

1. ~~**Podział dokumentu:** Czy cały WT na jednej stronie czy podzielić na rozdziały?~~ → **ZDECYDOWANO: 13 podstron**
2. **Załączniki:** Gdzie umieścić 13 załączników z normami?
3. ~~**SEO:** Czy dodać schema.org dla aktów prawnych?~~ → **ZROBIONE: tytuły i opisy, schema.org opcjonalnie później**

---

## BUGS / Do poprawy

### ~~Spis treści - brak zwijania~~ ✓ NAPRAWIONE
- **Problem:** Próby użycia `<details>/<summary>` powodowały niebieskie ikony MkDocs Material
- **Rozwiązanie:** Własne style CSS nadpisujące domyślne MkDocs Material
- **Data naprawy:** 2026-12-21

### Tabele - dokładne formatowanie ⚠️ DO SPRAWDZENIA
- **Problem:** Połączone komórki mogą się niepoprawnie renderować
- **TODO:** Przetestować wszystkie tabele w dokumencie

### Załączniki (JPG) ⚠️ ETAP 5
- **Problem:** Załączniki 1-13 to obrazy (schematy, normy)
- **TODO:** Konwersja załączników do obrazów i osadzenie w dokumencie

### Google Search Console - "Strona zawiera przekierowanie" ✓ WYJAŚNIONE
- **Problem:** Google zgłasza redirect dla URL bez trailing slash
- **Przyczyna:** GitHub Pages automatycznie przekierowuje `/prawo` → `/prawo/` (normalne zachowanie)
- **Rozwiązanie:** Użyć "Poproś o indeksowanie" dla URL z trailing slash (np. `https://iabim.eu/prawo/`)
- **Data:** 2026-12-21

### Google Search Console - Sitemap "Nie udało się pobrać" ✓ WYJAŚNIONE
- **Problem:** Stary wpis sitemap (z marca) pokazuje błąd pobierania
- **Weryfikacja:** Sitemap `https://iabim.eu/sitemap.xml` jest dostępny i prawidłowy (77 URL-i)
- **Rozwiązanie:** Usunąć stary wpis i dodać ponownie w Google Search Console
- **Data:** 2026-12-21

---

### ~~Spis treści pusty po deploy~~ ✓ NAPRAWIONE
- **Rozwiązanie:** Zamiana dynamicznego JS na statyczny HTML generowany przez konwerter Python
- **Data naprawy:** 2026-12-21

### ~~Hierarchia numeracji (ustępy/punkty)~~ ✓ NAPRAWIONE
- **Problem:** § 243 miał "§ 243. 1." w jednej linii, brak numeracji ust. 2-6
- **Rozwiązanie:** Podejście kontekstowe - wykrywanie dwukropka
- **Data naprawy:** 2026-12-21

### ~~DZIAŁ V nie linkował~~ ✓ NAPRAWIONE
- **Problem:** DZIAŁ V (bez rozdziałów) miał pusty TOC i linkował do § 1
- **Rozwiązanie:** Obsługa paragrafów bezpośrednio w dziale (bez rozdziału)
- **Data naprawy:** 2026-12-21

---

## Markery wznowienia pracy

```
OSTATNI ETAP: Etap 3 - Podział na działy + SEO + zwijane menu
STATUS: ZAKOŃCZONY ✓
NASTĘPNY KROK: Etap 4 (Wyszukiwarka) lub Etap 5 (Załączniki)

PLIKI DO EDYCJI:
- prawo_input/konwerter_wt.py (główny konwerter)
- docs/prawo/prawo.css (style)
- docs/prawo/warunki-techniczne/*.md (generowane automatycznie)

CO DZIAŁA:
- 13 podstron (1 na dział) + strona główna
- Wszystkie 395 paragrafów z ID (par-X-ust-Y-pkt-Z)
- Zwijane menu TOC (details/summary)
- Nawigacja między działami
- Linki do paragrafów w innych działach
- SEO: unikalne tytuły i opisy dla każdego działu
- Mobile: wyłączone animacje hero

DO ZROBIENIA (opcjonalnie):
- Scroll spy (podświetlanie aktywnego §)
- Własna wyszukiwarka
- Załączniki (obrazy JPG)
- Schema.org
```

---

## Notatki techniczne

### Struktura dokumentu WT:
```
DZIAŁ I–XIII
└── Rozdział 1–n
    └── § 1–n (paragraf)
        └── 1. 2. 3. (ustępy)
            └── 1) 2) 3) (punkty)
                └── a) b) c) (litery)
                    └── – tiret
```

### Klasy CSS:
- `.prawo-dokument` - kontener główny
- `.prawo-toc` - spis treści (fixed left, 410px)
- `.prawo-tresc` - treść dokumentu (margin-left: 420px)
- `.prawo-paragraf` - nagłówek § z id
- `.prawo-ustep`, `.prawo-punkt`, `.prawo-litera`, `.prawo-tiret`
- `.prawo-tabela` - tabele prawne
- `.prawo-powrot` - przycisk powrotu
- `.toc-dzial` - element działu w TOC
- `.toc-current` - aktualnie wyświetlany dział (bold)
- `.toc-simple` - dział bez rozwijania
- `.prawo-index-lista` - lista działów na stronie głównej

### Funkcje konwertera (konwerter_wt.py):
- `get_dzial_keywords()` - generuje słowa kluczowe SEO z nazw rozdziałów
- `get_dzial_par_range()` - zwraca zakres paragrafów (§ X-Y)
- `build_par_to_dzial_map()` - mapowanie paragraf → dział dla linków
- `split_content_by_dzial()` - dzieli content na 13 części
- `generate_toc_html_for_nav()` - TOC z nawigacją między działami
- `content_to_html_dzial()` - HTML dla pojedynczego działu
