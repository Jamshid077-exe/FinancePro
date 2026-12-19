document.addEventListener("DOMContentLoaded", function() {
    // Инициализация календаря Flatpickr в формате ДД.ММ.ГГГГ
    if (typeof flatpickr !== 'undefined') {
        flatpickr(".date-picker-input", {
            dateFormat: "d.m.Y",
            locale: "ru",
            allowInput: true,
            disableMobile: true
        });
    }

    // Авторасчет +30 дней для подписок
    const newSubDateInput = document.getElementById('newSubDate');
    const nextPaymentPreview = document.getElementById('nextPaymentPreview');
    if (newSubDateInput && nextPaymentPreview) {
        function updateNextSubDate() {
            const parts = newSubDateInput.value.split('.');
            if (parts.length === 3) {
                const d = new Date(parts[2], parts[1] - 1, parts[0]);
                if (!isNaN(d)) {
                    d.setDate(d.getDate() + 30);
                    const dd = String(d.getDate()).padStart(2, '0');
                    const mm = String(d.getMonth() + 1).padStart(2, '0');
                    const yyyy = d.getFullYear();
                    const isUz = document.documentElement.lang === 'uz';
                    const nextLabel = isUz ? "Keyingi to'lov (+30 kun)" : "Следующий платеж (+30 дней)";
                    nextPaymentPreview.innerHTML = `<i class="bi bi-arrow-repeat me-1"></i>${nextLabel}: <strong>${dd}.${mm}.${yyyy}</strong>`;
                }
            }
        }
        newSubDateInput.addEventListener('change', updateNextSubDate);
        newSubDateInput.addEventListener('input', updateNextSubDate);
        updateNextSubDate();
    }

    // Переключение темной/светлой темы
    const themeBtn = document.getElementById('themeToggleBtn');
    const themeIcon = document.getElementById('themeIcon');
    if (themeBtn && themeIcon) {
        function updateThemeIcon(theme) {
            themeIcon.className = theme === 'dark' ? 'bi bi-sun-fill text-warning' : 'bi bi-moon-stars-fill';
        }
        updateThemeIcon(document.documentElement.getAttribute('data-bs-theme'));

        themeBtn.addEventListener('click', () => {
            const currentTheme = document.documentElement.getAttribute('data-bs-theme');
            const nextTheme = currentTheme === 'dark' ? 'light' : 'dark';
            document.documentElement.setAttribute('data-bs-theme', nextTheme);
            localStorage.setItem('theme', nextTheme);
            updateThemeIcon(nextTheme);
        });
    }

    // Маска ввода сумм (пробелы между тысячами)
    document.querySelectorAll('.amount-input').forEach(function(input) {
        input.addEventListener('input', function() {
            let value = this.value.replace(/[^\d.,]/g, '');
            let parts = value.split(/[.,]/);
            parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
            this.value = parts.length > 1 ? parts[0] + '.' + parts[1].slice(0, 2) : parts[0];
        });
    });
});

// Переключение иконки (Пресет / URL)
function toggleIconMode(suffix, mode) {
    const presetBlock = document.getElementById('presetBlock' + suffix);
    const urlBlock = document.getElementById('urlBlock' + suffix);
    if (presetBlock && urlBlock) {
        if (mode === 'url') {
            presetBlock.style.display = 'none';
            urlBlock.style.display = 'block';
        } else {
            presetBlock.style.display = 'block';
            urlBlock.style.display = 'none';
        }
    }
}