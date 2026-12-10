(() => {
    const themeButton = document.getElementById('theme-toggle');
    const savedTheme = localStorage.getItem('moviedb-theme');
    if (savedTheme === 'light' || savedTheme === 'dark') {
        document.documentElement.dataset.theme = savedTheme;
    }
    themeButton?.addEventListener('click', () => {
        const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
        document.documentElement.dataset.theme = next;
        localStorage.setItem('moviedb-theme', next);
    });

    const menuButton = document.querySelector('.menu-toggle');
    const menu = document.getElementById('primary-nav');
    menuButton?.addEventListener('click', () => {
        const open = menu.classList.toggle('is-open');
        menuButton.setAttribute('aria-expanded', String(open));
        menuButton.setAttribute('aria-label', open ? 'Цэс хаах' : 'Цэс нээх');
    });

    document.querySelectorAll('img[data-fallback]').forEach((image) => {
        image.addEventListener('error', () => {
            if (image.src !== image.dataset.fallback) image.src = image.dataset.fallback;
        }, { once: true });
    });

    const header = document.querySelector('.site-header--home');
    if (header) {
        const updateHeader = () => header.classList.toggle('is-stuck', window.scrollY > 24);
        updateHeader();
        window.addEventListener('scroll', updateHeader, { passive: true });
    }

    const slides = [...document.querySelectorAll('[data-hero-slide]')];
    const images = [...document.querySelectorAll('.hero-image')];
    const title = document.querySelector('[data-feature-title]');
    const year = document.querySelector('[data-feature-year]');
    const link = document.querySelector('[data-feature-link]');
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (slides.length > 1 && images.length === slides.length && !reducedMotion) {
        let current = 0;
        window.setInterval(() => {
            images[current].classList.remove('is-active');
            current = (current + 1) % slides.length;
            images[current].classList.add('is-active');
            if (title) title.textContent = slides[current].dataset.title;
            if (year) year.textContent = slides[current].dataset.year;
            if (link) link.href = slides[current].dataset.url;
        }, 9000);
    }

    document.querySelectorAll('[data-password-toggle]').forEach((button) => {
        button.addEventListener('click', () => {
            const field = document.getElementById(button.getAttribute('aria-controls'));
            if (!field) return;
            const visible = field.type === 'password';
            field.type = visible ? 'text' : 'password';
            button.textContent = visible ? 'Нуух' : 'Харах';
            button.setAttribute('aria-pressed', String(visible));
        });
    });

    const rating = document.getElementById('rating');
    const ratingValue = document.getElementById('rating-value');
    rating?.addEventListener('input', () => {
        if (ratingValue) ratingValue.textContent = `${rating.value}%`;
    });

    const movieInput = document.getElementById('movie');
    const personInput = document.getElementById('person');
    const autocomplete = (input, url, list) => {
        if (!input || !list) return;
        let timer;
        input.addEventListener('input', () => {
            window.clearTimeout(timer);
            timer = window.setTimeout(async () => {
                try {
                    const response = await fetch(`${url}${encodeURIComponent(input.value)}`);
                    if (!response.ok) throw new Error(`Autocomplete failed (${response.status})`);
                    const values = await response.json();
                    list.replaceChildren(...values.map((value) => {
                        const option = document.createElement('option');
                        option.value = value;
                        return option;
                    }));
                } catch (error) {
                    console.error(error);
                }
            }, 180);
        });
    };
    autocomplete(movieInput, '/api/movies?q=', document.getElementById('ml'));
    autocomplete(personInput, '/api/people?q=', document.getElementById('pl'));

    const role = document.getElementById('role');
    const createPerson = document.querySelector('[name="create_person"]');
    const updateCrewFields = () => {
        const roles = document.getElementById('roles-wrap');
        const born = document.getElementById('born-wrap');
        if (roles) roles.hidden = role?.value !== 'ACTED_IN';
        if (born) born.hidden = !createPerson?.checked;
    };
    role?.addEventListener('change', updateCrewFields);
    createPerson?.addEventListener('change', updateCrewFields);
    updateCrewFields();

    window.setTimeout(() => {
        document.querySelectorAll('.flash').forEach((message) => message.remove());
    }, 5000);
})();
