(function () {
  'use strict';

  // ---- store ----
  const store = {
    token: localStorage.getItem('st_token') || '',
    user: JSON.parse(localStorage.getItem('st_user') || 'null'),
  };
  const listState = {
    tab: 'lostfound', category: '', campus: '', time: '', minPrice: '', maxPrice: '',
    page: 1, size: 20, total: 0, items: [], loading: false, done: false,
  };

  // ---- constants ----
  const STATUS = {
    draft: { label: '草稿', cls: 'gray' },
    published: { label: '发布中', cls: 'blue' },
    claim_pending: { label: '待审', cls: 'amber' },
    handover: { label: '待交接', cls: 'amber' },
    reserved: { label: '已预订', cls: 'amber' },
    completed: { label: '已完成', cls: 'green' },
    closed: { label: '已关闭', cls: 'gray' },
    expired: { label: '已过期', cls: 'gray' },
    delisted: { label: '已下架', cls: 'gray' },
    removed: { label: '已下架', cls: 'red' },
  };
  const TYPE_LABEL = { lost: '丢失', found: '拾获', sell: '出售' };
  const CATEGORIES = ['证件', '电子产品', '书籍', '生活用品', '其他'];
  const CAMPUSES = ['东校区', '西校区', '南校区', '北校区'];
  const CATEGORY_ICON = { '证件': '🪪', '电子产品': '📱', '书籍': '📚', '生活用品': '🧺', '其他': '📦' };
  const REASONS = {
    fake: '虚假信息', banned: '违禁物品', fraud: '骚扰诈骗', duplicate: '重复发布', other: '其他',
  };
  const TZ = 'Asia/Shanghai';

  // ---- helpers ----
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fmtTime(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    const p = new Intl.DateTimeFormat('en-CA', {
      timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hour12: false,
    }).formatToParts(d);
    const g = t => (p.find(x => x.type === t) || {}).value || '';
    return g('year') + '-' + g('month') + '-' + g('day') + ' ' + g('hour') + ':' + g('minute');
  }
  function nowLocalInput() {
    const p = new Intl.DateTimeFormat('en-CA', {
      timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hour12: false,
    }).formatToParts(new Date());
    const g = t => (p.find(x => x.type === t) || {}).value || '';
    return g('year') + '-' + g('month') + '-' + g('day') + 'T' + g('hour') + ':' + g('minute');
  }
  function localToUtc(localStr) {
    if (!localStr) return null;
    return new Date(localStr + ':00+08:00').toISOString();
  }
  function statusLabel(status, type) {
    if (type === 'sell' && status === 'published') return { label: '在售', cls: 'blue' };
    return STATUS[status] || { label: status, cls: 'gray' };
  }
  function tag(status, type) {
    const s = statusLabel(status, type);
    return '<span class="tag ' + s.cls + '">' + s.label + '</span>';
  }
  function priceText(p, type) {
    if (type !== 'sell' || p == null) return '';
    if (Number(p) === 0) return '免费';
    return '¥' + Number(p).toFixed(2);
  }
  function isLoggedIn() { return !!store.token && !!store.user; }
  function isReviewer() { return store.user && (store.user.role === 'reviewer' || store.user.role === 'admin'); }
  function isAdmin() { return store.user && store.user.role === 'admin'; }

  // ---- api ----
  async function api(method, path, body, isForm) {
    const headers = {};
    if (store.token) headers['Authorization'] = 'Bearer ' + store.token;
    let payload;
    if (body) {
      if (isForm) { payload = body; }
      else { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
    }
    let res;
    try {
      res = await fetch('/api' + path, { method: method, headers: headers, body: payload });
    } catch (e) {
      throw { code: 'NETWORK', message: '网络错误，请重试' };
    }
    const data = await res.json().catch(() => ({ code: 'INTERNAL_ERROR', message: '响应异常' }));
    if (!res.ok) {
      if (data.code === 'UNAUTHENTICATED') openLogin();
      throw data;
    }
    return data;
  }

  // ---- toast / modal / drawer ----
  function toast(msg, err) {
    const root = document.getElementById('toast-root');
    const el = document.createElement('div');
    el.className = 'toast' + (err ? ' err' : '');
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 2200);
  }
  function openModal(html) {
    const root = document.getElementById('modal-root');
    root.innerHTML = '<div class="modal-mask"><div class="modal">' + html + '</div></div>';
  }
  function closeModal() { document.getElementById('modal-root').innerHTML = ''; }
  function openDrawer(html) {
    const root = document.getElementById('modal-root');
    root.innerHTML = '<div class="drawer-mask"></div><div class="drawer">' + html + '</div>';
  }
  function closeDrawer() { document.getElementById('modal-root').innerHTML = ''; }

  // ---- topbar ----
  function renderTopbar() {
    const nav = document.getElementById('topbar-nav');
    const links = ['<a href="#/" class="nav-home">首页</a>'];
    if (isLoggedIn()) links.push('<a href="#/orders">我的订单</a>');
    if (isReviewer()) { links.push('<a href="#/admin">审核队列</a>'); links.push('<a href="#/metrics">数据看板</a>'); }
    nav.innerHTML = links.join('');
    const auth = document.getElementById('topbar-auth');
    if (isLoggedIn()) {
      auth.innerHTML =
        '<span class="hint">' + esc(store.user.nickname) + '</span>' +
        '<button class="btn sm" data-action="logout">退出</button>';
    } else {
      auth.innerHTML = '<button class="btn sm" data-action="login">登录</button>';
    }
    // 高亮当前路由
    const hash = location.hash || '#/';
    nav.querySelectorAll('a').forEach(a => {
      const href = a.getAttribute('href');
      a.classList.toggle('active', hash === href || (href !== '#/' && hash.startsWith(href)));
    });
  }

  // ---- router ----
  function parseHash() {
    const h = (location.hash || '#/').replace(/^#/, '');
    const parts = h.split('/').filter(Boolean);
    if (parts.length === 0) return { name: 'list' };
    if (parts[0] === 'publish') return { name: 'publish' };
    if (parts[0] === 'orders') return { name: 'orders' };
    if (parts[0] === 'admin') return { name: 'admin' };
    if (parts[0] === 'metrics') return { name: 'metrics' };
    if (parts[0] === 'items') {
      if (parts[2] === 'claims') return { name: 'claims', id: parts[1] };
      if (parts[1]) return { name: 'detail', id: parts[1] };
    }
    return { name: 'list' };
  }

  function setFab(show) {
    document.getElementById('fab').classList.toggle('hidden', !show);
  }

  async function render() {
    renderTopbar();
    const route = parseHash();
    const app = document.getElementById('app');
    closeModal();
    if (route.name === 'list') { setFab(true); await renderList(app); }
    else if (route.name === 'publish') { setFab(false); renderPublish(app); }
    else if (route.name === 'detail') { setFab(false); await renderDetail(app, route.id); }
    else if (route.name === 'claims') { setFab(false); await renderClaims(app, route.id); }
    else if (route.name === 'orders') { setFab(false); await renderOrders(app); }
    else if (route.name === 'admin') { setFab(false); await renderAdmin(app); }
    else if (route.name === 'metrics') { setFab(false); await renderMetrics(app); }
  }

  // ---- list page (PG-01) ----
  async function fetchList() {
    listState.loading = true;
    const q = new URLSearchParams();
    const type = listState.tab === 'sell' ? 'sell' : 'lost,found';
    q.set('type', type);
    if (listState.category) q.set('category', listState.category);
    if (listState.campus) q.set('campus', listState.campus);
    if (listState.time) {
      const n = parseInt(listState.time, 10);
      q.set('from', new Date(Date.now() - n * 86400000).toISOString());
    }
    if (listState.tab === 'sell') {
      if (listState.minPrice !== '') q.set('minPrice', listState.minPrice);
      if (listState.maxPrice !== '') q.set('maxPrice', listState.maxPrice);
    }
    q.set('page', listState.page);
    q.set('size', listState.size);
    const data = await api('GET', '/items?' + q.toString());
    listState.total = data.total;
    if (listState.page === 1) listState.items = data.items;
    else listState.items = listState.items.concat(data.items);
    listState.done = listState.items.length >= listState.total;
    listState.loading = false;
  }

  async function renderList(app) {
    app.innerHTML = '<div class="loading">加载中…</div>';
    try {
      listState.page = 1;
      await fetchList();
    } catch (e) {
      app.innerHTML = '<div class="error"><div class="big">⚠️</div>加载失败，请重试<br><br>' +
        '<button class="btn" data-action="reload">重试</button></div>';
      return;
    }
    app.innerHTML = listHtml();
    bindListFilters();
    observeSentinel();
  }

  function listHtml() {
    const cats = ['<option value="">全部分类</option>'].concat(
      CATEGORIES.map(c => '<option' + (listState.category === c ? ' selected' : '') + '>' + esc(c) + '</option>')
    ).join('');
    const camps = ['<option value="">全部校区</option>'].concat(
      CAMPUSES.map(c => '<option' + (listState.campus === c ? ' selected' : '') + '>' + esc(c) + '</option>')
    ).join('');
    const times = [
      ['', '全部时间'], ['7', '近 7 天'], ['30', '近 30 天'], ['90', '近 90 天'],
    ].map(t => '<option value="' + t[0] + '"' + (listState.time === t[0] ? ' selected' : '') + '>' + t[1] + '</option>').join('');

    let priceFilter = '';
    if (listState.tab === 'sell') {
      priceFilter =
        '<input data-filter="minPrice" type="number" min="0" placeholder="最低价" value="' + esc(listState.minPrice) + '">' +
        '<input data-filter="maxPrice" type="number" min="0" placeholder="最高价" value="' + esc(listState.maxPrice) + '">';
    }

    const chips = [];
    if (listState.category) chips.push(chipHtml('分类：' + listState.category, 'category'));
    if (listState.campus) chips.push(chipHtml('校区：' + listState.campus, 'campus'));
    if (listState.time) chips.push(chipHtml('近 ' + listState.time + ' 天', 'time'));
    if (listState.minPrice) chips.push(chipHtml('最低 ¥' + listState.minPrice, 'minPrice'));
    if (listState.maxPrice) chips.push(chipHtml('最高 ¥' + listState.maxPrice, 'maxPrice'));
    if (chips.length) chips.push('<button class="chip" data-action="reset-filter">重置</button>');

    let body;
    if (listState.items.length === 0) {
      body = emptyHtml('没有找到相关记录', listState.tab === 'sell' ? '没有符合条件的在售物品' : '没有符合条件的信息', '放宽条件', 'relax-filter');
    } else {
      const cards = listState.items.map((item, i) => cardHtml(item, i)).join('');
      body = '<div class="grid">' + cards + '</div>';
    }
    return '<div class="hero">' +
      '<span class="pill">🏫 校园失物招领 · 二手交易</span>' +
      '<h1>丢的找回来，闲的转出去</h1>' +
      '<p>分类、校区、时间、价格多条件检索，认领有审批，交易有留痕。</p>' +
      '</div>' +
      '<div class="tabs">' +
      '<div class="tab' + (listState.tab === 'lostfound' ? ' active' : '') + '" data-action="tab" data-tab="lostfound">失物招领</div>' +
      '<div class="tab' + (listState.tab === 'sell' ? ' active' : '') + '" data-action="tab" data-tab="sell">二手交易</div>' +
      '</div>' +
      '<div class="filterbar">' +
      '<select data-filter="category">' + cats + '</select>' +
      '<select data-filter="campus">' + camps + '</select>' +
      '<select data-filter="time">' + times + '</select>' +
      priceFilter +
      '</div>' +
      (chips.length ? '<div class="chips">' + chips.join('') + '</div>' : '') +
      '<div class="count-line">共 ' + listState.total + ' 条</div>' +
      body +
      (listState.done && listState.items.length ? '<div class="empty" style="padding:16px">没有更多了</div>' : '') +
      '<div id="sentinel" style="height:1px"></div>';
  }

  function cardHtml(item, i) {
    const icon = CATEGORY_ICON[item.category] || '📦';
    const cover = item.coverUrl
      ? '<img src="' + esc(item.coverUrl) + '" alt="">'
      : '<div class="noimg"><span>' + icon + '</span><span class="noimg-label">' + esc(item.category) + '</span></div>';
    const countBadge = item.imageCount > 1 ? '<span class="badge-count">共 ' + item.imageCount + ' 张</span>' : '';
    const price = priceText(item.price, item.type);
    return '<div class="card" style="--i:' + (i || 0) + '" data-action="go" data-href="#/items/' + item.id + '">' +
      '<div class="thumb">' + cover + countBadge + '</div>' +
      '<div class="body">' +
      '<div class="title">' + esc(item.title) + '</div>' +
      '<div class="meta"><span>' + tag(item.status, item.type) + ' ' + esc(item.category) + ' · ' + esc(item.campus) + '</span>' +
      '<span class="price">' + (price || '') + '</span></div>' +
      '<div class="meta" style="margin-top:4px"><span>' + esc(item.owner.nickname) + '</span><span>' + fmtTime(item.occurredAt) + '</span></div>' +
      '</div></div>';
  }

  function chipHtml(text, key) {
    return '<span class="chip">' + esc(text) + '<span class="x" data-action="clear-filter" data-key="' + key + '">×</span></span>';
  }
  function emptyHtml(title, sub, actionText, action) {
    return '<div class="empty"><span class="big">🔎</span><div class="ttl">' + esc(title) + '</div>' +
      '<div class="hint" style="margin:4px 0 16px">' + esc(sub) + '</div>' +
      '<button class="btn" data-action="' + action + '">' + esc(actionText) + '</button></div>';
  }

  function bindListFilters() {
    document.querySelectorAll('[data-filter]').forEach(el => {
      el.addEventListener('change', onFilterChange);
    });
  }
  function onFilterChange(e) {
    const el = e.target;
    const key = el.getAttribute('data-filter');
    if (key === 'minPrice' || key === 'maxPrice') {
      const min = document.querySelector('[data-filter="minPrice"]');
      const max = document.querySelector('[data-filter="maxPrice"]');
      if (min && max && min.value && max.value && Number(min.value) > Number(max.value)) {
        toast('价格区间最小值不能大于最大值', true);
        el.value = '';
        return;
      }
    }
    listState[key] = el.value;
    listState.page = 1;
    listState.items = [];
    renderList(document.getElementById('app'));
  }
  function observeSentinel() {
    const s = document.getElementById('sentinel');
    if (!s || listState.done) return;
    const io = new IntersectionObserver(function (entries) {
      if (entries[0].isIntersecting && !listState.loading) {
        io.disconnect();
        loadMore();
      }
    });
    io.observe(s);
  }
  async function loadMore() {
    if (listState.done || listState.loading) return;
    listState.page += 1;
    try { await fetchList(); } catch (e) { toast(e.message || '加载失败', true); return; }
    document.getElementById('app').innerHTML = listHtml();
    bindListFilters();
    observeSentinel();
  }

  // ---- publish page (PG-02) ----
  let pubImages = [];
  function renderPublish(app) {
    if (!isLoggedIn()) { openLogin('#/publish'); app.innerHTML = emptyHtml('请先登录', '登录后即可发布信息', '去登录', 'login'); return; }
    pubImages = [];
    app.innerHTML =
      '<div class="form"><h2 style="margin:0 0 16px">发布信息</h2>' +
      '<div class="field"><label>物品类型</label><div class="radios">' +
      '<label><input type="radio" name="ptype" value="lost" checked> 丢失</label>' +
      '<label><input type="radio" name="ptype" value="found"> 拾获</label>' +
      '<label><input type="radio" name="ptype" value="sell"> 出售</label>' +
      '</div></div>' +
      '<div class="field"><label>标题（4–30 字）</label><input id="p-title" maxlength="30"></div>' +
      '<div class="field"><label>分类</label><select id="p-category"><option value="">请选择分类</option>' +
      CATEGORIES.map(c => '<option>' + c + '</option>').join('') + '</select></div>' +
      '<div class="field"><label>校区</label><select id="p-campus"><option value="">请选择校区</option>' +
      CAMPUSES.map(c => '<option>' + c + '</option>').join('') + '</select></div>' +
      '<div class="field"><label>地点</label><input id="p-location" maxlength="40"></div>' +
      '<div class="field"><label>时间</label><input id="p-time" type="datetime-local" value="' + nowLocalInput() + '"></div>' +
      '<div class="field" id="p-price-wrap" style="display:none"><label>价格（元，0 表示免费）</label><input id="p-price" type="number" min="0" step="0.01"></div>' +
      '<div class="field"><label>图片（最多 5 张，单张 ≤ 5MB）</label>' +
      '<div class="uploads" id="p-uploads"><div class="upload-box" data-action="pick-image">＋</div></div>' +
      '<input id="p-file" type="file" accept="image/jpeg,image/png" style="display:none">' +
      '<div class="hint" id="p-upload-err"></div></div>' +
      '<div class="field"><label>描述</label><textarea id="p-desc" maxlength="500"></textarea><div class="hint" style="text-align:right" id="p-desc-count">0/500</div></div>' +
      '<button class="btn block" id="p-submit">发布</button>' +
      '<div class="hint" style="margin-top:8px;text-align:center">请勿在标题或描述中填写手机号、微信号</div></div>';

    document.getElementById('p-time').value = nowLocalInput();
    document.getElementById('p-file').addEventListener('change', onPickImage);
    document.getElementById('p-desc').addEventListener('input', function () {
      document.getElementById('p-desc-count').textContent = this.value.length + '/500';
    });
    document.getElementById('p-submit').addEventListener('click', submitPublish);
    document.querySelectorAll('input[name="ptype"]').forEach(r => r.addEventListener('change', onTypeChange));
    onTypeChange();
  }

  function onTypeChange() {
    const t = document.querySelector('input[name="ptype"]:checked').value;
    document.getElementById('p-price-wrap').style.display = t === 'sell' ? '' : 'none';
    if (t !== 'sell') document.getElementById('p-price').value = '';
  }

  async function onPickImage(e) {
    const file = e.target.files[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) { toast('单张不超过 5MB', true); return; }
    const fd = new FormData();
    fd.append('file', file);
    try {
      const data = await api('POST', '/uploads', fd, true);
      pubImages.push(data);
      renderUploads();
    } catch (err) { toast(err.message || '上传失败', true); }
  }
  function renderUploads() {
    const box = document.getElementById('p-uploads');
    const thumbs = pubImages.map((img, i) =>
      '<div class="thumb-item"><img src="' + esc(img.url) + '">' +
      '<button class="rm" data-action="remove-image" data-idx="' + i + '">×</button></div>'
    ).join('');
    const add = pubImages.length >= 5 ? '<div class="upload-box disabled">满</div>' : '<div class="upload-box" data-action="pick-image">＋</div>';
    box.innerHTML = thumbs + add;
  }

  async function submitPublish() {
    const type = document.querySelector('input[name="ptype"]:checked').value;
    const title = document.getElementById('p-title').value.trim();
    const category = document.getElementById('p-category').value;
    const campus = document.getElementById('p-campus').value;
    const location = document.getElementById('p-location').value.trim();
    const occurredAt = localToUtc(document.getElementById('p-time').value);
    const description = document.getElementById('p-desc').value.trim();
    const price = document.getElementById('p-price').value;

    if (title.length < 4 || title.length > 30) { toast('标题需 4–30 个字', true); return; }
    if (!category) { toast('请选择分类', true); return; }
    if (!campus) { toast('请选择校区', true); return; }
    if (!location) { toast('请填写具体地点', true); return; }
    if ((type === 'lost' || type === 'found') && new Date(occurredAt) > new Date()) { toast('时间不能晚于当前', true); return; }
    if (/1[3-9]\d{9}/.test(title + ' ' + description)) { toast('请勿填写联系方式，改用站内沟通', true); return; }
    if (type === 'sell') {
      const p = Number(price);
      if (price === '' || isNaN(p) || p < 0 || p > 9999) { toast('价格需在 0–9999 之间', true); return; }
    }

    const payload = { type, title, category, campus, location, occurredAt, description };
    if (type === 'sell') payload.price = Number(price);
    if (pubImages.length) payload.imageKeys = pubImages.map(i => i.objectKey);

    const btn = document.getElementById('p-submit');
    btn.disabled = true; btn.textContent = '发布中…';
    try {
      const data = await api('POST', '/items', payload);
      toast('发布成功');
      location.hash = '#/items/' + data.id;
    } catch (err) {
      toast(err.message || '发布未成功，内容已保留，请重试', true);
      btn.disabled = false; btn.textContent = '发布';
    }
  }

  // ---- detail page (PG-03) ----
  async function renderDetail(app, id) {
    app.innerHTML = '<div class="loading">加载中…</div>';
    let item;
    try { item = await api('GET', '/items/' + id); }
    catch (e) {
      if (e.code === 'NOT_FOUND') {
        app.innerHTML = '<div class="error"><div class="big">🔍</div>该记录已下架或不存在<br><br>' +
          '<button class="btn" data-action="go" data-href="#/">返回列表</button></div>';
        return;
      }
      app.innerHTML = '<div class="error"><div class="big">⚠️</div>加载失败<br><br><button class="btn" data-action="reload">重试</button></div>';
      return;
    }
    app.innerHTML = detailHtml(item);
  }

  function detailHtml(item) {
    const icon = CATEGORY_ICON[item.category] || '📦';
    const imgs = item.images.length
      ? item.images.map(i => '<img src="' + esc(i.url) + '" alt="">').join('')
      : '<div class="noimg">' + icon + '</div>';
    const price = priceText(item.price, item.type);
    const isOwner = store.user && store.user.id === item.ownerId;

    const info = [
      ['分类', item.category], ['校区', item.campus], ['地点', item.location],
      ['时间', fmtTime(item.occurredAt)],
    ];
    if (item.type === 'sell') info.push(['价格', price || '免费']);
    const infoHtml = info.map(r => '<div class="info">' + esc(r[0]) + '：' + esc(r[1]) + '</div>').join('');

    const ops = buildOps(item, isOwner);

    const desc = item.description
      ? '<div class="desc" id="desc">' + esc(item.description) + '</div>'
      : '';

    return '<div class="detail">' +
      '<div class="gallery">' + imgs + '</div>' +
      '<h1>' + esc(item.title) + '</h1>' +
      '<div style="margin-bottom:8px">' + tag(item.status, item.type) + ' <span class="hint">' + esc(TYPE_LABEL[item.type]) + '</span></div>' +
      infoHtml +
      (desc ? '<div class="desc">' + desc + '</div>' : '') +
      '<div class="info">发布者：' + esc(item.owner.nickname) + '</div>' +
      '<div class="ops">' + ops + '</div>' +
      '<div class="ops">' +
      '<button class="btn secondary sm" data-action="show-transitions">流转记录</button>' +
      '<button class="btn secondary sm" data-action="open-report" data-id="' + item.id + '">举报</button>' +
      '</div></div>';
  }

  function buildOps(item, isOwner) {
    if (!isLoggedIn()) {
      if (item.type === 'found' && item.status === 'published') return '<button class="btn" data-action="login">登录后认领</button>';
      if (item.type === 'sell' && item.status === 'published') return '<button class="btn" data-action="login">登录后预订</button>';
      return '<span class="hint">登录后可用</span>';
    }
    const out = [];
    if (isOwner) {
      if (item.type === 'lost' && item.status === 'published') out.push('<button class="btn" data-action="recover" data-id="' + item.id + '">标记已找回</button>');
      if (item.type === 'found' && item.status === 'published') out.push('<button class="btn" data-action="go" data-href="#/items/' + item.id + '/claims">查看申请</button>');
      if (item.status === 'claim_pending') out.push('<button class="btn" data-action="go" data-href="#/items/' + item.id + '/claims">去审批</button>');
      if (item.status === 'handover') out.push('<span class="hint">待交接（超时自动关闭）</span>');
      if (item.type === 'sell' && item.status === 'reserved') out.push('<button class="btn" data-action="go" data-href="#/orders">确认成交（我的订单）</button>');
      if (item.status === 'completed' || item.status === 'closed') out.push('<span class="hint">该记录已结束</span>');
    } else {
      if (item.type === 'found' && item.status === 'published') out.push('<button class="btn" data-action="open-claim" data-id="' + item.id + '">认领</button>');
      if (item.type === 'found' && (item.status === 'claim_pending' || item.status === 'handover')) out.push('<button class="btn" disabled>已有申请</button>');
      if (item.type === 'sell' && item.status === 'published') out.push('<button class="btn" data-action="reserve" data-id="' + item.id + '">预订</button>');
      if (item.type === 'sell' && item.status === 'reserved') out.push('<button class="btn" disabled>已预订</button>');
    }
    if (isReviewer() && ['published', 'claim_pending', 'handover', 'reserved'].indexOf(item.status) >= 0) {
      out.push('<button class="btn danger sm" data-action="takedown" data-id="' + item.id + '">下架</button>');
    }
    return out.join('');
  }

  // ---- claims page (PG-05) ----
  async function renderClaims(app, itemId) {
    app.innerHTML = '<div class="loading">加载中…</div>';
    let data;
    try { data = await api('GET', '/items/' + itemId + '/claims'); }
    catch (e) {
      if (e.code === 'FORBIDDEN') { app.innerHTML = '<div class="error"><div class="big">🔒</div>无权查看<br><br><button class="btn" data-action="go" data-href="#/">返回</button></div>'; return; }
      app.innerHTML = '<div class="error"><div class="big">⚠️</div>加载失败<br><br><button class="btn" data-action="reload">重试</button></div>'; return;
    }
    if (!data.claims.length) {
      app.innerHTML = '<div class="section-title">认领申请</div>' + emptyHtml('还没有人申请', '可分享记录链接让他人认领', '返回详情', 'go-back');
      const back = app.querySelector('[data-action="go-back"]');
      if (back) back.setAttribute('data-href', '#/items/' + itemId);
      return;
    }
    const rows = data.claims.map((c, i) => {
      const pending = c.status === 'pending';
      const actions = pending
        ? '<button class="btn sm" data-action="approve" data-id="' + c.id + '">通过</button> ' +
          '<button class="btn sm danger" data-action="reject" data-id="' + c.id + '">驳回</button>'
        : '<span class="hint">已处理</span>';
      return '<div class="list-row" style="--i:' + i + '"><div class="grow">' +
        '<div class="title">' + esc(c.applicant.nickname) + ' <span class="hint">' + fmtTime(c.createdAt) + '</span></div>' +
        '<div class="sub">' + esc(c.statement) + '</div>' +
        (c.reason ? '<div class="sub" style="color:#b91c1c">原因：' + esc(c.reason) + '</div>' : '') +
        '</div><div>' + actions + '</div></div>';
    }).join('');
    app.innerHTML = '<div class="section-title">认领申请（按提交时间正序）</div>' + rows;
  }

  // ---- orders page ----
  async function renderOrders(app) {
    if (!isLoggedIn()) { openLogin('#/orders'); app.innerHTML = emptyHtml('请先登录', '登录后查看我的订单', '去登录', 'login'); return; }
    app.innerHTML = '<div class="loading">加载中…</div>';
    let data;
    try { data = await api('GET', '/me/orders'); }
    catch (e) { app.innerHTML = '<div class="error"><div class="big">⚠️</div>加载失败<br><br><button class="btn" data-action="reload">重试</button></div>'; return; }
    if (!data.orders.length) {
      app.innerHTML = '<div class="section-title">我的订单</div>' + emptyHtml('还没有订单', '去逛逛看有没有想要的', '去逛逛', 'go-home');
      return;
    }
    const rows = data.orders.map((o, i) => {
      const isBuyer = store.user.id === o.buyerId;
      const role = isBuyer ? '我买到的' : '我卖出的';
      const cp = isBuyer ? o.seller.nickname : o.buyer.nickname;
      let actions = '';
      if (o.status === 'reserved') {
        if (isBuyer) actions = '<button class="btn sm danger" data-action="cancel-order" data-id="' + o.id + '">取消预订</button> ';
        actions += '<button class="btn sm" data-action="complete-order" data-id="' + o.id + '">确认成交</button>';
      } else {
        actions = '<span class="hint">' + (o.status === 'completed' ? '已成交' : '已结束') + '</span>';
      }
      const cover = o.coverUrl ? '<img class="thumb" src="' + esc(o.coverUrl) + '">' : '<div class="thumb" style="display:flex;align-items:center;justify-content:center;color:#9ca3af">无图</div>';
      return '<div class="list-row" style="--i:' + i + '">' + cover + '<div class="grow">' +
        '<div class="title">' + esc(o.itemTitle) + ' <span class="hint">' + role + '</span></div>' +
        '<div class="sub">对方：' + esc(cp) + ' · ' + fmtTime(o.createdAt) + '</div>' +
        (o.price != null ? '<div class="price">¥' + Number(o.price).toFixed(2) + '</div>' : '') +
        '</div><div>' + tag(o.status, o.itemType) + '<div style="margin-top:6px">' + actions + '</div></div></div>';
    }).join('');
    app.innerHTML = '<div class="section-title">我的订单</div>' + rows;
  }

  // ---- admin page (PG-09) ----
  async function renderAdmin(app) {
    if (!isReviewer()) { app.innerHTML = '<div class="error"><div class="big">🔒</div>无权访问后台<br><br><button class="btn" data-action="go" data-href="#/">返回首页</button></div>'; return; }
    app.innerHTML = '<div class="loading">加载中…</div>';
    let data;
    try { data = await api('GET', '/admin/review/queue'); }
    catch (e) { app.innerHTML = '<div class="error"><div class="big">⚠️</div>加载失败<br><br><button class="btn" data-action="reload">重试</button></div>'; return; }
    if (!data.reports.length) {
      app.innerHTML = '<div class="section-title">后台审核</div>' + emptyHtml('队列已清空', '暂无待处理举报', '刷新', 'reload');
      return;
    }
    const rows = data.reports.map((r, i) =>
      '<div class="list-row" style="--i:' + i + '"><div class="grow">' +
      '<div class="title">' + esc(REASONS[r.reasonCode] || r.reasonCode) + ' <span class="hint">' + esc(r.targetType) + '#' + r.targetId + '</span></div>' +
      '<div class="sub">' + esc(r.detail || '') + '</div>' +
      '<div class="sub">' + fmtTime(r.createdAt) + '</div>' +
      '</div><div>' +
      '<button class="btn sm" data-action="resolve" data-id="' + r.id + '" data-decision="upheld">成立并下架</button> ' +
      '<button class="btn sm secondary" data-action="resolve" data-id="' + r.id + '" data-decision="dismissed">驳回举报</button>' +
      '</div></div>'
    ).join('');
    app.innerHTML = '<div class="section-title">后台审核 · 待处理举报</div>' + rows;
  }

  // ---- metrics dashboard (PG-11) ----
  let metricsState = { preset: 30, from: '', to: '' };
  function dstr(offsetDays) {
    const d = new Date();
    d.setDate(d.getDate() - offsetDays);
    const p = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(d);
    const g = t => (p.find(x => x.type === t) || {}).value || '';
    return g('year') + '-' + g('month') + '-' + g('day');
  }
  function pct(v) { return v == null ? '—' : (v * 100).toFixed(1) + '%'; }
  function money(v) { return '¥' + Number(v).toFixed(2); }

  async function renderMetrics(app) {
    if (!isReviewer()) { app.innerHTML = '<div class="error"><div class="big">🔒</div>无权访问后台<br><br><button class="btn" data-action="go" data-href="#/">返回首页</button></div>'; return; }
    app.innerHTML = '<div class="loading">加载中…</div>';
    try {
      const range = metricsState.preset
        ? { from: dstr(metricsState.preset), to: dstr(0) }
        : { from: metricsState.from, to: metricsState.to };
      const data = await api('GET', '/admin/metrics?from=' + range.from + '&to=' + range.to);
      app.innerHTML = metricsHtml(data);
      bindMetrics();
    } catch (e) {
      app.innerHTML = '<div class="error"><div class="big">⚠️</div>' + esc(e.message || '加载失败') + '<br><br><button class="btn" data-action="reload">重试</button></div>';
    }
  }

  function metricsHtml(data) {
    const segBtn = (n, label) => '<button data-metric="preset" data-n="' + n + '" class="' + (metricsState.preset === n ? 'active' : '') + '">' + label + '</button>';
    const fromVal = metricsState.preset ? dstr(metricsState.preset) : metricsState.from;
    const toVal = metricsState.preset ? dstr(0) : metricsState.to;
    const toolbar =
      '<div class="metrics-toolbar">' +
      '<div class="seg">' + segBtn(7, '近 7 天') + segBtn(30, '近 30 天') + segBtn(90, '近 90 天') + '</div>' +
      '<input type="date" id="m-from" value="' + fromVal + '">' +
      '<span class="hint">至</span>' +
      '<input type="date" id="m-to" value="' + toVal + '">' +
      '<button class="btn sm secondary" data-metric="apply">应用</button>' +
      '</div>';

    const cards = [
      { label: '发布量', val: String(data.publishCount), cls: '', tip: '区间内发布且非草稿的记录数（items.created_at 落区间）' },
      { label: '成交量', val: String(data.dealCount), cls: '', tip: '区间内订单完成且 closed_at 落区间的订单数' },
      { label: '成交额', val: money(data.dealAmount), cls: 'accent', tip: '成交订单对应物品价格求和；0 元计入 0' },
      { label: '赠送笔数', val: String(data.giveawayCount), cls: '', tip: '成交订单中价格为 0 的笔数' },
      { label: '认领成功率', val: pct(data.claimSuccessRate), cls: '', tip: '通过的认领数 ÷ 拾获类发布数（分母为 0 显示 —）' },
      { label: '找回率', val: pct(data.recoveryRate), cls: 'accent', tip: '丢失类记录变为 completed 数 ÷ 丢失类发布数（Q-04 以交接完成为准）' },
    ].map((c, i) =>
      '<div class="metric-card ' + c.cls + '" style="--i:' + i + '"><div class="label">' + c.label + ' <span class="q" title="' + esc(c.tip) + '">?</span></div>' +
      '<div class="value">' + esc(c.val) + '</div></div>'
    ).join('');

    return toolbar + '<div class="metric-grid">' + cards + '</div>' +
      '<div class="panel"><h3>发布 / 成交趋势</h3><div class="chart-legend"><span><span class="dot" style="background:#0e7a5f"></span>发布</span><span><span class="dot" style="background:#e69a2d"></span>成交</span></div>' + trendChart(data.trend) + '</div>' +
      '<div class="panel"><h3>分类分布</h3>' + catDist(data.categoryDist) + '</div>';
  }

  function trendChart(trend) {
    if (!trend || !trend.length) return '<div class="hint">该区间暂无趋势数据</div>';
    const W = 640, H = 200, pl = 34, pr = 12, pt = 12, pb = 24;
    const n = trend.length;
    const max = Math.max(1, ...trend.map(t => Math.max(t.publish || 0, t.deal || 0)));
    const x = i => pl + (n === 1 ? (W - pl - pr) / 2 : (i / (n - 1)) * (W - pl - pr));
    const y = v => pt + (1 - v / max) * (H - pt - pb);
    const line = key => trend.map((t, i) => x(i).toFixed(1) + ',' + y(t[key] || 0).toFixed(1)).join(' ');
    const step = Math.ceil(n / 6);
    const labels = trend.map((t, i) => (i % step === 0 || i === n - 1)
      ? '<text x="' + x(i).toFixed(1) + '" y="' + (H - 6) + '" font-size="10" fill="#9aa39c" text-anchor="middle">' + esc(t.date.slice(5)) + '</text>'
      : '').join('');
    return '<svg viewBox="0 0 ' + W + ' ' + H + '" style="width:100%;height:auto">' +
      '<line x1="' + pl + '" y1="' + pt + '" x2="' + pl + '" y2="' + (H - pb) + '" stroke="#e5e0d3"/>' +
      '<line x1="' + pl + '" y1="' + (H - pb) + '" x2="' + (W - pr) + '" y2="' + (H - pb) + '" stroke="#e5e0d3"/>' +
      '<text x="6" y="' + (pt + 8) + '" font-size="10" fill="#9aa39c">' + max + '</text>' +
      '<polyline points="' + line('publish') + '" fill="none" stroke="#0e7a5f" stroke-width="2"/>' +
      '<polyline points="' + line('deal') + '" fill="none" stroke="#e69a2d" stroke-width="2"/>' +
      labels + '</svg>';
  }

  function catDist(dist) {
    if (!dist || !dist.length) return '<div class="hint">该区间暂无数据</div>';
    const max = Math.max(1, ...dist.map(d => d.count));
    return dist.map(d =>
      '<div class="bar-row"><span class="bar-label">' + esc(d.category) + '</span>' +
      '<div class="bar-track"><div class="bar-fill" style="width:' + Math.round(d.count / max * 100) + '%"></div></div>' +
      '<span class="bar-val">' + d.count + '</span></div>'
    ).join('');
  }

  function bindMetrics() {
    document.querySelectorAll('[data-metric="preset"]').forEach(b => b.addEventListener('click', function () {
      metricsState.preset = parseInt(b.getAttribute('data-n'), 10);
      renderMetrics(document.getElementById('app'));
    }));
    const apply = document.querySelector('[data-metric="apply"]');
    if (apply) apply.addEventListener('click', function () {
      const from = document.getElementById('m-from').value;
      const to = document.getElementById('m-to').value;
      if (from && to && from > to) { toast('开始日期不能晚于结束日期', true); return; }
      metricsState.preset = 0;
      metricsState.from = from; metricsState.to = to;
      renderMetrics(document.getElementById('app'));
    });
  }

  // ---- login modal ----
  function openLogin(redirect) {
    openModal('<h3>校园邮箱登录</h3>' +
      '<div class="field"><label>校园邮箱</label><input id="login-email" placeholder="xxx@stu.example.edu.cn"></div>' +
      '<div class="field"><label>昵称（首次登录可留空）</label><input id="login-nick" maxlength="30"></div>' +
      '<button class="btn block" id="login-submit">登录</button>' +
      '<div class="hint" style="margin-top:8px">仅限校内邮箱；演示域名见 .env.example</div>');
    document.getElementById('login-submit').addEventListener('click', submitLogin);
  }
  async function submitLogin() {
    const email = document.getElementById('login-email').value.trim();
    const nickname = document.getElementById('login-nick').value.trim();
    if (!email) { toast('请输入邮箱', true); return; }
    try {
      const data = await api('POST', '/auth/login', { email: email, nickname: nickname });
      store.token = data.token;
      store.user = data.user;
      localStorage.setItem('st_token', data.token);
      localStorage.setItem('st_user', JSON.stringify(data.user));
      toast('欢迎，' + data.user.nickname);
      closeModal();
      render();
    } catch (e) { toast(e.message || '登录失败', true); }
  }

  // ---- report modal ----
  function openReportModal(itemId) {
    openModal('<h3>举报</h3>' +
      '<div class="field"><label>原因</label><select id="rpt-reason">' +
      Object.keys(REASONS).map(k => '<option value="' + k + '">' + REASONS[k] + '</option>').join('') +
      '</select></div>' +
      '<div class="field"><label>说明（选“其他”时必填）</label><textarea id="rpt-detail" maxlength="200"></textarea></div>' +
      '<button class="btn block" id="rpt-submit">提交举报</button>');
    document.getElementById('rpt-submit').addEventListener('click', function () { submitReport(itemId); });
  }
  async function submitReport(itemId) {
    const reasonCode = document.getElementById('rpt-reason').value;
    const detail = document.getElementById('rpt-detail').value.trim();
    if (reasonCode === 'other' && !detail) { toast('选择“其他”时必须填写说明', true); return; }
    try {
      await api('POST', '/reports', { targetType: 'item', targetId: Number(itemId), reasonCode: reasonCode, detail: detail });
      toast('已提交，处理结果会通知你');
      closeModal();
    } catch (e) { toast(e.message || '提交失败', true); }
  }

  // ---- claim modal ----
  function openClaimModal(itemId) {
    openModal('<h3>提交认领申请</h3>' +
      '<div class="field"><label>认领说明（描述可核验特征）</label><textarea id="claim-statement" maxlength="300"></textarea></div>' +
      '<button class="btn block" id="claim-submit">提交</button>');
    document.getElementById('claim-submit').addEventListener('click', function () { submitClaim(itemId); });
  }
  async function submitClaim(itemId) {
    const statement = document.getElementById('claim-statement').value.trim();
    if (!statement) { toast('请填写认领说明', true); return; }
    try {
      await api('POST', '/items/' + itemId + '/claims', { statement: statement });
      toast('申请已提交，等待发布者审批');
      closeModal();
      render();
    } catch (e) { toast(e.message || '提交失败', true); }
  }

  // ---- takedown modal ----
  function openTakedownModal(itemId) {
    openModal('<h3>违规下架</h3>' +
      '<div class="field"><label>下架原因（必填）</label><textarea id="tk-reason" maxlength="200"></textarea></div>' +
      '<button class="btn danger block" id="tk-submit">确认下架</button>');
    document.getElementById('tk-submit').addEventListener('click', function () { submitTakedown(itemId); });
  }
  async function submitTakedown(itemId) {
    const reason = document.getElementById('tk-reason').value.trim();
    if (!reason) { toast('下架必须填写原因', true); return; }
    try {
      await api('POST', '/admin/items/' + itemId + '/takedown', { reason: reason });
      toast('已下架'); closeModal(); render();
    } catch (e) { toast(e.message || '操作失败', true); }
  }

  // ---- transitions drawer ----
  async function showTransitions() {
    const hash = location.hash.replace(/^#/, '');
    const id = hash.split('/')[1];
    const data = await api('GET', '/items/' + id);
    const items = data.transitions.map(t =>
      '<div class="item"><div>' + esc(statusLabel(t.fromStatus).label) + ' → ' + esc(statusLabel(t.toStatus).label) + '</div>' +
      '<div class="hint">' + esc(t.operatorType) + (t.operator ? ' · ' + esc(t.operator) : '') + ' · ' + fmtTime(t.createdAt) + '</div>' +
      (t.reason ? '<div class="hint">' + esc(t.reason) + '</div>' : '') + '</div>'
    ).join('');
    openDrawer('<h3>流转记录</h3>' + (items || '<div class="hint">暂无</div>'));
  }

  // ---- global event delegation ----
  document.addEventListener('click', async function (e) {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    const action = el.getAttribute('data-action');
    const href = el.getAttribute('data-href');
    const id = el.getAttribute('data-id');

    switch (action) {
      case 'go': if (href) location.hash = href; break;
      case 'go-home': location.hash = '#/'; break;
      case 'go-back': if (href) location.hash = href; break;
      case 'reload': render(); break;
      case 'login': openLogin(location.hash); break;
      case 'logout':
        store.token = ''; store.user = null;
        localStorage.removeItem('st_token'); localStorage.removeItem('st_user');
        toast('已退出'); render(); break;
      case 'tab':
        listState.tab = el.getAttribute('data-tab'); listState.page = 1; listState.items = [];
        renderList(document.getElementById('app')); break;
      case 'clear-filter': {
        const key = el.getAttribute('data-key'); listState[key] = ''; listState.page = 1; listState.items = [];
        renderList(document.getElementById('app')); break;
      }
      case 'reset-filter':
        ['category', 'campus', 'time', 'minPrice', 'maxPrice'].forEach(k => listState[k] = '');
        listState.page = 1; listState.items = [];
        renderList(document.getElementById('app')); break;
      case 'relax-filter':
        listState.time = ''; listState.minPrice = ''; listState.maxPrice = '';
        listState.page = 1; listState.items = [];
        renderList(document.getElementById('app')); break;
      case 'pick-image': document.getElementById('p-file').click(); break;
      case 'remove-image':
        pubImages.splice(parseInt(el.getAttribute('data-idx'), 10), 1); renderUploads(); break;
      case 'recover':
        try { await api('POST', '/items/' + id + '/recover', {}); toast('已标记找回'); render(); }
        catch (err) { toast(err.message || '操作失败', true); render(); } break;
      case 'open-claim': openClaimModal(id); break;
      case 'reserve':
        try { await api('POST', '/items/' + id + '/orders', {}); toast('预订成功'); render(); }
        catch (err) { toast(err.message || '预订失败', true); } break;
      case 'approve':
        try { await api('POST', '/claims/' + id + '/approve', {}); toast('已通过'); render(); }
        catch (err) { toast(err.message || '操作失败', true); render(); } break;
      case 'reject': {
        openModal('<h3>驳回申请</h3><div class="field"><label>驳回原因（必填）</label><textarea id="rej-reason" maxlength="200"></textarea></div><button class="btn danger block" id="rej-submit">确认驳回</button>');
        document.getElementById('rej-submit').addEventListener('click', async function () {
          const reason = document.getElementById('rej-reason').value.trim();
          if (!reason) { toast('驳回必须填写原因', true); return; }
          try { await api('POST', '/claims/' + id + '/reject', { reason: reason }); toast('已驳回'); closeModal(); render(); }
          catch (err) { toast(err.message || '操作失败', true); }
        });
        break;
      }
      case 'cancel-order':
        try { await api('POST', '/orders/' + id + '/cancel', {}); toast('已取消预订'); render(); }
        catch (err) { toast(err.message || '操作失败', true); render(); } break;
      case 'complete-order':
        try { await api('POST', '/orders/' + id + '/complete', {}); toast('成交完成'); render(); }
        catch (err) { toast(err.message || '操作失败', true); render(); } break;
      case 'open-report': openReportModal(id); break;
      case 'takedown': openTakedownModal(id); break;
      case 'resolve':
        try { await api('POST', '/admin/reports/' + id + '/resolve', { decision: el.getAttribute('data-decision') }); toast('已处理'); render(); }
        catch (err) { toast(err.message || '操作失败', true); render(); } break;
      case 'show-transitions': showTransitions(); break;
    }
  });

  document.addEventListener('click', function (e) {
    if (e.target.classList.contains('modal-mask') || e.target.classList.contains('drawer-mask')) closeModal();
  });

  window.addEventListener('hashchange', render);
  render();
})();
