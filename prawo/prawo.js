/* Zwijane menu TOC - sekcja Prawo */
document.addEventListener('DOMContentLoaded', function() {
  document.querySelectorAll('.toc-toggle').forEach(function(toggle) {
    toggle.addEventListener('click', function(e) {
      e.stopPropagation();
      var li = this.closest('.toc-collapsible');
      li.classList.toggle('toc-collapsed');
    });
  });
});
