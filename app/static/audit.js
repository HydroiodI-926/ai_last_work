import {$, message, openDialog} from './ui.js';
import {renderPostDetail} from './feed.js';
import {panelState, retryState} from './controls.js';
import {renderRecord, renderAudit, renderStats} from './records.js';

const states = { '':'全部', published:'已发布', blocked:'已拦截', degraded:'异常' };

export function createHistory(api, revise) {
  const rows = new Map();
  let admin = false;
  let state = '', author = '', label = '';
  let selected, cursor, counts, sequence = 0;

  function showCounts() {
    $('myTotals').hidden = admin || !counts;
    $('myTotals').textContent = !counts || admin ? '' :
      `共 ${counts.total} 条 · 已发布 ${counts.published} · 已拦截 ${counts.blocked} · 异常 ${counts.degraded}`;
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
    if (state || label || author) {
      return panelState('search', '没有符合条件的记录', '可以调整筛选条件或查看全部记录。',
        '<button class="key stateAction" data-reset aria-label="重置筛选">重置</button>');
    }
    return admin ? panelState('history', '目前没有投稿', '收到投稿后，这里会显示审核结果。')
      : panelState('history', '还没有投稿', '第一次发帖后，可以在这里核对审核结果。',
        '<a class="primary stateAction" href="#post" data-compose>发帖</a>');
  }

  async function load(append = false) {
    const request = ++sequence;
    const params = new URLSearchParams({limit:21});
    if (append) params.set('before', cursor);
    if (admin && author) params.set('author_id', author);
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
      const [data, totals] = await Promise.all([
        api('audit?' + params), append ? null : api(admin ? 'admin/stats' : 'me/stats'),
      ]);
      if (request !== sequence) return;
      if (totals) {
        counts = totals;
        showCounts();
        if (admin) $('overview').innerHTML = renderStats(counts);
      }
      // API 按时间正序返回最近一页。多请求一行，只用来判断能否继续翻页。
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
    author = $('author').value.trim();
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
      openDialog('story', renderPostDetail({
        item_id:record.item_id, owner_id:record.author_id, title:record.text,
        created_at:record.created_at, category:'用户投稿',
      }));
    } else if (edit && !admin && !record.published) {
      revise(record.text);
    }
  };

  function resetFilters() {
    state = author = label = '';
    selected = null;
    $('filters').reset();
  }
  return {
    open(isAdmin) {
      admin = isAdmin;
      $('filters').hidden = $('overview').hidden = !admin;
      load();
    },
    leave() { sequence++; },
    afterSubmit(id) {
      resetFilters();
      selected = String(id);
    },
    clear() {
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
