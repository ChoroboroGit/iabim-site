// Funkcja inicjalizująca filtrowanie
function initWiedzaFilter() {
  const filterContainer = document.getElementById('kategorie-filter');
  const grid = document.getElementById('wiedza-grid');

  if (!filterContainer || !grid) return;

  const buttons = filterContainer.querySelectorAll('.kategoria-link');
  const cards = grid.querySelectorAll('.wiedza-card');

  buttons.forEach(btn => {
    btn.onclick = function() {
      const filter = this.dataset.filter;

      // Aktualizuj aktywny przycisk
      buttons.forEach(b => b.classList.remove('active'));
      this.classList.add('active');

      // Filtruj karty
      cards.forEach(card => {
        if (filter === 'all' || card.dataset.problem === filter) {
          card.style.display = '';
        } else {
          card.style.display = 'none';
        }
      });
    };
  });
}

// Funkcja inicjalizująca filtrowanie portfolio
function initPortfolioFilter() {
  const filterContainer = document.querySelector('.portfolio-filter');
  const grid = document.getElementById('portfolio-grid');

  if (!filterContainer || !grid) return;

  const buttons = filterContainer.querySelectorAll('.kategoria-link');
  const cards = grid.querySelectorAll('.portfolio-card');

  buttons.forEach(btn => {
    btn.onclick = function() {
      const filter = this.dataset.filter;

      // Aktualizuj aktywny przycisk
      buttons.forEach(b => b.classList.remove('active'));
      this.classList.add('active');

      // Zawsze pokazuj wszystkie karty (expanded)
      grid.classList.add('expanded');

      // Filtruj karty
      cards.forEach(card => {
        if (filter === 'all' || card.dataset.typ === filter) {
          card.style.display = '';
        } else {
          card.style.display = 'none';
        }
      });
    };
  });
}

// Inicjalizacja: obsługa navigation.instant
if (typeof document$ !== 'undefined') {
  // Material for MkDocs - subscribe do zmian strony
  document$.subscribe(function() {
    initWiedzaFilter();
    initPortfolioFilter();
  });
} else {
  // Fallback dla standardowego ładowania
  document.addEventListener('DOMContentLoaded', function() {
    initWiedzaFilter();
    initPortfolioFilter();
  });
}
