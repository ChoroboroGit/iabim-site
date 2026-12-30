#!/usr/bin/env python3
"""
Interaktywny skrypt do dodawania aktów prawnych.
Wyszukuje w API Sejmu, sprawdza dostępność i uruchamia konwerter.
"""

import requests
import subprocess
import sys
import os
import re
from pathlib import Path

API_BASE = "https://api.sejm.gov.pl/eli"
DOCS_PATH = Path(__file__).parent.parent / "docs" / "prawo"
INDEX_PATH = DOCS_PATH / "index.md"


def szukaj_akty(zapytanie: str, limit: int = 100, tylko_dz_u: bool = True) -> list:
    """Wyszukuje akty po tytule."""
    url = f"{API_BASE}/acts/search"
    params = {
        "title": zapytanie,
        "inForce": "true",
        "limit": limit
    }
    if tylko_dz_u:
        params["publisher"] = "DU"  # Tylko Dziennik Ustaw (nie Monitor Polski)

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        return resp.json().get("items", [])
    except requests.RequestException as e:
        print(f"Błąd połączenia z API: {e}")
        return []


def pobierz_metadane(eli: str) -> dict:
    """Pobiera metadane aktu."""
    url = f"{API_BASE}/acts/{eli}"

    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        print(f"Błąd pobierania metadanych: {e}")
        return {}


def wyswietl_wyniki(wyniki: list) -> None:
    """Wyświetla listę wyników wyszukiwania."""
    print("\nWyniki:")
    print("-" * 80)

    for i, akt in enumerate(wyniki, 1):
        eli = akt.get("ELI", "?")
        tytul = akt.get("title", "Brak tytułu")
        status = akt.get("status", "")
        text_html = "HTML" if akt.get("textHTML") else "PDF"

        # Status skrócony
        if status == "obowiązujący":
            status_str = "✓"
        elif "uchylony" in status:
            status_str = "✗ uchylony"
        else:
            status_str = status[:15] if status else ""

        print(f"{i:2}. [{eli}] [{text_html}] {status_str}")
        # Pełny tytuł - zawijanie co 76 znaków
        if len(tytul) > 76:
            print(f"    {tytul[:76]}")
            print(f"    {tytul[76:152]}")
        else:
            print(f"    {tytul}")
        print()


def generuj_nazwe_folderu(tytul: str) -> str:
    """Generuje propozycję nazwy folderu z tytułu."""
    import re
    # Usuń "Rozporządzenie...", "Ustawa..." itp.
    nazwa = tytul.lower()
    nazwa = re.sub(r'^(rozporządzenie|ustawa|obwieszczenie).*?w sprawie\s*', '', nazwa)
    nazwa = re.sub(r'^(rozporządzenie|ustawa|obwieszczenie).*?o\s*', '', nazwa)
    # Zostaw tylko litery, cyfry, spacje
    nazwa = re.sub(r'[^\w\s-]', '', nazwa)
    # Zamień spacje na myślniki
    nazwa = re.sub(r'\s+', '-', nazwa.strip())
    # Skróć do 40 znaków
    if len(nazwa) > 40:
        nazwa = nazwa[:40].rsplit('-', 1)[0]
    return nazwa or "nowy-akt"


def typ_aktu(tytul: str) -> str:
    """Określa typ aktu z tytułu."""
    tytul_lower = tytul.lower()
    if tytul_lower.startswith("ustawa"):
        return "Ustawa"
    elif tytul_lower.startswith("rozporządzenie"):
        return "Rozporządzenie"
    elif tytul_lower.startswith("obwieszczenie"):
        return "Obwieszczenie"
    else:
        return "Akt prawny"


def skroc_tytul(tytul: str) -> str:
    """Wyciąga krótki tytuł z pełnej nazwy aktu."""
    # Usuń "Ustawa z dnia... w sprawie" / "Rozporządzenie ... w sprawie"
    match = re.search(r'w sprawie\s+(.+)', tytul, re.IGNORECASE)
    if match:
        krotki = match.group(1)
        # Skróć do 50 znaków
        if len(krotki) > 50:
            krotki = krotki[:47] + "..."
        return krotki.capitalize()

    # Dla ustaw "o ..."
    match = re.search(r'\so\s+(.+)', tytul, re.IGNORECASE)
    if match:
        krotki = match.group(1)
        if len(krotki) > 50:
            krotki = krotki[:47] + "..."
        return krotki.capitalize()

    return tytul[:50]


def eli_do_dziennik(eli: str) -> str:
    """Konwertuje ELI na format Dz.U."""
    # DU/2022/1679 -> Dz.U. 2022 poz. 1679
    parts = eli.split("/")
    if len(parts) == 3:
        return f"Dz.U. {parts[1]} poz. {parts[2]}"
    return eli


def policz_rozdzialy(folder: Path) -> tuple:
    """Liczy rozdziały i paragrafy w wygenerowanym akcie."""
    rozdzialy = list(folder.glob("rozdzial-*"))
    zalaczniki = list(folder.glob("zalacznik-*"))
    return len(rozdzialy), len(zalaczniki)


def dodaj_kafelek_do_index(nazwa_folderu: str, meta: dict, eli: str) -> bool:
    """Dodaje kafelek nowego aktu do prawo/index.md."""
    if not INDEX_PATH.exists():
        print(f"⚠ Nie znaleziono {INDEX_PATH}")
        return False

    # Przygotuj dane kafelka
    tytul = meta.get("title", "")
    typ = typ_aktu(tytul)
    krotki_tytul = skroc_tytul(tytul)
    dziennik = eli_do_dziennik(eli)
    data = meta.get("promulgation", "")  # Data ogłoszenia

    # Policz strukturę
    folder_path = DOCS_PATH / nazwa_folderu
    liczba_rozdzialow, liczba_zalacznikow = policz_rozdzialy(folder_path)

    zakres_parts = []
    if liczba_rozdzialow > 0:
        zakres_parts.append(f"{liczba_rozdzialow} Rozdziałów")
    if liczba_zalacznikow > 0:
        zakres_parts.append(f"{liczba_zalacznikow} Załączników")
    zakres = " · ".join(zakres_parts) if zakres_parts else ""

    # Generuj HTML kafelka
    kafelek = f'''
<a href="{nazwa_folderu}/" class="prawo-kafelek">
  <div class="kafelek-typ">{typ}</div>
  <h3>{krotki_tytul}</h3>
  <div class="kafelek-meta">
    <span class="kafelek-dziennik">{dziennik}</span>
    <span class="kafelek-data">{data}</span>
  </div>
  <div class="kafelek-zakres">{zakres}</div>
</a>
'''

    # Wczytaj index.md
    content = INDEX_PATH.read_text(encoding="utf-8")

    # Sprawdź czy kafelek już istnieje
    if f'href="{nazwa_folderu}/"' in content:
        print(f"⚠ Kafelek dla '{nazwa_folderu}' już istnieje w index.md")
        return True

    # Wstaw przed </div> kończącym .prawo-kafelki
    # Szukamy </div> przed <div class="prawo-zastrzezenia">
    marker = '</div>\n\n<div class="prawo-zastrzezenia">'
    if marker in content:
        content = content.replace(marker, kafelek + marker)
        INDEX_PATH.write_text(content, encoding="utf-8")
        print(f"✓ Dodano kafelek do prawo/index.md")
        return True
    else:
        print(f"⚠ Nie znaleziono miejsca na kafelek w index.md")
        print(f"  Dodaj ręcznie do sekcji .prawo-kafelki")
        return False


def main():
    print("=" * 60)
    print("  DODAJ AKT PRAWNY")
    print("=" * 60)

    # Krok 1: Wyszukiwanie
    while True:
        zapytanie = input("\nSzukaj aktu (tytuł lub słowa kluczowe): ").strip()

        if not zapytanie:
            print("Podaj frazę do wyszukania.")
            continue

        if zapytanie.lower() in ('q', 'quit', 'exit'):
            print("Anulowano.")
            sys.exit(0)

        print(f"\nSzukam: '{zapytanie}'...")
        wyniki = szukaj_akty(zapytanie)

        if not wyniki:
            print("Brak wyników. Spróbuj innej frazy.")
            continue

        wyswietl_wyniki(wyniki)
        break

    # Krok 2: Wybór aktu
    while True:
        wybor = input(f"Wybierz numer [1-{len(wyniki)}] lub 'n' dla nowego wyszukiwania: ").strip()

        if wybor.lower() == 'n':
            return main()  # Nowe wyszukiwanie

        try:
            idx = int(wybor) - 1
            if 0 <= idx < len(wyniki):
                wybrany = wyniki[idx]
                break
            else:
                print(f"Podaj numer od 1 do {len(wyniki)}")
        except ValueError:
            print("Podaj numer.")

    eli = wybrany.get("ELI")
    print(f"\nWybrano: {eli}")

    # Krok 3: Sprawdzenie dostępności
    print("Sprawdzam dostępność...")
    meta = pobierz_metadane(eli)

    if not meta:
        print("Nie udało się pobrać metadanych.")
        sys.exit(1)

    text_html = meta.get("textHTML", False)
    status = meta.get("status", "?")
    tytul = meta.get("title", "")

    print()
    print(f"  Tytuł: {tytul[:80]}{'...' if len(tytul) > 80 else ''}")
    print(f"  Status: {status}")
    print(f"  textHTML: {'TAK' if text_html else 'NIE'}")

    if not text_html:
        print("\n⚠ Brak tekstu HTML - nie można skonwertować.")
        print("  Ten akt może być dostępny tylko jako PDF.")
        sys.exit(1)

    print("\n✓ Akt dostępny do konwersji!")

    # Krok 4: Nazwa folderu
    propozycja = generuj_nazwe_folderu(tytul)

    while True:
        nazwa = input(f"\nNazwa folderu [{propozycja}]: ").strip()
        if not nazwa:
            nazwa = propozycja

        # Walidacja nazwy
        if not nazwa.replace('-', '').replace('_', '').isalnum():
            print("Użyj tylko liter, cyfr, myślników i podkreśleń.")
            continue

        folder_path = DOCS_PATH / nazwa

        if folder_path.exists():
            nadpisz = input(f"⚠ Folder '{nazwa}' istnieje! Nadpisać? [t/N]: ").strip().lower()
            if nadpisz != 't':
                continue

        break

    # Krok 5: Potwierdzenie
    print()
    print("-" * 60)
    print(f"  ELI:    {eli}")
    print(f"  Folder: docs/prawo/{nazwa}/")
    print("-" * 60)

    potwierdz = input("\nUtworzyć strukturę? [T/n]: ").strip().lower()
    if potwierdz == 'n':
        print("Anulowano.")
        sys.exit(0)

    # Krok 6: Uruchomienie konwertera
    print("\nUruchamiam konwerter...")
    print("=" * 60)

    skrypt_path = Path(__file__).parent / "konwerter_sejm_api.py"

    result = subprocess.run(
        [sys.executable, str(skrypt_path), eli, "--output", nazwa],
        cwd=Path(__file__).parent
    )

    if result.returncode == 0:
        print("=" * 60)
        print(f"\n✓ Gotowe! Pliki w: docs/prawo/{nazwa}/")

        # Dodaj kafelek do index.md
        dodaj_kafelek_do_index(nazwa, meta, eli)

        print(f"\nSprawdź lokalnie: mkdocs serve")
    else:
        print(f"\n✗ Błąd konwersji (kod: {result.returncode})")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nPrzerwano.")
        sys.exit(0)
