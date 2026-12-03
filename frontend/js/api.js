const baseMeta = document.querySelector('meta[name="api-base"]');

export const API_BASE = (baseMeta?.content || '/api/v1').replace(/\/+$/, '');

export class ApiError extends Error {
    constructor(message, status = 0, data = null) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.data = data;
    }
}

export const buildUrl = (path, params = {}) => {
    const url = new URL(`${API_BASE}${path}`, document.baseURI);

    Object.entries(params).forEach(([key, value]) => {
        if (value === undefined || value === null || value === '') return;
        url.searchParams.set(key, String(value));
    });

    return url.toString();
};

const extractDetail = (data, status) => {
    const detail = data?.detail;

    if (typeof detail === 'string' && detail.trim()) return detail;

    if (Array.isArray(detail)) {
        const parts = detail.map((entry) => {
            const location = Array.isArray(entry?.loc) ? entry.loc.slice(1).join('.') : '';
            return location ? `${location}: ${entry.msg}` : entry.msg;
        }).filter(Boolean);

        if (parts.length) return parts.join('; ');
    }

    return `Ошибка запроса (HTTP ${status})`;
};

export const apiRequest = async (path, {method = 'GET', body, params} = {}) => {
    const headers = {Accept: 'application/json'};
    if (body !== undefined) headers['Content-Type'] = 'application/json';

    let response;

    try {
        response = await fetch(buildUrl(path, params), {
            method,
            headers,
            body: body === undefined ? undefined : JSON.stringify(body),
        });
    } catch (cause) {
        throw new ApiError(
            'Сервер недоступен: проверьте, запущен ли backend на порту 8000',
            0,
            cause,
        );
    }

    if (response.status === 204) return null;

    const raw = await response.text();
    let data = null;

    if (raw) {
        try {
            data = JSON.parse(raw);
        } catch {
            data = null;
        }
    }

    if (!response.ok) {
        throw new ApiError(extractDetail(data, response.status), response.status, data);
    }

    return data;
};

export const categoriesApi = {
    list: () => apiRequest('/categories'),
};

export const productsApi = {
    list: (params) => apiRequest('/products', {params}),
    get: (id) => apiRequest(`/products/${id}`),
    create: (payload) => apiRequest('/products', {method: 'POST', body: payload}),
    update: (id, payload) => apiRequest(`/products/${id}`, {method: 'PUT', body: payload}),
    remove: (id) => apiRequest(`/products/${id}`, {method: 'DELETE'}),
};