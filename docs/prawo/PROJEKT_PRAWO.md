# Projekt: Sekcja PRAWO - Warunki Techniczne

## STATUS: ETAP 1 - TEST OK ✓

**Data:** 2026-12-21
**Ostatni etap:** Próbka § 238-245 z formatowaniem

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

### Spis treści pusty po deploy
- **Opis:** W `mkdocs serve` spis treści (§238-245) wyświetla się poprawnie, ale po `mkdocs gh-deploy` jest pusty
- **Prawdopodobna przyczyna:** JavaScript generujący spis treści nie działa po deploy (problem z ładowaniem/timing)
- **Priorytet:** WYSOKI - naprawić w Etapie 2

---

## Markery wznowienia pracy

```
OSTATNI ETAP: Etap 1 - Próbka § 238-245
STATUS: TEST OK ✓
NASTĘPNY KROK: Etap 2 - Pełna konwersja dokumentu

PLIKI DO EDYCJI:
- prawo_input/konwerter_wt.py (rozbudowa parsera)
- docs/prawo/warunki-techniczne.md (pełna treść)

KONTEKST:
- Skrypt konwersji działa dla § 238-245
- Tabele wymagają poprawy (połączone komórki)
- Layout i style są zaakceptowane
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
