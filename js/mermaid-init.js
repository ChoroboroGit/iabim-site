// Mermaid lazy loading - ładuje tylko gdy strona ma diagramy
(function() {
    window.addEventListener('DOMContentLoaded', function() {
        var diagrams = document.querySelectorAll('.mermaid');
        if (diagrams.length === 0) return; // brak diagramów = nie ładuj

        var script = document.createElement('script');
        script.src = 'https://unpkg.com/mermaid@10/dist/mermaid.min.js';
        script.onload = function() {
            mermaid.initialize({
                startOnLoad: false,
                theme: 'base',
                themeVariables: {
                    primaryColor: '#e1f5fe',
                    primaryBorderColor: '#00b8d4',
                    primaryTextColor: '#01579b',
                    lineColor: '#00b8d4',
                    arrowheadColor: '#00b8d4',
                    nodeBorderRadius: '4px'
                },
                flowchart: {
                    nodeSpacing: 50,
                    rankSpacing: 50,
                    curve: 'basis'
                }
            });
            diagrams.forEach(function(el) {
                var code = el.textContent;
                code = code.replace(/&gt;/g, '>').replace(/&lt;/g, '<').replace(/&amp;/g, '&');
                el.textContent = code;
            });
            mermaid.init(undefined, '.mermaid');
        };
        document.head.appendChild(script);
    });
})();
