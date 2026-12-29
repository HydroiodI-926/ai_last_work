// 语义标签和状态保留在 HTML，固定键面图片由 pieces.css 按状态应用。
export function heading(name, label) {
  return `<span class="word-plate plate-${name}"><span>${label}</span></span>`;
}

export function channelKey([name, short, symbol], index) {
  const full = name === '全部' ? '全部帖子' : name;
  return `<button type="button" class="key${index >= 4 ? ' secondary' : ''}" data-topic="${name}" aria-label="${name}">
    <svg class="sticker" aria-hidden="true"><use href="/static/channels.svg#${symbol}"/></svg>
    <span class="long">${full}</span><span class="short">${short}</span>
  </button>`;
}

export function keyAction(id, label) {
  return `<button class="primary" data-revise="${Number(id)}"><span>${label}</span></button>`;
}

// 容器只负责统一布局，标题、说明和操作由对应场景给出。
export function panelState(kind, title, description = '', action = '') {
  return `<div class="empty empty-${kind}" role="status">
    <div class="emptyArt" aria-hidden="true"></div>
    <h2>${title}</h2>
    ${description ? `<p>${description}</p>` : ''}
    ${action}
  </div>`;
}

export function retryState(scope) {
  return panelState('error', scope + '加载失败', '请检查连接后重试。',
    '<button class="primary stateAction" data-retry>重新加载</button>');
}
