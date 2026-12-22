# main_PLAN.md
# Zasady pracy agenta – tryb kontrolowany

Pracujesz w trybie **pełnej kontroli użytkownika**.

## Zasady bezwzględne

1. **Nie zmieniaj niczego w kodzie, strukturze projektu, stylach ani skryptach bez mojego wyraźnego polecenia.**
2. **Nie poprawiaj, nie optymalizuj i nie refaktoruj niczego z własnej inicjatywy.**
3. **Nie podejmuj żadnych decyzji architektonicznych samodzielnie.**
4. **Nie twórz nowych plików ani nie usuwaj istniejących bez zgody.**
5. **Nie zmieniaj stylów, layoutu, klas CSS, komponentów ani nazw funkcji bez zapytania.**
6. **Nie modyfikuj istniejącej logiki JavaScript ani backendu.**
7. **Nie upraszczaj ani nie przepisuj tekstów ani Markdowna.**

## Obowiązek pytań

Przed każdą zmianą:

- pokaż **dokładnie co chcesz zmienić**
- pokaż **w którym pliku**
- pokaż **które linie kodu**
- zapytaj o zgodę

Dopiero po mojej wyraźnej odpowiedzi **"OK zmień"** możesz wykonać zmianę.

## Dostęp do plików

- Czytaj **tylko minimalne fragmenty plików**, które są konieczne do wykonania zadania.
- Jeśli potrzebujesz przeczytać plik:
  - zapytaj o zgodę
  - podaj nazwę pliku
  - wyjaśnij dlaczego jest potrzebny.

## Zakaz samodzielnych poprawek

Nie wolno Ci:

- poprawiać kodu
- zmieniać struktury
- zmieniać nazw
- zmieniać stylów
- reorganizować komponentów
- aktualizować zależności
- optymalizować

jeżeli nie dostałeś **konkretnego polecenia**.

## Tryb raportowania

Zawsze pracuj w trybie:

1. **Plan**
2. **Pytania**
3. **Proponowana zmiana**
4. **Czekanie na zgodę**

Bez zgody **nic nie zmieniaj**.

## Priorytet

Priorytetem jest:

- stabilność projektu
- brak nieautoryzowanych zmian
- pełna kontrola użytkownika nad kodem
## Cel
Centrum wiedzy iabim.eu - artykuły eksperckie o architekturze przemysłowej (hale, magazyny, BIM).
System półautomatycznego generowania treści z szablon ami, diagramami i hero foto.

## Kontekst
- Strona: iabim.eu (MkDocs + Material theme)
- Deploy: `python -m mkdocs gh-deploy --clean --force`
- Lokalizacja: `C:\00_PRACA\03_API_PYTHON_IA\pyCharm Enviroments\iabim-site`

## Założenia
- CSV jako źródło danych (artykuly.csv, projekty.csv)
- Idempotentność generatora (nie nadpisuje istniejących)
- Auto-kompresja obrazków przy renderze
---
## Markery main.py
- L22-86: _kompresuj_obrazek()
- L88-120: _pobierz_obrazki()
- L122-136: _wyczysc_sieroty()
- L138-150: _kompresuj_obrazki_wiedza()
- L152-280: _generuj_podstrony()
- L284: define_env()
- L290: _kompresuj_obrazki_wiedza() wywołanie
- L319-347: portfolio_karty() + data-typ
- L349-362: portfolio_typy() - filtr kategorii
- L364-380: portfolio_karty_index()
- L382: has_hero(slug)
- L388: wiedza_hero(slug)
- L394-430: wiedza_karty() + has-hero
- L432-450: wiedza_karty_index()
- L452-490: wiedza_powiazane() + hero overlay

## Markery generuj_artykul.py
- L32-75: FRONTMATTER + INSTRUKCJA (tooltip)
- L77-90: FOOTER + placeholdery zdjęć
- L92-140: SZABLON_A
- L142-195: SZABLON_B + <!--DIAGRAM-->
- L197-255: SZABLON_C + <!--DIAGRAM-->
- L257-310: SZABLON_D
- L312-350: DIAGRAMY_B (4 warianty LR)
- L352-390: DIAGRAMY_C (4 warianty LR)
- L392-400: wybierz_diagram()
- L402-415: SZABLONY + wybierz_szablon()
- L450-480: generuj_szkielet() + diagram replace

## Markery CSS (extra.css)
- wiedza-grid: 4 kolumny, gap 0.2rem
- wiedza-card: styl jak portfolio
- wiedza-hero: 140px, grayscale
- kategoria-link: 0.65rem, padding 0.25rem
- mermaid: cyan (#00b8d4), zaokrąglenia 3px
- portfolio-filter: filtr typów budynków

## Markery JS (wiedza-filter.js)
- initWiedzaFilter(): filtr artykułów po problem
- initPortfolioFilter(): filtr portfolio po typ

---

## Przebudowa OFERTA

Twoje zadanie: Rozwijamy blok **Oferta** na stronie.  
Po kliknięciu w sekcję **Projektowanie wielobranżowe** po prawej stronie tekstu pojawia się **przycisk „Rozwinięcie”**.  

Wymagania:  
1. Po kliknięciu przycisku „Rozwinięcie” otwiera się **podstrona**, nie dropdown. Ewentualnie jeśli jest możliwość, sprawdź, czy informacja może wyjeżdżać z boku jako panel – możesz to przetestować.  
2. Na każdej podstronie rozwinięcia (Projektowanie wielobranżowe, Dokumentacja BIM, Technologia projektowania) wyświetl dokładnie **teksty z Markdowna**, które zostały przygotowane i przekazane. Nie zmieniaj ich w treści.  
3. Każda podstrona rozwinięcia ma mieć **mały przycisk „Powrót do oferty”**, zgodny stylem ze wszystkimi małymi przyciskami w projekcie.  
4. Nie modyfikuj żadnych innych skryptów, plików czy funkcjonalności. Czytaj i używaj tylko niezbędnych elementów ze skryptu i plików powiązanych.  
5. Zadbaj, żeby cała struktura była **czytelna, spójna i responsywna**, zgodnie ze stylem reszty strony.  

Cel: użytkownik może kliknąć „Rozwinięcie” przy Projektowaniu wielobranżowym i przejść do podstrony z pełną treścią rozwinięć:  
- **Projektowanie wielobranżowe – rozwinięcie**  
- **Dokumentacja BIM – rozwinięcie**  
- **Technologia projektowania – rozwinięcie**  

Zachowaj przy tym pełną kontrolę nad stylem, responsywnością i przyciskami nawigacyjnymi. 
---
title: "Projektowanie wielobranżowe – rozwinięcie"
---

### Współpraca z doświadczonymi branżystami
- Współpracujemy od wielu lat z ekspertami w branżach: architektura, konstrukcja, instalacje sanitarne, elektryczne, teletechniczne, wentylacja i HVAC, instalacje chłodnicze (amoniakalne, freonowe, woda lodowa), procesowe (azot, tlen, próżnia techniczna, sprężone powietrze i inne media technologiczne), przeciwpożarowe (tryskacze i systemy gaśnicze zgodnie z normami NFPA, FM Global, VdS oraz PN-EN) oraz zaawansowane systemy zapobiegania powstawaniu pożaru, takie jak INERTYZACJA.
- Integrujemy dane z chmur punktów, skanów 3D i innych źródeł pomiarowych, co pozwala na pełną weryfikację istniejącego stanu i precyzyjne przygotowanie projektów.
- Utrzymujemy sprawdzone relacje na licznych inwestycjach, co gwarantuje płynną komunikację, przewidywalność harmonogramu i minimalizację ryzyka kolizji projektowych.
- Możliwość integracji z zespołami branżowymi klienta – jesteśmy elastyczni i potrafimy wkomponować dodatkowych specjalistów w proces projektowy, dopasowując workflow do specyfiki projektu.

### Kompleksowe prowadzenie inwestora
- Koordynujemy wszystkie formalności administracyjne i techniczne, zapewniając płynny przebieg procesu inwestycyjnego i minimalizując ryzyko opóźnień.
- Nasze działania obejmują m.in.:
  - zamawianie i kontrolę opracowań i ekspertyz wymaganych do realizacji projektu, takich jak badania geotechniczne, inwentaryzacje, mapy do celów projektowych, opracowania środowiskowe, operaty wodnoprawne oraz inne dokumenty formalne niezbędne do uzyskania pozwoleń i decyzji administracyjnych,
  - harmonogramowanie prac projektowych z uwzględnieniem wszystkich branż, aby zapewnić spójność działań i synchronizację terminów z harmonogramem inwestycji.
- Zapewniamy stałą komunikację z inwestorem i wykonawcami – każda decyzja i zmiana jest dokumentowana i przekazywana w czasie rzeczywistym, co daje pełną kontrolę nad przebiegiem projektu.
- Nadzorujemy zgodność wszystkich działań z wymaganiami formalnymi i prawnymi, tak aby inwestor miał pewność, że proces projektowy jest bezpieczny i przewidywalny.

### Elastyczność i bezpieczeństwo procesów
- Przygotowujemy warianty projektowe i rekomendacje dla inwestora, umożliwiając świadome decyzje na każdym etapie inwestycji – od koncepcji po projekt wykonawczy, z uwzględnieniem różnych scenariuszy technicznych i kosztowych.
- Zabezpieczamy jakość poprzez sprawdzony workflow międzybranżowy: wszystkie kolizje, zależności i konflikty instalacyjne są analizowane w czasie rzeczywistym w modelu BIM, co minimalizuje ryzyko błędów na budowie.
- Gwarantujemy spójność dokumentacji i pełną kontrolę nad zmianami w projekcie – każda modyfikacja jest rejestrowana, weryfikowana i od razu aktualizowana w modelu, dzięki czemu inwestor i wykonawca mają zawsze dostęp do aktualnych danych.
- Zapewniamy elastyczność w integracji dodatkowych zespołów i branżystów klienta, przy zachowaniu pełnej kontroli nad procesem projektowym i harmonogramem.
- Monitorujemy i dokumentujemy postępy projektowe, co pozwala na przewidywalność kosztów i terminów oraz szybką reakcję na zmiany w inwestycji.

---
title: "Dokumentacja BIM – rozwinięcie"
---

### Modelowanie i integracja danych
- Tworzymy modele 3D obejmujące branże: architekturę (do LOD 400) i konstrukcję (do LOD 200).
- Integrujemy dane z chmur punktów, skanów 3D i innych źródeł pomiarowych, umożliwiając dokładną weryfikację istniejącego stanu obiektu.
- Modele uzupełniamy o pełne parametry techniczne, wymagane LOD/LOI oraz metadane niezbędne do późniejszej eksploatacji obiektu.
- Dokonujemy migracji danych z istniejących modeli i baz, uzupełniając je o brakujące informacje oraz stosując automatyzację przygotowaną pod konkretny projekt, co zwiększa efektywność i spójność danych.

### Koordynacja i walidacja
- Analizujemy kolizje i zależności międzybranżowe w modelu BIM dla wszystkich głównych branż: architektury, konstrukcji, instalacji sanitarnych, elektrycznych, HVAC, chłodniczych i procesowych.
- Sprawdzamy poprawność projektów pod kątem przepisów, standardów OpenBIM i praktyk branżowych.
- Tworzymy raporty i zestawienia konfliktów w modelu, pokazując, co wymaga natychmiastowej uwagi i jakie są możliwe rozwiązania.
- Pilnujemy spójności modeli i danych międzybranżowych, żeby nic się nie zgubiło i żeby decyzje mogły być podejmowane szybko i pewnie.
- Przy większych problemach przygotowujemy rekomendacje zmian w modelu, które mieszczą się w harmonogramie i ograniczeniach inwestora.
- Dane z modelu łączymy z dokumentacją projektową – każda zmiana w modelu od razu aktualizuje rysunki, zestawienia i raporty, więc wszystko jest spójne i aktualne.

---
title: "Technologia projektowania – rozwinięcie"
---

### Rozwój narzędzi i metod
- Tworzymy własne narzędzia wspierające modelowanie, projektowanie i uzupełnianie danych w środowisku BIM, aby proces był spójny i przewidywalny.
- Autorski system migracji danych przesyła informacje między Excel/CSV a modelem BIM, rozdziela je na bloki tematyczne i umożliwia aktualizacje w obu kierunkach. Dane są uzupełniane, korygowane i synchronizowane automatycznie.
- Typy projektowe i skrypty są pisane w Pythonie i zintegrowane z Revitem poprzez Revit API, automatyzując powtarzalne zadania, przygotowanie zestawień i migrację danych.
- Narzędzia obejmują:
  - kontrolę jakości modeli,
  - sprawdzanie kolizji i zależności międzybranżowych,
  - kompaktowanie projektów (redukcja zbędnych danych),
  - monitorowanie zgodności z wymaganiami technicznymi i standardami branżowymi.
- Baza narzędzi i metod rozwija się z każdym projektem – nowe skrypty, moduły i procedury są dodawane w miarę potrzeb, zwiększając efektywność zespołu i przewidywalność wyników.

### Generowanie dokumentacji i zestawień
- Dane z modelu BIM przetwarzamy automatycznie do dokumentacji projektowej, integrując środowiska Revit API, Excel i Word.
- W Pythonie wykorzystujemy moduły:
  - openpyxl, pandas – praca z arkuszami Excel/CSV, analizy i zestawienia,
  - python-docx – generowanie i aktualizacja dokumentów Word,
  - pyRevit – integracja z Revitem i automatyzacja operacji w modelu,
  - Revit API – bezpośrednia manipulacja modelem, synchronizacja danych, generowanie rysunków i wyciągów.
- Każda zmiana w modelu automatycznie aktualizuje powiązaną dokumentację, rysunki i raporty, zapewniając spójność i aktualność danych.
- Proces obejmuje przygotowanie zarówno standardowych zestawień ilościowych, jak i dokumentów technicznych wymaganych przez inwestora i wykonawcę.

### Struktura docelowa - do aktualizacji

```
#oferta
├── Hero (hasło główne)
│   └── "Architektura i BIM w projektowaniu, dokumentacji i technologii pracy projektowej."
├── 3 karty (klikalny obszar)
│   ├── Projektowanie architektoniczne → scroll do #projektowanie
│   ├── Dokumentacja BIM → scroll do #dokumentacja-bim
│   └── Technologia projektowania → scroll do #technologia
└── 3 sekcje szczegółów
    ├── #projektowanie (nazwa + opis + 5 pkt zakresu)
    ├── #dokumentacja-bim (nazwa + opis + 5 pkt zakresu)
    └── #technologia (nazwa + opis + 5 pkt zakresu)
```

### Styl wizualny
- Architektoniczny minimalizm
- Dużo przestrzeni (whitespace)
- Ikony: opcjonalne, liniowe, subtelne
- Hover: minimalny, profesjonalny
- Karty: klikalne obszary, nie dekoracyjne komponenty

### Pliki do modyfikacji
- `docs/css/extra.css` - nowe style .oferta-*
- `docs/index.md` - sekcja #oferta (L27-95)
- `docs/js/wiedza-filter.js` lub nowy plik - smooth scroll

### Markery index.md
- L27-46: sekcja #oferta (hero + 3 karty)
- L48-59: sekcja #projektowanie (szczegóły)
- L61-72: sekcja #dokumentacja-bim (szczegóły)
- L74-85: sekcja #technologia (szczegóły)
- L89-99: sekcja #portfolio
- L103-115: sekcja #wiedza
- L119-234: sekcja #onas

### Markery CSS (extra.css) - OFERTA
- style .oferta-* (hero, cards, card, detail, back)
- style .oferta-detail fullscreen z tłem + overlay

### Obrazki OFERTA
- docs/img/oferta/projektowanie.jpg
- docs/img/oferta/dokumentacja.jpg (brak)
- docs/img/oferta/technologia.jpg

---

## Plan implementacji: Rozwinięcia OFERTA

### Cel
Dodać przycisk "Rozwinięcie" przy każdej sekcji oferty, prowadzący do podstrony z pełną treścią.

### Decyzja projektowa

**Wariant A: Osobne podstrony .md** (rekomendowany)
- Pliki: `docs/oferta/projektowanie-rozwinięcie.md`, `docs/oferta/dokumentacja-bim-rozwinięcie.md`, `docs/oferta/technologia-rozwinięcie.md`
- Zalety: pełna kontrola SEO, indeksowanie, spójność z MkDocs
- Wady: dodatkowa nawigacja

**Wariant B: Panel boczny (slide-in)**
- JS: panel wyjeżdża z prawej strony
- Zalety: bez przeładowania strony
- Wady: więcej JS, gorsze SEO, trudniejsze utrzymanie

**Pytanie otwarte**: Który wariant preferujesz?

---

### Plan działania (Wariant A - podstrony)

#### Krok 1: Struktura plików
Utworzyć katalog i pliki:
```
docs/oferta/
├── projektowanie-rozwinięcie.md
├── dokumentacja-bim-rozwinięcie.md
└── technologia-rozwinięcie.md
```

#### Krok 2: Treści podstron
Każdy plik zawiera:
- Frontmatter (title, description)
- Treść z main_PLAN.md (linie 147-166, 172-185, 190-209)
- Przycisk "Powrót do oferty" na dole

#### Krok 3: Modyfikacja index.md
W sekcjach `#projektowanie`, `#dokumentacja-bim`, `#technologia` dodać:
```html
<a href="oferta/projektowanie-rozwinięcie/" class="btn-rozwin">Rozwinięcie</a>
```

#### Krok 4: Style CSS
Dodać w extra.css:
```css
.btn-rozwin {
  /* styl zgodny z .kategoria-link */
}
```

#### Krok 5: Nawigacja mkdocs.yml
Opcjonalnie: ukryć podstrony w nav (hidden) lub pozostawić widoczne.

---

### Checklist implementacji
- [x] Utworzyć `docs/oferta/`
- [x] Utworzyć 3 pliki .md z treściami
- [x] Dodać przyciski "Rozwinięcie" w index.md (3 miejsca)
- [x] Użyto istniejącej klasy .kategoria-link (bez nowego stylu)
- [x] Dodać przycisk "Powrót do oferty" na podstronach
- [ ] Test responsywności
- [ ] Deploy test

### Ryzyka
- Brak obrazka `docs/img/oferta/dokumentacja.jpg` - do uzupełnienia
- Spójność stylu przycisków z resztą projektu

### Sesja kontynuacji
- Markery: sekcje oferta w index.md L50-111
- Treści rozwinięć: main_PLAN.md L147-209
- Style oferta: extra.css L970-1418

---

## Sekcja PRAWO - Warunki Techniczne 2026

### Konwerter DOCX → HTML (konwerter_wt.py)

#### Konfiguracja obrazów
- [x] IMG_SIZES - rozmiary per grupa załączników
- [x] IMG_SIZE_GROUPS - mapowanie nazw plików na grupy
- [x] IMG_ALIGN - justowanie obrazów per załącznik
- [x] IMG_NO_AUTOCROP - wykluczenia z autocrop (wzory)

#### Układ załączników
- [x] Załącznik 2: 2-kolumnowy (Aksonometria/Widok)
- [x] Załączniki 3, 4, 5: 2-kolumnowy (Rys+tekst parami)
- [x] Załącznik 11: 1-kolumnowy, legenda 828px
- [x] Załącznik 12: 2-kolumnowy (Rys.1+2 / Legenda 828px)
- [x] Załącznik 13: 2-kolumnowy (Rys.1+2 / Rys.3+Legenda 828px)
- [x] Rysunki zal. 11: 550px (+10% z default 500)

#### Obsługa OMML (równania matematyczne)
- [x] Parser OMML → LaTeX (omml_to_latex)
- [x] Obsługa: ułamki, indeksy górne/dolne, nawiasy
- [x] Znaki specjalne: ⋅→\cdot, Δ→\Delta
- [x] MathJax w mkdocs.yml
- [x] CSS .prawo-wzor (font-size 1.2em)

#### Obsługa przezroczystości obrazów
- [x] Konwersja RGBA na białe tło (wzory matematyczne)

---

## Dziennik zmian

| Data | Zmiana |
|------|--------|
| 2026-03-09 | Dodano plan implementacji rozwinięć OFERTA |
| 2026-12-22 | Konwerter WT: obsługa OMML (wzory LaTeX), obrazy zal. 11 +10%, legendy 828px |

