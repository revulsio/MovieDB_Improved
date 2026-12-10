(() => {
    const input = document.getElementById('global-search');
    const results = document.getElementById('search-results');
    if (!input || !results) return;

    let timer;
    let controller;
    let selected = -1;
    let currentItems = [];
    const hide = () => {
        results.hidden = true;
        input.setAttribute('aria-expanded', 'false');
        selected = -1;
    };

    const showMessage = (message) => {
        currentItems = [];
        const row = document.createElement('div');
        row.className = message === 'Хайж байна…' ? 'search-loading' : 'search-result-copy';
        row.textContent = message;
        results.replaceChildren(row);
        results.hidden = false;
        input.setAttribute('aria-expanded', 'true');
    };

    const render = (items) => {
        currentItems = items;
        selected = -1;
        if (!items.length) {
            showMessage('Тохирох үр дүн олдсонгүй.');
            return;
        }
        const fragment = document.createDocumentFragment();
        items.forEach((item, index) => {
            const link = document.createElement('a');
            link.className = 'search-result';
            link.href = item.url;
            link.role = 'option';
            link.setAttribute('aria-selected', 'false');
            link.dataset.index = String(index);

            const image = document.createElement('img');
            image.src = item.image || input.dataset.placeholder;
            image.alt = '';
            image.loading = 'lazy';
            image.addEventListener('error', () => {
                if (image.src !== input.dataset.placeholder) image.src = input.dataset.placeholder;
            }, { once: true });
            const copy = document.createElement('span');
            copy.className = 'search-result-copy';
            const title = document.createElement('strong');
            title.textContent = item.title;
            const subtitle = document.createElement('small');
            subtitle.textContent = item.released || 'Он тодорхойгүй';
            copy.append(title, subtitle);
            const kind = document.createElement('span');
            kind.className = 'search-kind';
            kind.textContent = item.kind || 'Кино';
            link.append(image, copy, kind);
            fragment.append(link);
        });
        results.replaceChildren(fragment);
        results.hidden = false;
        input.setAttribute('aria-expanded', 'true');
    };

    const choose = (index) => {
        const links = [...results.querySelectorAll('.search-result')];
        if (!links.length) return;
        selected = (index + links.length) % links.length;
        links.forEach((link, i) => {
            const active = i === selected;
            link.setAttribute('aria-selected', String(active));
            if (active) link.scrollIntoView({ block: 'nearest' });
        });
    };

    input.addEventListener('input', () => {
        window.clearTimeout(timer);
        controller?.abort();
        const query = input.value.trim();
        if (query.length < 2) {
            hide();
            return;
        }
        timer = window.setTimeout(async () => {
            controller = new AbortController();
            showMessage('Хайж байна…');
            try {
                const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal });
                if (!response.ok) throw new Error(`Search failed (${response.status})`);
                const items = await response.json();
                if (query !== input.value.trim()) return;
                render(items);
            } catch (error) {
                if (error.name === 'AbortError') return;
                console.error(error);
                showMessage('Хайлт хийхэд алдаа гарлаа.');
            }
        }, 220);
    });

    input.addEventListener('keydown', (event) => {
        if (results.hidden) return;
        if (event.key === 'ArrowDown') {
            event.preventDefault();
            choose(selected + 1);
        } else if (event.key === 'ArrowUp') {
            event.preventDefault();
            choose(selected < 0 ? currentItems.length - 1 : selected - 1);
        } else if (event.key === 'Enter' && selected >= 0) {
            event.preventDefault();
            results.querySelectorAll('.search-result')[selected]?.click();
        } else if (event.key === 'Escape') {
            hide();
        }
    });
    document.addEventListener('click', (event) => {
        if (!event.target.closest('.site-search')) hide();
    });
    input.addEventListener('blur', () => window.setTimeout(() => {
        if (!results.contains(document.activeElement)) hide();
    }, 100));
})();
