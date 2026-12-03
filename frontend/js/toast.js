const container = document.querySelector('#toast-container');

const DURATION = 5000;
const MAX_TOASTS = 3;

const hide = (toast) => {
    toast.dataset.closing = 'true';
    window.setTimeout(() => toast.remove(), 220);
};

export const showToast = ({text, actionLabel, onAction, duration = DURATION}) => {
    while (container.children.length >= MAX_TOASTS) {
        container.firstElementChild.remove();
    }

    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.setAttribute('role', 'status');

    const message = document.createElement('span');
    message.className = 'toast__text';
    message.textContent = text;

    const controls = document.createElement('div');
    controls.className = 'toast__controls';

    const closeButton = document.createElement('button');
    closeButton.type = 'button';
    closeButton.className = 'toast__close';
    closeButton.textContent = '×';
    closeButton.setAttribute('aria-label', 'Закрыть уведомление');
    closeButton.addEventListener('click', () => hide(toast));

    let timer = window.setTimeout(() => hide(toast), duration);

    if (actionLabel && typeof onAction === 'function') {
        const actionButton = document.createElement('button');
        actionButton.type = 'button';
        actionButton.className = 'toast__action';
        actionButton.textContent = actionLabel;

        actionButton.addEventListener('click', () => {
            window.clearTimeout(timer);
            hide(toast);
            onAction();
        });

        controls.append(actionButton);
    }

    controls.append(closeButton);
    toast.append(message, controls);
    container.append(toast);

    toast.addEventListener('mouseenter', () => window.clearTimeout(timer));
    toast.addEventListener('mouseleave', () => {
        timer = window.setTimeout(() => hide(toast), duration);
    });

    return toast;
};
