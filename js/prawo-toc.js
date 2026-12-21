/* Hierarchiczny spis treści - toggle rozwijanie/zwijanie */
/* Delegacja zdarzeń - działa zawsze */

console.log('prawo-toc.js załadowany');

document.addEventListener('click', function(e) {
  // Sprawdź czy kliknięto w toggle
  if (!e.target.classList.contains('toc-toggle')) {
    return;
  }

  e.preventDefault();
  e.stopPropagation();

  var toggle = e.target;
  var targetId = toggle.getAttribute('data-target');
  var targetUl = document.getElementById('toc-' + targetId);

  if (!targetUl) {
    console.log('Nie znaleziono: toc-' + targetId);
    return;
  }

  var isCollapsed = targetUl.classList.contains('toc-collapsed');

  if (isCollapsed) {
    targetUl.classList.remove('toc-collapsed');
    targetUl.classList.add('toc-expanded');
    toggle.classList.add('expanded');
    toggle.textContent = '▼';
  } else {
    targetUl.classList.remove('toc-expanded');
    targetUl.classList.add('toc-collapsed');
    toggle.classList.remove('expanded');
    toggle.textContent = '▶';
  }
});
