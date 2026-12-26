/**
 * ========================================================
 * محرك القوائم المنسدلة الحديثة والذكية (Custom Select Engine)
 * للمنصة الأكاديمية لإدارة الدرجات
 * ========================================================
 */

(function () {
    'use strict';

    // تطبيع الحروف العربية للبحث السلس (معالجة الهمزات والتاء المربوطة)
    function normalizeArabic(text) {
        if (!text) return '';
        return text.toString()
            .trim()
            .toLowerCase()
            .replace(/[أإآ]/g, 'ا')
            .replace(/ة/g, 'ه')
            .replace(/ى/g, 'ي')
            .replace(/[\u064B-\u065F]/g, ''); // إزالة التشكيل
    }

    const SVG_CHEVRON = `<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"></path>
    </svg>`;

    const SVG_CHECK = `<svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="3" d="M5 13l4 4L19 7"></path>
    </svg>`;

    const SVG_SEARCH = `<svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path>
    </svg>`;

    // إغلاق جميع القوائم المفتوحة
    function closeAllDropdowns(exceptWrapper) {
        document.querySelectorAll('.custom-select-wrapper.is-open').forEach(wrapper => {
            if (wrapper !== exceptWrapper) {
                wrapper.classList.remove('is-open');
                wrapper.classList.remove('opens-up');
                const trigger = wrapper.querySelector('.custom-select-trigger');
                if (trigger) trigger.setAttribute('aria-expanded', 'false');
            }
        });
    }

    class CustomSelect {
        constructor(selectElement) {
            this.select = selectElement;
            if (this.select._customSelectInstance) {
                return this.select._customSelectInstance;
            }
            this.select._customSelectInstance = this;
            this.init();
        }

        init() {
            // إخفاء الـ select الأصلي برمجياً
            this.select.classList.add('custom-select-hidden');
            this.select.setAttribute('tabindex', '-1');

            // إنشاء الحاوية الأساسية
            this.wrapper = document.createElement('div');
            this.wrapper.className = 'custom-select-wrapper';
            
            // نقل أصناف التصميم التلقائية
            if (this.select.classList.contains('text-xs') || this.select.classList.contains('py-1.5')) {
                this.wrapper.classList.add('custom-select-sm');
            }
            if (this.select.classList.contains('w-full') || this.select.style.width === '100%') {
                this.wrapper.classList.add('w-full');
            }

            // إدراج الحاوية في مكان الـ select الأصلي
            this.select.parentNode.insertBefore(this.wrapper, this.select);
            this.wrapper.appendChild(this.select);

            // إنشاء زر القائمة (Trigger)
            this.trigger = document.createElement('button');
            this.trigger.type = 'button';
            this.trigger.className = 'custom-select-trigger';
            this.trigger.setAttribute('aria-haspopup', 'listbox');
            this.trigger.setAttribute('aria-expanded', 'false');
            if (this.select.disabled) {
                this.trigger.classList.add('disabled');
                this.trigger.disabled = true;
            }

            this.label = document.createElement('span');
            this.label.className = 'custom-select-label';

            this.arrow = document.createElement('span');
            this.arrow.className = 'custom-select-arrow';
            this.arrow.innerHTML = SVG_CHEVRON;

            this.trigger.appendChild(this.label);
            this.trigger.appendChild(this.arrow);
            this.wrapper.appendChild(this.trigger);

            // إنشاء لوحة القائمة (Menu)
            this.menu = document.createElement('div');
            this.menu.className = 'custom-select-menu';
            this.menu.setAttribute('role', 'listbox');

            // حاوية الخيارات
            this.optionsContainer = document.createElement('div');
            this.optionsContainer.className = 'custom-select-options';

            this.wrapper.appendChild(this.menu);

            // بناء الخيارات
            this.buildOptions();

            // ربط الأحداث
            this.bindEvents();

            // مراقبة أي تحديثات على الـ select الأصلي (إضافة أو إزالة خيارات)
            this.observeChanges();
        }

        buildOptions() {
            this.menu.innerHTML = '';
            this.optionsContainer.innerHTML = '';

            const options = Array.from(this.select.options);
            const totalCount = options.length;

            // إذا كان عدد الخيارات 6 فما فوق، نضيف مربع بحث سريع
            if (totalCount >= 6) {
                const searchBox = document.createElement('div');
                searchBox.className = 'custom-select-search-box';

                const searchIcon = document.createElement('span');
                searchIcon.className = 'custom-select-search-icon';
                searchIcon.innerHTML = SVG_SEARCH;

                this.searchInput = document.createElement('input');
                this.searchInput.type = 'text';
                this.searchInput.className = 'custom-select-search-input';
                this.searchInput.placeholder = 'بحث سريع في الخيارات...';
                this.searchInput.setAttribute('autocomplete', 'off');

                this.searchInput.addEventListener('input', (e) => {
                    this.filterOptions(e.target.value);
                });

                // منع إغلاق القائمة عند النقر داخل مربع البحث
                this.searchInput.addEventListener('click', (e) => e.stopPropagation());
                this.searchInput.addEventListener('keydown', (e) => {
                    e.stopPropagation();
                    if (e.key === 'Escape') this.close();
                });

                searchBox.appendChild(searchIcon);
                searchBox.appendChild(this.searchInput);
                this.menu.appendChild(searchBox);
            } else {
                this.searchInput = null;
            }

            this.menu.appendChild(this.optionsContainer);

            // بناء العناصر
            let selectedFound = false;

            Array.from(this.select.children).forEach(child => {
                if (child.tagName === 'OPTGROUP') {
                    const groupLabel = document.createElement('div');
                    groupLabel.className = 'custom-select-optgroup-label';
                    groupLabel.textContent = child.label;
                    this.optionsContainer.appendChild(groupLabel);

                    Array.from(child.children).forEach(opt => {
                        this.createOptionElement(opt);
                    });
                } else if (child.tagName === 'OPTION') {
                    this.createOptionElement(child);
                }
            });

            // رسالة عند عدم العثور على نتائج بحث
            this.noResultsEl = document.createElement('div');
            this.noResultsEl.className = 'custom-select-no-results';
            this.noResultsEl.textContent = 'لا توجد نتائج مطابقة لعملية البحث';
            this.noResultsEl.style.display = 'none';
            this.optionsContainer.appendChild(this.noResultsEl);

            this.syncFromSelect();
        }

        createOptionElement(opt) {
            const item = document.createElement('div');
            item.className = 'custom-select-option';
            item.setAttribute('role', 'option');
            item.dataset.value = opt.value;
            item.dataset.text = opt.textContent;

            const textSpan = document.createElement('span');
            textSpan.className = 'truncate';
            textSpan.textContent = opt.textContent;
            item.appendChild(textSpan);

            if (opt.selected) {
                item.classList.add('is-selected');
                const check = document.createElement('span');
                check.className = 'custom-select-check';
                check.innerHTML = SVG_CHECK;
                item.appendChild(check);
            }

            if (opt.disabled) {
                item.classList.add('opacity-40', 'cursor-not-allowed');
            } else {
                item.addEventListener('click', (e) => {
                    e.stopPropagation();
                    this.selectOption(opt.value);
                });
            }

            this.optionsContainer.appendChild(item);
        }

        filterOptions(query) {
            const term = normalizeArabic(query);
            let visibleCount = 0;

            const items = this.optionsContainer.querySelectorAll('.custom-select-option');
            items.forEach(item => {
                const text = normalizeArabic(item.dataset.text);
                if (!term || text.includes(term)) {
                    item.style.display = 'flex';
                    visibleCount++;
                } else {
                    item.style.display = 'none';
                }
            });

            // إخفاء أو إظهار ترويسات المجموعات إذا لم تعد تحوي عناصر ظاهرة
            this.optionsContainer.querySelectorAll('.custom-select-optgroup-label').forEach(lbl => {
                let next = lbl.nextElementSibling;
                let hasVisible = false;
                while (next && !next.classList.contains('custom-select-optgroup-label') && !next.classList.contains('custom-select-no-results')) {
                    if (next.style.display !== 'none') {
                        hasVisible = true;
                        break;
                    }
                    next = next.nextElementSibling;
                }
                lbl.style.display = hasVisible ? 'block' : 'none';
            });

            if (this.noResultsEl) {
                this.noResultsEl.style.display = visibleCount === 0 ? 'block' : 'none';
            }
        }

        selectOption(value) {
            if (this.select.value !== value) {
                this.select.value = value;
                this.syncFromSelect();

                // إطلاق أحداث التغيير المعتمدة في المتصفح و Django
                const changeEvent = new Event('change', { bubbles: true });
                const inputEvent = new Event('input', { bubbles: true });
                this.select.dispatchEvent(inputEvent);
                this.select.dispatchEvent(changeEvent);
            } else {
                this.syncFromSelect();
            }
            this.close();
        }

        syncFromSelect() {
            const selectedOpt = this.select.options[this.select.selectedIndex];
            if (selectedOpt) {
                this.label.textContent = selectedOpt.textContent;
                this.label.classList.remove('is-placeholder');
            } else {
                this.label.textContent = this.select.getAttribute('placeholder') || 'اختر من القائمة...';
                this.label.classList.add('is-placeholder');
            }

            // تحديث أصناف الخيارات داخل القائمة
            const items = this.optionsContainer.querySelectorAll('.custom-select-option');
            items.forEach(item => {
                const check = item.querySelector('.custom-select-check');
                if (item.dataset.value === this.select.value) {
                    item.classList.add('is-selected');
                    if (!check) {
                        const checkEl = document.createElement('span');
                        checkEl.className = 'custom-select-check';
                        checkEl.innerHTML = SVG_CHECK;
                        item.appendChild(checkEl);
                    }
                } else {
                    item.classList.remove('is-selected');
                    if (check) check.remove();
                }
            });
        }

        open() {
            if (this.select.disabled) return;
            closeAllDropdowns(this.wrapper);

            // تحديد اتجاه الفتح (أعلى أم أسفل) لتفادي الخروج عن حدود الشاشة
            const rect = this.wrapper.getBoundingClientRect();
            const spaceBelow = window.innerHeight - rect.bottom;
            const menuApproxHeight = 270;

            if (spaceBelow < menuApproxHeight && rect.top > menuApproxHeight) {
                this.wrapper.classList.add('opens-up');
            } else {
                this.wrapper.classList.remove('opens-up');
            }

            this.wrapper.classList.add('is-open');
            this.trigger.setAttribute('aria-expanded', 'true');

            // تصفير البحث والتركيز عليه إن وجد
            if (this.searchInput) {
                this.searchInput.value = '';
                this.filterOptions('');
                setTimeout(() => this.searchInput.focus(), 60);
            }

            // التمرير للخيار النشط تلقائياً
            setTimeout(() => {
                const selectedItem = this.optionsContainer.querySelector('.custom-select-option.is-selected');
                if (selectedItem) {
                    selectedItem.scrollIntoView({ block: 'nearest' });
                }
            }, 50);
        }

        close() {
            this.wrapper.classList.remove('is-open');
            this.wrapper.classList.remove('opens-up');
            this.trigger.setAttribute('aria-expanded', 'false');
        }

        toggle() {
            if (this.wrapper.classList.contains('is-open')) {
                this.close();
            } else {
                this.open();
            }
        }

        bindEvents() {
            this.trigger.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                this.toggle();
            });

            // لوحة المفاتيح
            this.trigger.addEventListener('keydown', (e) => {
                if (e.key === ' ' || e.key === 'Enter' || e.key === 'ArrowDown') {
                    e.preventDefault();
                    this.open();
                } else if (e.key === 'Escape') {
                    this.close();
                }
            });

            // الاستماع لأي تغيير مباشر على الـ select الأصلي
            this.select.addEventListener('change', () => {
                this.syncFromSelect();
            });
        }

        observeChanges() {
            // مراقبة تحديث الخيارات داخل الـ select الأصلي تلقائياً
            const observer = new MutationObserver(() => {
                this.buildOptions();
            });

            observer.observe(this.select, {
                childList: true,
                subtree: true,
                attributes: true,
                attributeFilter: ['disabled', 'value']
            });
        }
    }

    // اعتراف بتغيير خاصية .value عبر JavaScript (لتوافق النوافذ المنبثقة)
    const selectDescriptor = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
    if (selectDescriptor && selectDescriptor.set) {
        Object.defineProperty(HTMLSelectElement.prototype, 'value', {
            set: function (val) {
                selectDescriptor.set.call(this, val);
                if (this._customSelectInstance) {
                    this._customSelectInstance.syncFromSelect();
                }
            },
            get: function () {
                return selectDescriptor.get.call(this);
            }
        });
    }

    // إغلاق القوائم عند النقر في أي مكان خارجها
    document.addEventListener('click', (e) => {
        if (!e.target.closest('.custom-select-wrapper')) {
            closeAllDropdowns();
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            closeAllDropdowns();
        }
    });

    // التهيئة التلقائية
    function initCustomSelects(root = document) {
        const selects = root.querySelectorAll('select:not([data-no-custom]):not([multiple]):not(.no-custom-select)');
        selects.forEach(select => {
            if (!select._customSelectInstance) {
                new CustomSelect(select);
            }
        });
    }

    // تصدير الكائن العام للاستخدام في أي وقت
    window.CustomSelect = {
        init: initCustomSelects,
        sync: function (select) {
            if (select && select._customSelectInstance) {
                select._customSelectInstance.syncFromSelect();
            }
        },
        syncAll: function () {
            document.querySelectorAll('select').forEach(select => {
                if (select._customSelectInstance) {
                    select._customSelectInstance.syncFromSelect();
                }
            });
        }
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => initCustomSelects());
    } else {
        initCustomSelects();
    }
})();
