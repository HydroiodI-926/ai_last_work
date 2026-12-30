import {photoMarkup} from './attachments.js';
// 展示文案只按 item_id 关联。保留服务返回的标题作为缺失文案时的回退。
export function esc(value) {
  const chars = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
  return String(value ?? '').replace(/[&<>"']/g, ch => chars[ch]);
}

function displayReason(item, basis, posts) {
  if (basis[0]?.type === 'new_item_fallback') {
    return '这条新帖还没有历史互动，按发布时间优先展示。每次推荐最多留两个位置给新帖。';
  }

  // 仅替换本次推荐及其来源中由书名号标记的完整标题，避免将“内容2”误换进“内容20”。
  const titles = new Map([[item.title, posts[item.item_id]?.title]]);
  for (const b of basis) {
    if (b.source_item_id) titles.set(b.source_title, posts[b.source_item_id]?.title);
  }
  return String(item.reason ?? '').replace(/《([^《》]+)》/g, (match, title) => {
    const name = titles.get(title);
    return name ? `《${name}》` : match;
  });
}

function renderBasis(b, posts) {
  if (b.type === 'new_item_fallback') {
    const related = b.source_item_id
      ? `<small>历史示例 · ${esc(sourceName(b, posts))} · ${esc(b.source_item_id)}（不参与新帖打分）</small>`
      : '';
    return `<li>优先规则 ${esc(b.fallback_rule)} · 展示分 ${esc(b.fallback_score)}${related}</li>`;
  }
  if (b.type !== 'itemknn_similarity') {
    return `<li>${esc(b.type || '其他依据')}<small>${esc(JSON.stringify(b))}</small></li>`;
  }
  if (!b.source_item_id) return '<li>没有可用的相似度贡献，按内容编号排序。</li>';
  const source = sourceName(b, posts);
  const known = Number.isFinite(b.similarity);
  const value = known ? b.similarity.toFixed(4) : '无';
  return `<li>
    <div class="basisRow"><b>${esc(source)} <span>${esc(b.source_item_id)}</span></b>
      <small>相似度 <strong>${value}</strong></small></div>
    ${known ? meter(b.similarity) : ''}
    <details><summary>核对数值</summary>
      <small>相似度 ${esc(b.similarity)} · 贡献值 ${esc(b.contribution)}</small>
    </details>
  </li>`;
}

import {heading} from './controls.js';
export {heading} from './controls.js';
export const icon = name => `<svg class="ico" aria-hidden="true"><use href="/static/icons.svg#${name}"/></svg>`;

export const sticker = name =>
  `<svg class="sticker" aria-hidden="true"><use href="/static/channels.svg#${name}"/></svg>`;

const channelIcon = {
  '社团活动':'club', '课程资料':'study', '二手交易':'trade',
  '失物招领':'lost', '讲座信息':'talk', '用户投稿':'pen',
};

const covers = {
  i0001:'notes', i0007:'camera', i0008:'racket', i0016:'desk', i0017:'badminton',
  i0020:'library', i0022:'theatre', i0032:'bird', i0036:'study', i0042:'clay', i0052:'run',
};

export function selectPosts(items, posts, query, category) {
  const text = query.trim().toLowerCase();
  return items.filter(item => {
    if (category && category !== '全部' && category !== item.category) return false;
    const p = posts[item.item_id] || item;
    return !text || [p.title, p.body, item.category, p.owner_id || item.owner_id, item.item_id]
      .some(v => (v || '').toLowerCase().includes(text));
  });
}

function sourceName(b, posts) {
  return posts[b.source_item_id]?.title || b.source_title || b.source_item_id;
}

// 只有真实正相似度参与图示。零贡献、无历史和新帖优先分别使用对应的说明。
function describe(item, posts) {
  const basis = item.reason_basis || [];
  const first = basis[0];
  const sources = basis.filter(b =>
    b.type === 'itemknn_similarity' && b.source_item_id && Number.isFinite(b.similarity) && b.similarity > 0);
  const reason = displayReason(item, basis, posts);
  let brief = '查看推荐依据';
  let summary = reason;
  if (first?.type === 'new_item_fallback') {
    brief = '新投稿优先展示';
  } else if (sources.length) {
    brief = `你互动过《${sourceName(sources[0], posts)}》`;
    summary = `你互动过的 ${sources.length} 条内容与它相似。`;
  } else if (first?.type === 'itemknn_similarity') {
    brief = first.source_item_id ? '没有正相似度贡献，按编号展示' : '暂无历史互动，按编号展示';
  }
  const method = first?.type === 'new_item_fallback' ? '新帖优先'
    : sources.length ? 'ItemKNN · 历史相似度'
    : first?.type === 'itemknn_similarity' ? '按编号排序' : '';
  return {basis, sources, brief, reason, summary, method};
}

function meter(value) {
  const width = Math.max(0, Math.min(100, value * 100));
  return `<div class="bar" aria-hidden="true"><i style="width:${width}%"></i></div>`;
}

export function renderWhy(item, posts) {
  if (!item) return '';
  const {basis, sources, summary, method} = describe(item, posts);
  const id = esc(item.item_id);
  const title = esc(posts[item.item_id]?.title || item.title);
  if (!basis.length) {
    return `<div class="note reveal"><h2>${heading('info','帖子信息')}</h2><h3>${title}</h3>
      <p>${esc(item.category)} · ${id}</p>
      <button class="link" data-read="${id}">展开正文 →</button></div>`;
  }
  const chart = sources.length ? `
    <div class="score"><b>最高相似度</b><strong>${sources[0].similarity.toFixed(4)}</strong></div>
    <p class="muted">历史帖子与相似度</p>
    ${sources.slice(0, 3).map(b => `
      <div class="why-line"><span>${esc(sourceName(b, posts))}</span><b>${b.similarity.toFixed(4)}</b></div>
      ${meter(b.similarity)}`).join('')}` : '';
  return `<div class="note reveal"><h2>${heading('reason', '为什么推荐')}</h2>
    <h3>${title}</h3>${method ? `<span class="rankMethod">${method}</span>` : ''}<p>${esc(summary)}</p>${chart}
    <button class="link" data-all="${id}">查看全部 ${basis.length} 条依据 →</button></div>`;
}

function evidence(item, posts) {
  const {basis, sources, reason, brief, method} = describe(item, posts);
  if (!basis.length) return '';
  const id = esc(item.item_id);
  const metric = sources.length ? '相似度 ' + sources[0].similarity.toFixed(4) : '';
  // 历史单字段投稿的 title 保存全文，在推荐依据中按需展开。
  const original = !item.body && !posts[item.item_id] &&
    (item.category === '用户投稿' || basis[0]?.type === 'new_item_fallback');
  const subject = original
    ? `<h3>用户投稿 · ${id}</h3>
      <details class="technical originalPost"><summary>查看投稿原文</summary><p class="full">${esc(item.title)}</p></details>`
    : `<h3>${esc(posts[item.item_id]?.title || item.title)}</h3>`;
  // 两种屏宽都用同一份完整依据。点击时再把模板放进详情对话框。
  return `<div class="mobileReason">
    <button class="whyMini" data-all="${id}">${heading('reason', '为什么推荐')}
      ${esc(brief)}<span>${metric}<strong>查看依据 ${icon('chevron-right')}</strong></span>
    </button></div>
    <template class="proof">
      ${subject}
      ${method ? `<span class="rankMethod">${method}</span>` : ''}
      <p class="explanation">${esc(reason)}</p>
      <div class="evidenceSummary">
        <span>${basis[0]?.type === 'new_item_fallback' ? '展示分' : '推荐分'} <strong>${esc(item.score)}</strong></span><span>${basis.length} 条依据</span>
        <small>${original ? '' : id + ' · '}内容版本 ${esc(item.content_version ?? 0)}</small>
      </div>
      <ol class="basis">${basis.map(b => renderBasis(b, posts)).join('')}</ol>
    </template>`;
}

export function renderPostCard(item, posts, opts = {}) {
  const id = esc(item.item_id);
  const post = posts[item.item_id] || (item.body ? item : null);
  const owner = post?.owner_id || item.owner_id;
  const author = owner ? '用户' + owner.slice(1) : '用户投稿';
  const source = covers[item.item_id];
  const img = source && opts.credits?.[source];
  const uploaded = photoMarkup(item.image_id, true);
  const category = channelIcon[item.category] || 'all';
  const why = item.reason_basis?.length
    ? `<button class="link" data-why="${id}" aria-haspopup="dialog">
         ${sticker('pin')} 推荐依据 ›</button>` : '';
  return `<article class="story${opts.active ? ' active' : ''}" data-id="${id}">
    <div class="copy">
      <div class="by">
        <span class="avatar">${sticker('user')}</span>${esc(author)} <i class="byDivider"></i>
        <span class="tag${category === 'club' ? '' : ' other'}">${sticker(category)}${esc(item.category)}</span>
        ${why}
        <button type="button" class="save" data-bookmark="${id}" aria-label="${opts.saved ? '取消收藏' : '收藏'}"
                aria-pressed="${!!opts.saved}">${icon('bookmark')}</button>
      </div>
      <button class="headline${post ? '' : ' original'}" data-read="${id}">${esc(post?.title || item.title)}</button>
      ${post?.body ? `<p class="body">${esc(post.body)}</p>` : ''}
    </div>
    ${img || uploaded ? `<button class="photo" aria-label="查看配图和正文 · ${esc(img?.alt || '投稿图片')}" data-read="${id}">
      ${uploaded || `<img loading="${opts.featured ? 'eager' : 'lazy'}" src="/static/photos/${source}.jpg" alt="${esc(img.alt)}">`}
    </button>` : ''}
    ${evidence(item, posts)}
  </article>`;
}

export function renderPhoto(key, credits, action = '') {
  const pic = credits[key];
  if (!pic) return '';
  const link = `<a href="${esc(pic.source)}" target="_blank" rel="noopener noreferrer">Unsplash 作品页 ↗</a>`;
  return `<figure class="work">
    <img class="hero" src="/static/photos/${esc(key)}.jpg" alt="${esc(pic.alt)}">
    <figcaption>
      <span>摄影 · ${esc(pic.author)}</span>
      ${action || link}
      <small>${esc(pic.device)} · ${esc(pic.published)} 发布 ${action ? link : ''}</small>
    </figcaption>
  </figure>`;
}

export const photoNote = '<p class="photoNote">题材配图，拍摄地点及人物与模拟帖子无关。</p>';

export function deleteButton(id) {
  return `<button type="button" class="deletePost" data-delete-post="${esc(id)}" aria-haspopup="dialog">
    <svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/></svg>删除帖子</button>`;
}

export function renderPostDetail(item, posts = {}, credits = {}, canDelete = false) {
  const post = posts[item.item_id] || (item.body ? item : null);
  const owner = post?.owner_id || item.owner_id;
  const author = owner ? '用户' + owner.slice(1) : '用户投稿';
  const created = item.created_at ? ' · ' + new Date(item.created_at).toLocaleString('zh-CN') : '';
  const action = item.reason_basis?.length
    ? `<button class="link proofLink" data-all="${esc(item.item_id)}" aria-haspopup="dialog">查看依据 ${icon('chevron-right')}</button>` : '';
  const photo = renderPhoto(covers[item.item_id], credits, action);
  const uploaded = photoMarkup(item.image_id);
  return `<article class="postDetail">
    <div class="by"><span class="avatar">${sticker('user')}</span>${esc(author)}
      <span class="tag">${esc(item.category)}</span>
      <small>${esc(item.item_id)}${created}</small>
    </div>
    ${post?.title ? `<h3>${esc(post.title)}</h3>` : ''}
    <p class="full">${esc(post?.body || item.title)}</p>
    ${uploaded ? `<figure class="work">${uploaded}<figcaption><span>投稿图片</span>${action}</figcaption></figure>` : photo ? photo + photoNote : action}
    ${canDelete ? `<div class="postManage">${deleteButton(item.item_id)}</div>` : ''}
  </article>`;
}
