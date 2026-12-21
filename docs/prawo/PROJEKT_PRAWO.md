# Projekt: Sekcja PRAWO - Warunki Techniczne

## STATUS: ETAP 2 - TEST 80% OK | DO POPRAWY SPIS TREŚCI

**Data:** 2026-12-21
**Ostatni etap:** Pełna konwersja § 1-395 (wszystkie 13 działów)

---

## Wykonane prace (Etap 1)

### Pliki utworzone:
| Plik | Opis |
|------|------|
| `docs/prawo/index.md` | Strona główna sekcji Prawo |
| `docs/prawo/warunki-techniczne.md` | Treść § 238-245 (próbka) |
| `docs/prawo/prawo.css` | Style dla dokumentów prawnych |
| `prawo_input/konwerter_wt.py` | Skrypt konwersji DOCX → HTML |
| `prawo_input/D20261579.docx` | Źródło - Warunki Techniczne 2026 |

### Zmiany w istniejących plikach:
- `mkdocs.yml` - dodano nawigację "Prawo" i CSS
- `docs/index.md` - dodano button "Prawo" w sekcji hero

### Przyjęte rozwiązania:
1. **Format:** HTML osadzony w Markdown (MkDocs Material)
2. **Konwersja:** Automatyczny skrypt Python (python-docx)
3. **Layout:** Spis treści fixed po lewej, treść na pełną szerokość
4. **Nawigacja:** Przycisk "Powrót" zamiast sidebara MkDocs
5. **Czcionki:** Zmniejszone (0.75rem treść, 0.7rem tabele)

---

## Plan kolejnych etapów

### Etap 2: Pełna konwersja dokumentu
- [ ] Poprawić parser tabel (połączone komórki)
- [ ] Rozpoznawanie hierarchii ustęp/punkt/litera
- [ ] Konwersja całego dokumentu WT 2026
- [ ] Podział na rozdziały/sekcje

### Etap 3: Nawigacja i spis treści
- [ ] Dynamiczny spis treści (działy, rozdziały, §)
- [ ] Nawigacja między rozdziałami
- [ ] Scroll spy (podświetlanie aktywnego §)

### Etap 4: Wyszukiwarka
- [ ] Własny mechanizm wyszukiwania (nie MkDocs search)
- [ ] Wyszukiwanie wielu słów (AND)
- [ ] Prezentacja kontekstu znalezionych przepisów
- [ ] Podświetlanie wyników

### Etap 5: Załączniki i rozszerzenia
- [ ] Obsługa załączników (normy, tabele)
- [ ] Linkowanie między dokumentami
- [ ] Kolejne akty prawne (Prawo budowlane, etc.)

---

## Kwestie do decyzji (następna sesja)

1. **Podział dokumentu:** Czy cały WT na jednej stronie czy podzielić na rozdziały?
2. **Załączniki:** Gdzie umieścić 13 załączników z normami?
3. **SEO:** Czy dodać schema.org dla aktów prawnych?

---

## BUGS / Do poprawy

### Spis treści - brak zwijania ⚠️ DO POPRAWY
- **Problem:** Próby użycia `<details>/<summary>` powodowały niebieskie ikony MkDocs Material
- **Stan:** Obecnie proste listy `<ul>/<li>` bez zwijania
- **TODO:** Zaimplementować zwijanie przez JS bez konfliktów z MkDocs Material

### Tabele - dokładne formatowanie ⚠️ DO SPRAWDZENIA
- **Problem:** Połączone komórki mogą się niepoprawnie renderować
- **TODO:** Przetestować wszystkie tabele w dokumencie

### Załączniki (JPG) ⚠️ ETAP 5
- **Problem:** Załączniki 1-13 to obrazy (schematy, normy)
- **TODO:** Konwersja załączników do obrazów i osadzenie w dokumencie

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
OSTATNI ETAP: Etap 2 - Pełna konwersja § 1-395
STATUS: TEST 80% OK
NASTĘPNY KROK: Poprawić spis treści (zwijanie) + sprawdzić tabele

PLIKI DO EDYCJI:
- prawo_input/konwerter_wt.py (zwijany TOC)
- docs/prawo/prawo.css (style dla TOC)
- docs/prawo/warunki-techniczne.md (generowany)

CO DZIAŁA:
- Wszystkie 13 działów (I-XIII)
- Wszystkie 395 paragrafów
- Hierarchia DZIAŁ → Rozdział → § → ustęp → punkt
- Linki w spisie treści do działów/rozdziałów
- Linki wewnętrzne między paragrafami

DO POPRAWY:
- Spis treści nie zwija się (problem z MkDocs Material)
- Sprawdzić formatowanie tabel
- Załączniki (obrazy JPG) - osobny etap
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
- `.prawo-toc` - spis treści (fixed left)
- `.prawo-tresc` - treść dokumentu
- `.prawo-paragraf` - nagłówek § z id
- `.prawo-ustep`, `.prawo-punkt`, `.prawo-litera`, `.prawo-tiret`
- `.prawo-tabela` - tabele prawne
- `.prawo-powrot` - przycisk powrotu
