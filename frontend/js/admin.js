import { categoriesApi, productsApi } from './api.js';
import { clearSession, getUser, requireSession } from './auth.js';
import { currency, makeElement } from './ui.js';
import { showToast } from './toast.js';

const currentUser = requireSession() ? getUser() : null;
const role = currentUser?.role ?? 'guest';
const canEdit = role === 'manager' || role === 'admin';
const canDelete = role === 'admin';

const ROLE_NAMES = {
    admin: 'администратор',
    manager: 'менеджер',
    user: 'пользователь',
};

const PAGE_SIZE = 10;
const SKELETON_ROWS = 5;
const SKELETON_WIDTHS = [30, 70, 55, 35, 30, 50];
const MIN_SKELETON_MS = 500;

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
    results: [],
    loading: false,
};

const spinner = () => {
    const node = makeElement('span', 'spinner');
    node.setAttribute('aria-hidden', 'true');
    return node;
};

const wait = (ms) => new Promise((resolve) => {
    setTimeout(resolve, ms);
});

const setStatus = (text = '', tone = 'info') => {
    statusLine.textContent = text;
    statusLine.dataset.tone = tone;
};

const notify = (error, retry) => {
    showToast({
        text: error.message,
        actionLabel: retry ? 'Повторить' : undefined,
        onAction: retry,
    });
};

const categoryName = (id) => state.categories.get(id) ?? '—';

const renderSkeleton = () => {
    const rows = Array.from({length: SKELETON_ROWS}, () => {
        const row = makeElement('tr', 'admin-table__row');
        row.dataset.skeleton = 'true';

        SKELETON_WIDTHS.forEach((width) => {
            const cell = makeElement('td', 'admin-table__cell');
            const bar = makeElement('span', 'skeleton');
            bar.style.width = `${width}%`;
            cell.append(bar);
            row.append(cell);
        });

        return row;
    });

    tbody.replaceChildren(...rows);
};

const renderEmpty = (text) => {
    const row = makeElement('tr', 'admin-table__row');
    row.dataset.empty = 'true';

    const cell = makeElement('td', 'admin-table__cell admin-table__empty', text);
    cell.colSpan = 6;

    row.append(cell);
    tbody.replaceChildren(row);
};

const createRow = (product) => {
    const row = makeElement('tr', 'admin-table__row');
    row.dataset.productId = String(product.id);

    row.append(
        makeElement('td', 'admin-table__cell admin-table__cell--id', `#${product.id}`),
        makeElement('td', 'admin-table__cell admin-table__cell--title', product.title),
        makeElement('td', 'admin-table__cell', categoryName(product.category_id)),
        makeElement('td', 'admin-table__cell admin-table__cell--number', currency.format(product.price)),
        makeElement('td', 'admin-table__cell admin-table__cell--number', String(product.stock_count)),
    );

    const actions = makeElement('td', 'admin-table__cell admin-table__cell--actions');

    if (canEdit) {
        const editButton = makeElement('button', 'admin-table__action', 'Изменить');
        editButton.type = 'button';
        editButton.dataset.action = 'edit';
        editButton.setAttribute('aria-label', `Изменить товар «${product.title}»`);
        actions.append(editButton);
    }

    if (canDelete) {
        const deleteButton = makeElement('button', 'admin-table__action admin-table__action--danger', 'Удалить');
        deleteButton.type = 'button';
        deleteButton.dataset.action = 'delete';
        deleteButton.setAttribute('aria-label', `Удалить товар «${product.title}»`);
        actions.append(deleteButton);
    }

    if (!canEdit && !canDelete) {
        actions.append(makeElement('span', 'admin-table__empty', 'Только просмотр'));
    }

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
    if (tbody.querySelector('[data-empty]') || tbody.querySelector('[data-skeleton]')) {
        tbody.replaceChildren();
    }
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

    const previous = makeElement('button', 'admin-pager__button', 'Назад');
    previous.type = 'button';
    previous.disabled = state.offset === 0;

    const next = makeElement('button', 'admin-pager__button', 'Вперёд');
    next.type = 'button';
    next.disabled = to >= state.total;

    pager.replaceChildren(
        makeElement('span', 'admin-pager__info', `Записи ${from}–${to} из ${state.total}`),
        makeElement('span', 'admin-pager__page', `Страница ${page} из ${pageCount}`),
        previous,
        next,
    );

    previous.addEventListener('click', () => {
        state.offset = Math.max(0, state.offset - PAGE_SIZE);
        load();
    });

    next.addEventListener('click', () => {
        state.offset += PAGE_SIZE;
        load();
    });
};

const load = async () => {
    if (state.loading) return;

    const showSkeleton = state.results.length === 0;

    state.loading = true;
    addButton.disabled = true;
    table.setAttribute('aria-busy', 'true');
    pager.querySelectorAll('button').forEach((button) => {
        button.disabled = true;
    });

    if (showSkeleton) {
        renderSkeleton();
        setStatus('Загрузка списка товаров…', 'loading');
    } else {
        tbody.dataset.loading = 'true';
        setStatus('Обновление списка…', 'loading');
    }

    try {
        const [data] = await Promise.all([
            productsApi.list({
                category_id: state.categoryId || undefined,
                limit: PAGE_SIZE,
                offset: state.offset,
            }),
            showSkeleton ? wait(MIN_SKELETON_MS) : Promise.resolve(),
        ]);

        state.total = data.total;
        state.offset = data.offset;
        state.results = data.results;

        renderRows(state.results);
        renderPager();
        setStatus('');
    } catch (error) {
        if (state.results.length > 0) {
            renderRows(state.results);
            renderPager();
        } else {
            renderEmpty('Не удалось загрузить список товаров');
            renderPager();
        }

        setStatus('');
        notify(error, load);
    } finally {
        state.loading = false;
        addButton.disabled = false;
        delete tbody.dataset.loading;
        table.removeAttribute('aria-busy');
    }
};

const loadCategories = async () => {
    try {
        const categories = await categoriesApi.list();

        state.categories = new Map(categories.map((category) => [category.id, category.name]));

        categories.forEach((category) => {
            const option = makeElement('option', null, `${category.name} (${category.product_count})`);
            option.value = String(category.id);
            categoryFilter.append(option);
        });

        return categories;
    } catch (error) {
        notify(error, loadCategories);
        return [];
    }
};

const createProductDialog = (categories) => {
    const dialog = makeElement('dialog', 'admin-dialog');
    dialog.setAttribute('aria-labelledby', 'admin-dialog-title');

    const form = makeElement('form', 'admin-dialog__form');

    const title = makeElement('h2', 'admin-dialog__title', 'Новый товар');
    title.id = 'admin-dialog-title';

    const closeButton = makeElement('button', 'admin-dialog__close', '×');
    closeButton.type = 'button';
    closeButton.setAttribute('aria-label', 'Закрыть окно');

    const header = makeElement('div', 'admin-dialog__header');
    header.append(title, closeButton);

    const categorySelect = makeElement('select', 'admin-dialog__control');
    categorySelect.name = 'category_id';
    categorySelect.required = true;
    categories.forEach((category) => {
        const option = makeElement('option', null, category.name);
        option.value = String(category.id);
        categorySelect.append(option);
    });

    const titleInput = makeElement('input', 'admin-dialog__control');
    titleInput.type = 'text';
    titleInput.name = 'title';
    titleInput.required = true;
    titleInput.minLength = 1;
    titleInput.maxLength = 200;
    titleInput.placeholder = 'Например, «Праймтайм»';

    const priceInput = makeElement('input', 'admin-dialog__control');
    priceInput.type = 'number';
    priceInput.name = 'price';
    priceInput.required = true;
    priceInput.min = '0';
    priceInput.step = '0.01';
    priceInput.placeholder = '0';

    const stockInput = makeElement('input', 'admin-dialog__control');
    stockInput.type = 'number';
    stockInput.name = 'stock_count';
    stockInput.required = true;
    stockInput.min = '0';
    stockInput.step = '1';
    stockInput.value = '0';

    const descriptionInput = makeElement('textarea', 'admin-dialog__control admin-dialog__control--area');
    descriptionInput.name = 'description';
    descriptionInput.maxLength = 5000;
    descriptionInput.rows = 4;
    descriptionInput.placeholder = 'Краткое описание фильма';

    const field = (labelText, control) => {
        const wrapper = makeElement('label', 'admin-dialog__field');
        wrapper.append(makeElement('span', 'admin-dialog__label', labelText), control);
        return wrapper;
    };

    const body = makeElement('div', 'admin-dialog__body');
    body.append(
        field('Категория', categorySelect),
        field('Название', titleInput),
        field('Цена, ₽', priceInput),
        field('Остаток на складе', stockInput),
        field('Описание', descriptionInput),
    );

    const cancelButton = makeElement('button', 'admin-dialog__cancel', 'Отмена');
    cancelButton.type = 'button';

    const submitButton = makeElement('button', 'admin-dialog__submit', 'Сохранить');
    submitButton.type = 'submit';

    const footer = makeElement('div', 'admin-dialog__footer');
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
        if (!submitting) close();
    });

    dialog.addEventListener('click', (event) => {
        if (event.target === dialog && !submitting) close();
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
        submitButton.replaceChildren(spinner(), document.createTextNode(' Сохранение…'));

        try {
            if (editingId === null) {
                const created = await productsApi.create(payload);
                const product = await productsApi.get(created.product_id);

                if (state.offset === 0 && !state.categoryId) {
                    insertRow(product);
                    state.total += 1;
                    state.results = [product, ...state.results];
                    renderPager();
                } else {
                    state.offset = 0;
                    state.categoryId = '';
                    categoryFilter.value = '';
                    await load();
                }

                setStatus(`Товар «${product.title}» добавлен (id=${product.id})`, 'success');
            } else {
                const updated = await productsApi.update(editingId, payload);
                replaceRow(updated);
                setStatus(`Товар «${updated.title}» сохранён`, 'success');
            }

            close();
        } catch (error) {
            notify(error);
        } finally {
            submitting = false;
            submitButton.disabled = false;
            submitButton.textContent = 'Сохранить';
        }
    });

    return {open};
};

const createConfirmDialog = () => {
    const dialog = makeElement('dialog', 'admin-dialog admin-dialog--confirm');

    const text = makeElement('p', 'admin-dialog__text');
    text.id = 'admin-confirm-text';
    dialog.setAttribute('aria-labelledby', 'admin-confirm-text');

    const cancelButton = makeElement('button', 'admin-dialog__cancel', 'Отмена');
    cancelButton.type = 'button';

    const confirmButton = makeElement('button', 'admin-dialog__submit admin-dialog__submit--danger', 'Удалить');
    confirmButton.type = 'button';

    const actions = makeElement('div', 'admin-dialog__actions');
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

const removeProduct = async (row, product) => {
    const deleteButton = row.querySelector('[data-action="delete"]');
    if (deleteButton) deleteButton.disabled = true;

    try {
        await productsApi.remove(product.id);

        state.total = Math.max(0, state.total - 1);
        state.results = state.results.filter((item) => item.id !== product.id);

        animateRemoval(row);

        if (state.total === 0) {
            state.offset = 0;
            window.setTimeout(() => renderEmpty('Товаров не найдено'), 240);
        } else if (state.offset >= state.total) {
            state.offset = Math.max(0, state.offset - PAGE_SIZE);
            window.setTimeout(load, 240);
        }

        renderPager();
        setStatus(`Товар «${product.title}» удалён`, 'success');
    } catch (error) {
        if (deleteButton) deleteButton.disabled = false;
        notify(error, () => removeProduct(row, product));
    }
};

const handleDelete = async (row, product) => {
    const confirmed = await confirmDialog.open(
        `Удалить товар «${product.title}» (id=${product.id})? Действие нельзя отменить.`,
    );

    if (confirmed) removeProduct(row, product);
};

const handleEdit = async (row) => {
    const id = Number(row.dataset.productId);

    try {
        const product = await productsApi.get(id);
        productDialog.open(product);
    } catch (error) {
        notify(error, () => handleEdit(row));
    }
};

const userLabel = document.querySelector('#admin-user');
const logoutButton = document.querySelector('#logout');

let productDialog = null;
let confirmDialog = null;

if (currentUser) {
    userLabel.textContent = `${currentUser.username} · ${ROLE_NAMES[role] ?? role}`;
    addButton.hidden = !canEdit;

    const categories = await loadCategories();
    productDialog = createProductDialog(categories);
    confirmDialog = createConfirmDialog();

    categoryFilter.addEventListener('change', () => {
        state.categoryId = categoryFilter.value;
        state.offset = 0;
        state.results = [];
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
}

logoutButton.addEventListener('click', () => {
    clearSession();
    window.location.replace('login.html');
});
