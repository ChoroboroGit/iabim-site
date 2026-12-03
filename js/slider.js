/**
 * Hero Slider - iABIM
 * Płynne przenikanie zdjęć (crossfade)
 * 8s wyświetlanie, 2s przejście
 */
(function() {
  'use strict';

  // Poczekaj na załadowanie DOM
  document.addEventListener('DOMContentLoaded', function() {
    const slides = document.querySelectorAll('.hero-slide');
    const captions = document.querySelectorAll('.hero-caption');

    // Sprawdź czy elementy istnieją (tylko strona główna)
    if (slides.length === 0) return;

    let currentIndex = 0;
    const slideCount = slides.length;
    const displayTime = 10000; // 10 sekund wyświetlania

    // Funkcja zmiany slajdu
    function nextSlide() {
      // Usuń aktywną klasę z obecnego slajdu i podpisu
      slides[currentIndex].classList.remove('active');
      if (captions[currentIndex]) {
        captions[currentIndex].classList.remove('active');
      }

      // Przejdź do następnego slajdu
      currentIndex = (currentIndex + 1) % slideCount;

      // Dodaj aktywną klasę do nowego slajdu i podpisu
      slides[currentIndex].classList.add('active');
      if (captions[currentIndex]) {
        captions[currentIndex].classList.add('active');
      }
    }

    // Sprawdź preferencje użytkownika dotyczące animacji
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Uruchom autoplay tylko jeśli użytkownik nie preferuje ograniczonych animacji
    if (!prefersReducedMotion) {
      setInterval(nextSlide, displayTime);
    }

    // Preload pozostałych obrazów
    slides.forEach(function(slide) {
      const bgImage = slide.style.backgroundImage;
      if (bgImage) {
        const url = bgImage.replace(/url\(['"]?([^'"]+)['"]?\)/i, '$1');
        const img = new Image();
        img.src = url;
      }
    });
  });
})();
