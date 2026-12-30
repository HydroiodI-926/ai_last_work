import {$, message, openDialog} from './ui.js';
import {renderPostDetail} from './feed.js';
import {createCorpus} from './corpus.js';
import {photoCredits} from './reader.js';
import {panelState, retryState} from './controls.js';
import {renderRecord, renderAudit, renderStats} from './records.js';

const states = { '':'全部', published:'已发布', blocked:'已拦截', degraded:'异常' };

export function createHistory(api, revise) {
  const rows = new Map();
  const corpus = createCorpus(api);
  let admin = false, showingCorpus = false;
  let state = '', author = '', label = '', source = 'all';
  let credits = {};
  let selected, cursor, counts, sequence = 0;

  function showCounts() {
    $('myTotals').hidden = admin || !counts;
    $('myTotals').textContent = !counts || admin ? '' :
      `共 ${counts.total} 条 · 已发布 ${counts.published} · 已拦截 ${counts.blocked} · 异常 ${counts.degraded}` +
      (counts.presets ? ` · 含预置帖 ${counts.presets} 条` : '') +
      (counts.deleted ? ` · 已删除 ${counts.deleted} 条` : '');
    for (const button of $('states').children) {
      const key = button.dataset.state;
      button.setAttribute('aria-pressed', String(key === state));
      button.textContent = states[key];
      if (counts) {
        button.title = states[key] + ' ' + counts[key || 'total'] + ' 条';
      } else button.removeAttribute('title');
    }
  }

  function select(id) {
    if (selected === id && $('audit').firstElementChild) return;
    const r = rows.get(id);
    selected = r ? id : null;
    for (const el of $('logs').querySelectorAll('[data-row]')) {
      el.setAttribute('aria-current', String(el.dataset.row === selected));
    }
    $('audit').innerHTML = r ? renderAudit(r, admin) : '';
  }

  function emptyHistory() {
    if (state || label || author || source !== 'all') {
      return panelState('search', '没有符合条件的记录', '可以调整筛选条件或查看全部记录。',
        '<button class="key stateAction" data-reset aria-label="重置筛选">重置</button>');
    }
    return admin ? panelState('history', '暂无审核记录', '这里会显示预置帖复核和用户投稿。')
      : panelState('history', '暂无你的审核记录', '这里显示你名下的预置帖和新投稿。',
        '<a class="primary stateAction" href="#post" data-compose>发帖</a>');
  }

  async function load(append = false) {
    const request = ++sequence;
    const params = new URLSearchParams({limit:21, source});
    if (append) params.set('before', cursor);
    if (admin && author) params.set(author.startsWith('i') ? 'item_id' : 'author_id', author);
    if (admin && label) params.set('label', label);
    if (state === 'degraded') params.set('status', 'degraded');
    if (state === 'blocked') {
      params.set('status', 'ok');
      params.set('published', 'false');
    }
    if (state === 'published') params.set('published', 'true');
    message();
    $('more').disabled = true;
    if (!append) {
      rows.clear();
      $('logs').innerHTML = panelState('loading', '正在读取审核记录…');
      $('more').hidden = true;
      $('audit').replaceChildren();
    }
    showCounts();
    try {
      const [data, totals, images] = await Promise.all([
        api('audit?' + params), append ? null : api((admin ? 'admin/stats' : 'me/stats') + '?source=all'),
        photoCredits,
      ]);
      if (request !== sequence) return;
      credits = images;
      if (totals) {
        counts = totals;
        showCounts();
        if (admin) $('overview').innerHTML = renderStats(counts);
      }
      // 倒序后先显示最新投稿，再按编号显示预置帖。多取一条用于判断能否翻页。
      const entries = data.reverse().slice(0, 20);
      if (!append) $('logs').replaceChildren();
      for (const r of entries) rows.set(String(r.id), r);
      if (!rows.size) $('logs').innerHTML = emptyHistory();
      $('logs').insertAdjacentHTML('beforeend', entries.map(r => renderRecord(r, admin, true)).join(''));
      if (!append) select(rows.has(selected) ? selected : rows.keys().next().value);
      cursor = entries.at(-1)?.id;
      $('more').hidden = data.length <= 20;
    } catch (err) {
      if (request !== sequence) return;
      if (append) message(err.message);
      else {
        $('logs').innerHTML = retryState('审核记录');
        $('overview').replaceChildren();
        $('myTotals').hidden = true;
      }
    } finally {
      if (request === sequence) $('more').disabled = false;
    }
  }

  $('states').onclick = e => {
    const b = e.target.closest('[data-state]');
    if (!b || (b.dataset.state === state && rows.size)) return;
    state = b.dataset.state;
    load();
  };
  $('filters').onsubmit = e => {
    e.preventDefault();
    author = $('author').value.trim().toLowerCase();
    source = $('reviewSource').value;
    label = $('label').value;
    load();
  };
  $('clearFilters').onclick = () => {
    resetFilters();
    load();
  };
  $('more').onclick = () => load(true);
  $('historyPage').onclick = e => {
    const action = e.target.closest('button');
    const row = e.target.closest('[data-row]');
    const narrow = matchMedia('(max-width:840px)').matches;
    if (!action) {
      if (row && !narrow && !String(window.getSelection())) select(row.dataset.row);
      return;
    }
    if (action.hasAttribute('data-reset')) { resetFilters(); load(); return; }
    if (action.hasAttribute('data-retry')) { load(); return; }
    const {audit, checked, revise: edit} = action.dataset;
    const record = rows.get(audit || checked || edit);
    if (!record) return;
    if (audit) {
      select(audit);
      if (narrow) openDialog('audit', renderAudit(record, admin, true));
    } else if (checked && record.published) {
      const preset = record.source === 'preset';
      const item = {
        item_id:record.item_id, owner_id:record.author_id, title:record.title || record.text,
        body:record.body, image_id:record.image_id,
        created_at:record.created_at, category:preset ? record.category : '用户投稿',
      };
      const catalog = preset && record.body ? {[record.item_id]:record} : {};
      openDialog('story', renderPostDetail(item, catalog, credits, true));
    } else if (edit && !admin && !record.published && !record.deleted_at) {
      revise(record);
    }
  };

  function resetFilters() {
    state = author = label = '';
    source = 'all';
    selected = null;
    $('filters').reset();
  }
  function display(chooseCorpus) {
    sequence++;
    showingCorpus = admin && chooseCorpus;
    $('reviewModes').hidden = !admin;
    $('postMode').setAttribute('aria-pressed', String(!showingCorpus));
    $('corpusMode').setAttribute('aria-pressed', String(showingCorpus));
    $('filters').hidden = $('overview').hidden = !admin || showingCorpus;
    $('states').hidden = $('logs').closest('.receipts').hidden = showingCorpus;
    $('corpus').hidden = !showingCorpus;
    message();
    if (showingCorpus) corpus.load();
    else { corpus.clear(); load(); }
  }
  $('postMode').onclick = () => { if (showingCorpus) display(false); };
  $('corpusMode').onclick = () => { if (!showingCorpus) display(true); };

  return {
    open(isAdmin) {
      admin = isAdmin;
      display(showingCorpus);
    },
    leave() { sequence++; corpus.clear(); },
    afterSubmit(id) {
      resetFilters();
      selected = String(id);
    },
    clear() {
      showingCorpus = admin = false;
      corpus.clear();
      resetFilters();
      counts = null;
      rows.clear();
      showCounts();
      $('logs').replaceChildren();
      $('audit').replaceChildren();
      $('overview').replaceChildren();
    },
  };
}
