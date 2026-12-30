import {channelKey, panelState, retryState} from './controls.js';
import {esc, icon, photoNote, sticker, heading, selectPosts, renderPostCard, renderPostDetail, renderPhoto, renderWhy} from './feed.js';
import {$, message, notice, openDialog} from './ui.js';

const channels = [
  ['为你推荐', '推荐', 'recommend'], ['社团活动', '社团', 'club'],
  ['课程资料', '课程', 'study'], ['二手交易', '二手', 'trade'],
  ['失物招领', '失物', 'lost'], ['讲座信息', '讲座', 'talk'],
  ['用户投稿', '投稿', 'pen'], ['全部', '全部', 'all'],
];

const optionalJSON = url => fetch(url).then(r => r.ok ? r.json() : {}).catch(() => ({}));
const catalog = optionalJSON('/static/posts.json');
export const photoCredits = optionalJSON('/static/photos/credits.json');

export function createReader(api) {
  let items = [], recommendations = [], bookmarks = [];
  let posts = {}, credits = {};
  let page = new Map(), selected, displayedItem, saved = false;
  let channel = '为你推荐', visible = 12, sequence = 0;
  let bookmarked = 0, slide = 0, recommendedOnly = false;
  const saving = new Set();

  $('channels').innerHTML = channels.slice(0, 4).map(channelKey).join('') +
    '<button class="key" id="extraTopics" aria-expanded="false">' + sticker('more') + '<span id="moreLabel"></span></button>' +
    channels.slice(4).map((c, i) => channelKey(c, i + 4)).join('');
  function expand(value) {
    $('channels').classList.toggle('expand', value);
    $('extraTopics').setAttribute('aria-expanded', String(value));
    syncMore();
  }
  function syncMore() {
    const active = channel === '为你推荐' && $('query').value.trim() ? '全部' : channel;
    const secondary = channels.slice(4).find(([name]) => name === active);
    const collapsed = !$('channels').classList.contains('expand');
    const showSelection = !saved && collapsed && !!secondary;
    $('extraTopics').setAttribute('aria-pressed', String(showSelection));
    $('moreLabel').textContent = showSelection ? secondary[1] : '更多';
    $('extraTopics').setAttribute('aria-label', showSelection ? secondary[0] + '，更多频道' : '更多');
  }
  $('extraTopics').onclick = () => expand(!$('channels').classList.contains('expand'));

  function searchOpen(value) {
    $('searchBox').classList.toggle('open', value);
    $('searchBtn').setAttribute('aria-expanded', String(value));
  }

  // 搜索和分页会重建列表，同一条内容的侧栏不必反复播放入场动画。
  function updateWhy() {
    const item = page.get(selected);
    if (displayedItem === item) return;
    displayedItem = item;
    $('why').innerHTML = renderWhy(item, posts);
  }

  function select(id) {
    if (selected === id) return;
    selected = id;
    for (const row of $('list').querySelectorAll('.story')) {
      const chosen = row.dataset.id === selected;
      row.classList.toggle('active', chosen);
    }
    updateWhy();
  }

  function emptyList(query) {
    if (recommendedOnly) return panelState('search', '本次推荐里没有匹配帖', '可以查看全部符合条件的帖子。',
      '<button class="key stateAction" data-show-all>查看全部</button>');
    if (query) return panelState('search', '没有找到相关帖子', '试试其他关键词，或清除搜索条件。',
      '<button class="key stateAction" data-clear>清空搜索</button>');
    const browse = '<button class="primary stateAction" data-topic="全部">浏览帖子</button>';
    return saved
      ? panelState('saved', '还没有收藏', '点帖子右侧的书签，就能把它留在这里。', browse)
      : panelState('history', '暂时没有帖子', '换个频道看看其他同学的分享。', browse);
  }

  function render() {
    const query = $('query').value.trim();
    const ranked = !saved && channel === '为你推荐' && !query;
    const byId = new Map(items.map(item => [item.item_id, item]));
    const source = saved ? bookmarks.map(id => byId.get(id)).filter(Boolean) : items;
    const filter = saved || channel === '为你推荐' ? '全部' : channel;
    // 普通检索保留全站结果。只看推荐时，按后端原顺序取本次 Top-K 的交集。
    const canFilter = !ranked && !saved;
    if (!canFilter) recommendedOnly = false;
    const matches = ranked ? recommendations : selectPosts(source, posts, query, filter);
    const ids = new Set(matches.map(r => r.item_id));
    const inTop = recommendations.filter(r => ids.has(r.item_id));
    const list = recommendedOnly ? inTop : matches;
    $('resultScope').hidden = !canFilter;
    $('onlyRecommended').setAttribute('aria-pressed',String(recommendedOnly));
    $('scopeInfo').textContent = canFilter
      ? `匹配 ${matches.length} 条 · 本次推荐 ${inTop.length} 条` : '';
    const rows = ranked ? list : list.slice(0, visible);
    page = new Map(rows.map(r => [r.item_id, r]));
    if (!page.has(selected)) selected = rows[0]?.item_id;
    const active = ranked ? '为你推荐' : filter;
    for (const button of $('channels').querySelectorAll('[data-topic]')) {
      button.setAttribute('aria-pressed', String(!saved && button.dataset.topic === active));
    }
    syncMore();
    $('limit').hidden = !ranked;
    $('countHint').textContent = saved ? '共 ' + list.length + ' 条' : '';
    $('loadMore').hidden = ranked || rows.length === list.length;
    $('count').textContent = bookmarks.length || '';
    $('list').innerHTML = rows.map((item, i) => renderPostCard(item, posts, {
      credits, active: selected === item.item_id, saved: bookmarks.includes(item.item_id), featured: i < 5,
    })).join('') || emptyList(query);
    updateWhy();
  }

  async function load() {
    const request = ++sequence;
    const stamp = bookmarked;
    $('refresh').disabled = true;
    message();
    $('list').setAttribute('aria-busy', 'true');
    if (!page.size) $('list').innerHTML = panelState('loading', '正在加载帖子…');
    try {
      const [rec, community, content, photos] = await Promise.all([
        api('recommend?k=' + $('limit').value), api('community'), catalog, photoCredits,
      ]);
      if (request !== sequence) return;
      items = community.items;
      recommendations = rec;
      if (stamp === bookmarked) bookmarks = community.bookmarks;
      posts = content;
      credits = photos;
      $('gallery').hidden = !galleryKeys().length;
      $('agenda').hidden = !posts.i0022;
      render();
    } catch (err) {
      if (request !== sequence) return;
      if (page.size) message(err.message);
      else {
        $('resultScope').hidden = true;
        $('list').innerHTML = retryState('帖子');
        $('countHint').textContent = '';
      }
    } finally {
      if (request === sequence) {
        $('list').removeAttribute('aria-busy');
        $('refresh').disabled = false;
      }
    }
  }

  function choose(name) {
    const wasLimited = recommendedOnly;
    recommendedOnly = false;
    if (!wasLimited && !saved && name === channel && !$('query').value && page.size) {
      expand(false);
      searchOpen(false);
      window.scrollTo(0, 0);
      return;
    }
    visible = 12;
    selected = null;
    channel = name;
    $('query').value = '';
    expand(false);
    searchOpen(false);
    if (saved) location.hash = 'feed';
    else render();
    window.scrollTo(0, 0);
  }

  async function toggle(button) {
    const id = button.dataset.bookmark;
    if (saving.has(id)) return;
    const value = !bookmarks.includes(id);
    saving.add(id);
    button.disabled = true;
    try {
      await api('bookmarks', {item_id:id, saved:value});
      // 不用并发响应的整份收藏列表覆盖其他刚完成的操作。
      bookmarked++;
      if (value && !bookmarks.includes(id)) bookmarks.unshift(id);
      if (!value) bookmarks = bookmarks.filter(k => k !== id);
      $('count').textContent = bookmarks.length || '';
      notice(value ? '已加入我的收藏' : '已取消收藏');
      if (saved) render();
      else {
        for (const b of $('list').querySelectorAll('[data-bookmark]')) {
          if (b.dataset.bookmark !== id) continue;
          b.classList.toggle('justSaved', value && !document.documentElement.classList.contains('reduce'));
          b.setAttribute('aria-pressed', String(value));
          b.setAttribute('aria-label', value ? '取消收藏' : '收藏');
        }
      }
    } catch (err) {
      if (err.name !== 'AbortError') message(err.message);
    } finally {
      saving.delete(id);
      button.disabled = false;
    }
  }

  $('list').addEventListener('animationend', event => {
    if (event.animationName === 'star') event.target.classList.remove('justSaved');
  });

  function showEvidence(id) {
    const row = Array.from($('list').children).find(node => node.dataset.id === id);
    const proof = row?.querySelector('.proof');
    if (proof) openDialog('evidence', proof.content.cloneNode(true));
  }

  $('reader').onclick = e => {
    const b = e.target.closest('button');
    const row = e.target.closest('.story');
    if (!b) {
      if (row && !matchMedia('(max-width:840px)').matches && !String(window.getSelection())) select(row.dataset.id);
      return;
    }
    const x = b.dataset;
    if (b.hasAttribute('data-retry')) { load(); return; }
    if (b.id === 'onlyRecommended' || b.hasAttribute('data-show-all')) {
      recommendedOnly = b.id === 'onlyRecommended' && !recommendedOnly;
      visible = 12;
      render();
      $('onlyRecommended').focus({preventScroll:true});
      return;
    }
    if (b.hasAttribute('data-clear')) {
      $('query').value = '';
      render();
      $('query').focus();
      return;
    }
    if (x.topic) choose(x.topic);
    if (x.bookmark) toggle(b);
    if (x.why) {
      if (selected !== x.why) select(x.why);
      showEvidence(x.why);
    }
    if (x.all) showEvidence(x.all);
    if (x.read) {
      const p = page.get(x.read);
      if (!p) return;
      if (selected !== x.read) select(x.read);
      openDialog('story', renderPostDetail(p, posts, credits));
    }
  };

  const galleryKeys = () => ['grove', 'plaza', 'sunset'].filter(key => credits[key]);

  function advancePhoto(step) {
    const keys = galleryKeys();
    slide = (slide + step + keys.length) % keys.length;
    const key = keys[slide];
    $('frame').innerHTML = `<h3>${esc(credits[key].alt)}</h3>${renderPhoto(key, credits)}`;
    $('photoIndex').textContent = (slide + 1) + ' / ' + keys.length;
    $('detailBody').scrollTop = 0;
  }

  $('gallery').onclick = () => {
    slide = 0;
    openDialog('photos', `
      <div class="galleryTools">
        <button class="panelKey" data-step="-1" aria-label="上一张">←</button>
        <b id="photoIndex"></b>
        <button class="panelKey" data-step="1" aria-label="下一张">→</button>
      </div>
      <div id="frame" aria-live="polite"></div>${photoNote}`);
    advancePhoto(0);
  };
  $('detail').addEventListener('keydown', e => {
    if ($('detail').dataset.panel !== 'photos' || !['ArrowLeft','ArrowRight'].includes(e.key)) return;
    e.preventDefault();
    advancePhoto(e.key === 'ArrowRight' ? 1 : -1);
  });
  $('agenda').onclick = () => {
    const events = [
      ['i0022', '周三', '19:00', '活动中心小剧场'],
      ['i0007', '周六', '15:00', '图书馆门口'],
      ['i0017', '周日', '14:00', '东区球馆 3 号场'],
    ];
    openDialog('agenda', events.filter(([id]) => posts[id]).map(([id,day,time,where]) =>
      `<button class="event" data-event="${id}">
        <span class="eventDay">${day}</span>
        <span class="eventCopy">
          <b>${icon('clock')}${time}</b><strong>${esc(posts[id].title)}</strong>
          <small>${where}</small>
        </span>${icon('chevron-right')}
      </button>`).join(''));
  };

  $('detailBody').addEventListener('click', e => {
    const btn = e.target.closest('button');
    if (!btn) return;
    const {all, step, event} = btn.dataset;
    if (all) showEvidence(all);
    if (step) advancePhoto(Number(step));
    if (event) {
      const item = page.get(event) || items.find(i => i.item_id === event);
      if (item) openDialog('story', renderPostDetail(item, posts, credits));
    }
  });
  $('searchBtn').onclick = () => {
    const open = !$('searchBox').classList.contains('open');
    searchOpen(open);
    if (open) $('query').focus();
    else { $('query').value = ''; render(); }
  };
  $('query').oninput = () => { visible = 12; render(); };
  $('limit').onchange = load;
  $('refresh').onclick = load;
  $('loadMore').onclick = () => { visible += 12; render(); };

  return {
    open(isSaved) {
      saved = isSaved;
      recommendedOnly = false;
      $('resultScope').hidden = true;
      visible = 12;
      $('query').value = '';
      $('query').placeholder = saved ? '搜索收藏' : '搜索校园帖子';
      $('feedTitle').innerHTML = saved ? heading('bookmarks', '我的收藏') : heading('feed', '推荐流');
      expand(false);
      page.clear();
      updateWhy();
      $('loadMore').hidden = true;
      load();
    },
    leave() {
      sequence++;
      searchOpen(false);
    },
    resetRanking() {
      channel = '为你推荐';
      selected = null;
    },
    clear() {
      items = []; recommendations = []; bookmarks = [];
      saved = false;
      page.clear();
      saving.clear();
      $('limit').value = '10';
      $('query').value = '';
      $('list').replaceChildren();
      updateWhy();
      $('agenda').hidden = $('gallery').hidden = true;
      $('count').textContent = $('countHint').textContent = '';
      this.resetRanking();
    },
  };
}
