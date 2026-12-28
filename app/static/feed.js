// 展示文案只按 item_id 关联。保留服务返回的标题作为缺失文案时的回退。
export function esc(value) {
  const chars = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
  return String(value ?? '').replace(/[&<>"']/g, ch => chars[ch]);
}

function displayReason(item, basis, posts) {
  if (basis[0]?.type === 'new_item_fallback') {
    return '新发布的帖子按新内容优先规则展示。';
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
    return `<li>优先规则 ${esc(b.fallback_rule)} · 展示分 ${esc(b.fallback_score)}</li>`;
  }
  if (!b.source_item_id) return '<li>没有可用的相似度贡献，按内容编号排序。</li>';
  const source = posts[b.source_item_id]?.title || b.source_title;
  return `<li>${esc(source)} <span>${esc(b.source_item_id)}</span>
    <small>相似度 ${esc(b.similarity)} · 贡献值 ${esc(b.contribution)}</small></li>`;
}

export function renderPostCard(item, posts) {
  const post = posts[item.item_id];
  const basis = item.reason_basis || [];
  const title = post?.title || item.title;
  const author = post?.owner_id ? `用户${post.owner_id.slice(1)}` : '';
  const count = basis.filter(b => b.type === 'itemknn_similarity' && b.source_item_id).length;
  return `<div class="card" data-category="${esc(item.category)}" data-item-id="${esc(item.item_id)}">
    <p class="m"><span class="topic">${esc(item.category)}</span>${esc(author)}</p>
    <div class="t">${esc(title)}</div>
    ${post?.body ? `<p class="body">${esc(post.body)}</p>` : ''}
    <div class="r">${esc(displayReason(item, basis, posts))}</div>
    <details>
      <summary>推荐依据${count ? `（${count} 条）` : ''}<span>推荐分 ${esc(item.score)}</span></summary>
      <div class="b">
        <div>帖子 ${esc(item.item_id)} · 内容版本 ${esc(item.content_version)}</div>
        <ul>${basis.map(b => renderBasis(b, posts)).join('')}</ul>
      </div>
    </details>
  </div>`;
}
