// ui/notes/notes_page.js — Notlar sayfası orkestratörü (window.NotesPage)
(function () {
  const S = () => window.NotesState;
  const listGate = window.ViewRuntime.latest();
  const detailGate = window.ViewRuntime.latest();
  let searchTimer = null;

  function el(id) {
    return document.getElementById(id);
  }

  function sessionRef() {
    return window.SinyalciSession || null;
  }

  function canView() {
    const sess = sessionRef();
    if (!sess || !sess.me) return false;
    if (typeof sess.canSeeTab === 'function') return Boolean(sess.canSeeTab('notes'));
    return sess.me.role === 'admin' || (sess.me.pages || []).includes('notes');
  }

  function canEdit() {
    const sess = sessionRef();
    if (!sess || !sess.me) return false;
    return sess.me.role === 'admin' || sess.me.auth_enabled === false;
  }

  function isNotesTabActive() {
    if (typeof window.activeTab !== 'undefined') return window.activeTab === 'notes';
    const tabEl = el('tab-notes');
    return Boolean(tabEl && !tabEl.classList.contains('hidden'));
  }

  function effectiveDraftTags() {
    const st = S().state;
    const ti = el('notes-tags-input');
    const rawInput = ti ? ti.value : st.draft.tagInput;
    return S().normalizeTagList([...(st.draft.tags || []), ...S().parseTagInput(rawInput)]);
  }

  function isDirty() {
    const st = S().state;
    if (st.mode !== 'edit' && st.mode !== 'create') return false;
    const titleEl = el('notes-title-input');
    const contentEl = el('notes-content-input');
    const tagsEl = el('notes-tags-input');
    const curTitle = titleEl ? titleEl.value : st.draft.title;
    const curContent = contentEl ? contentEl.value : st.draft.content;
    const curTagInput = tagsEl ? tagsEl.value : st.draft.tagInput;
    const curTags = S().normalizeTagList([...(st.draft.tags || []), ...S().parseTagInput(curTagInput)]);
    const baseTags = S().normalizeTagList(st.baseline.tags || []);
    if (curTitle !== (st.baseline.title || '')) return true;
    if (curContent !== (st.baseline.content || '')) return true;
    if (curTagInput.trim().length > 0) return true;
    if (curTags.length !== baseTags.length) return true;
    return curTags.some((t, i) => t !== baseTags[i]);
  }

  function confirmDiscardDraft(message) {
    const st = S().state;
    if (st.writing) return false;
    if (!isDirty()) return true;
    return confirm(message || 'Kaydedilmemiş not değişiklikleri var. Devam edilsin mi?');
  }

  function cancelPendingSearch() {
    if (searchTimer) clearTimeout(searchTimer);
    searchTimer = null;
    const search = el('notes-search-input');
    if (search) search.value = S().state.q;
  }

  function invalidateReads() {
    cancelPendingSearch();
    listGate.invalidate();
    detailGate.invalidate();
    S().state.loadingList = false;
    S().state.loadingDetail = false;
  }

  function discardDraftState() {
    const st = S().state;
    st.uncertainCreate = false;
    st.draft = { title: '', tags: [], content: '', tagInput: '' };
    st.baseline = { title: '', tags: [], content: '' };
    if (st.detail && st.selectedId) {
      st.mode = 'read';
    } else {
      st.mode = 'empty';
    }
  }

  function setBanner(tone, msg) {
    S().state.banner = msg ? { tone, msg } : null;
    renderBanner();
  }

  function renderBanner() {
    const b = el('notes-banner');
    if (!b) return;
    const banner = S().state.banner;
    if (!banner || !banner.msg) {
      b.classList.add('hidden');
      b.textContent = '';
      return;
    }
    const cls = banner.tone === 'error'
      ? 'rounded border border-red-800 bg-red-950/60 text-red-200 px-3 py-2 text-xs'
      : banner.tone === 'warn'
        ? 'rounded border border-amber-700 bg-amber-950/60 text-amber-200 px-3 py-2 text-xs'
        : 'rounded border border-blue-800 bg-blue-950/50 text-blue-200 px-3 py-2 text-xs';
    b.className = cls;
    b.classList.remove('hidden');
    b.textContent = banner.msg;
  }

  function updateMobileView() {
    const tab = el('tab-notes');
    if (!tab) return;
    tab.classList.toggle('notes-mobile-detail', Boolean(S().state.mobileDetail));
  }

  function updateWriteLockUi() {
    const st = S().state;
    const editable = canEdit();
    const locked = st.writing;

    const titleEl = el('notes-title-input');
    const tagsEl = el('notes-tags-input');
    const contentEl = el('notes-content-input');
    if (titleEl) titleEl.readOnly = locked;
    if (tagsEl) tagsEl.readOnly = locked;
    if (contentEl) contentEl.readOnly = locked;

    const newBtn = el('notes-new-btn');
    const editBtn = el('notes-edit-btn');
    const delBtn = el('notes-delete-btn');
    const saveBtn = el('notes-save-btn');
    const cancelBtn = el('notes-cancel-btn');
    const tagAddBtn = el('notes-tag-add-btn');
    const refreshBtn = el('notes-refresh-btn');
    const moreBtn = el('notes-load-more-btn');

    if (newBtn) {
      newBtn.classList.toggle('hidden', !editable);
      newBtn.disabled = locked;
    }
    if (editBtn) {
      editBtn.classList.toggle('hidden', !editable || st.mode !== 'read');
      editBtn.disabled = locked;
    }
    if (delBtn) {
      delBtn.classList.toggle('hidden', !editable || st.mode !== 'read');
      delBtn.disabled = locked;
    }
    if (saveBtn) {
      saveBtn.classList.toggle('hidden', !editable);
      saveBtn.disabled = locked || st.uncertainCreate;
      saveBtn.textContent = locked ? 'Kaydediliyor...' : 'Kaydet';
    }
    if (cancelBtn) {
      cancelBtn.classList.toggle('hidden', !editable);
      cancelBtn.disabled = locked;
    }
    if (tagAddBtn) {
      tagAddBtn.classList.toggle('hidden', !editable);
      tagAddBtn.disabled = locked;
    }
    if (refreshBtn) refreshBtn.disabled = locked;
    if (moreBtn) moreBtn.disabled = st.loadingList || locked;

    const chipsEl = el('notes-edit-tags-chips');
    if (chipsEl && chipsEl.children) {
      for (const chip of chipsEl.children) {
        if (chip.children && chip.children[1]) {
          chip.children[1].disabled = locked;
        }
      }
    }
  }

  function updateCounters() {
    const st = S().state;
    const counterEl = el('notes-edit-counters');
    if (!counterEl) return;
    const titleLen = (st.draft.title || '').trim().length;
    const tagCount = effectiveDraftTags().length;
    const bytes = S().utf8Bytes(st.draft.content || '');
    const kib = (bytes / 1024).toFixed(1);
    counterEl.textContent = `Başlık ${titleLen}/${S().MAX_TITLE_LEN} · Etiket ${tagCount}/${S().MAX_TAGS} · ${kib} / 200 KiB`;
  }

  function renderEditTags() {
    const chipsEl = el('notes-edit-tags-chips');
    if (!chipsEl) return;
    const st = S().state;
    const nodes = (st.draft.tags || []).map((tag, idx) => {
      const chip = document.createElement('span');
      chip.className = 'inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded bg-dark-950 border border-gray-700 text-blue-300';

      const txt = document.createElement('span');
      txt.textContent = tag;
      chip.appendChild(txt);

      const rm = document.createElement('button');
      rm.type = 'button';
      rm.setAttribute('aria-label', 'Etiketi kaldır');
      rm.className = 'text-gray-400 hover:text-red-400 font-bold px-0.5';
      rm.textContent = '×';
      rm.disabled = st.writing;
      rm.addEventListener('click', () => {
        if (S().state.writing) return;
        S().state.draft.tags.splice(idx, 1);
        renderEditTags();
        updateCounters();
      });
      chip.appendChild(rm);
      return chip;
    });
    chipsEl.replaceChildren(...nodes);
  }

  function renderList() {
    const st = S().state;
    const totalEl = el('notes-total-badge');
    if (totalEl) totalEl.textContent = `${st.total} not`;

    const malEl = el('notes-malformed-badge');
    if (malEl) {
      if (st.malformedCount > 0) {
        malEl.textContent = `${st.malformedCount} bozuk dosya`;
        malEl.classList.remove('hidden');
      } else {
        malEl.textContent = '';
        malEl.classList.add('hidden');
      }
    }

    const listEl = el('notes-list-items');
    if (listEl) {
      if (!st.items.length) {
        const empty = document.createElement('div');
        empty.className = 'text-xs text-gray-500 py-4 text-center';
        empty.textContent = st.loadingList ? 'Notlar yükleniyor...' : 'Not bulunamadı.';
        listEl.replaceChildren(empty);
      } else {
        const nodes = st.items.map((item) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.dataset.noteId = item.id;
          const active = item.id === st.selectedId;
          btn.className = active
            ? 'w-full text-left rounded-md p-2.5 border border-l-4 border-l-blue-500 bg-dark-800/90 border-gray-700 transition space-y-1'
            : 'w-full text-left rounded-md p-2.5 border border-l-4 border-l-transparent bg-dark-950/75 hover:bg-dark-800/50 border-gray-800/80 transition space-y-1';

          const titleEl = document.createElement('div');
          titleEl.className = 'text-xs font-bold text-gray-100 truncate';
          titleEl.textContent = item.title;
          btn.appendChild(titleEl);

          if (item.tags && item.tags.length) {
            const tagsRow = document.createElement('div');
            tagsRow.className = 'flex flex-wrap gap-1';
            item.tags.slice(0, 3).forEach((t) => {
              const chip = document.createElement('span');
              chip.className = 'text-[9px] px-1.5 py-0.2 rounded bg-dark-900 border border-gray-800 text-blue-300';
              chip.textContent = t;
              tagsRow.appendChild(chip);
            });
            btn.appendChild(tagsRow);
          }

          const metaEl = document.createElement('div');
          metaEl.className = 'text-[10px] text-gray-400 font-num';
          metaEl.textContent = S().fmtTsi(item.updated_at);
          btn.appendChild(metaEl);

          btn.addEventListener('click', () => selectNote(item.id));
          return btn;
        });
        listEl.replaceChildren(...nodes);
      }
    }

    const statusEl = el('notes-list-status');
    if (statusEl) {
      statusEl.textContent = st.total > 0 ? `Gösterilen: ${st.items.length} / ${st.total}` : '';
    }

    const pagEl = el('notes-pagination');
    const moreBtn = el('notes-load-more-btn');
    if (pagEl) pagEl.classList.toggle('hidden', !st.hasMore);
    if (moreBtn) {
      moreBtn.disabled = st.loadingList || st.writing;
      moreBtn.textContent = st.loadingList ? 'Yükleniyor...' : `Daha fazla yükle (${st.items.length}/${st.total})`;
    }

    const tagFilter = el('notes-tag-filter');
    if (tagFilter) {
      const options = [];
      const allOpt = document.createElement('option');
      allOpt.value = '';
      allOpt.textContent = 'Tüm etiketler';
      options.push(allOpt);
      (st.availableTags || []).forEach((tagName) => {
        const opt = document.createElement('option');
        opt.value = tagName;
        opt.textContent = tagName;
        options.push(opt);
      });
      if (st.tag && !(st.availableTags || []).includes(st.tag)) {
        const extra = document.createElement('option');
        extra.value = st.tag;
        extra.textContent = st.tag;
        options.push(extra);
      }
      tagFilter.replaceChildren(...options);
      tagFilter.value = st.tag || '';
    }
  }

  function renderDetail() {
    const st = S().state;
    const emptyEl = el('notes-empty-state');
    const readEl = el('notes-read-view');
    const editEl = el('notes-edit-view');

    if (st.mode === 'read' && st.detail) {
      if (emptyEl) emptyEl.classList.add('hidden');
      if (editEl) editEl.classList.add('hidden');
      if (readEl) readEl.classList.remove('hidden');

      const titleEl = el('notes-read-title');
      if (titleEl) titleEl.textContent = st.detail.title || '';
      const metaEl = el('notes-read-meta');
      if (metaEl) {
        const revShort = st.detail.revision ? String(st.detail.revision).slice(0, 8) : '--';
        metaEl.textContent = `Güncellendi: ${S().fmtTsi(st.detail.updated_at)} · Oluşturuldu: ${S().fmtTsi(st.detail.created_at)} · Rev: ${revShort}`;
      }
      const tagsEl = el('notes-read-tags');
      if (tagsEl) {
        const tagChips = (st.detail.tags || []).map((t) => {
          const sp = document.createElement('span');
          sp.className = 'text-[11px] px-2 py-0.5 rounded bg-dark-950 border border-gray-700 text-blue-300';
          sp.textContent = t;
          return sp;
        });
        tagsEl.replaceChildren(...tagChips);
      }
      const contentEl = el('notes-read-content');
      if (contentEl) contentEl.textContent = st.detail.content || '';
    } else if (st.mode === 'edit' || st.mode === 'create') {
      if (emptyEl) emptyEl.classList.add('hidden');
      if (readEl) readEl.classList.add('hidden');
      if (editEl) editEl.classList.remove('hidden');

      const lbl = el('notes-edit-mode-label');
      if (lbl) lbl.textContent = st.mode === 'create' ? 'Yeni Not' : 'Notu Düzenle';
      const titleIn = el('notes-title-input');
      if (titleIn) titleIn.value = st.draft.title || '';
      const tagsIn = el('notes-tags-input');
      if (tagsIn) tagsIn.value = st.draft.tagInput || '';
      const contentIn = el('notes-content-input');
      if (contentIn) contentIn.value = st.draft.content || '';
      renderEditTags();
      updateCounters();
    } else {
      if (readEl) readEl.classList.add('hidden');
      if (editEl) editEl.classList.add('hidden');
      if (emptyEl) emptyEl.classList.remove('hidden');
    }

    updateMobileView();
    updateWriteLockUi();
    renderBanner();
  }

  async function selectNote(id) {
    const st = S().state;
    if (st.writing) return false;
    if (st.mode === 'edit' || st.mode === 'create') {
      if (!confirmDiscardDraft('Kaydedilmemiş not değişiklikleri var. Başka nota geçilsin mi?')) return false;
    }
    st.uncertainCreate = false;
    st.draft = { title: '', tags: [], content: '', tagInput: '' };
    st.baseline = { title: '', tags: [], content: '' };
    setBanner(null, '');

    cancelPendingSearch();
    const ticket = detailGate.begin(id);
    st.selectedId = id;
    if (window.AppRouter) window.AppRouter.update({ noteId: id });
    st.detail = null;
    st.mode = 'read';
    st.mobileDetail = true;
    st.loadingDetail = true;
    renderDetail();
    updateMobileView();
    renderList();
    try {
      const detail = await S().apiRequest(`/api/v1/notes/${encodeURIComponent(id)}`, { signal: ticket.signal });
      if (!detailGate.current(ticket) || st.selectedId !== id || st.mode !== 'read') return false;
      st.detail = detail;
      st.loadingDetail = false;
      renderDetail();
      return true;
    } catch (err) {
      if (!detailGate.current(ticket) || err.name === 'AbortError') return false;
      st.loadingDetail = false;
      renderDetail();
      setBanner('error', err.message || 'Not yüklenemedi.');
      return false;
    }
  }

  async function loadList(opts = {}) {
    const st = S().state;
    const append = Boolean(opts.append);
    const offset = append ? st.items.length : 0;
    const qs = new URLSearchParams({ offset: String(offset), limit: String(st.limit) });
    if (st.q) qs.set('q', st.q);
    if (st.tag) qs.set('tag', st.tag);
    const ticket = listGate.begin(`${append ? 'more:' : 'list:'}${qs.toString()}`);
    st.loadingList = true;
    renderList();
    try {
      const data = await S().apiRequest(`/api/v1/notes?${qs.toString()}`, { signal: ticket.signal });
      if (!listGate.current(ticket)) return;
      const incoming = data.items || [];
      if (append) {
        const seen = new Set(st.items.map((x) => x.id));
        incoming.forEach((x) => {
          if (!seen.has(x.id)) {
            seen.add(x.id);
            st.items.push(x);
          }
        });
      } else {
        st.items = incoming;
      }
      st.total = Number(data.total || 0);
      st.hasMore = Boolean(data.has_more);
      st.availableTags = data.available_tags || [];
      st.malformedCount = Number(data.malformed_count || 0);
      st.malformed = data.malformed || [];
      st.loadingList = false;
      renderList();
      if (!opts.preserveDraft && !st.selectedId && st.items.length > 0 && st.mode === 'empty') {
        await selectNote(st.items[0].id);
      } else if (!opts.preserveDraft) {
        renderDetail();
      }
    } catch (err) {
      if (!listGate.current(ticket) || err.name === 'AbortError') return;
      st.loadingList = false;
      renderList();
      setBanner('error', err.message || 'Not listesi yüklenemedi.');
    }
  }

  async function loadMore() {
    const st = S().state;
    if (!st.hasMore || st.loadingList || st.writing) return;
    await loadList({ append: true, preserveDraft: st.mode === 'edit' || st.mode === 'create' });
  }

  async function setSearch(q) {
    const st = S().state;
    const nextQ = String(q || '').trim();
    const searchEl = el('notes-search-input');
    if (st.writing) {
      if (searchEl) searchEl.value = st.q;
      return false;
    }
    if ((st.mode === 'edit' || st.mode === 'create') && nextQ !== st.q) {
      if (!confirmDiscardDraft('Kaydedilmemiş not değişiklikleri var. Arama yapılsın mı?')) {
        if (searchEl) searchEl.value = st.q;
        return false;
      }
      discardDraftState();
    }
    st.q = nextQ;
    if (searchEl && searchEl.value !== st.q) searchEl.value = st.q;
    await loadList();
    return true;
  }

  async function setTagFilter(tag) {
    const st = S().state;
    const nextTag = String(tag || '').trim();
    const tagEl = el('notes-tag-filter');
    if (st.writing) {
      if (tagEl) tagEl.value = st.tag;
      return false;
    }
    if ((st.mode === 'edit' || st.mode === 'create') && nextTag !== st.tag) {
      if (!confirmDiscardDraft('Kaydedilmemiş not değişiklikleri var. Etiket filtresi değiştirilsin mi?')) {
        if (tagEl) tagEl.value = st.tag;
        return false;
      }
      discardDraftState();
    }
    cancelPendingSearch();
    st.tag = nextTag;
    if (tagEl && tagEl.value !== st.tag) tagEl.value = st.tag;
    await loadList();
    return true;
  }

  async function refresh() {
    const st = S().state;
    if (st.writing) return false;
    if (st.mode === 'edit' || st.mode === 'create') {
      if (!confirmDiscardDraft('Kaydedilmemiş not değişiklikleri var. Liste yenilensin mi?')) return false;
      discardDraftState();
    }
    cancelPendingSearch();
    setBanner(null, '');
    const selected = st.selectedId;
    await loadList();
    if (selected && st.selectedId === selected && st.mode === 'read') await selectNote(selected);
    return true;
  }

  function startCreate() {
    if (!canEdit()) return;
    const st = S().state;
    if (st.writing) return;
    if (st.mode === 'edit' || st.mode === 'create') {
      if (!confirmDiscardDraft('Kaydedilmemiş not değişiklikleri var. Yeni not açılsın mı?')) return;
    }
    invalidateReads();
    st.uncertainCreate = false;
    st.mode = 'create';
    st.selectedId = null;
    if (window.AppRouter) window.AppRouter.update({ noteId: null });
    st.detail = null;
    st.mobileDetail = true;
    st.draft = { title: '', tags: [], content: '', tagInput: '' };
    st.baseline = { title: '', tags: [], content: '' };
    setBanner(null, '');
    renderList();
    renderDetail();
  }

  function startEdit() {
    const st = S().state;
    if (!canEdit() || !st.detail || st.writing) return;
    invalidateReads();
    st.uncertainCreate = false;
    st.mode = 'edit';
    st.mobileDetail = true;
    const tagsCopy = [...(st.detail.tags || [])];
    st.draft = {
      title: st.detail.title || '',
      tags: tagsCopy,
      content: st.detail.content || '',
      tagInput: '',
    };
    st.baseline = {
      title: st.detail.title || '',
      tags: [...tagsCopy],
      content: st.detail.content || '',
    };
    setBanner(null, '');
    renderDetail();
  }

  function cancelEdit() {
    const st = S().state;
    if (st.writing) return false;
    if (!confirmDiscardDraft('Kaydedilmemiş değişiklikler silinsin mi?')) return false;
    cancelPendingSearch();
    discardDraftState();
    if (!st.detail) st.mobileDetail = false;
    setBanner(null, '');
    renderDetail();
    return true;
  }

  function addTagFromInput() {
    const st = S().state;
    if (st.writing || (st.mode !== 'edit' && st.mode !== 'create')) return;
    const ti = el('notes-tags-input');
    const raw = ti ? ti.value : st.draft.tagInput;
    const parsed = S().parseTagInput(raw);
    if (parsed.length) {
      st.draft.tags = S().normalizeTagList([...(st.draft.tags || []), ...parsed]);
    }
    st.draft.tagInput = '';
    if (ti) ti.value = '';
    renderEditTags();
    updateCounters();
  }

  function syncDraftInputs() {
    const st = S().state;
    const titleEl = el('notes-title-input');
    const tagsEl = el('notes-tags-input');
    const contentEl = el('notes-content-input');
    if (titleEl) st.draft.title = titleEl.value;
    if (tagsEl) st.draft.tagInput = tagsEl.value;
    if (contentEl) st.draft.content = contentEl.value;
    updateCounters();
  }

  function validateDraft(title, tags, content) {
    if (!title || title.includes('\n') || title.includes('\r')) {
      return 'Başlık tek satır olmalı ve boş bırakılamaz.';
    }
    if (title.length > S().MAX_TITLE_LEN) {
      return `Başlık en fazla ${S().MAX_TITLE_LEN} karakter olabilir.`;
    }
    if (tags.length > S().MAX_TAGS) {
      return `En fazla ${S().MAX_TAGS} etiket eklenebilir.`;
    }
    for (const t of tags) {
      if (t.length > S().MAX_TAG_LEN) {
        return `Her etiket en fazla ${S().MAX_TAG_LEN} karakter olabilir.`;
      }
    }
    if (S().utf8Bytes(content) > S().MAX_CONTENT_BYTES) {
      return 'Not içeriği en fazla 200 KiB olabilir.';
    }
    return null;
  }

  async function saveNote() {
    const st = S().state;
    if (!canEdit() || st.writing || st.uncertainCreate) return false;
    if (st.mode !== 'create' && st.mode !== 'edit') return false;

    syncDraftInputs();
    const title = String(st.draft.title || '').trim();
    const tags = effectiveDraftTags();
    const content = String(st.draft.content || '');

    const valErr = validateDraft(title, tags, content);
    if (valErr) {
      setBanner('error', valErr);
      return false;
    }

    const isCreate = st.mode === 'create';
    const targetId = st.selectedId;
    const revision = st.detail && st.detail.revision;

    st.writing = true;
    setBanner(null, '');
    updateWriteLockUi();

    try {
      let saved;
      if (isCreate) {
        saved = await S().apiRequest('/api/v1/notes', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title, tags, content }),
        });
      } else {
        saved = await S().apiRequest(`/api/v1/notes/${encodeURIComponent(targetId)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title, tags, content, revision }),
        });
      }
      st.writing = false;
      st.uncertainCreate = false;
      st.detail = saved;
      st.selectedId = saved.id;
      if (window.AppRouter) window.AppRouter.update({ noteId: saved.id });
      st.mode = 'read';
      st.draft = { title: '', tags: [], content: '', tagInput: '' };
      st.baseline = { title: '', tags: [], content: '' };
      renderDetail();
      await loadList({ preserveDraft: true });
      renderList();
      return true;
    } catch (err) {
      st.writing = false;
      const isUnknownPost = isCreate && Boolean(
        err.isNetworkError || err.status === 502 || err.status === 504 || (err.status >= 500 && !err.isJson)
      );
      if (isUnknownPost) {
        st.uncertainCreate = true;
        updateWriteLockUi();
        setBanner(
          'warn',
          'Bağlantı/sunucu yanıtı belirsiz: Notun oluşup oluşmadığı doğrulanamadı. Çift kayıt önlemek için yeniden gönderim kapatıldı; liste mutabakat için yenilendi. Taslağınız korunuyor.'
        );
        await loadList({ preserveDraft: true });
        return false;
      }

      updateWriteLockUi();
      if (err.status === 409) {
        setBanner('error', `Çakışma (409): ${err.message} Taslağınız korundu.`);
      } else {
        setBanner('error', err.message || 'Not kaydedilemedi.');
      }
      return false;
    }
  }

  async function deleteCurrent() {
    const st = S().state;
    if (!canEdit() || st.writing || st.mode !== 'read' || !st.detail) return false;
    if (!confirm(`"${st.detail.title}" notunu silmek istediğinize emin misiniz?`)) return false;

    const targetId = st.detail.id;
    const revision = st.detail.revision;
    st.writing = true;
    setBanner(null, '');
    updateWriteLockUi();

    try {
      await S().apiRequest(`/api/v1/notes/${encodeURIComponent(targetId)}`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ revision }),
      });
      st.writing = false;
      st.selectedId = null;
      if (window.AppRouter) window.AppRouter.update({ noteId: null });
      st.detail = null;
      st.mode = 'empty';
      st.mobileDetail = false;
      renderDetail();
      await loadList();
      return true;
    } catch (err) {
      st.writing = false;
      updateWriteLockUi();
      if (err.status === 409) {
        setBanner('error', `Çakışma (409): ${err.message}`);
      } else {
        setBanner('error', err.message || 'Not silinemedi.');
      }
      return false;
    }
  }

  function backToList() {
    const st = S().state;
    if (st.writing) return false;
    if (st.mode === 'edit' || st.mode === 'create') {
      if (!confirmDiscardDraft('Kaydedilmemiş not değişiklikleri var. Listeye dönülsün mi?')) return false;
      discardDraftState();
      setBanner(null, '');
    }
    st.mobileDetail = false;
    renderDetail();
    return true;
  }

  async function onTabActivated() {
    updateWriteLockUi();
    const sess = sessionRef();
    if (sess && sess.ready) {
      try { await sess.ready; } catch (_) {}
    }
    updateWriteLockUi();
    if (!isNotesTabActive()) return;
    if (!canView()) {
      setBanner('error', 'Bu sayfayı görüntüleme izniniz yok (403).');
      renderDetail();
      return;
    }
    setBanner(null, '');
    await loadList();
  }

  function beforeLeave() {
    const st = S().state;
    if (st.writing) return false;
    if (st.mode === 'edit' || st.mode === 'create') {
      if (!confirmDiscardDraft('Kaydedilmemiş not değişiklikleri var. Sekmeden çıkmak istediğinize emin misiniz?')) {
        return false;
      }
      discardDraftState();
      setBanner(null, '');
      renderDetail();
    }
    invalidateReads();
    return true;
  }

  function bindDomEvents() {
    const bind = (id, ev, fn) => {
      const node = el(id);
      if (node && !node[`_notesBound_${ev}`]) {
        node[`_notesBound_${ev}`] = true;
        node.addEventListener(ev, fn);
      }
    };

    bind('notes-new-btn', 'click', () => startCreate());
    bind('notes-edit-btn', 'click', () => startEdit());
    bind('notes-delete-btn', 'click', () => deleteCurrent());
    bind('notes-save-btn', 'click', () => saveNote());
    bind('notes-cancel-btn', 'click', () => cancelEdit());
    bind('notes-refresh-btn', 'click', () => refresh());
    bind('notes-load-more-btn', 'click', () => loadMore());
    bind('notes-tag-add-btn', 'click', () => addTagFromInput());
    bind('notes-mobile-back-btn', 'click', () => backToList());

    bind('notes-title-input', 'input', () => syncDraftInputs());
    bind('notes-content-input', 'input', () => syncDraftInputs());
    bind('notes-tags-input', 'input', (e) => {
      syncDraftInputs();
      const val = (e && e.target && typeof e.target.value === 'string') ? e.target.value : (el('notes-tags-input') && el('notes-tags-input').value) || '';
      if (val.includes(',')) {
        const parts = val.split(',');
        const trailing = parts.pop() || '';
        const completed = parts.map((p) => p.trim()).filter(Boolean);
        if (completed.length) {
          S().state.draft.tags = S().normalizeTagList([...(S().state.draft.tags || []), ...completed]);
          const ti = el('notes-tags-input');
          if (ti) ti.value = trailing.trimStart();
          S().state.draft.tagInput = ti ? ti.value : trailing.trimStart();
          renderEditTags();
          updateCounters();
        }
      }
    });
    bind('notes-tags-input', 'keydown', (e) => {
      if (e && e.key === 'Enter') {
        if (typeof e.preventDefault === 'function') e.preventDefault();
        addTagFromInput();
      }
    });

    bind('notes-tag-filter', 'change', (e) => {
      const val = (e && e.target && e.target.value !== undefined) ? e.target.value : (el('notes-tag-filter') && el('notes-tag-filter').value) || '';
      setTagFilter(val);
    });

    bind('notes-search-input', 'input', () => {
      if (searchTimer) clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        searchTimer = null;
        const val = (el('notes-search-input') && el('notes-search-input').value) || '';
        setSearch(val);
      }, 200);
    });
    bind('notes-search-input', 'keydown', (e) => {
      if (e && e.key === 'Enter') {
        if (searchTimer) clearTimeout(searchTimer);
        if (typeof e.preventDefault === 'function') e.preventDefault();
        const val = (el('notes-search-input') && el('notes-search-input').value) || '';
        setSearch(val);
      }
    });

    if (typeof document !== 'undefined' && typeof document.addEventListener === 'function' && !document._notesKeyBound) {
      document._notesKeyBound = true;
      document.addEventListener('keydown', (e) => {
        if (!e || !(e.ctrlKey || e.metaKey) || String(e.key || '').toLowerCase() !== 's') return;
        const st = S().state;
        if (!isNotesTabActive() || !canEdit()) return;
        if (st.mode !== 'edit' && st.mode !== 'create') return;
        if (typeof e.preventDefault === 'function') e.preventDefault();
        saveNote();
      });
    }

    if (typeof window !== 'undefined' && typeof window.addEventListener === 'function' && !window._notesUnloadBound) {
      window._notesUnloadBound = true;
      window.addEventListener('beforeunload', (e) => {
        if (S().state.writing || isDirty()) {
          if (e && typeof e.preventDefault === 'function') e.preventDefault();
          if (e) e.returnValue = '';
        }
      });
    }
  }

  bindDomEvents();

  window.NotesPage = {
    onTabActivated,
    beforeLeave,
    selectNote,
    startCreate,
    startEdit,
    cancelEdit,
    saveNote,
    deleteCurrent,
    addTagFromInput,
    loadMore,
    setSearch,
    setTagFilter,
    refresh,
    backToList,
    isDirty,
    canView,
    canEdit,
  };
})();
