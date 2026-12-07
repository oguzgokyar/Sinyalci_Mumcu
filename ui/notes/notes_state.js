// ui/notes/notes_state.js — Notlar sayfası durum yönetimi ve API istemcisi
(function () {
  const MAX_TITLE_LEN = 160;
  const MAX_TAG_LEN = 40;
  const MAX_TAGS = 20;
  const MAX_CONTENT_BYTES = 200 * 1024;
  const PAGE_LIMIT = 50;

  function createState() {
    return {
      items: [],
      total: 0,
      offset: 0,
      limit: PAGE_LIMIT,
      hasMore: false,
      availableTags: [],
      malformedCount: 0,
      malformed: [],
      q: '',
      tag: '',
      selectedId: null,
      detail: null,
      mode: 'empty', // 'empty' | 'read' | 'edit' | 'create'
      draft: { title: '', tags: [], content: '', tagInput: '' },
      baseline: { title: '', tags: [], content: '' },
      writing: false,
      uncertainCreate: false,
      mobileDetail: false,
      banner: null,
      loadingList: false,
      loadingDetail: false,
    };
  }

  function normalizeTagList(rawTags) {
    const out = [];
    const seen = new Set();
    for (const raw of (rawTags || [])) {
      const cleaned = String(raw || '').trim();
      if (!cleaned) continue;
      const key = cleaned.normalize('NFC').toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(cleaned.normalize('NFC'));
    }
    return out;
  }

  function parseTagInput(text) {
    return String(text || '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
  }

  function utf8Bytes(text) {
    if (typeof TextEncoder !== 'undefined') {
      return new TextEncoder().encode(String(text || '')).length;
    }
    return unescape(encodeURIComponent(String(text || ''))).length;
  }

  function fmtTsi(iso) {
    if (!iso) return '--';
    try {
      return new Date(iso).toLocaleString('tr-TR', {
        timeZone: 'Europe/Istanbul',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch (_) {
      return String(iso);
    }
  }

  async function apiRequest(url, opts = {}) {
    const init = {
      credentials: 'same-origin',
      cache: 'no-store',
      ...opts,
    };
    let res;
    try {
      res = await fetch(url, init);
    } catch (err) {
      const netErr = new Error('Ağ bağlantısı kurulamadı veya yanıt zaman aşımına uğradı.');
      netErr.isNetworkError = true;
      netErr.cause = err;
      throw netErr;
    }

    if (res.status === 204) return null;

    let data = null;
    try {
      data = await res.json();
    } catch (_) {
      data = null;
    }

    if (!res.ok) {
      const detail = (data && (typeof data.detail === 'string' ? data.detail : null)) || `HTTP ${res.status}`;
      const err = new Error(detail);
      err.status = res.status;
      err.code = data && data.code ? data.code : null;
      err.data = data;
      err.isJson = data !== null;
      throw err;
    }
    const method = opts.method || 'GET';
    const detailRequest = method === 'POST' || method === 'PUT' ||
      (method === 'GET' && /\/notes\/[^/?]+/.test(url));
    const badList = method === 'GET' && !detailRequest && data &&
      (!Array.isArray(data.items) || !Number.isInteger(data.total) || data.total < 0 ||
       data.items.some(x => !x || typeof x.id !== 'string' || typeof x.title !== 'string') ||
       (data.available_tags !== undefined && !Array.isArray(data.available_tags)));
    if (!data || badList || (detailRequest &&
        (typeof data.id !== 'string' || typeof data.revision !== 'string'))) {
      const err = new Error('Sunucu yanıtı doğrulanamadı; kayıt sonucu belirsiz.');
      err.isNetworkError = true;
      throw err;
    }
    return data;
  }

  window.NotesState = {
    MAX_TITLE_LEN,
    MAX_TAG_LEN,
    MAX_TAGS,
    MAX_CONTENT_BYTES,
    PAGE_LIMIT,
    state: createState(),
    reset() {
      this.state = createState();
      return this.state;
    },
    normalizeTagList,
    parseTagInput,
    utf8Bytes,
    fmtTsi,
    apiRequest,
  };
})();
