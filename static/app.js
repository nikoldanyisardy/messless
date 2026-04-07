/* ═══════════════════════════════════════════════
   MessLess — Main App JS
   Single-file SPA, no build step required
═══════════════════════════════════════════════ */

// ── State ────────────────────────────────────
const State = {
  token: localStorage.getItem('ml_token'),
  user: null,
  flat: null,
  cities: [],
  chores: [],
  expenses: [],
  cleaningBookings: [],
  currentChoreTab: 'today',
  currentExpenseTab: 'list',
  currentCleanerTab: 'available',
  selectedStars: 5,
  reviewBookingId: null,
  reviewFlatId: null,
  participantIds: new Set(),   // for expense form
};

// ── API Helper ────────────────────────────────
async function api(method, path, body) {
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json' },
  };
  if (State.token) opts.headers['Authorization'] = `Bearer ${State.token}`;
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
  return data;
}
const GET = (p) => api('GET', p);
const POST = (p, b) => api('POST', p, b);
const PATCH = (p, b) => api('PATCH', p, b);
const DEL = (p) => api('DELETE', p);

// ── UI Helpers ────────────────────────────────
function $(id) { return document.getElementById(id); }
function show(id) { $(id).classList.remove('hidden'); }
function hide(id) { $(id).classList.add('hidden'); }
function toggle(id, cond) { $(id).classList.toggle('hidden', !cond); }

function showToast(msg, duration = 2500) {
  const t = $('toast');
  t.textContent = msg;
  t.classList.remove('hidden');
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => t.classList.add('hidden'), duration);
}

function showError(elId, msg) {
  const el = $(elId);
  el.textContent = msg;
  el.classList.remove('hidden');
}
function clearError(elId) { $(elId).classList.add('hidden'); }

function openModal(id) { $(id).classList.remove('hidden'); }
function closeModal(id) { $(id).classList.add('hidden'); }

function initials(name) {
  return (name || '?').split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2);
}

function formatDate(str) {
  if (!str) return '';
  const d = new Date(str);
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}
function formatDatetime(str) {
  if (!str) return '';
  const d = new Date(str);
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) +
    ' at ' + d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
}
function isToday(str) {
  if (!str) return false;
  return str.slice(0, 10) === new Date().toISOString().slice(0, 10);
}
function isPast(str) {
  if (!str) return false;
  return str.slice(0, 10) < new Date().toISOString().slice(0, 10);
}
function isFuture(str) {
  if (!str) return false;
  return str.slice(0, 10) > new Date().toISOString().slice(0, 10);
}

const CATEGORY_ICONS = {
  RENT: '🏠', UTILITIES: '⚡', GROCERIES: '🛒', HOUSEHOLD: '🧴', OTHER: '📦'
};
const SERVICE_LABELS = {
  STANDARD: '🧹 Standard', DEEP: '✨ Deep Clean', KITCHEN: '🍳 Kitchen', BATHROOM: '🚿 Bathroom'
};

// ── ONBOARDING ───────────────────────────────
let _obSlide = 0;
const OB_TOTAL = 5;

function showOnboarding() {
  if (localStorage.getItem('ml_onboarded')) return;
  _obSlide = 0;
  _renderObSlide();
  show('onboarding');
}

function _renderObSlide() {
  const slides = document.querySelectorAll('#onboarding .onboarding-slide');
  slides.forEach((s, i) => s.classList.toggle('active', i === _obSlide));
  const dots = document.querySelectorAll('#onboarding .ob-dot');
  dots.forEach((d, i) => d.classList.toggle('active', i === _obSlide));
}

function nextSlide() {
  if (_obSlide < OB_TOTAL - 1) {
    _obSlide++;
    _renderObSlide();
  } else {
    finishOnboarding();
  }
}

function skipOnboarding() { finishOnboarding(); }

function finishOnboarding() {
  localStorage.setItem('ml_onboarded', '1');
  hide('onboarding');
  // Ask for notification permission after onboarding
  setTimeout(requestPushPermission, 800);
}

// ── NOTIFICATIONS ─────────────────────────────
function openNotifPanel() {
  show('notif-panel');
  show('notif-overlay');
  $('notif-panel').classList.add('open');
  refreshNotifPanel();
}

function closeNotifPanel() {
  $('notif-panel').classList.remove('open');
  $('notif-overlay').classList.remove('open');
  setTimeout(() => {
    hide('notif-panel');
    hide('notif-overlay');
  }, 300);
}

async function refreshNotifPanel() {
  const list = $('notif-list');
  if (!list) return;
  list.innerHTML = '<div class="loading-state" style="padding:20px">Loading…</div>';
  const items = [];

  try {
    if (State.flat) {
      // Overdue chores
      const chores = await GET(`/api/flat/${State.flat.id}/chores`);
      const overdue = chores.filter(c => c.status === 'OVERDUE');
      overdue.forEach(c => {
        items.push({
          icon: '⚠️',
          title: `Overdue: ${c.title}`,
          body: c.assigned_to_name ? `Assigned to ${c.assigned_to_name}` : 'Unassigned',
          action: () => { closeNotifPanel(); navTo('chores'); switchChoreTab('overdue'); }
        });
      });

      // Balance debts
      try {
        const balData = await GET(`/api/flat/${State.flat.id}/balances`);
        const myDebt = balData.settlements.filter(s => s.from_user_id === State.user?.id);
        myDebt.forEach(s => {
          items.push({
            icon: '💰',
            title: `You owe €${s.amount.toFixed(2)} to ${s.to_name}`,
            body: 'Tap to view balances',
            action: () => { closeNotifPanel(); navTo('expenses'); switchExpenseTab('balances'); }
          });
        });
      } catch(e) {}

      // Upcoming bookings
      const bookings = await GET(`/api/flat/${State.flat.id}/cleaning`);
      const upcoming = bookings.filter(b => b.status === 'ACCEPTED' || b.status === 'REQUESTED');
      upcoming.forEach(b => {
        items.push({
          icon: '🧹',
          title: `${SERVICE_LABELS[b.service_type] || b.service_type} booked`,
          body: formatDatetime(b.datetime_start),
          action: () => { closeNotifPanel(); navTo('cleaning'); }
        });
      });
    }
  } catch(e) {}

  if (items.length === 0) {
    list.innerHTML = '<div class="notif-empty">🎉 All clear! No new notifications.</div>';
    return;
  }

  list.innerHTML = items.map((item, i) => `
    <div class="notif-item" onclick="_notifAction(${i})">
      <div class="notif-icon">${item.icon}</div>
      <div class="notif-body">
        <div class="notif-title">${esc(item.title)}</div>
        <div class="notif-sub">${esc(item.body)}</div>
      </div>
    </div>
  `).join('');

  // Store actions for onclick
  window._notifActions = items.map(i => i.action);
  // Update badge
  $('notif-badge').textContent = items.length;
  items.length > 0 ? show('notif-badge') : hide('notif-badge');
}

function _notifAction(i) {
  if (window._notifActions && window._notifActions[i]) {
    window._notifActions[i]();
  }
}

function requestPushPermission() {
  if (!('Notification' in window)) return;
  if (Notification.permission === 'default') {
    Notification.requestPermission().then(perm => {
      if (perm === 'granted') {
        showNativeNotif('MessLess', "You'll get notified about chores, bills, and cleanings 🏠");
        startNotificationPolling();
      }
    });
  } else if (Notification.permission === 'granted') {
    startNotificationPolling();
  }
}

function showNativeNotif(title, body) {
  if (!('Notification' in window) || Notification.permission !== 'granted') return;
  try {
    new Notification(title, {
      body,
      icon: '/static/icon-192.png',
      badge: '/static/icon-192.png',
    });
  } catch(e) {}
}

async function computeAndShowNativeNotif() {
  if (!State.flat || !State.token) return;
  try {
    const chores = await GET(`/api/flat/${State.flat.id}/chores`);
    const overdue = chores.filter(c => c.status === 'OVERDUE');
    if (overdue.length > 0) {
      showNativeNotif(
        `⚠️ ${overdue.length} overdue chore${overdue.length > 1 ? 's' : ''}`,
        overdue.map(c => c.title).join(', ')
      );
    }
  } catch(e) {}
}

function startNotificationPolling() {
  // Fire once after a short delay, then every 5 minutes
  setTimeout(computeAndShowNativeNotif, 10000);
  setInterval(computeAndShowNativeNotif, 5 * 60 * 1000);
}

// ── INIT ─────────────────────────────────────
// Set real viewport height as CSS variable — the only 100% reliable method
// across PWA, mobile Safari, Chrome emulation, etc.
function setViewportHeight() {
  const vh = window.innerHeight;
  document.documentElement.style.setProperty('--modal-max-h',      Math.floor(vh * 0.88) + 'px');
  document.documentElement.style.setProperty('--modal-max-h-tall', Math.floor(vh * 0.96) + 'px');
}
setViewportHeight();
window.addEventListener('resize', setViewportHeight);

window.addEventListener('DOMContentLoaded', async () => {
  setViewportHeight(); // re-run after DOM ready in case size changed
  // Load cities
  try {
    State.cities = await GET('/api/cities');
    populateCitySelects();
  } catch(e) {}

  // Auth role selectors
  document.querySelectorAll('.role-option').forEach(el => {
    el.addEventListener('click', () => {
      document.querySelectorAll('.role-option').forEach(r => r.classList.remove('active'));
      el.classList.add('active');
    });
  });

  // Set default date inputs to today
  const today = new Date().toISOString().slice(0, 10);
  const expDateInput = document.querySelector('#form-add-expense input[name=expense_date]');
  if (expDateInput) expDateInput.value = today;
  const dueInput = document.querySelector('#form-add-chore input[name=due_date]');
  if (dueInput) dueInput.value = today;

  // Form listeners
  $('form-login').addEventListener('submit', onLogin);
  $('form-register').addEventListener('submit', onRegister);
  $('goto-register').addEventListener('click', e => { e.preventDefault(); showRegister(); });
  $('form-create-flat').addEventListener('submit', onCreateFlat);
  $('form-join-flat').addEventListener('submit', onJoinFlat);
  $('form-cleaner-profile').addEventListener('submit', onSaveCleanerProfile);
  $('form-add-chore').addEventListener('submit', onAddChore);
  $('form-add-expense').addEventListener('submit', onAddExpense);
  $('form-book-cleaning').addEventListener('submit', onBookCleaning);
  $('form-review').addEventListener('submit', onSubmitReview);

  // Notification panel overlay click to close
  const notifOverlay = $('notif-overlay');
  if (notifOverlay) notifOverlay.addEventListener('click', closeNotifPanel);

  // Price update on service change
  ['booking-rooms', 'booking-bathrooms', 'emergency-check'].forEach(id => {
    const el = $(id);
    if (el) el.addEventListener('input', updatePrice);
  });

  // Check initial datetime min for booking
  const dtInput = document.querySelector('#form-book-cleaning input[name=datetime_start]');
  if (dtInput) {
    const now = new Date();
    now.setMinutes(now.getMinutes() + 60);
    dtInput.min = now.toISOString().slice(0, 16);
    dtInput.value = now.toISOString().slice(0, 16);
  }

  // Boot
  if (State.token) {
    await bootApp();
  } else {
    hideSplash();
    showScreen('screen-auth');
  }
});

function hideSplash() {
  const splash = $('splash');
  splash.classList.add('fade-out');
  setTimeout(() => splash.classList.add('hidden'), 400);
}

function showScreen(id) {
  ['screen-auth', 'screen-app', 'screen-flat-setup', 'screen-cleaner-setup'].forEach(s => {
    const el = $(s);
    if (el) el.classList.add('hidden');
  });
  $(id).classList.remove('hidden');
}

async function bootApp() {
  try {
    State.user = await GET('/api/auth/me');
    hideSplash();

    if (State.user.role === 'CLEANER') {
      if (!State.user.cleaner_profile) {
        showScreen('screen-cleaner-setup');
        return;
      }
      showApp(true);
    } else {
      if (!State.user.flat) {
        showScreen('screen-flat-setup');
        return;
      }
      State.flat = await GET('/api/flat');
      showApp(false);
    }
    // Start notification polling if permission already granted
    // Guard: Notification API not available on iOS Safari
    if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
      startNotificationPolling();
    }
  } catch(e) {
    // Token invalid
    State.token = null;
    localStorage.removeItem('ml_token');
    hideSplash();
    showScreen('screen-auth');
  }
}

function showApp(isCleanerMode) {
  showScreen('screen-app');

  // Update top bar
  if (State.flat) {
    $('flat-name-badge').textContent = State.flat.name;
  }

  // Adjust nav for cleaner
  if (isCleanerMode) {
    document.querySelectorAll('.nav-item').forEach(el => {
      const page = el.dataset.page;
      if (['chores', 'expenses', 'cleaning'].includes(page)) {
        el.style.display = 'none';
      }
    });
    const cleanerNav = document.querySelector('[data-page="cleaning"]');
    if (cleanerNav) {
      cleanerNav.style.display = '';
      cleanerNav.querySelector('.nav-icon').textContent = '🧹';
      cleanerNav.querySelector('.nav-label').textContent = 'Jobs';
      cleanerNav.onclick = () => navTo('cleaner');
      cleanerNav.dataset.page = 'cleaner';
    }
    navTo('cleaner');
  } else {
    navTo('home');
    loadDashboard();
  }

  // Show onboarding for first-time users
  setTimeout(showOnboarding, 600);
}

// ── NAVIGATION ────────────────────────────────
function navTo(page) {
  // Update nav
  document.querySelectorAll('.nav-item').forEach(el => {
    el.classList.toggle('active', el.dataset.page === page);
  });
  // Switch page
  document.querySelectorAll('.page').forEach(el => el.classList.remove('active'));
  const pageEl = $(`page-${page}`);
  if (pageEl) pageEl.classList.add('active');

  // Load page data
  if (page === 'home') loadDashboard();
  else if (page === 'chores') loadChores();
  else if (page === 'expenses') loadExpenses();
  else if (page === 'cleaning') loadCleaning();
  else if (page === 'cleaner') loadCleanerPortal();
  else if (page === 'profile') loadProfile();
}

// ── AUTH FLOWS ────────────────────────────────
async function onLogin(e) {
  e.preventDefault();
  clearError('login-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true; btn.textContent = 'Signing in…';
  try {
    const fd = new FormData(e.target);
    const res = await POST('/api/auth/login', { email: fd.get('email'), password: fd.get('password') });
    State.token = res.token;
    State.user = res.user;
    localStorage.setItem('ml_token', State.token);
    await bootApp();
  } catch(err) {
    showError('login-error', err.message);
  } finally {
    btn.disabled = false; btn.textContent = 'Sign In';
  }
}

async function onRegister(e) {
  e.preventDefault();
  clearError('register-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true; btn.textContent = 'Creating…';
  try {
    const fd = new FormData(e.target);
    const role = document.querySelector('.role-option.active')?.dataset.role || 'ROOMMATE';
    const res = await POST('/api/auth/register', {
      name: fd.get('name'), email: fd.get('email'),
      password: fd.get('password'), role
    });
    State.token = res.token;
    State.user = res.user;
    localStorage.setItem('ml_token', State.token);
    await bootApp();
  } catch(err) {
    showError('register-error', err.message);
  } finally {
    btn.disabled = false; btn.textContent = 'Create Account';
  }
}

function showLogin() { hide('view-register'); show('view-login'); }
function showRegister() { hide('view-login'); show('view-register'); }

function fillDemo(email) {
  document.querySelector('#form-login input[name=email]').value = email;
  document.querySelector('#form-login input[name=password]').value = 'password123';
}

function logout() {
  State.token = null;
  State.user = null;
  State.flat = null;
  localStorage.removeItem('ml_token');
  location.reload();
}

// ── FLAT SETUP ────────────────────────────────
function showCreateFlat() {
  hide('join-flat-form');
  $('create-flat-form').classList.toggle('hidden');
}
function showJoinFlat() {
  hide('create-flat-form');
  $('join-flat-form').classList.toggle('hidden');
}

async function onCreateFlat(e) {
  e.preventDefault();
  clearError('create-flat-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const fd = new FormData(e.target);
    const flat = await POST('/api/flat', {
      name: fd.get('name'), city: fd.get('city'),
      address_text: fd.get('address_text'),
      rooms_count: parseInt(fd.get('rooms_count')),
      bathrooms_count: parseInt(fd.get('bathrooms_count'))
    });
    State.flat = flat;
    State.user = await GET('/api/auth/me');
    showApp(false);
  } catch(err) {
    showError('create-flat-error', err.message);
  } finally {
    btn.disabled = false;
  }
}

async function onJoinFlat(e) {
  e.preventDefault();
  clearError('join-flat-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const fd = new FormData(e.target);
    let token = fd.get('token').trim();
    // Handle full URL
    if (token.includes('/join/')) token = token.split('/join/').pop();
    const res = await POST(`/api/join/${token}`, {});
    State.flat = res.flat;
    State.user = await GET('/api/auth/me');
    showApp(false);
  } catch(err) {
    showError('join-flat-error', err.message);
  } finally {
    btn.disabled = false;
  }
}

// ── CLEANER SETUP ─────────────────────────────
async function onSaveCleanerProfile(e) {
  e.preventDefault();
  clearError('cleaner-setup-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const fd = new FormData(e.target);
    await POST('/api/cleaner/profile', {
      base_city: fd.get('base_city'),
      bio: fd.get('bio'),
      years_experience: parseInt(fd.get('years_experience') || 0),
      languages: fd.get('languages')
    });
    State.user = await GET('/api/auth/me');
    showApp(true);
  } catch(err) {
    showError('cleaner-setup-error', err.message);
  } finally {
    btn.disabled = false;
  }
}

// ── CITIES ────────────────────────────────────
function populateCitySelects() {
  document.querySelectorAll('select[name=city], select[name=base_city]').forEach(sel => {
    const currentVal = sel.value;
    while (sel.options.length > 1) sel.remove(1);
    State.cities.forEach(c => {
      const opt = document.createElement('option');
      opt.value = c; opt.textContent = c;
      sel.appendChild(opt);
    });
    if (currentVal) sel.value = currentVal;
  });
}

// ── HOME DASHBOARD ────────────────────────────
async function loadDashboard() {
  if (!State.flat) return;
  try {
    const data = await GET(`/api/flat/${State.flat.id}/dashboard`);
    const name = State.user?.name?.split(' ')[0] || 'there';
    const hour = new Date().getHours();
    const greeting = hour < 12 ? '☀️ Good morning' : hour < 18 ? '👋 Good afternoon' : '🌙 Good evening';
    $('home-greeting').textContent = `${greeting}, ${name}!`;

    // Overdue banner
    if (data.overdue_chores > 0) {
      $('home-overdue-text').textContent = `⚠️ ${data.overdue_chores} overdue chore${data.overdue_chores > 1 ? 's' : ''}`;
      show('home-overdue-banner');
    }

    // My balance
    const bal = data.my_balance;
    const balEl = $('home-balance-content');
    if (Math.abs(bal) < 0.01) {
      balEl.innerHTML = '<span class="balance-neutral">All settled ✓</span>';
    } else if (bal > 0) {
      balEl.innerHTML = `<span class="balance-positive">+€${bal.toFixed(2)}</span><div class="text-muted mt-2">Others owe you</div>`;
    } else {
      balEl.innerHTML = `<span class="balance-negative">−€${Math.abs(bal).toFixed(2)}</span><div class="text-muted mt-2">You owe others</div>`;
    }

    // Next chore
    if (data.next_chore) {
      const c = data.next_chore;
      $('home-chore-content').innerHTML = `
        <div class="chore-title">${esc(c.title)}</div>
        <div class="chore-meta">
          ${c.due_date ? `<span class="tag ${c.status === 'OVERDUE' ? 'tag-overdue' : 'tag-open'}">${formatDate(c.due_date)}</span>` : ''}
          ${c.recurrence !== 'NONE' ? `<span class="recur-pill">${c.recurrence}</span>` : ''}
        </div>
      `;
      show('home-chore-card');
    }

    // Upcoming booking
    if (data.upcoming_booking) {
      const b = data.upcoming_booking;
      $('home-booking-content').innerHTML = `
        <div>${SERVICE_LABELS[b.service_type] || b.service_type}</div>
        <div class="text-muted mt-2">${formatDatetime(b.datetime_start)}</div>
        <div class="text-muted">€${b.price_quote.toFixed(2)} • <span class="tag tag-${b.status.toLowerCase()}">${b.status}</span></div>
      `;
      show('home-booking-card');
    }

    // Badge updates
    const overdueCount = data.overdue_chores;
    const badge = $('chores-badge');
    if (overdueCount > 0) {
      badge.textContent = overdueCount;
      show('chores-badge');
    } else {
      hide('chores-badge');
    }

    // Update notification badge
    try {
      const balData = await GET(`/api/flat/${State.flat.id}/balances`);
      const myDebts = balData.settlements.filter(s => s.from_user_id === State.user?.id).length;
      const totalAlerts = overdueCount + myDebts;
      const nb = $('notif-badge');
      if (nb) {
        if (totalAlerts > 0) { nb.textContent = totalAlerts; show('notif-badge'); }
        else { hide('notif-badge'); }
      }
    } catch(e) {}
  } catch(e) {
    console.error('Dashboard error:', e);
  }
}

// ── CHORES ────────────────────────────────────
async function loadChores() {
  if (!State.flat) return;
  $('chores-list').innerHTML = '<div class="loading-state">Loading chores…</div>';
  try {
    State.chores = await GET(`/api/flat/${State.flat.id}/chores`);
    renderChores();
  } catch(e) {
    $('chores-list').innerHTML = `<div class="loading-state">Error: ${esc(e.message)}</div>`;
  }
}

function switchChoreTab(tab) {
  State.currentChoreTab = tab;
  document.querySelectorAll('#page-chores .tab').forEach(t => {
    t.classList.toggle('active', t.dataset.tab === tab);
  });
  renderChores();
}

function renderChores() {
  const today = new Date().toISOString().slice(0, 10);
  let filtered = State.chores;

  if (State.currentChoreTab === 'today') {
    filtered = State.chores.filter(c =>
      (c.status === 'OPEN' || c.status === 'OVERDUE') && c.due_date && c.due_date <= today
    );
  } else if (State.currentChoreTab === 'upcoming') {
    filtered = State.chores.filter(c => c.status === 'OPEN' && c.due_date && c.due_date > today);
  } else if (State.currentChoreTab === 'overdue') {
    filtered = State.chores.filter(c => c.status === 'OVERDUE');
  } else if (State.currentChoreTab === 'done') {
    filtered = State.chores.filter(c => c.status === 'DONE');
  }

  if (filtered.length === 0) {
    $('chores-list').innerHTML = `<div class="empty-state"><div class="empty-icon">${State.currentChoreTab === 'done' ? '🎉' : '✅'}</div><p>${State.currentChoreTab === 'done' ? 'No completed chores yet' : 'No chores here!'}</p></div>`;
    return;
  }

  $('chores-list').innerHTML = filtered.map(c => choreCard(c)).join('');
}

function choreCard(c) {
  const isDone = c.status === 'DONE';
  return `
    <div class="chore-card status-${c.status.toLowerCase()}" id="chore-${c.id}">
      <div class="chore-checkbox ${isDone ? 'checked' : ''}" onclick="toggleChore('${c.id}', '${c.status}')"></div>
      <div class="chore-body">
        <div class="chore-title">${esc(c.title)}</div>
        <div class="chore-meta">
          ${c.assigned_to_name ? `<span class="avatar">${initials(c.assigned_to_name)}</span><span class="text-muted">${esc(c.assigned_to_name)}</span>` : '<span class="text-muted">Unassigned</span>'}
          ${c.due_date ? `<span class="tag ${c.status === 'OVERDUE' ? 'tag-overdue' : c.status === 'DONE' ? 'tag-done' : 'tag-open'}">${isToday(c.due_date) ? 'Today' : formatDate(c.due_date)}</span>` : ''}
          ${c.recurrence !== 'NONE' ? `<span class="recur-pill">${c.recurrence}</span>` : ''}
        </div>
        ${c.description ? `<div class="text-muted mt-2" style="font-size:13px">${esc(c.description)}</div>` : ''}
      </div>
      <button class="expense-delete" onclick="deleteChore('${c.id}')" title="Delete">🗑</button>
    </div>
  `;
}

async function toggleChore(id, currentStatus) {
  const newStatus = currentStatus === 'DONE' ? 'OPEN' : 'DONE';
  try {
    const updated = await PATCH(`/api/flat/${State.flat.id}/chores/${id}`, { status: newStatus });
    const idx = State.chores.findIndex(c => c.id === id);
    if (idx >= 0) State.chores[idx] = updated;
    renderChores();
    if (newStatus === 'DONE') showToast('✅ Chore marked done!');
  } catch(e) { showToast('Error: ' + e.message); }
}

async function deleteChore(id) {
  if (!confirm('Delete this chore?')) return;
  try {
    await DEL(`/api/flat/${State.flat.id}/chores/${id}`);
    State.chores = State.chores.filter(c => c.id !== id);
    renderChores();
    showToast('Chore deleted');
  } catch(e) { showToast('Error: ' + e.message); }
}

function openAddChore() {
  // Populate assign dropdown
  const sel = document.querySelector('#form-add-chore select[name=assigned_to_user_id]');
  sel.innerHTML = '<option value="">Unassigned</option>';
  if (State.flat?.members) {
    State.flat.members.forEach(m => {
      const opt = document.createElement('option');
      opt.value = m.user_id;
      opt.textContent = m.name;
      if (m.user_id === State.user?.id) opt.textContent += ' (you)';
      sel.appendChild(opt);
    });
  }
  $('form-add-chore').reset();
  clearError('add-chore-error');
  const dueInput = document.querySelector('#form-add-chore input[name=due_date]');
  if (dueInput) dueInput.value = new Date().toISOString().slice(0, 10);
  openModal('modal-add-chore');
}

async function onAddChore(e) {
  e.preventDefault();
  clearError('add-chore-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const fd = new FormData(e.target);
    const chore = await POST(`/api/flat/${State.flat.id}/chores`, {
      title: fd.get('title'),
      description: fd.get('description'),
      assigned_to_user_id: fd.get('assigned_to_user_id') || null,
      due_date: fd.get('due_date') || null,
      recurrence: fd.get('recurrence')
    });
    State.chores.unshift(chore);
    renderChores();
    closeModal('modal-add-chore');
    showToast('✅ Chore added!');
  } catch(err) {
    showError('add-chore-error', err.message);
  } finally {
    btn.disabled = false;
  }
}

// ── EXPENSES ──────────────────────────────────
async function loadExpenses() {
  if (!State.flat) return;
  $('expenses-list').innerHTML = '<div class="loading-state">Loading…</div>';
  try {
    State.expenses = await GET(`/api/flat/${State.flat.id}/expenses`);
    renderExpenses();
    if (State.currentExpenseTab === 'balances') loadBalances();
  } catch(e) {
    $('expenses-list').innerHTML = `<div class="loading-state">Error: ${esc(e.message)}</div>`;
  }
}

function switchExpenseTab(tab) {
  State.currentExpenseTab = tab;
  document.querySelectorAll('#page-expenses .tab').forEach(t => {
    t.classList.toggle('active', t.dataset.tab === tab);
  });
  toggle('expenses-list-tab', tab === 'list');
  toggle('expenses-balances-tab', tab === 'balances');
  if (tab === 'balances') loadBalances();
}

function renderExpenses() {
  if (State.expenses.length === 0) {
    $('expenses-list').innerHTML = '<div class="empty-state"><div class="empty-icon">💰</div><p>No expenses yet. Add your first one!</p></div>';
    return;
  }
  // Group by month
  const groups = {};
  State.expenses.forEach(e => {
    const key = e.expense_date?.slice(0, 7) || 'Unknown';
    if (!groups[key]) groups[key] = [];
    groups[key].push(e);
  });
  let html = '';
  Object.entries(groups).sort((a, b) => b[0].localeCompare(a[0])).forEach(([month, exps]) => {
    const total = exps.filter(e => e.status === 'OPEN').reduce((s, e) => s + e.amount, 0);
    html += `<div class="section-title">${formatMonthKey(month)} · €${total.toFixed(2)} open</div>`;
    exps.forEach(e => {
      html += expenseCard(e);
    });
  });
  $('expenses-list').innerHTML = html;
}

function formatMonthKey(key) {
  const [y, m] = key.split('-');
  if (!y || !m) return key;
  return new Date(+y, +m - 1, 1).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
}

function expenseCard(e) {
  const icon = CATEGORY_ICONS[e.category] || '📦';
  const settled = e.status === 'SETTLED';
  return `
    <div class="expense-card ${settled ? 'opacity-60' : ''}">
      <div class="expense-icon">${icon}</div>
      <div class="expense-body">
        <div class="expense-title">${esc(e.title)}</div>
        <div class="expense-meta">
          <span class="text-muted">${esc(e.paid_by_name)} paid</span>
          <span class="text-muted">·</span>
          <span class="text-muted">${formatDate(e.expense_date)}</span>
          ${settled ? '<span class="tag tag-done">Settled</span>' : ''}
        </div>
      </div>
      <div class="expense-amount">€${parseFloat(e.amount).toFixed(2)}</div>
      <button class="expense-delete" onclick="deleteExpense('${e.id}')" title="Delete">🗑</button>
    </div>
  `;
}

async function deleteExpense(id) {
  if (!confirm('Delete this expense?')) return;
  try {
    await DEL(`/api/flat/${State.flat.id}/expenses/${id}`);
    State.expenses = State.expenses.filter(e => e.id !== id);
    renderExpenses();
    showToast('Expense deleted');
  } catch(e) { showToast('Error: ' + e.message); }
}

// ── EXPENSE FORM (fixed participant selection) ─
function openAddExpense() {
  const paidBySel = $('expense-paid-by');
  paidBySel.innerHTML = '';

  // Reset participant Set to all members
  State.participantIds = new Set();

  const participantsDiv = $('expense-participants');
  participantsDiv.innerHTML = '';

  if (State.flat?.members) {
    State.flat.members.forEach(m => {
      // Paid by select
      const opt = document.createElement('option');
      opt.value = m.user_id;
      opt.textContent = m.name + (m.user_id === State.user?.id ? ' (you)' : '');
      if (m.user_id === State.user?.id) opt.selected = true;
      paidBySel.appendChild(opt);

      // Pre-select everyone
      State.participantIds.add(m.user_id);

      // Custom click-toggle pill (NOT a native form input so form.reset() won't affect it)
      const item = document.createElement('div');
      item.className = 'checkbox-item selected';
      item.dataset.uid = m.user_id;
      item.innerHTML = `
        <div class="check-circle">✓</div>
        <span>${esc(m.name)}${m.user_id === State.user?.id ? ' (you)' : ''}</span>
      `;
      item.addEventListener('click', () => {
        if (State.participantIds.has(m.user_id)) {
          State.participantIds.delete(m.user_id);
          item.classList.remove('selected');
        } else {
          State.participantIds.add(m.user_id);
          item.classList.add('selected');
        }
      });
      participantsDiv.appendChild(item);
    });
  }

  // Reset just the form fields (title, amount, date, category) — NOT the participant divs
  const titleEl = $('exp-title');
  const amountEl = $('exp-amount');
  const dateEl = $('exp-date');
  const catEl = $('exp-category');
  if (titleEl) titleEl.value = '';
  if (amountEl) amountEl.value = '';
  if (dateEl) dateEl.value = new Date().toISOString().slice(0, 10);
  if (catEl) catEl.value = 'OTHER';

  clearError('add-expense-error');
  openModal('modal-add-expense');
}

async function onAddExpense(e) {
  e.preventDefault();
  clearError('add-expense-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const participants = Array.from(State.participantIds);
    if (participants.length === 0) throw new Error('Select at least one participant');

    const title = $('exp-title')?.value || document.querySelector('#form-add-expense input[name=title]')?.value || '';
    const amount = parseFloat($('exp-amount')?.value || document.querySelector('#form-add-expense input[name=amount]')?.value || '0');
    const category = $('exp-category')?.value || document.querySelector('#form-add-expense select[name=category]')?.value || 'OTHER';
    const expense_date = $('exp-date')?.value || document.querySelector('#form-add-expense input[name=expense_date]')?.value || new Date().toISOString().slice(0, 10);
    const paid_by_user_id = $('expense-paid-by')?.value || '';

    const expense = await POST(`/api/flat/${State.flat.id}/expenses`, {
      title, amount, category, expense_date, paid_by_user_id, participant_ids: participants
    });
    State.expenses.unshift(expense);
    renderExpenses();
    closeModal('modal-add-expense');
    showToast('💰 Expense added!');
  } catch(err) {
    showError('add-expense-error', err.message);
  } finally {
    btn.disabled = false;
  }
}

async function loadBalances() {
  if (!State.flat) return;
  $('balances-content').innerHTML = '<div class="loading-state">Calculating…</div>';
  try {
    const data = await GET(`/api/flat/${State.flat.id}/balances`);
    renderBalances(data);
  } catch(e) {
    $('balances-content').innerHTML = `<div class="loading-state">Error: ${esc(e.message)}</div>`;
  }
}

function renderBalances(data) {
  const { balances, settlements } = data;
  let html = '';

  // Hero summary for current user
  const me = balances.find(b => b.user_id === State.user?.id);
  if (me) {
    const net = me.net;
    const heroClass = Math.abs(net) < 0.01 ? 'hero-settled' : net > 0 ? 'hero-positive' : 'hero-negative';
    const heroLabel = Math.abs(net) < 0.01
      ? '🎉 You\'re all settled up!'
      : net > 0
        ? `You are owed`
        : `You owe`;
    const heroAmount = Math.abs(net) < 0.01 ? '' : `€${Math.abs(net).toFixed(2)}`;
    html += `
      <div class="balance-hero ${heroClass}">
        <div class="balance-hero-label">${heroLabel}</div>
        ${heroAmount ? `<div class="balance-hero-amount">${heroAmount}</div>` : ''}
      </div>
    `;
  }

  // Member breakdown
  html += '<div class="section-title" style="margin-top:16px">Everyone\'s balance</div>';
  balances.forEach(b => {
    const net = b.net;
    const cls = Math.abs(net) < 0.01 ? 'balance-neutral' : net > 0 ? 'balance-positive' : 'balance-negative';
    const label = Math.abs(net) < 0.01
      ? '✓ Settled'
      : net > 0
        ? `+€${net.toFixed(2)} — others owe them`
        : `−€${Math.abs(net).toFixed(2)} — they owe`;
    const isYou = b.user_id === State.user?.id;
    html += `
      <div class="balance-row">
        <div class="balance-row-left">
          <div class="avatar">${initials(b.name)}</div>
          <div class="balance-name">${esc(b.name)}${isYou ? ' <span style="font-size:11px;opacity:.6">(you)</span>' : ''}</div>
        </div>
        <div class="balance-net ${cls}">${label}</div>
      </div>
    `;
  });

  // Who pays whom
  if (settlements.length > 0) {
    html += '<div class="section-title" style="margin-top:20px">Who pays whom 💸</div>';
    html += '<div class="settlement-explain">To balance things out, these payments need to be made:</div>';
    settlements.forEach(s => {
      const isFromMe = s.from_user_id === State.user?.id;
      const isToMe = s.to_user_id === State.user?.id;
      html += `
        <div class="settlement-row ${isFromMe ? 'settlement-mine' : ''}">
          <div class="settlement-left">
            <div class="settlement-text">
              <strong>${esc(s.from_name)}</strong>
              <span class="settlement-arrow">→</span>
              <strong>${esc(s.to_name)}</strong>
            </div>
            ${isFromMe ? '<div class="settlement-you-label">You need to pay this</div>' : ''}
            ${isToMe ? '<div class="settlement-you-label">You will receive this</div>' : ''}
          </div>
          <div class="settlement-right">
            <div class="settlement-amount">€${s.amount.toFixed(2)}</div>
            ${isFromMe ? `<button class="settle-btn" onclick="settlePayment('${s.to_user_id}', ${s.amount}, '${esc(s.to_name)}')">Mark paid</button>` : ''}
          </div>
        </div>
      `;
    });
  } else if (balances.every(b => Math.abs(b.net) < 0.01)) {
    html += '<div class="empty-state" style="margin-top:16px"><div class="empty-icon">🎉</div><p>All settled up!</p></div>';
  }

  $('balances-content').innerHTML = html;
}

async function settlePayment(toUserId, amount, toName) {
  if (!confirm(`Record payment of €${amount.toFixed(2)} to ${toName}?`)) return;
  try {
    await POST(`/api/flat/${State.flat.id}/payments`, { to_user_id: toUserId, amount });
    showToast(`✅ Payment of €${amount.toFixed(2)} recorded!`);
    loadBalances();
  } catch(e) { showToast('Error: ' + e.message); }
}

// ── CLEANING ──────────────────────────────────
async function loadCleaning() {
  if (!State.flat) return;
  $('cleaning-list').innerHTML = '<div class="loading-state">Loading…</div>';
  try {
    State.cleaningBookings = await GET(`/api/flat/${State.flat.id}/cleaning`);
    renderCleaning();
  } catch(e) {
    $('cleaning-list').innerHTML = `<div class="loading-state">Error: ${esc(e.message)}</div>`;
  }
}

function renderCleaning() {
  if (State.cleaningBookings.length === 0) {
    $('cleaning-list').innerHTML = '<div class="empty-state"><div class="empty-icon">🧹</div><p>No bookings yet. Book your first cleaning!</p></div>';
    return;
  }
  $('cleaning-list').innerHTML = State.cleaningBookings.map(b => bookingCard(b)).join('');
}

function bookingCard(b) {
  const statusTag = `tag-${b.status.toLowerCase()}`;
  const members = State.flat?.members || [];
  const memberCount = members.length || 1;
  const perPerson = (b.price_quote / memberCount).toFixed(2);

  return `
    <div class="booking-card">
      <div class="booking-header">
        <div class="booking-service">${SERVICE_LABELS[b.service_type] || b.service_type}</div>
        <span class="tag ${statusTag}">${b.status}</span>
      </div>
      <div class="booking-meta">
        <span class="text-muted">📅 ${formatDatetime(b.datetime_start)}</span>
        <span class="text-muted">🏠 ${b.flat_rooms} rooms, ${b.flat_bathrooms} bathrooms</span>
        <span class="text-muted">💰 €${b.price_quote.toFixed(2)} total · €${perPerson}/person</span>
        ${b.cleaner_name ? `<span class="text-muted">🧹 ${esc(b.cleaner_name)}</span>` : '<span class="text-muted">Awaiting cleaner…</span>'}
      </div>
      <div class="booking-actions">
        ${b.status === 'COMPLETED' ? `<button class="btn btn-secondary btn-sm" onclick="openReview('${b.id}', '${b.flat_id}')">⭐ Rate</button>` : ''}
        ${b.status === 'REQUESTED' ? `<button class="btn btn-ghost btn-sm" onclick="cancelBooking('${b.id}')">Cancel</button>` : ''}
      </div>
    </div>
  `;
}

async function cancelBooking(id) {
  if (!confirm('Cancel this booking?')) return;
  try {
    await PATCH(`/api/flat/${State.flat.id}/cleaning/${id}`, { status: 'CANCELLED' });
    await loadCleaning();
    showToast('Booking cancelled');
  } catch(e) { showToast('Error: ' + e.message); }
}

function openBookCleaning() {
  if (!State.flat) return;
  // Prefill rooms/bathrooms from flat
  $('booking-rooms').value = State.flat.rooms_count || 1;
  $('booking-bathrooms').value = State.flat.bathrooms_count || 1;

  // Default datetime to tomorrow at 10am
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  tomorrow.setHours(10, 0, 0, 0);
  const dtInput = document.querySelector('#form-book-cleaning input[name=datetime_start]');
  if (dtInput) dtInput.value = tomorrow.toISOString().slice(0, 16);

  clearError('book-cleaning-error');
  updatePrice();
  openModal('modal-book-cleaning');
}

function selectService(service) {
  document.querySelectorAll('.service-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.service === service);
  });
  $('selected-service').value = service;
  updatePrice();
}

function updatePrice() {
  const service = $('selected-service')?.value || 'STANDARD';
  const rooms = parseInt($('booking-rooms')?.value || 1);
  const bathrooms = parseInt($('booking-bathrooms')?.value || 1);
  const emergency = $('emergency-check')?.checked || false;

  const BASE = { STANDARD: 30, DEEP: 50, KITCHEN: 25, BATHROOM: 25 };
  const base = BASE[service] || 30;
  const extraRooms = Math.max(0, rooms - 1) * 5;
  const extraBaths = Math.max(0, bathrooms - 1) * 5;
  const emerg = emergency ? 15 : 0;
  const total = base + extraRooms + extraBaths + emerg;

  let lines = `<div class="price-line"><span>${service} base</span><span>€${base}</span></div>`;
  if (extraRooms > 0) lines += `<div class="price-line"><span>${rooms-1} extra room(s) × €5</span><span>€${extraRooms}</span></div>`;
  if (extraBaths > 0) lines += `<div class="price-line"><span>${bathrooms-1} extra bathroom(s) × €5</span><span>€${extraBaths}</span></div>`;
  if (emerg > 0) lines += `<div class="price-line"><span>Emergency surcharge</span><span>€15</span></div>`;
  $('price-lines').innerHTML = lines;
  $('price-total-amount').textContent = `€${total.toFixed(2)}`;

  const memberCount = State.flat?.members?.length || 1;
  $('price-per-person').textContent = `€${(total / memberCount).toFixed(2)} per person (${memberCount} roommates)`;
}

async function onBookCleaning(e) {
  e.preventDefault();
  clearError('book-cleaning-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const fd = new FormData(e.target);
    const booking = await POST(`/api/flat/${State.flat.id}/cleaning`, {
      service_type: fd.get('service_type'),
      datetime_start: fd.get('datetime_start'),
      flat_rooms: parseInt(fd.get('flat_rooms')),
      flat_bathrooms: parseInt(fd.get('flat_bathrooms')),
      emergency_clean: $('emergency-check')?.checked || false
    });
    State.cleaningBookings.unshift(booking);
    renderCleaning();
    closeModal('modal-book-cleaning');
    showToast('🧹 Cleaning booked! A cleaner will be assigned soon.');
  } catch(err) {
    showError('book-cleaning-error', err.message);
  } finally {
    btn.disabled = false;
  }
}

// ── CLEANER PORTAL ────────────────────────────
async function loadCleanerPortal() {
  switchCleanerTab(State.currentCleanerTab);
}

function switchCleanerTab(tab) {
  State.currentCleanerTab = tab;
  document.querySelectorAll('#page-cleaner .tab').forEach(t => {
    t.classList.toggle('active', t.dataset.tab === tab);
  });
  ['cleaner-available', 'cleaner-my-jobs', 'cleaner-earnings', 'cleaner-profile-tab'].forEach(id => {
    $(id).classList.add('hidden');
  });

  if (tab === 'available') { show('cleaner-available'); loadAvailableJobs(); }
  else if (tab === 'my-jobs') { show('cleaner-my-jobs'); loadMyJobs(); }
  else if (tab === 'earnings') { show('cleaner-earnings'); loadEarnings(); }
  else if (tab === 'profile') { show('cleaner-profile-tab'); loadCleanerProfileTab(); }
}

async function loadAvailableJobs() {
  $('cleaner-available').innerHTML = '<div class="loading-state">Finding jobs…</div>';
  try {
    const jobs = await GET('/api/cleaner/jobs');
    if (jobs.length === 0) {
      $('cleaner-available').innerHTML = '<div class="empty-state"><div class="empty-icon">🔍</div><p>No available jobs in your city right now</p></div>';
      return;
    }
    $('cleaner-available').innerHTML = jobs.map(j => cleanerJobCard(j, true)).join('');
  } catch(e) {
    $('cleaner-available').innerHTML = `<div class="loading-state">Error: ${esc(e.message)}</div>`;
  }
}

async function loadMyJobs() {
  $('cleaner-my-jobs').innerHTML = '<div class="loading-state">Loading…</div>';
  try {
    const jobs = await GET('/api/cleaner/my-jobs');
    if (jobs.length === 0) {
      $('cleaner-my-jobs').innerHTML = '<div class="empty-state"><div class="empty-icon">📋</div><p>No jobs accepted yet</p></div>';
      return;
    }
    $('cleaner-my-jobs').innerHTML = jobs.map(j => cleanerJobCard(j, false)).join('');
  } catch(e) {
    $('cleaner-my-jobs').innerHTML = `<div class="loading-state">Error: ${esc(e.message)}</div>`;
  }
}

function cleanerJobCard(j, showAccept) {
  const canComplete = j.status === 'ACCEPTED' && new Date(j.datetime_start) <= new Date();
  return `
    <div class="cleaner-job-card">
      <div class="cleaner-job-header">
        <div class="job-service">${SERVICE_LABELS[j.service_type] || j.service_type}</div>
        <div class="job-price">€${j.price_quote.toFixed(2)}</div>
      </div>
      <div class="job-meta">
        <span class="tag tag-${j.status.toLowerCase()}">${j.status}</span>
        <span class="text-muted">📍 ${esc(j.city)}</span>
        <span class="text-muted">📅 ${formatDatetime(j.datetime_start)}</span>
        <span class="text-muted">🏠 ${j.flat_rooms} rooms, ${j.flat_bathrooms} baths</span>
        <span class="text-muted">By: ${esc(j.booked_by_name || j.flat_name)}</span>
      </div>
      <div class="job-actions">
        ${showAccept && j.status === 'REQUESTED' ? `<button class="btn btn-primary btn-sm" onclick="acceptJob('${j.id}')">✅ Accept Job</button>` : ''}
        ${canComplete ? `<button class="btn btn-success btn-sm" onclick="completeJob('${j.id}')">Mark Complete</button>` : ''}
      </div>
    </div>
  `;
}

async function acceptJob(id) {
  try {
    await POST(`/api/cleaner/jobs/${id}/accept`, {});
    showToast('✅ Job accepted!');
    loadAvailableJobs();
  } catch(e) { showToast('Error: ' + e.message); }
}

async function completeJob(id) {
  if (!confirm('Mark this job as complete?')) return;
  try {
    await POST(`/api/cleaner/jobs/${id}/complete`, {});
    showToast('🎉 Job marked as complete!');
    loadMyJobs();
  } catch(e) { showToast('Error: ' + e.message); }
}

async function loadEarnings() {
  $('cleaner-earnings').innerHTML = '<div class="loading-state">Loading…</div>';
  try {
    const data = await GET('/api/cleaner/earnings');
    let html = `
      <div class="earnings-summary">
        <div class="earnings-label">Total Earnings</div>
        <div class="earnings-total">€${data.total_earnings.toFixed(2)}</div>
        <div class="earnings-month">This month: €${data.this_month.toFixed(2)}</div>
        <div style="margin-top:8px; font-size:13px; opacity:.8">${data.job_count} completed job${data.job_count !== 1 ? 's' : ''}</div>
      </div>
    `;
    if (data.jobs.length > 0) {
      html += '<div class="section-title">Completed Jobs</div>';
      data.jobs.forEach(j => {
        html += `
          <div class="booking-card" style="margin-bottom:10px">
            <div class="booking-header">
              <div>${SERVICE_LABELS[j.service_type] || j.service_type}</div>
              <strong>€${j.price_quote.toFixed(2)}</strong>
            </div>
            <div class="text-muted">${esc(j.city)} · ${formatDatetime(j.datetime_start)}</div>
          </div>
        `;
      });
    }
    $('cleaner-earnings').innerHTML = html;
  } catch(e) {
    $('cleaner-earnings').innerHTML = `<div class="loading-state">Error: ${esc(e.message)}</div>`;
  }
}

async function loadCleanerProfileTab() {
  const profile = State.user?.cleaner_profile;
  const container = $('cleaner-profile-tab');
  container.innerHTML = `
    <div class="dash-card" style="margin-bottom:12px">
      <div class="dash-card-title">Your Profile</div>
      ${profile ? `
        <div><strong>${esc(State.user.name)}</strong></div>
        <div class="text-muted mt-2">📍 ${esc(profile.base_city)}</div>
        <div class="text-muted">⭐ ${profile.rating_avg.toFixed(1)} (${profile.rating_count} reviews)</div>
        <div class="text-muted">💼 ${profile.years_experience} years experience</div>
        <div class="text-muted">🌍 ${esc(profile.languages)}</div>
        ${profile.bio ? `<div class="text-muted mt-2" style="font-size:13px">${esc(profile.bio)}</div>` : ''}
      ` : '<div class="text-muted">No profile yet</div>'}
    </div>
    <form id="form-cleaner-profile-edit" style="display:flex;flex-direction:column;gap:14px">
      <div class="field">
        <label>City</label>
        <select name="base_city" required>
          <option value="">Select city…</option>
          ${State.cities.map(c => `<option value="${c}" ${profile?.base_city === c ? 'selected' : ''}>${c}</option>`).join('')}
        </select>
      </div>
      <div class="field">
        <label>Bio</label>
        <textarea name="bio" rows="3">${profile?.bio || ''}</textarea>
      </div>
      <div class="field">
        <label>Years Experience</label>
        <input type="number" name="years_experience" value="${profile?.years_experience || 0}" min="0" />
      </div>
      <div class="field">
        <label>Languages</label>
        <input type="text" name="languages" value="${profile?.languages || 'Spanish'}" />
      </div>
      <button type="submit" class="btn btn-primary btn-full">Update Profile</button>
    </form>
  `;
  document.getElementById('form-cleaner-profile-edit').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const btn = e.target.querySelector('button[type=submit]');
    btn.disabled = true;
    try {
      await POST('/api/cleaner/profile', {
        base_city: fd.get('base_city'), bio: fd.get('bio'),
        years_experience: parseInt(fd.get('years_experience') || 0),
        languages: fd.get('languages')
      });
      State.user = await GET('/api/auth/me');
      showToast('Profile updated!');
      loadCleanerProfileTab();
    } catch(err) { showToast('Error: ' + err.message); }
    finally { btn.disabled = false; }
  });
}

// ── REVIEWS ───────────────────────────────────
function openReview(bookingId, flatId) {
  State.reviewBookingId = bookingId;
  State.reviewFlatId = flatId;
  $('form-review').reset();
  setStar(5);
  clearError('review-error');
  openModal('modal-review');
}

function setStar(n) {
  State.selectedStars = n;
  $('review-stars').value = n;
  document.querySelectorAll('.star-btn').forEach(b => {
    b.classList.toggle('active', parseInt(b.dataset.star) <= n);
  });
}

async function onSubmitReview(e) {
  e.preventDefault();
  clearError('review-error');
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const fd = new FormData(e.target);
    await POST(`/api/flat/${State.reviewFlatId}/cleaning/${State.reviewBookingId}/review`, {
      stars: parseInt($('review-stars').value),
      comment: fd.get('comment')
    });
    closeModal('modal-review');
    showToast('⭐ Review submitted!');
  } catch(err) {
    showError('review-error', err.message);
  } finally {
    btn.disabled = false;
  }
}

// ── INVITE ────────────────────────────────────
async function generateInvite() {
  if (!State.flat) return;
  try {
    const res = await POST(`/api/flat/${State.flat.id}/invite`, {});
    const result = $('invite-result');
    result.innerHTML = `
      <div class="invite-url">${res.url}</div>
      <div style="display:flex;gap:8px;align-items:center">
        <button class="copy-btn" onclick="copyInvite('${res.url}')">Copy Link</button>
        <span class="text-muted" style="font-size:11px">Expires ${formatDate(res.expires_at)}</span>
      </div>
    `;
    show('invite-result');
  } catch(e) { showToast('Error: ' + e.message); }
}

function copyInvite(url) {
  navigator.clipboard?.writeText(url).then(() => showToast('Link copied!')).catch(() => {
    const ta = document.createElement('textarea');
    ta.value = url; document.body.appendChild(ta);
    ta.select(); document.execCommand('copy');
    document.body.removeChild(ta);
    showToast('Link copied!');
  });
}

// ── PROFILE ───────────────────────────────────
function loadProfile() {
  const u = State.user;
  if (!u) return;
  $('profile-content').innerHTML = `
    <div class="profile-avatar">${initials(u.name)}</div>
    <div class="profile-name">${esc(u.name)}</div>
    <div class="profile-email">${esc(u.email)}</div>
    <div class="profile-role">${u.role === 'CLEANER' ? '🧹 Cleaner' : '🏠 Roommate'}</div>

    ${State.flat ? `
    <div class="profile-section">
      <h3>Your Flat</h3>
      <div class="dash-card">
        <div style="font-weight:700">${esc(State.flat.name)}</div>
        <div class="text-muted">📍 ${esc(State.flat.city)}</div>
        ${State.flat.address_text ? `<div class="text-muted">${esc(State.flat.address_text)}</div>` : ''}
        <div class="text-muted" style="margin-top:8px">🏠 ${State.flat.rooms_count} rooms · 🚿 ${State.flat.bathrooms_count} bathrooms</div>
        <div class="divider" style="margin:12px 0"></div>
        <div class="section-title">Roommates</div>
        ${(State.flat.members || []).map(m => `
          <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px">
            <div class="avatar">${initials(m.name)}</div>
            <div>
              <div style="font-weight:600;font-size:14px">${esc(m.name)}${m.user_id === u.id ? ' (you)' : ''}</div>
              <div class="text-muted">${esc(m.email)}</div>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
    ` : ''}

    <div class="profile-section">
      <h3>Notifications</h3>
      <button class="btn btn-secondary btn-full" onclick="requestPushPermission()">🔔 Enable push notifications</button>
    </div>

    <div class="profile-section">
      <h3>Account</h3>
      <button class="btn btn-ghost btn-full" onclick="logout()">Sign Out</button>
    </div>

    <div style="text-align:center;margin-top:24px;color:var(--text-muted);font-size:12px">
      MessLess — Made for Spanish student flats<br>
      <span style="font-size:11px">Bizum & bank transfers accepted for payments</span>
    </div>
  `;
}

// ── UTILS ─────────────────────────────────────
function esc(str) {
  if (!str) return '';
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// Handle join via URL (e.g. /join/TOKEN)
if (window.location.pathname.startsWith('/join/')) {
  const token = window.location.pathname.split('/join/')[1];
  if (token && State.token) {
    POST(`/api/join/${token}`, {}).then(res => {
      showToast('🎉 Joined ' + res.flat?.name + '!');
      setTimeout(() => window.location.href = '/', 1500);
    }).catch(err => showToast('Error: ' + err.message));
  } else if (token && !State.token) {
    localStorage.setItem('pending_invite', token);
  }
}

// PWA install prompt
let deferredPrompt;
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredPrompt = e;
});
