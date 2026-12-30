---
title: "Prawo budowlane"
description: "Akty prawne dla architektów i inżynierów budownictwa"
---

# Prawo budowlane

<p class="prawo-intro">
Zbiór aktualnych przepisów technicznych i prawnych dla branży budowlanej.
</p>

<div class="prawo-kafelki">

<a href="prawo-budowlane/" class="prawo-kafelek">
  <div class="kafelek-typ">Ustawa</div>
  <h3>Prawo budowlane</h3>
  <div class="kafelek-meta">
    <span class="kafelek-dziennik">Dz.U. 2026 poz. 524</span>
    <span class="kafelek-data">t.j. 27.03.2026</span>
  </div>
  <div class="kafelek-zakres">Art. 1–108 · 16 Rozdziałów</div>
</a>

<a href="warunki-techniczne/" class="prawo-kafelek">
  <div class="kafelek-typ">Rozporządzenie</div>
  <h3>Warunki Techniczne</h3>
  <div class="kafelek-meta">
    <span class="kafelek-dziennik">Dz.U. 2026 poz. 2016</span>
    <span class="kafelek-data">z dnia 20.11.2026</span>
  </div>
  <div class="kafelek-zakres">§ 1–395 · 13 Działów</div>
</a>

<a href="projekt-budowlany/" class="prawo-kafelek">
  <div class="kafelek-typ">Rozporządzenie</div>
  <h3>Zakres i forma projektu budowlanego</h3>
  <div class="kafelek-meta">
    <span class="kafelek-dziennik">Dz.U. 2022 poz. 1679</span>
    <span class="kafelek-data">t.j. 12.07.2022</span>
  </div>
  <div class="kafelek-zakres">§ 1–26 · 5 Rozdziałów · 2 Załączniki</div>
</a>

<a href="prawo_autorskie/" class="prawo-kafelek">
  <div class="kafelek-typ">Ustawa</div>
  <h3>Prawo autorskie i prawa pokrewne</h3>
  <div class="kafelek-meta">
    <span class="kafelek-dziennik">Dz.U. 1994 poz. 83</span>
    <span class="kafelek-data">t.j. 04.02.1994</span>
  </div>
  <div class="kafelek-zakres">Art. 1–130 · 15 Rozdziałów</div>
</a>

</div>

<div class="prawo-zastrzezenia">

<p><strong>Zastrzeżenia i zasady korzystania z serwisu</strong></p>

<p>Serwis ma <strong>charakter informacyjny i edukacyjny</strong>. Jego celem jest udostępnianie tekstów aktów prawnych oraz materiałów pomocniczych dotyczących procesu projektowania architektonicznego, budownictwa i planowania przestrzennego.</p>

<p>Teksty ustaw, rozporządzeń i innych aktów normatywnych publikowane są w celu ułatwienia użytkownikom dostępu do obowiązujących regulacji prawnych. <strong>Przy każdym dokumencie wskazywane jest źródło</strong> jego pochodzenia oraz, w miarę możliwości, status prawny i data weryfikacji.</p>

<p><strong>Komentarze, opracowania i materiały</strong> przygotowane przez autora serwisu stanowią jego własne opracowania informacyjne i edukacyjne. Nie są tekstami urzędowymi, indywidualnymi poradami prawnymi ani opiniami prawnymi dotyczącymi konkretnego przypadku.</p>

<p>Pomimo podejmowania starań w celu zapewnienia aktualności i rzetelności publikowanych materiałów, <strong>użytkownik powinien każdorazowo zweryfikować</strong> aktualne brzmienie przepisów, ich obowiązywanie oraz przepisy przejściowe w oficjalnych publikatorach.</p>

<p>Materiały zamieszczone w serwisie <strong>nie zastępują analizy przepisów</strong> wymaganej przy przygotowaniu dokumentacji projektowej, realizacji inwestycji ani podejmowaniu decyzji administracyjnych.</p>

<p>Autor serwisu nie gwarantuje, że materiały informacyjne będą wystarczające do rozstrzygnięcia indywidualnej sprawy użytkownika. Odpowiedzialność za sposób wykorzystania informacji należy oceniać zgodnie z obowiązującymi przepisami prawa.</p>

</div>

<style>
.prawo-intro {
  font-size: 1.1rem;
  color: var(--md-default-fg-color--light);
  margin-bottom: 2rem;
}

/* === KAFELKI === */
.prawo-kafelki {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  grid-auto-rows: 1fr; /* wszystkie wiersze tej samej wysokości */
  gap: 1.25rem;
}

.prawo-kafelek {
  display: flex;
  flex-direction: column;
  padding: 1.25rem;
  background: var(--md-code-bg-color);
  border-radius: 8px;
  border: 1px solid var(--md-default-fg-color--lightest);
  text-decoration: none;
  color: var(--md-default-fg-color);
  transition: transform 0.2s, box-shadow 0.2s, border-color 0.2s;
}

.prawo-kafelek:hover {
  transform: translateY(-4px);
  box-shadow: 0 8px 24px rgba(0,0,0,0.12);
  border-color: var(--md-primary-fg-color);
}

@media screen and (max-width: 1200px) {
  .prawo-kafelki { grid-template-columns: repeat(3, 1fr); }
}

@media screen and (max-width: 900px) {
  .prawo-kafelki { grid-template-columns: repeat(2, 1fr); }
}

@media screen and (max-width: 500px) {
  .prawo-kafelki { grid-template-columns: 1fr; }
}

.kafelek-typ {
  font-size: 0.7rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--md-primary-fg-color);
  font-weight: 600;
  margin-bottom: 0.5rem;
}

.prawo-kafelek h3 {
  margin: 0;
  font-size: 1.1rem;
  line-height: 1.3;
  flex-grow: 1;
}

.kafelek-meta {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
  margin-top: auto;
  padding-top: 0.75rem;
  border-top: 1px solid var(--md-default-fg-color--lightest);
}

.kafelek-dziennik {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--md-default-fg-color);
}

.kafelek-data {
  font-size: 0.7rem;
  color: var(--md-default-fg-color--light);
}

.kafelek-zakres {
  font-size: 0.7rem;
  color: var(--md-default-fg-color--lighter);
  margin-top: 0.5rem;
}

.prawo-zastrzezenia {
  margin-top: 1.25rem;
  padding: 1.25rem;
  background: var(--md-code-bg-color);
  border-radius: 4px;
  border-left: 3px solid var(--md-default-fg-color--lighter);
  font-size: 0.72rem;
  line-height: 1.5;
  color: var(--md-default-fg-color--light);
}

.prawo-zastrzezenia h2 {
  margin-top: 0;
  font-size: 1rem;
  color: var(--md-default-fg-color);
}

.prawo-zastrzezenia p {
  margin: 0.75rem 0;
}
</style>
