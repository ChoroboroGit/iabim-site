/**
 * Hero Slider - iABIM
 * Płynne przenikanie zdjęć (crossfade)
 * Kompatybilny z Material navigation.instant
 */
(function() {
  'use strict';

  let sliderInterval = null;

  function initSlider() {
    // Wyczyść poprzedni interval (przy ponownej inicjalizacji)
    if (sliderInterval) {
      clearInterval(sliderInterval);
      sliderInterval = null;
    }

    const slides = document.querySelectorAll('.hero-slide');
    const captions = document.querySelectorAll('.hero-caption');

    // Sprawdź czy elementy istnieją (tylko strona główna)
    if (slides.length === 0) return;

    let currentIndex = 0;
    const slideCount = slides.length;
    const displayTime = 10000; // 10 sekund wyświetlania

    // Funkcja zmiany slajdu
    function nextSlide() {
      slides[currentIndex].classList.remove('active');
      if (captions[currentIndex]) {
        captions[currentIndex].classList.remove('active');
      }

      currentIndex = (currentIndex + 1) % slideCount;

      slides[currentIndex].classList.add('active');
      if (captions[currentIndex]) {
        captions[currentIndex].classList.add('active');
      }
    }

    // Sprawdź preferencje użytkownika
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (!prefersReducedMotion) {
      sliderInterval = setInterval(nextSlide, displayTime);
    }

    // Preload obrazów
    slides.forEach(function(slide) {
      const bgImage = slide.style.backgroundImage;
      if (bgImage) {
        const url = bgImage.replace(/url\(['"]?([^'"]+)['"]?\)/i, '$1');
        const img = new Image();
        img.src = url;
      }
    });
  }

  // Inicjalizacja: obsługa navigation.instant
  if (typeof document$ !== 'undefined') {
    // Material for MkDocs - subscribe do zmian strony
    document$.subscribe(function() {
      initSlider();
    });
  } else {
    // Fallback dla standardowego ładowania
    document.addEventListener('DOMContentLoaded', initSlider);
  }
})();

/**
 * Page Transitions - płynne przejścia między stronami
 * TYMCZASOWO WYŁĄCZONE - test slidera
 */
/*
(function() {
  'use strict';

  document.addEventListener('DOMContentLoaded', function() {
    // Przechwytuj kliknięcia w linki wewnętrzne
    document.addEventListener('click', function(e) {
      const link = e.target.closest('a');

      // Sprawdź czy to link wewnętrzny
      if (!link) return;
      if (link.hostname !== window.location.hostname) return;
      if (link.hash && link.pathname === window.location.pathname) return; // anchor na tej samej stronie
      if (link.target === '_blank') return;
      if (e.ctrlKey || e.metaKey || e.shiftKey) return; // modifier keys

      e.preventDefault();
      const href = link.href;

      // Dodaj klasę fade-out
      document.body.classList.add('page-leaving');

      // Poczekaj na animację i przejdź
      setTimeout(function() {
        window.location.href = href;
      }, 300);
    });
  });
})();
*/
