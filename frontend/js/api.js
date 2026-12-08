const configuredApiBase = window.BCL_CONFIG && window.BCL_CONFIG.API_BASE;
const API_BASE = (configuredApiBase || window.location.origin).replace(/\/$/, '');

async function apiFetch(path, options = {}) {
  const res = await fetch(API_BASE + path, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = 'Request failed';
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch (_) {
      detail = res.statusText || detail;
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function getToken() {
  return localStorage.getItem('bcl_token');
}
function getAdminName() {
  return localStorage.getItem('bcl_admin_name') || 'Admin';
}
function setAuth(token, name, email) {
  localStorage.setItem('bcl_token', token);
  localStorage.setItem('bcl_admin_name', name || 'Admin');
  localStorage.setItem('bcl_admin_email', email || '');
}
function clearAuth() {
  localStorage.removeItem('bcl_token');
  localStorage.removeItem('bcl_admin_name');
  localStorage.removeItem('bcl_admin_email');
}

async function adminFetch(path, options = {}) {
  const token = getToken();
  if (!token) {
    window.location.href = '/admin/login.html';
    throw new Error('Not authenticated');
  }
  const res = await fetch(API_BASE + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
      ...(options.headers || {}),
    },
  });
  if (res.status === 401) {
    clearAuth();
    window.location.href = '/admin/login.html';
    throw new Error('Session expired');
  }
  if (!res.ok) {
    let detail = 'Request failed';
    try { const d = await res.json(); detail = d.detail || JSON.stringify(d); } catch (_) {}
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

function fmtDateTime(iso) {
  if (!iso) return 'TBD';
  const d = new Date(iso);
  return d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function statusBadge(status) {
  if (status === 'live') return `<span class="status-badge status-live"><span class="dot"></span>Live</span>`;
  if (status === 'completed') return `<span class="status-badge status-completed">Completed</span>`;
  if (status === 'abandoned') return `<span class="status-badge status-scheduled">Abandoned</span>`;
  return `<span class="status-badge status-scheduled">Upcoming</span>`;
}

function teamBadge(name, shortName) {
  const txt = (shortName || name || '?').slice(0, 3).toUpperCase();
  return `<span class="team-badge">${escapeHtml(txt)}</span>`;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function qs(sel) { return document.querySelector(sel); }
function qsa(sel) { return Array.from(document.querySelectorAll(sel)); }
