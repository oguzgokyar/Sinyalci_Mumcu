const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function deferred() {
  let resolve, reject;
  const promise = new Promise((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}
const settle = () => new Promise((r) => setImmediate(r));

// Review regressions: selection identity, explicit reload, uncertain responses.
test('new draft cancels pending search and clears abandoned loading flags', async () => {
  const pending = deferred();
  const e = makeNotesEnv({ activeTab: 'notes', session: { me: { role: 'admin' } }, fetch: () => pending.promise });
  const load = e.ctx.NotesPage.onTabActivated();
  e.node('notes-search-input').value = 'pending';
  e.node('notes-search-input').dispatchEvent({ type: 'input' });
  e.ctx.NotesPage.startCreate();
  assert.equal(e.ctx.NotesState.state.loadingList, false);
  await new Promise(r => setTimeout(r, 260));
  assert.equal(e.ctx.NotesState.state.mode, 'create');
  assert.equal(e.fetchCalls.length, 1);
  pending.resolve({ ok: true, status: 200, json: async () => ({items: [], total: 0}) });
  await load;
});

test('session readiness after tab exit cannot start a note request', async () => {
  const ready = deferred();
  const session = { me: null, ready: ready.promise };
  const e = makeNotesEnv({ activeTab: 'notes', session });
  const load = e.ctx.NotesPage.onTabActivated();
  e.ctx.NotesPage.beforeLeave();
  e.ctx.activeTab = 'cockpit';
  session.me = { role: 'admin' };
  ready.resolve();
  await load;
  assert.equal(e.fetchCalls.length, 0);
});

test('malformed GET list and detail surface load errors without corrupting state', async () => {
  const e = makeNotesEnv({ activeTab: 'notes', session: { me: { role: 'admin' } }, fetch: async url => ({
    ok: true, status: 200, json: async () => url.includes('?') ? {items:'bad', total:1} : {},
  }) });
  await e.ctx.NotesPage.onTabActivated();
  assert.equal(Array.isArray(e.ctx.NotesState.state.items), true);
  assert.ok(e.ctx.NotesState.state.banner);
  await e.ctx.NotesPage.selectNote('a');
  assert.equal(e.ctx.NotesState.state.detail, null);
  assert.ok(e.ctx.NotesState.state.banner);
});
test('leaving notes clears pending search debounce without background fetch', async () => {
  const e = makeNotesEnv({ session: { me: { role: 'admin' } } });
  e.node('notes-search-input').value = 'pending';
  e.node('notes-search-input').dispatchEvent({ type: 'input' });
  assert.equal(e.ctx.NotesPage.beforeLeave(), true);
  await new Promise(r => setTimeout(r, 260));
  assert.equal(e.fetchCalls.length, 0);
});
test('pending selection cannot edit the previous note or delete it on failure', async () => {
  const pending = deferred();
  const e = makeNotesEnv({ session: { me: { role: 'admin' } }, fetch: () => pending.promise });
  const st = e.ctx.NotesState.state;
  st.mode = 'read'; st.selectedId = 'a'; st.detail = { id: 'a', title: 'A', content: 'A', tags: [], revision: 'r' };
  const selection = e.ctx.NotesPage.selectNote('b');
  e.ctx.NotesPage.startEdit();
  assert.notEqual(st.mode, 'edit');
  assert.equal(st.detail, null);
  pending.reject(new Error('missing'));
  await selection;
  assert.equal(st.detail, null);
});

test('refresh rereads the selected note revision', async () => {
  const e = makeNotesEnv({ session: { me: { role: 'admin' } }, fetch: async (url) => ({
    ok: true, status: 200, json: async () => url.includes('?')
      ? { items: [{ id: 'a', title: 'New' }], total: 1 }
      : { id: 'a', title: 'New', content: 'new', tags: [], revision: 'new' },
  }) });
  Object.assign(e.ctx.NotesState.state, { mode: 'read', selectedId: 'a', detail: { id: 'a', revision: 'old' } });
  await e.ctx.NotesPage.refresh();
  assert.equal(e.ctx.NotesState.state.detail.revision, 'new');
});

test('malformed successful POST response preserves draft and prevents duplicate retry', async () => {
  const e = makeNotesEnv({ session: { me: { role: 'admin' } }, fetch: async (url, init) => ({
    ok: true, status: init.method === 'POST' ? 201 : 200,
    json: async () => { if (init.method === 'POST') throw new Error('truncated'); return { items: [], total: 0 }; },
  }) });
  e.ctx.NotesPage.startCreate();
  e.node('notes-title-input').value = 'Keep draft';
  e.node('notes-content-input').value = 'preserve';
  await e.ctx.NotesPage.saveNote();
  assert.equal(e.ctx.NotesState.state.mode, 'create');
  assert.equal(e.ctx.NotesState.state.uncertainCreate, true);
  assert.equal(e.node('notes-content-input').value, 'preserve');
});

function makeElement(tag = 'div', id = '') {
  const classes = new Set();
  const listeners = new Map();
  const attrs = new Map();
  const el = {
    tagName: tag.toUpperCase(),
    id,
    _text: '',
    innerHTML: '',
    className: '',
    value: '',
    readOnly: false,
    disabled: false,
    dataset: {},
    style: {},
    children: [],
    parentNode: null,
    isConnected: true,
    clientWidth: 800,
    get textContent() {
      if (this.children.length > 0 && !this._text) {
        return this.children.map((c) => c.textContent).join('');
      }
      return this._text;
    },
    set textContent(v) {
      this._text = String(v ?? '');
      this.children = [];
    },
    get innerText() {
      return this.textContent;
    },
    set innerText(v) {
      this.textContent = v;
    },
    setAttribute(k, v) {
      attrs.set(k, String(v));
      if (k === 'class') this.className = String(v);
      else this[k] = v;
    },
    getAttribute(k) {
      return attrs.has(k) ? attrs.get(k) : (this[k] ?? null);
    },
    appendChild(child) {
      child.parentNode = this;
      this.children.push(child);
      return child;
    },
    replaceChildren(...items) {
      this.children = [];
      this._text = '';
      this.innerHTML = '';
      for (const item of items) {
        if (typeof item === 'string') {
          this._text += item;
        } else if (item) {
          this.appendChild(item);
        }
      }
    },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    dispatchEvent(evt) {
      const event = evt && typeof evt === 'object' ? evt : { type: String(evt) };
      event.target = event.target || this;
      event.currentTarget = this;
      event.preventDefault = event.preventDefault || (() => { event.defaultPrevented = true; });
      const list = listeners.get(event.type) || [];
      for (const fn of list) fn(event);
      return !event.defaultPrevented;
    },
    click() {
      return this.dispatchEvent({ type: 'click' });
    },
    focus() {},
    classList: {
      add(...xs) { xs.forEach((x) => classes.add(x)); },
      remove(...xs) { xs.forEach((x) => classes.delete(x)); },
      contains(x) { return classes.has(x); },
      toggle(x, on) {
        const yes = on === undefined ? !classes.has(x) : Boolean(on);
        if (yes) classes.add(x); else classes.delete(x);
        return yes;
      },
    },
    querySelectorAll() { return []; },
  };
  return el;
}

function makeNotesEnv(opts = {}) {
  const nodes = new Map();
  const winListeners = new Map();
  const docListeners = new Map();
  const fetchCalls = [];
  const confirmCalls = [];

  const HIDDEN_AT_START = new Set([
    'tab-notes',
    'notes-new-btn',
    'notes-edit-btn',
    'notes-delete-btn',
    'notes-malformed-badge',
    'notes-pagination',
    'notes-banner',
    'notes-read-view',
    'notes-edit-view',
  ]);

  function node(id) {
    if (!nodes.has(id)) {
      const el = makeElement('div', id);
      if (HIDDEN_AT_START.has(id)) el.classList.add('hidden');
      nodes.set(id, el);
    }
    return nodes.get(id);
  }

  const ctx = vm.createContext({
    console,
    URLSearchParams,
    AbortController,
    TextEncoder,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
    Map,
    Set,
    Date,
    Promise,
    Math,
    Number,
    String,
    Array,
    Object,
    JSON,
    encodeURIComponent,
    activeTab: opts.activeTab || 'cockpit',
    confirm(msg) {
      confirmCalls.push(String(msg));
      return opts.confirmResult !== undefined ? Boolean(opts.confirmResult) : true;
    },
    fetch(url, init) {
      fetchCalls.push({ url: String(url), init: init || {} });
      if (opts.fetch) return opts.fetch(String(url), init || {});
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ items: [], total: 0, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [] }),
      });
    },
    document: {
      hidden: false,
      body: makeElement('body', 'body'),
      getElementById: node,
      createElement: (tag) => makeElement(tag),
      addEventListener(type, fn) {
        if (!docListeners.has(type)) docListeners.set(type, []);
        docListeners.get(type).push(fn);
      },
      dispatchEvent(evt) {
        const list = docListeners.get(evt.type) || [];
        list.forEach((fn) => fn(evt));
      },
    },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener(type, fn) {
      if (!winListeners.has(type)) winListeners.set(type, []);
      winListeners.get(type).push(fn);
    },
    removeEventListener() {},
    dispatchWindowEvent(evt) {
      const list = winListeners.get(evt.type) || [];
      list.forEach((fn) => fn(evt));
    },
    requestAnimationFrame: (fn) => setTimeout(fn, 0),
    cancelAnimationFrame: clearTimeout,
  });
  ctx.window = ctx;

  if (opts.session !== undefined) {
    ctx.SinyalciSession = opts.session;
  }

  function load(path) {
    vm.runInContext(fs.readFileSync(path, 'utf8'), ctx, { filename: path });
  }

  load('ui/view_runtime.js');
  load('ui/notes/notes_state.js');
  load('ui/notes/notes_page.js');

  return { ctx, node, load, fetchCalls, confirmCalls, winListeners, docListeners };
}

test('startup loading triggers zero note fetches and sets no intervals', () => {
  let intervals = 0;
  const e = makeNotesEnv({
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
  });
  e.ctx.setInterval = () => { intervals += 1; return 1; };
  e.load('ui/notes/notes_state.js');
  e.load('ui/notes/notes_page.js');
  assert.equal(e.fetchCalls.length, 0);
  assert.equal(intervals, 0);
});

test('fail-closed while session ready is pending: no edit flash and write actions blocked', async () => {
  const readyDef = deferred();
  const session = {
    ready: readyDef.promise,
    me: null,
    canSeeTab: () => true,
  };
  const e = makeNotesEnv({
    activeTab: 'notes',
    session,
    fetch: async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        items: [{ id: '11111111-1111-1111-1111-111111111111', title: 'Test', tags: [], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }],
        total: 1, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [],
      }),
    }),
  });

  const actPromise = e.ctx.NotesPage.onTabActivated();
  // Hazır beklenirken düzenleme/oluşturma kontrolleri gizli ve engelli olmalıdır
  assert.equal(e.node('notes-new-btn').classList.contains('hidden'), true);
  assert.equal(e.node('notes-edit-btn').classList.contains('hidden'), true);
  assert.equal(e.node('notes-delete-btn').classList.contains('hidden'), true);
  assert.equal(e.fetchCalls.length, 0);

  e.ctx.NotesPage.startCreate();
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), true);

  // Şimdi admin oturumu çözülür
  session.me = { role: 'admin', auth_enabled: true, pages: ['notes'] };
  readyDef.resolve(session.me);
  await actPromise;
  await settle();

  assert.equal(e.node('notes-new-btn').classList.contains('hidden'), false);
});

test('expert with notes permission is strictly read-only', async () => {
  const session = {
    ready: Promise.resolve({ role: 'expert', auth_enabled: true, pages: ['notes'] }),
    me: { role: 'expert', auth_enabled: true, pages: ['notes'] },
    canSeeTab: (t) => t === 'notes',
  };
  const noteId = '11111111-1111-1111-1111-111111111111';
  const e = makeNotesEnv({
    activeTab: 'notes',
    session,
    fetch: async (url) => {
      if (url.endsWith(`/notes/${noteId}`)) {
        return {
          ok: true, status: 200,
          json: async () => ({ id: noteId, title: 'Uzman Görür', tags: ['SMC'], content: '# Okuma', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rev1' }),
        };
      }
      return {
        ok: true, status: 200,
        json: async () => ({
          items: [{ id: noteId, title: 'Uzman Görür', tags: ['SMC'], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rev1' }],
          total: 1, offset: 0, limit: 50, has_more: false, available_tags: ['SMC'], malformed_count: 0, malformed: [],
        }),
      };
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  await settle();

  assert.equal(e.node('notes-read-title').textContent, 'Uzman Görür');
  assert.equal(e.node('notes-new-btn').classList.contains('hidden'), true);
  assert.equal(e.node('notes-edit-btn').classList.contains('hidden'), true);
  assert.equal(e.node('notes-delete-btn').classList.contains('hidden'), true);

  e.ctx.NotesPage.startCreate();
  e.ctx.NotesPage.startEdit();
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), true);
});

test('expert without notes permission does not fetch notes and sees permission notice', async () => {
  const session = {
    ready: Promise.resolve({ role: 'expert', auth_enabled: true, pages: ['cockpit'] }),
    me: { role: 'expert', auth_enabled: true, pages: ['cockpit'] },
    canSeeTab: (t) => t === 'cockpit',
  };
  const e = makeNotesEnv({ activeTab: 'notes', session });
  await e.ctx.NotesPage.onTabActivated();
  assert.equal(e.fetchCalls.length, 0);
  assert.equal(e.node('notes-banner').classList.contains('hidden'), false);
  assert.match(e.node('notes-banner').textContent, /yetki|izn|403/i);
});

test('XSS-safe rendering: HTML payloads in title, tags and content stay text-only', async () => {
  const noteId = '22222222-2222-2222-2222-222222222222';
  const xssTitle = '<img src=x onerror=alert(1)>';
  const xssTag = '<script>evil()</script>';
  const xssBody = '<b>bold</b>\n  indented   line\n<script>alert(2)</script>';
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: async (url) => {
      if (url.includes(`/notes/${noteId}`)) {
        return {
          ok: true, status: 200,
          json: async () => ({ id: noteId, title: xssTitle, tags: [xssTag], content: xssBody, created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }),
        };
      }
      return {
        ok: true, status: 200,
        json: async () => ({
          items: [{ id: noteId, title: xssTitle, tags: [xssTag], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }],
          total: 1, offset: 0, limit: 50, has_more: false, available_tags: [xssTag], malformed_count: 0, malformed: [],
        }),
      };
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  await settle();

  assert.equal(e.node('notes-read-title').innerHTML, '');
  assert.equal(e.node('notes-read-title').textContent, xssTitle);
  assert.equal(e.node('notes-read-content').innerHTML, '');
  assert.equal(e.node('notes-read-content').textContent, xssBody);
  assert.equal(e.node('notes-read-tags').innerHTML, '');
  assert.equal(e.node('notes-read-tags').children[0].textContent, xssTag);
  assert.equal(e.node('notes-list-items').innerHTML, '');
  assert.equal(e.node('notes-list-items').children[0].children[0].textContent, xssTitle);
});

test('search, tag filter, malformed count, and pagination (>50 notes) fetch with offset', async () => {
  const page1Items = Array.from({ length: 50 }, (_, i) => ({
    id: `00000000-0000-0000-0000-${String(i + 1).padStart(12, '0')}`,
    title: `Not ${i + 1}`,
    tags: ['SMC'],
    created_at: '2026-12-07T10:00:00Z',
    updated_at: '2026-12-07T10:00:00Z',
    revision: `r${i + 1}`,
  }));
  const page2Items = Array.from({ length: 15 }, (_, i) => ({
    id: `00000000-0000-0000-0000-${String(i + 51).padStart(12, '0')}`,
    title: `Not ${i + 51}`,
    tags: ['XAUUSD'],
    created_at: '2026-12-07T09:00:00Z',
    updated_at: '2026-12-07T09:00:00Z',
    revision: `r${i + 51}`,
  }));

  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: async (url) => {
      if (url.includes('/notes/00000000-')) {
        return {
          ok: true, status: 200,
          json: async () => ({ ...page1Items[0], content: 'detay' }),
        };
      }
      if (url.includes('q=altin') || url.includes('tag=XAUUSD')) {
        return {
          ok: true, status: 200,
          json: async () => ({
            items: [page2Items[0]], total: 1, offset: 0, limit: 50, has_more: false,
            available_tags: ['SMC', 'XAUUSD'], malformed_count: 1, malformed: [{ name: 'bad.md', code: 'NOTE_MALFORMED' }],
          }),
        };
      }
      if (url.includes('offset=50')) {
        return {
          ok: true, status: 200,
          json: async () => ({
            items: page2Items, total: 65, offset: 50, limit: 50, has_more: false,
            available_tags: ['SMC', 'XAUUSD'], malformed_count: 2, malformed: [],
          }),
        };
      }
      return {
        ok: true, status: 200,
        json: async () => ({
          items: page1Items, total: 65, offset: 0, limit: 50, has_more: true,
          available_tags: ['SMC', 'XAUUSD'], malformed_count: 2, malformed: [],
        }),
      };
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  await settle();

  assert.equal(e.node('notes-list-items').children.length, 50);
  assert.equal(e.node('notes-pagination').classList.contains('hidden'), false);
  assert.equal(e.node('notes-malformed-badge').classList.contains('hidden'), false);
  assert.match(e.node('notes-malformed-badge').textContent, /2/);
  assert.equal(e.node('notes-tag-filter').children.length, 3); // Tüm etiketler + SMC + XAUUSD

  await e.ctx.NotesPage.loadMore();
  assert.equal(e.node('notes-list-items').children.length, 65);
  assert.equal(e.node('notes-pagination').classList.contains('hidden'), true);

  await e.ctx.NotesPage.setSearch('altin');
  await e.ctx.NotesPage.setTagFilter('XAUUSD');
  assert.ok(e.fetchCalls.some((c) => c.url.includes('q=altin') && c.url.includes('tag=XAUUSD')));
  assert.equal(e.node('notes-list-items').children.length, 1);
});

test('fast A -> B selection ignores late A response and late A error', async () => {
  const idA = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
  const idB = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
  const dA = deferred();
  const dB = deferred();
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: (url) => {
      if (url.includes(idA)) return dA.promise;
      if (url.includes(idB)) return dB.promise;
      return Promise.resolve({
        ok: true, status: 200,
        json: async () => ({
          items: [
            { id: idA, title: 'Not A', tags: [], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rA' },
            { id: idB, title: 'Not B', tags: [], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rB' },
          ],
          total: 2, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [],
        }),
      });
    },
  });

  const pA = e.ctx.NotesPage.selectNote(idA);
  const pB = e.ctx.NotesPage.selectNote(idB);

  dB.resolve({
    ok: true, status: 200,
    json: async () => ({ id: idB, title: 'Not B', tags: [], content: 'Body B', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rB' }),
  });
  await pB;

  dA.reject(new Error('late A failure'));
  await pA;

  assert.equal(e.ctx.NotesState.state.selectedId, idB);
  assert.equal(e.node('notes-read-title').textContent, 'Not B');
  assert.equal(e.node('notes-read-content').textContent, 'Body B');
  assert.equal(e.node('notes-banner').classList.contains('hidden'), true);
});

test('leaving tab invalidates pending list and detail GETs', async () => {
  const listDef = deferred();
  const detailDef = deferred();
  const idA = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: (url) => (url.includes(idA) ? detailDef.promise : listDef.promise),
  });

  const pList = e.ctx.NotesPage.onTabActivated();
  await settle();
  const pDet = e.ctx.NotesPage.selectNote(idA);

  assert.equal(e.ctx.NotesPage.beforeLeave(), true);

  listDef.resolve({
    ok: true, status: 200,
    json: async () => ({
      items: [{ id: idA, title: 'Geç Liste', tags: [], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }],
      total: 1, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [],
    }),
  });
  detailDef.resolve({
    ok: true, status: 200,
    json: async () => ({ id: idA, title: 'Geç Detay', tags: [], content: 'x', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }),
  });
  await pList;
  await pDet;

  assert.equal(e.ctx.NotesState.state.items.length, 0);
  assert.equal(e.node('notes-read-title').textContent, '');
});

test('new note is draft-only with zero requests and empty cancel needs no confirm', async () => {
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
  });
  await e.ctx.NotesPage.onTabActivated();
  const initialCalls = e.fetchCalls.length;

  e.ctx.NotesPage.startCreate();
  assert.equal(e.fetchCalls.length, initialCalls);
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), false);
  assert.equal(e.node('notes-title-input').value, '');
  assert.equal(e.node('notes-content-input').value, '');

  e.ctx.NotesPage.cancelEdit();
  assert.equal(e.confirmCalls.length, 0);
  assert.equal(e.fetchCalls.length, initialCalls);
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), true);
});

test('tag editing supports comma input, chip display/removal, and un-committed tags on save', async () => {
  let postedBody = null;
  const createdId = '33333333-3333-3333-3333-333333333333';
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: async (url, init) => {
      if (init.method === 'POST' && url === '/api/v1/notes') {
        postedBody = JSON.parse(init.body);
        return {
          ok: true, status: 201,
          json: async () => ({
            id: createdId, ...postedBody,
            created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rev-new',
          }),
        };
      }
      return {
        ok: true, status: 200,
        json: async () => ({ items: [], total: 0, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [] }),
      };
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  e.ctx.NotesPage.startCreate();

  e.node('notes-title-input').value = 'Etiket Testi';
  e.node('notes-title-input').dispatchEvent({ type: 'input' });
  e.node('notes-tags-input').value = 'SMC, XAUUSD, smc';
  e.node('notes-tag-add-btn').click();

  assert.equal(e.node('notes-edit-tags-chips').children.length, 2); // SMC, XAUUSD (deduped)
  assert.equal(e.node('notes-tags-input').value, '');

  // İlk çipi kaldır (SMC)
  const removeBtn = e.node('notes-edit-tags-chips').children[0].children[1];
  removeBtn.click();
  assert.equal(e.node('notes-edit-tags-chips').children.length, 1);

  // Kaydetmeden önce inputta kalan virgüllü metin de kaydedilmeli
  e.node('notes-tags-input').value = 'London, NY';
  e.node('notes-tags-input').dispatchEvent({ type: 'input' });
  e.node('notes-content-input').value = '# İçerik';
  e.node('notes-content-input').dispatchEvent({ type: 'input' });

  await e.ctx.NotesPage.saveNote();
  assert.deepEqual(postedBody.tags, ['XAUUSD', 'London', 'NY']);
  assert.equal(e.node('notes-read-title').textContent, 'Etiket Testi');
});

test('PUT edit sends revision and confirmed DELETE sends JSON revision', async () => {
  const id = '44444444-4444-4444-4444-444444444444';
  const requests = [];
  let deleted = false;
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: async (url, init) => {
      requests.push({ url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : null });
      if (init.method === 'PUT') {
        return {
          ok: true, status: 200,
          json: async () => ({ id, title: 'Yeni Başlık', tags: ['SMC'], content: 'Yeni gövde', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:05:00Z', revision: 'rev-2' }),
        };
      }
      if (init.method === 'DELETE') {
        deleted = true;
        return { ok: true, status: 204, json: async () => null };
      }
      if (url.endsWith(`/notes/${id}`)) {
        return {
          ok: true, status: 200,
          json: async () => ({ id, title: 'Eski Başlık', tags: ['SMC'], content: 'Eski gövde', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rev-1' }),
        };
      }
      return {
        ok: true, status: 200,
        json: async () => ({
          items: deleted ? [] : [{ id, title: 'Eski Başlık', tags: ['SMC'], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rev-1' }],
          total: deleted ? 0 : 1, offset: 0, limit: 50, has_more: false, available_tags: deleted ? [] : ['SMC'], malformed_count: 0, malformed: [],
        }),
      };
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  await settle();

  e.ctx.NotesPage.startEdit();
  e.node('notes-title-input').value = 'Yeni Başlık';
  e.node('notes-title-input').dispatchEvent({ type: 'input' });
  e.node('notes-content-input').value = 'Yeni gövde';
  e.node('notes-content-input').dispatchEvent({ type: 'input' });
  await e.ctx.NotesPage.saveNote();

  const putReq = requests.find((r) => r.method === 'PUT');
  assert.ok(putReq);
  assert.equal(putReq.body.revision, 'rev-1');
  assert.equal(e.ctx.NotesState.state.detail.revision, 'rev-2');

  await e.ctx.NotesPage.deleteCurrent();
  const delReq = requests.find((r) => r.method === 'DELETE');
  assert.ok(delReq);
  assert.deepEqual(delReq.body, { revision: 'rev-2' });
  assert.equal(e.confirmCalls.length, 1);
  assert.equal(e.ctx.NotesState.state.detail, null);
});

test('write in flight locks inputs readOnly, disables repeated save/tab exit, and preserves draft on 409', async () => {
  const id = '55555555-5555-5555-5555-555555555555';
  const putDef = deferred();
  let putCount = 0;
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: (url, init) => {
      if (init.method === 'PUT') {
        putCount += 1;
        return putDef.promise;
      }
      if (url.endsWith(`/notes/${id}`)) {
        return Promise.resolve({
          ok: true, status: 200,
          json: async () => ({ id, title: 'Başlık', tags: [], content: 'Eski', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rev-1' }),
        });
      }
      return Promise.resolve({
        ok: true, status: 200,
        json: async () => ({
          items: [{ id, title: 'Başlık', tags: [], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rev-1' }],
          total: 1, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [],
        }),
      });
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  await settle();
  e.ctx.NotesPage.startEdit();
  e.node('notes-content-input').value = 'Taslak korunmalı';
  e.node('notes-content-input').dispatchEvent({ type: 'input' });

  const saving = e.ctx.NotesPage.saveNote();
  // Yazma sürerken kontroller kilitli ve girdi readOnly olmalı
  assert.equal(e.node('notes-title-input').readOnly, true);
  assert.equal(e.node('notes-tags-input').readOnly, true);
  assert.equal(e.node('notes-content-input').readOnly, true);
  assert.equal(e.node('notes-save-btn').disabled, true);
  assert.equal(e.node('notes-cancel-btn').disabled, true);
  assert.equal(e.ctx.NotesPage.beforeLeave(), false);

  // Tekrar kaydetme engellenmeli
  await e.ctx.NotesPage.saveNote();
  assert.equal(putCount, 1);

  putDef.resolve({
    ok: false, status: 409,
    json: async () => ({ detail: 'Not başka bir işlem tarafından güncellendi.', code: 'NOTE_CONFLICT' }),
  });
  await saving;

  // 409 sonrası edit modu & taslak korunmalı, readOnly kalkmalı
  assert.equal(e.node('notes-title-input').readOnly, false);
  assert.equal(e.node('notes-content-input').readOnly, false);
  assert.equal(e.node('notes-content-input').value, 'Taslak korunmalı');
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), false);
  assert.equal(e.node('notes-banner').classList.contains('hidden'), false);
  assert.match(e.node('notes-banner').textContent, /409|çakışma|güncellendi/i);
});

test('unknown POST outcome disables blind retry, refreshes list, and retains draft with reconciliation warning', async () => {
  let postCount = 0;
  let listCount = 0;
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: async (url, init) => {
      if (init.method === 'POST' && url === '/api/v1/notes') {
        postCount += 1;
        throw new TypeError('network timeout');
      }
      listCount += 1;
      return {
        ok: true, status: 200,
        json: async () => ({
          items: listCount > 1 ? [{ id: '66666666-6666-6666-6666-666666666666', title: 'Yeni Notum', tags: [], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }] : [],
          total: listCount > 1 ? 1 : 0, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [],
        }),
      };
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  e.ctx.NotesPage.startCreate();
  e.node('notes-title-input').value = 'Yeni Notum';
  e.node('notes-title-input').dispatchEvent({ type: 'input' });
  e.node('notes-content-input').value = 'Önemli taslak metni';
  e.node('notes-content-input').dispatchEvent({ type: 'input' });

  await e.ctx.NotesPage.saveNote();
  await settle();

  assert.equal(postCount, 1);
  assert.ok(listCount >= 2, 'Belirsiz POST sonrası liste mutabakat için yenilenmelidir.');
  // Taslak ve editör korunmalı, kör POST tekrarı kapatılmalı
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), false);
  assert.equal(e.node('notes-title-input').value, 'Yeni Notum');
  assert.equal(e.node('notes-content-input').value, 'Önemli taslak metni');
  assert.equal(e.node('notes-save-btn').disabled, true);
  assert.equal(e.node('notes-banner').classList.contains('hidden'), false);
  assert.match(e.node('notes-banner').textContent, /belirsiz|doğrulanamadı|yenilendi/i);

  // saveNote() tekrar çağrılsa bile kör POST atmamalı
  await e.ctx.NotesPage.saveNote();
  assert.equal(postCount, 1);
});

test('Ctrl+S saves only when notes tab is active and editing', async () => {
  let postCount = 0;
  const e = makeNotesEnv({
    activeTab: 'cockpit',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: async (url, init) => {
      if (init.method === 'POST') {
        postCount += 1;
        return {
          ok: true, status: 201,
          json: async () => ({ id: '77777777-7777-7777-7777-777777777777', title: 'Kısayol', tags: [], content: 'x', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }),
        };
      }
      return { ok: true, status: 200, json: async () => ({ items: [], total: 0, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [] }) };
    },
  });

  // Kokpitte Ctrl+S engellenmez / kaydetmez
  let prevented = false;
  e.ctx.document.dispatchEvent({ type: 'keydown', ctrlKey: true, key: 's', preventDefault() { prevented = true; } });
  assert.equal(prevented, false);
  assert.equal(postCount, 0);

  // Notlar sekmesinde ve create modunda Ctrl+S engeller ve kaydeder
  e.ctx.activeTab = 'notes';
  await e.ctx.NotesPage.onTabActivated();
  e.ctx.NotesPage.startCreate();
  e.node('notes-title-input').value = 'Kısayol';
  e.node('notes-title-input').dispatchEvent({ type: 'input' });
  e.ctx.document.dispatchEvent({ type: 'keydown', ctrlKey: true, key: 's', preventDefault() { prevented = true; } });
  await settle();

  assert.equal(prevented, true);
  assert.equal(postCount, 1);
});

test('dirty draft blocks note switch, search, tag filter, and refresh when confirm is cancelled', async () => {
  const idA = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
  const idB = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
  const e = makeNotesEnv({
    activeTab: 'notes',
    confirmResult: false,
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: async (url) => {
      if (url.includes(idA)) {
        return {
          ok: true, status: 200,
          json: async () => ({ id: idA, title: 'Not A', tags: ['SMC'], content: 'İçerik A', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rA' }),
        };
      }
      return {
        ok: true, status: 200,
        json: async () => ({
          items: [
            { id: idA, title: 'Not A', tags: ['SMC'], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'rA' },
            { id: idB, title: 'Not B', tags: ['XAUUSD'], created_at: '2026-12-07T09:00:00Z', updated_at: '2026-12-07T09:00:00Z', revision: 'rB' },
          ],
          total: 2, offset: 0, limit: 50, has_more: false, available_tags: ['SMC', 'XAUUSD'], malformed_count: 0, malformed: [],
        }),
      };
    },
  });

  await e.ctx.NotesPage.onTabActivated();
  await settle();
  e.ctx.NotesPage.startEdit();
  e.node('notes-content-input').value = 'Kaydedilmemiş metin';
  e.node('notes-content-input').dispatchEvent({ type: 'input' });
  const callsBefore = e.fetchCalls.length;

  assert.equal(await e.ctx.NotesPage.selectNote(idB), false);
  assert.equal(await e.ctx.NotesPage.setSearch('B'), false);
  assert.equal(await e.ctx.NotesPage.setTagFilter('XAUUSD'), false);
  assert.equal(await e.ctx.NotesPage.refresh(), false);

  assert.equal(e.confirmCalls.length, 4);
  assert.equal(e.fetchCalls.length, callsBefore);
  assert.equal(e.ctx.NotesState.state.selectedId, idA);
  assert.equal(e.ctx.NotesState.state.mode, 'edit');
  assert.equal(e.node('notes-content-input').value, 'Kaydedilmemiş metin');
  assert.equal(e.node('notes-search-input').value, '');
  assert.equal(e.node('notes-tag-filter').value, '');
});

test('real switchTab and goToCockpitSymbol prevent side effects and double confirm on cancel', async () => {
  const html = fs.readFileSync('ui/index.html', 'utf8');
  const swStart = html.indexOf('    function switchTab(tab) {');
  const swEnd = html.indexOf('    function isTwoDecSymbol(', swStart);
  const goStart = html.indexOf('    function goToCockpitSymbol(symbol) {');
  const goEnd = html.indexOf('    async function focusTradeChart(', goStart);
  assert.ok(swStart >= 0 && swEnd > swStart);
  assert.ok(goStart >= 0 && goEnd > goStart);

  let confirmAnswer = false;
  const selectCalls = [];
  const pageOpenCalls = [];
  const e = makeNotesEnv({
    activeTab: 'notes',
    fetch: async (url, init) => {
      if (url === '/api/v1/me') {
        return { ok: true, status: 200, json: async () => ({ username: 'admin', role: 'admin', pages: ['cockpit', 'notes'], auth_enabled: true }) };
      }
      if (url.includes('/api/v1/me/page-open')) {
        pageOpenCalls.push(JSON.parse(init.body));
      }
      return { ok: true, status: 200, json: async () => ({ items: [], total: 0, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [] }) };
    },
  });
  e.ctx.confirm = (msg) => { e.confirmCalls.push(String(msg)); return confirmAnswer; };
  e.ctx.chart = null;
  e.ctx.selectSymbol = (sym) => selectCalls.push(sym);
  e.ctx.loadOperationsData = () => {};
  e.ctx.loadStrategyPipeline = () => {};
  e.ctx.loadKnowledgeBase = () => {};

  vm.runInContext(html.slice(swStart, swEnd), e.ctx);
  vm.runInContext(html.slice(goStart, goEnd), e.ctx);
  e.load('ui/auth/session.js');
  await e.ctx.SinyalciSession.ready;

  await e.ctx.NotesPage.onTabActivated();
  e.ctx.NotesPage.startCreate();
  e.node('notes-title-input').value = 'Taslak Başlık';
  e.node('notes-title-input').dispatchEvent({ type: 'input' });

  // 1. İptal edilen watchlist tıklaması: tek confirm, sıfır selectSymbol, sekme notes kalır
  confirmAnswer = false;
  e.ctx.goToCockpitSymbol('XAUUSD');
  assert.equal(e.confirmCalls.length, 1);
  assert.equal(selectCalls.length, 0);
  assert.equal(e.ctx.activeTab, 'notes');
  assert.equal(pageOpenCalls.length, 0);
  assert.equal(e.node('notes-title-input').value, 'Taslak Başlık');

  // 2. İptal edilen doğrudan switchTab: false döner, sekme değişmez
  assert.equal(e.ctx.switchTab('cockpit'), false);
  assert.equal(e.confirmCalls.length, 2);
  assert.equal(e.ctx.activeTab, 'notes');

  // 3. Onaylanan watchlist tıklaması: tek confirm, kokpite geçer ve selectSymbol çalışır
  confirmAnswer = true;
  e.ctx.goToCockpitSymbol('XAUUSD');
  assert.equal(e.confirmCalls.length, 3);
  assert.equal(e.ctx.activeTab, 'cockpit');
  assert.deepEqual(selectCalls, ['XAUUSD']);
});

test('beforeunload warns only when dirty or writing', async () => {
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
  });
  await e.ctx.NotesPage.onTabActivated();

  const evClean = { type: 'beforeunload', defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, returnValue: undefined };
  e.ctx.dispatchWindowEvent(evClean);
  assert.equal(evClean.defaultPrevented, false);

  e.ctx.NotesPage.startCreate();
  e.node('notes-content-input').value = 'Değişiklik';
  e.node('notes-content-input').dispatchEvent({ type: 'input' });

  const evDirty = { type: 'beforeunload', defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, returnValue: undefined };
  e.ctx.dispatchWindowEvent(evDirty);
  assert.equal(evDirty.defaultPrevented, true);
  assert.equal(evDirty.returnValue, '');
});

test('mobile detail view toggles class and mobile back button guards dirty draft', async () => {
  let confirmAnswer = false;
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
  });
  e.ctx.confirm = (msg) => { e.confirmCalls.push(String(msg)); return confirmAnswer; };

  await e.ctx.NotesPage.onTabActivated();
  assert.equal(e.node('tab-notes').classList.contains('notes-mobile-detail'), false);

  e.ctx.NotesPage.startCreate();
  assert.equal(e.node('tab-notes').classList.contains('notes-mobile-detail'), true);
  e.node('notes-title-input').value = 'Mobil Taslak';
  e.node('notes-title-input').dispatchEvent({ type: 'input' });

  e.node('notes-mobile-back-btn').click();
  assert.equal(e.confirmCalls.length, 1);
  assert.equal(e.node('tab-notes').classList.contains('notes-mobile-detail'), true);
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), false);

  confirmAnswer = true;
  e.node('notes-mobile-back-btn').click();
  assert.equal(e.node('tab-notes').classList.contains('notes-mobile-detail'), false);
  assert.equal(e.node('notes-edit-view').classList.contains('hidden'), true);
});

test('late GET list or detail cannot overwrite active create/edit draft', async () => {
  const listDef = deferred();
  const detailDef = deferred();
  const idA = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
  const e = makeNotesEnv({
    activeTab: 'notes',
    session: { ready: Promise.resolve({ role: 'admin', auth_enabled: true }), me: { role: 'admin', auth_enabled: true }, canSeeTab: () => true },
    fetch: (url) => (url.includes(idA) ? detailDef.promise : listDef.promise),
  });

  const pList = e.ctx.NotesPage.onTabActivated();
  await settle();
  const pDet = e.ctx.NotesPage.selectNote(idA);

  e.ctx.NotesPage.startCreate();
  e.node('notes-title-input').value = 'Benim Yeni Taslağım';
  e.node('notes-title-input').dispatchEvent({ type: 'input' });

  listDef.resolve({
    ok: true, status: 200,
    json: async () => ({
      items: [{ id: idA, title: 'Eski Liste', tags: [], created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }],
      total: 1, offset: 0, limit: 50, has_more: false, available_tags: [], malformed_count: 0, malformed: [],
    }),
  });
  detailDef.resolve({
    ok: true, status: 200,
    json: async () => ({ id: idA, title: 'Eski Detay', tags: [], content: 'Eski içerik', created_at: '2026-12-07T10:00:00Z', updated_at: '2026-12-07T10:00:00Z', revision: 'r1' }),
  });
  await pList;
  await pDet;

  assert.equal(e.ctx.NotesState.state.mode, 'create');
  assert.equal(e.node('notes-title-input').value, 'Benim Yeni Taslağım');
  assert.equal(e.node('notes-read-view').classList.contains('hidden'), true);
});
