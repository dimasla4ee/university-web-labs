import { authApi } from './api.js';
import { isAuthenticated, redirectToLogin, saveSession, saveUser } from './auth.js';

const form = document.querySelector('#login-form');
const usernameInput = document.querySelector('#login-username');
const passwordInput = document.querySelector('#login-password');
const submitButton = document.querySelector('#login-submit');
const errorLine = document.querySelector('#login-error');

const setError = (text = '') => {
    errorLine.textContent = text;
};

if (isAuthenticated()) {
    window.location.replace('admin.html');
}

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    setError('');

    if (!form.reportValidity()) return;

    submitButton.disabled = true;
    submitButton.textContent = 'Проверка…';

    try {
        const tokens = await authApi.login({
            username: usernameInput.value.trim(),
            password: passwordInput.value,
        });

        saveSession(tokens);

        const user = await authApi.me();
        saveUser(user);

        window.location.replace('admin.html');
    } catch (error) {
        setError(error.status === 401 || error.status === 429
            ? error.message
            : `Не удалось войти: ${error.message}`);

        passwordInput.value = '';
        passwordInput.focus();

        if (error.status === 401) {
            redirectToLogin();
        }
    } finally {
        submitButton.disabled = false;
        submitButton.textContent = 'Войти';
    }
});
