import { categoriesApi, productsApi } from './api.js';
import { currency } from './ui.js';

const PAGE_SIZE = 10;

const table = document.querySelector('#admin-table');
const tbody = table.querySelector('tbody');
const categoryFilter = document.querySelector('#category-filter');
const addButton = document.querySelector('#add-product');
const pager = document.querySelector('#admin-pager');
const statusLine = document.querySelector('#admin-status');

const state = {
    categories: new Map(),
    categoryId: '',
    offset: 0,
    total: 0,
    loading: false,
};

const el = (tag, text) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
};

const setStatus = (text = '') => {
    statusLine.textContent = text;
};

const setLoading = (value) => {
    state.loading = value;
    table.setAttribute('aria-busy', String(value));
    addButton.disabled = value;
};

const categoryName = (id) => state.categories.get(id) ?? '—';

const renderEmpty = (text) => {
    const row = el('tr');
    row.dataset.empty = 'true';

    const cell = el('td', text);
    cell.colSpan = 6;

    row.append(cell);
    tbody.replaceChildren(row);
};

const createRow = (product) => {
    const row = el('tr');
    row.dataset.productId = String(product.id);

    row.append(
        el('td', `#${product.id}`),
        el('td', product.title),
        el('td', categoryName(product.category_id)),
        el('td', currency.format(product.price)),
        el('td', String(product.stock_count)),
    );

    const actions = el('td');

    const editButton = el('button', 'Изменить');
    editButton.type = 'button';
    editButton.dataset.action = 'edit';
    editButton.setAttribute('aria-label', `Изменить товар «${product.title}»`);

    const deleteButton = el('button', 'Удалить');
    deleteButton.type = 'button';
    deleteButton.dataset.action = 'delete';
    deleteButton.setAttribute('aria-label', `Удалить товар «${product.title}»`);

    actions.append(editButton, deleteButton);
    row.append(actions);

    return row;
};

const renderRows = (products) => {
    tbody.replaceChildren();

    if (products.length === 0) {
        renderEmpty('Товаров не найдено');
        return;
    }

    tbody.append(...products.map(createRow));
};

const insertRow = (product) => {
    if (tbody.querySelector('[data-empty]')) tbody.replaceChildren();
    tbody.prepend(createRow(product));
};

const replaceRow = (product) => {
    const current = tbody.querySelector(`tr[data-product-id="${product.id}"]`);
    if (!current) {
        insertRow(product);
        return;
    }
    current.replaceWith(createRow(product));
};

const animateRemoval = (row) => {
    if (typeof row.animate !== 'function') {
        row.remove();
        return;
    }

    const animation = row.animate(
        [{opacity: 1}, {opacity: 0}],
        {duration: 220, easing: 'ease-out'},
    );

    animation.onfinish = () => row.remove();
};

const renderPager = () => {
    const pageCount = Math.max(1, Math.ceil(state.total / PAGE_SIZE));
    const page = Math.floor(state.offset / PAGE_SIZE) + 1;
    const from = state.total === 0 ? 0 : state.offset + 1;
    const to = Math.min(state.offset + PAGE_SIZE, state.total);

    const previous = el('button', 'Назад');
    previous.type = 'button';
    previous.disabled = state.offset === 0;

    const next = el('button', 'Вперёд');
    next.type = 'button';
    next.disabled = to >= state.total;

    pager.replaceChildren(
        previous,
        el('span', `Записи ${from}–${to} из ${state.total}`),
        el('span', `Страница ${page} из ${pageCount}`),
        next,
    );

    previous.addEventListener('click', () => {
        if (state.loading) return;
        state.offset = Math.max(0, state.offset - PAGE_SIZE);
        load();
    });

    next.addEventListener('click', () => {
        if (state.loading) return;
        state.offset += PAGE_SIZE;
        load();
    });
};

const load = async () => {
    setLoading(true);
    setStatus('Загрузка списка товаров…');

    try {
        const data = await productsApi.list({
            category_id: state.categoryId || undefined,
            limit: PAGE_SIZE,
            offset: state.offset,
        });

        state.total = data.total;
        state.offset = data.offset;

        renderRows(data.results);
        renderPager();
        setStatus('');
    } catch (error) {
        renderEmpty('Не удалось загрузить список товаров');
        renderPager();
        setStatus(`Ошибка: ${error.message}`);
    } finally {
        setLoading(false);
    }
};

const loadCategories = async () => {
    try {
        const categories = await categoriesApi.list();

        state.categories = new Map(categories.map((category) => [category.id, category.name]));

        categories.forEach((category) => {
            const option = el('option', `${category.name} (${category.product_count})`);
            option.value = String(category.id);
            categoryFilter.append(option);
        });

        return categories;
    } catch (error) {
        setStatus(`Ошибка загрузки категорий: ${error.message}`);
        return [];
    }
};

const createProductDialog = (categories) => {
    const dialog = el('dialog');
    dialog.setAttribute('aria-labelledby', 'admin-dialog-title');

    const form = el('form');

    const title = el('h2', 'Новый товар');
    title.id = 'admin-dialog-title';

    const closeButton = el('button', '×');
    closeButton.type = 'button';
    closeButton.setAttribute('aria-label', 'Закрыть окно');

    const header = el('div');
    header.append(title, closeButton);

    const categorySelect = el('select');
    categorySelect.name = 'category_id';
    categorySelect.required = true;
    categories.forEach((category) => {
        const option = el('option', category.name);
        option.value = String(category.id);
        categorySelect.append(option);
    });

    const titleInput = el('input');
    titleInput.type = 'text';
    titleInput.name = 'title';
    titleInput.required = true;
    titleInput.minLength = 1;
    titleInput.maxLength = 200;

    const priceInput = el('input');
    priceInput.type = 'number';
    priceInput.name = 'price';
    priceInput.required = true;
    priceInput.min = '0';
    priceInput.step = '0.01';

    const stockInput = el('input');
    stockInput.type = 'number';
    stockInput.name = 'stock_count';
    stockInput.required = true;
    stockInput.min = '0';
    stockInput.step = '1';
    stockInput.value = '0';

    const descriptionInput = el('textarea');
    descriptionInput.name = 'description';
    descriptionInput.maxLength = 5000;
    descriptionInput.rows = 4;

    const field = (labelText, control) => {
        const wrapper = el('label');
        wrapper.append(el('span', labelText), control);
        return wrapper;
    };

    const body = el('div');
    body.append(
        field('Категория', categorySelect),
        field('Название', titleInput),
        field('Цена, ₽', priceInput),
        field('Остаток на складе', stockInput),
        field('Описание', descriptionInput),
    );

    const cancelButton = el('button', 'Отмена');
    cancelButton.type = 'button';

    const submitButton = el('button', 'Сохранить');
    submitButton.type = 'submit';

    const footer = el('div');
    footer.append(cancelButton, submitButton);

    form.append(header, body, footer);
    dialog.append(form);
    document.body.append(dialog);

    let editingId = null;
    let submitting = false;

    const close = () => {
        if (dialog.open) dialog.close();
    };

    const open = (product = null) => {
        editingId = product ? product.id : null;
        title.textContent = product ? `Товар #${product.id}` : 'Новый товар';
        submitButton.textContent = 'Сохранить';

        categorySelect.value = String(product ? product.category_id : categories[0]?.id ?? '');
        titleInput.value = product ? product.title : '';
        priceInput.value = product ? String(product.price) : '';
        stockInput.value = product ? String(product.stock_count) : '0';
        descriptionInput.value = product?.description ?? '';

        dialog.showModal();
        titleInput.focus();
    };

    closeButton.addEventListener('click', close);
    cancelButton.addEventListener('click', close);

    dialog.addEventListener('cancel', (event) => {
        event.preventDefault();
        close();
    });

    dialog.addEventListener('click', (event) => {
        if (event.target === dialog) close();
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (submitting) return;
        if (!form.reportValidity()) return;

        const payload = {
            category_id: Number(categorySelect.value),
            title: titleInput.value.trim(),
            price: Number(priceInput.value),
            description: descriptionInput.value.trim() || null,
            stock_count: Number(stockInput.value),
        };

        submitting = true;
        submitButton.disabled = true;
        submitButton.textContent = 'Сохранение…';

        try {
            if (editingId === null) {
                const created = await productsApi.create(payload);
                const product = await productsApi.get(created.product_id);

                if (state.offset === 0 && !state.categoryId) {
                    insertRow(product);
                    state.total += 1;
                    renderPager();
                } else {
                    state.offset = 0;
                    state.categoryId = '';
                    categoryFilter.value = '';
                    await load();
                }

                setStatus(`Товар «${product.title}» добавлен (id=${product.id})`);
            } else {
                const updated = await productsApi.update(editingId, payload);
                replaceRow(updated);
                setStatus(`Товар «${updated.title}» сохранён`);
            }

            close();
        } catch (error) {
            setStatus(`Ошибка: ${error.message}`);
        } finally {
            submitting = false;
            submitButton.disabled = false;
            submitButton.textContent = 'Сохранить';
        }
    });

    return {open};
};

const createConfirmDialog = () => {
    const dialog = el('dialog');
    const text = el('p');
    text.id = 'admin-confirm-text';
    dialog.setAttribute('aria-labelledby', 'admin-confirm-text');

    const cancelButton = el('button', 'Отмена');
    cancelButton.type = 'button';

    const confirmButton = el('button', 'Удалить');
    confirmButton.type = 'button';

    const actions = el('div');
    actions.append(cancelButton, confirmButton);

    dialog.append(text, actions);
    document.body.append(dialog);

    let resolver = null;

    const finish = (value) => {
        const resolve = resolver;
        resolver = null;
        if (dialog.open) dialog.close();
        resolve?.(value);
    };

    cancelButton.addEventListener('click', () => finish(false));
    confirmButton.addEventListener('click', () => finish(true));

    dialog.addEventListener('cancel', (event) => {
        event.preventDefault();
        finish(false);
    });

    return {
        open(message) {
            text.textContent = message;
            dialog.showModal();
            return new Promise((resolve) => {
                resolver = resolve;
            });
        },
    };
};

const handleDelete = async (row, product) => {
    const confirmed = await confirmDialog.open(
        `Удалить товар «${product.title}» (id=${product.id})? Действие нельзя отменить.`,
    );
    if (!confirmed) return;

    try {
        await productsApi.remove(product.id);

        state.total = Math.max(0, state.total - 1);
        animateRemoval(row);

        if (state.total === 0) {
            state.offset = 0;
            window.setTimeout(() => renderEmpty('Товаров не найдено'), 240);
        } else if (state.offset >= state.total) {
            state.offset = Math.max(0, state.offset - PAGE_SIZE);
            window.setTimeout(load, 240);
        }

        renderPager();
        setStatus(`Товар «${product.title}» удалён`);
    } catch (error) {
        setStatus(`Ошибка: ${error.message}`);
    }
};

const handleEdit = async (row) => {
    const id = Number(row.dataset.productId);

    try {
        const product = await productsApi.get(id);
        productDialog.open(product);
    } catch (error) {
        setStatus(`Ошибка: ${error.message}`);
    }
};

const categories = await loadCategories();
const productDialog = createProductDialog(categories);
const confirmDialog = createConfirmDialog();

categoryFilter.addEventListener('change', () => {
    state.categoryId = categoryFilter.value;
    state.offset = 0;
    load();
});

addButton.addEventListener('click', () => productDialog.open());

tbody.addEventListener('click', (event) => {
    const button = event.target.closest('[data-action]');
    if (!button) return;

    const row = button.closest('tr[data-product-id]');
    if (!row) return;

    const product = {
        id: Number(row.dataset.productId),
        title: row.cells[1]?.textContent ?? '',
    };

    if (button.dataset.action === 'delete') handleDelete(row, product);
    if (button.dataset.action === 'edit') handleEdit(row);
});

await load();