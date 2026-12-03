const ACCESS_KEY = 'access_token';
const REFRESH_KEY = 'refresh_token';
const USER_KEY = 'user';

export const getAccessToken = () => localStorage.getItem(ACCESS_KEY);

export const getRefreshToken = () => localStorage.getItem(REFRESH_KEY);

export const getUser = () => {
    try {
        return JSON.parse(localStorage.getItem(USER_KEY) || 'null');
    } catch {
        return null;
    }
};

export const saveSession = ({access_token: accessToken, refresh_token: refreshToken}) => {
    localStorage.setItem(ACCESS_KEY, accessToken);
    localStorage.setItem(REFRESH_KEY, refreshToken);
};

export const saveUser = (user) => {
    localStorage.setItem(USER_KEY, JSON.stringify(user));
};

export const clearSession = () => {
    [ACCESS_KEY, REFRESH_KEY, USER_KEY].forEach((key) => localStorage.removeItem(key));
};

export const isAuthenticated = () => Boolean(getAccessToken());

export const redirectToLogin = () => {
    if (!window.location.pathname.endsWith('login.html')) {
        window.location.replace('login.html');
    }
};

export const requireSession = () => {
    if (!isAuthenticated()) {
        redirectToLogin();
        return false;
    }
    return true;
};
