export const APP_NAME = 'А-СПФ';
export const APP_SUBTITLE = 'АРМ сверки постановлений Федеральной службы';

// The Vite base path keeps browser requests on the same origin as the app.
export const API_BASE = import.meta.env.VITE_API_URL || import.meta.env.BASE_URL.replace(/\/$/, '');
export const ACCEPTED_DOCUMENTS = '.pdf,image/*';
export const FORM_WIDTH = { initial: 34, min: 28, max: 62, keyboardStep: 2 };
export const VIEWER_ZOOM = { initial: 1, min: 0.5, max: 3, step: 0.1 };
export const PRESENCE_POLL_MS = 20_000;
