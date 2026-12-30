import {icon, heading} from './feed.js';
import {renderRecord} from './records.js';
import {registerPhotos, imageEditor} from './attachments.js';
import {createReader} from './reader.js';
import {createHistory} from './audit.js';
import {$, message, notice, closeDialog, confirmDraft, confirmDelete} from './ui.js';

const storageKey = 'campus.session';
let token = sessionStorage.getItem(storageKey);
let profile = null, mode = 'student', view = 'login';
const reader = createReader(api);
const records = createHistory(api, revise);
let publishing = false;
registerPhotos(api);
const picture = imageEditor(edit, text => message(text, 'postError'));

async function api(path, body, method = body ? 'POST' : 'GET') {
  const activeToken = token;
  const headers = activeToken ? {Authorization: 'Bearer ' + activeToken} : {};
  const options = {method, headers, cache:'no-store'};
  if (body) {
    headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  let response, data;
  try {
    response = await fetch('/api/' + path, options);
    data = response.ok && path.startsWith('attachments/')
      ? await response.blob() : await response.json();
  } catch {
    throw new Error('未收到服务响应，请检查连接后重试。');
  } finally {
    // 退出或切换账号后，忽略上一个会话的返回值。
    if (activeToken !== token) throw new DOMException('会话已切换', 'AbortError');
  }
  if (!response.ok) {
    const problem = typeof data.detail === 'string' ? data.detail : '操作未完成，请检查输入。';
    if (response.status === 401 && activeToken) signOut(problem);
    throw Object.assign(new Error(problem), {status:response.status});
  }
  return data;
}

async function stats() {
  try {
    const s = await api('stats');
    const backend = s.benchmark ? '压测模式' : s.llm_is_mock ? '离线审核' : s.llm_model;
    $('backend').textContent = backend;
    $('backend').title = s.llm_is_mock ? 'mock · 课程版离线规则审核' : s.llm_backend;
    $('backend').classList.remove('offline');
    $('stat').textContent = `${backend} · ${s.users} 位用户 · ${s.items} 条内容 · ${s.interactions} 次历史互动`;
    $('postBackend').textContent = '当前审核方式 · ' + (s.llm_is_mock ? '离线规则（本机）' : backend);
  } catch (err) {
    if (err.name === 'AbortError') return;
    $('backend').textContent = '连接中断';
    $('backend').classList.add('offline');
    $('stat').textContent = '无法获取服务状态';
    $('postBackend').textContent = '请检查服务连接';
  }
}

function setMode(value) {
  mode = value;
  const admin = value === 'admin';
  $('enter').dataset.mode = mode;
  if (!profile && (location.hash === '#admin-login' || admin)) {
    history.replaceState(null, '', admin ? '#admin-login' : location.pathname);
  }
  const register = value === 'register';
  $('admin').setAttribute('aria-pressed', String(admin));
  $('student').setAttribute('aria-pressed', String(!admin));
  $('welcome').textContent = admin ? '管理员登录' : register ? '开通学生账号' : '学生登录';
  // 固定账号行的高度，切出管理员模式后恢复原来的学生编号。
  const uid = $('uid');
  if (admin && !uid.readOnly) {
    uid.dataset.student = uid.value;
    uid.value = 'admin';
  } else if (!admin && uid.readOnly) {
    uid.value = uid.dataset.student ?? uid.defaultValue;
    delete uid.dataset.student;
  }
  uid.readOnly = admin;
  $('accountLabel').textContent = admin ? '管理账号' : '模拟账号';
  $('password').value = '';
  reveal(false);
  $('password').autocomplete = register ? 'new-password' : 'current-password';
  $('password').minLength = register ? 8 : 1;
  $('passwordTitle').textContent = admin ? '管理员密码' : register ? '设置密码' : '登录密码';
  $('password').placeholder = register ? '至少 8 个字符' : '请输入密码';
  $('loginHint').textContent = admin ? '使用本机管理员密码登录，查看全站审核记录。'
    : register ? '每个编号单独设置密码，请勿用真实密码。'
    : '首次使用请开通账号，编号范围 u0001 至 u0320。';
  $('enterLabel').classList.toggle('signup', register);
  $('enterLabel').textContent = admin ? '进入审核台' : register ? '开通并进入社群' : '进入社群';
  $('register').textContent = admin ? '返回学生登录' : register ? '已有账号？返回登录' : '首次使用？开通账号';
  message();
  message('', 'loginError');
}

function reveal(visible) {
  $('password').type = visible ? 'text' : 'password';
  $('reveal').innerHTML = icon(visible ? 'eye-off' : 'eye');
  $('reveal').setAttribute('aria-label', visible ? '隐藏密码' : '显示密码');
}

$('reveal').onclick = () => reveal($('password').type === 'password');
async function login(event) {
  event.preventDefault();
  message('', 'loginError');
  const body = {user_id: mode === 'admin' ? 'admin' : $('uid').value.trim(), password:$('password').value};
  if (mode !== 'admin' && body.user_id === 'admin') {
    message('请切换到管理员登录。', 'loginError');
    return;
  }
  if (!body.user_id || !body.password) {
    message('请填写账号和密码。', 'loginError');
    $(body.user_id ? 'password' : 'uid').focus();
    return;
  }
  if (mode === 'register' && Array.from(body.password.trim()).length < 8) {
    message('请设置至少 8 个字符的密码。', 'loginError');
    $('password').focus();
    return;
  }
  const controls = $('gate').querySelectorAll('button,input:not(:disabled)');
  controls.forEach(el => el.disabled = true);
  try {
    const {token: issued, ...user} = await api(mode === 'register' ? 'register' : 'login', body);
    token = issued;
    sessionStorage.setItem(storageKey, token);
    $('password').value = '';
    reveal(false);
    routeUser(user);
  } catch (e) {
    const denied = mode === 'admin' ? '管理员密码错误，请重试。' : '账号或密码错误。首次使用请先开通学生账号。';
    message(e.status === 401 ? denied : e.message, 'loginError');
  } finally {
    controls.forEach(el => el.disabled = false);
  }
}

function routeUser(user) {
  profile = user;
  const admin = user.role === 'admin';
  document.body.dataset.role = user.role;
  $('who').textContent = admin ? '管理员' : user.user_id;
  $('profile').textContent = user.name;
  $('identity').textContent = admin ? '管理员 · 全站审核' : [user.dept, user.user_id].filter(Boolean).join(' · ');
  $('menuBadge').textContent = $('initial').textContent = admin ? '管' : 'U';
  $('account').hidden = false;
  $('gate').hidden = true;
  $('nav').hidden = $('savedLink').hidden = $('mySaved').hidden = admin;
  route();
  stats();
}

function signOut(problem = '') {
  token = profile = null;
  sessionStorage.removeItem(storageKey);
  reader.leave();
  records.leave();
  reader.clear();
  records.clear();
  closeDialog();
  $('account').open = false;
  for (const a of document.querySelectorAll('a[aria-current]')) a.removeAttribute('aria-current');
  for (const id of ['profile','who','identity','initial','menuBadge','feedback']) $(id).replaceChildren();
  for (const id of ['account','nav','savedLink','reader','composePage','historyPage','reloadLogs','toast']) $(id).hidden = true;
  resetDraft();
  message('', 'postError');
  document.body.dataset.role = 'guest';
  document.body.dataset.view = view = 'login';
  history.replaceState(null, '', location.pathname);
  document.title = '课间见 · 校园社群';
  $('gate').hidden = false;
  setMode('student');
  message(problem, 'loginError');
  stats();
}

const phone = matchMedia('(max-width:720px)');
function placeControls() {
  // 手机将搜索框和刷新操作移到顶栏，仍是同一组 DOM 和事件。
  if (phone.matches) {
    $('searchBtn').after($('searchBox'), $('reloadLogs'));
  } else {
    $('limit').before($('searchBox'));
    $('refreshSlot').append($('reloadLogs'));
  }
}
placeControls();
phone.addEventListener('change', placeControls);

function route() {
  if (!profile) {
    setMode(location.hash === '#admin-login' ? 'admin' : 'student');
    return;
  }
  const admin = profile.role === 'admin';
  const hash = location.hash.slice(1);
  const pages = {saved:'我的收藏', feed:'推荐流', history:'审核记录', post:'发布'};
  // 兼容旧书签 #home 和 #mine。
  view = admin || hash === 'mine' ? 'history' : Object.hasOwn(pages, hash) ? hash : 'feed';
  if (hash !== view) history.replaceState(null, '', '#' + view);
  const reading = view === 'feed' || view === 'saved';
  document.body.dataset.view = view;
  document.title = (admin ? '全站审核' : pages[view]) + ' · 课间见';
  const historyTitle = admin ? heading('admin','全站审核') : heading('history','审核记录');
  $('historyTitle').innerHTML = historyTitle;
  $('mobileTitle').innerHTML = view === 'history' ? historyTitle : heading(view === 'saved' ? 'bookmarks' : view, pages[view]);
  $('account').open = false;
  closeDialog();
  message('', 'toast');
  message();
  reader.leave();
  records.leave();
  $('reader').hidden = !reading;
  $('composePage').hidden = view !== 'post';
  $('historyPage').hidden = $('reloadLogs').hidden = view !== 'history';
  for (const a of document.querySelectorAll('nav a, a[href="#saved"]')) {
    if (a.hash === '#' + view) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
  if (reading) reader.open(view === 'saved', profile.user_id);
  if (view === 'history') records.open(admin);
  if (view === 'post') countChars();
  else {
    $('feedback').replaceChildren();
    message('', 'postError');
  }
  window.scrollTo(0, 0);
}

function resetDraft() {
  $('postTitle').value = $('copy').value = '';
  picture.set();
  countChars();
}

function countChars() {
  const titleLength = Array.from($('postTitle').value).length;
  $('titleCount').textContent = titleLength + ' / 60';
  $('titleCount').classList.toggle('over', titleLength > 60);
  const size = Array.from($('copy').value).length;
  $('counter').textContent = size + ' / 1000';
  $('counter').classList.toggle('over', size > 1000);
}

function edit() {
  message('', 'postError');
  $('feedback').replaceChildren();
  countChars();
}

function setPublishing(busy) {
  publishing = busy;
  $('send').disabled = $('postTitle').disabled = $('copy').disabled = busy;
  picture.disable(busy);
  $('sendLabel').textContent = busy ? '正在审核…' : '提交审核';
}

function revise(record) {
  if (publishing || profile?.role !== 'student') return;
  const draft = $('copy').value;
  const subject = $('postTitle').value;
  const title = record.title || '';
  const text = record.body || record.text;
  const samePhoto = picture.matches(record.image_id);
  async function fill() {
    if (publishing) return;
    const session = token;
    setPublishing(true);
    try {
      if (!samePhoto) {
        const photo = record.image_id ? await api('attachments/' + record.image_id) : null;
        picture.set(photo, record.image_id);
      }
      $('postTitle').value = title;
      $('copy').value = text;
      edit();
      location.hash = 'post';
    } catch (err) {
      if (session === token) message('无法恢复原帖图片，请重试。');
    } finally {
      setPublishing(false);
    }
  }
  if ((draft || subject || picture.present) && (draft !== text || subject !== title || !samePhoto)) {
    confirmDraft(fill);
  } else fill();
}

async function publish(event) {
  event.preventDefault();
  if (publishing || profile?.role !== 'student') return;
  edit();
  const title = $('postTitle').value.trim();
  const text = $('copy').value.trim();
  if (Array.from(title).length > 60) {
    message('标题最多 60 个字符。', 'postError');
    $('postTitle').focus();
    return;
  }
  const size = Array.from(text).length;
  if (size < 4 || size > 1000) {
    message('请填写 4 至 1000 个字符的正文。', 'postError');
    $('copy').focus();
    return;
  }
  if (picture.busy) {
    message('正在读取图片，请预览后再提交。', 'postError');
    return;
  }
  const session = token;
  setPublishing(true);
  try {
    const image = await picture.encode();
    if (session !== token) return;
    const data = await api('publish', {title, text, image});
    records.afterSubmit(data.id);
    if (data.published) {
      resetDraft();
      reader.resetRanking();
      stats();
    } else picture.mark(data.image_id);
    const original = title ? title + '\n' + text : text;
    $('feedback').innerHTML = renderRecord({...data, ...data.audit, text:original});
    if (view === 'post') {
      $('feedback').scrollIntoView({block:'nearest'});
    } else {
      route();
      notice(data.published ? '已发布' : '未发布，请查看审核记录', !data.published);
    }
  } catch (err) {
    if (session !== token || err.name === 'AbortError') return;
    message(err.message, view === 'post' ? 'postError' : 'error');
  } finally {
    setPublishing(false);
  }
}

$('editor').onsubmit = publish;
$('postTitle').onkeydown = event => {
  if (event.key === 'Enter' && !event.isComposing) {
    event.preventDefault();
    $('copy').focus();
  }
};
$('postTitle').oninput = () => {
  const input = $('postTitle');
  if (input.value.includes('\n')) input.value = input.value.replace(/\n+/g,' ');
  edit();
};
$('copy').oninput = edit;
$('feedback').onclick = e => {
  if (e.target.closest('[data-edit]')) $('copy').focus();
};
$('student').onclick = () => { if (mode !== 'student') setMode('student'); };
$('admin').onclick = () => { if (mode !== 'admin') setMode('admin'); };
$('register').onclick = () => setMode(mode === 'student' ? 'register' : 'student');
$('login').onsubmit = login;
const deleting = new Set();
document.addEventListener('click', event => {
  const id = event.target.closest('[data-delete-post]')?.dataset.deletePost;
  if (!id || !profile || deleting.has(id)) return;
  confirmDelete(id, async () => {
    deleting.add(id);
    try {
      await api('posts/' + encodeURIComponent(id), null, 'DELETE');
      if (view === 'history') records.open(profile.role === 'admin');
      if (view === 'feed' || view === 'saved') reader.reload();
      stats();
      notice('帖子已删除');
    } catch (err) {
      if (err.name === 'AbortError' || !profile) return;
      if (err.status === 404) route();
      message(err.message);
    } finally {
      deleting.delete(id);
    }
  });
});

$('reloadLogs').onclick = () => { records.open(profile.role === 'admin'); stats(); };
$('logout').onclick = async () => {
  try { await api('logout', {}); signOut(); }
  catch (err) { if (profile) message(err.message); }
};
$('account').addEventListener('click', e => {
  if (e.target.closest('a')) $('account').open = false;
});
document.addEventListener('click', e => {
  if (!$('account').contains(e.target)) $('account').open = false;
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('account').open) {
    $('account').open = false;
    $('account').querySelector('summary').focus();
  }
});
$('account').addEventListener('focusout', e => {
  if (e.relatedTarget && !$('account').contains(e.relatedTarget)) $('account').open = false;
});
window.addEventListener('hashchange', route);
window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });

// 每个部件独立加载。某张图片缺失时，只保留该控件的文字和基础样式。
function useArtwork() {
  const root = document.documentElement;
  const contrast = matchMedia('(forced-colors: active)');
  const sync = () => root.classList.toggle('artwork', !contrast.matches);
  sync();
  contrast.addEventListener('change', sync);
  const names = [
    'title-story', 'title-info', 'title-evidence', 'title-account',
    'browse', 'keep-draft', 'replace-draft', 'retry', 'load-more', 'back', 'dismiss',
    'empty-saved', 'empty-search', 'empty-history',
    'brand', 'bookmark', 'title-feed', 'title-history', 'title-post', 'title-bookmarks', 'title-admin',
    'title-audit', 'why', 'note', 'roles', 'roles-admin', 'states', 'quick-post',
    'enter', 'enter-admin', 'enter-register', 'send', 'revise', 'filter', 'reset',
    'topic-pick', 'topic-club', 'topic-study', 'topic-trade', 'topic-more',
    'topic-pick-wide', 'topic-club-wide', 'key-on', 'key-off', 'brush', 'swoop',
    'home-caption', 'post-caption', 'history-caption', 'published', 'blocked', 'degraded', 'divider',
  ];
  for (const name of names) {
    const image = new Image();
    image.src = '/static/pieces/' + name + '.png';
    image.decode().then(() => root.classList.add('has-' + name))
      .catch(() => console.warn('界面素材不可用，已保留基础样式', name));
  }
}

async function init() {
  useArtwork();
  if (!token) {
    route();
    stats();
    return;
  }
  $('gate').hidden = true;
  try { routeUser(await api('me')); }
  catch (err) { if (token) signOut(err.message); }
}
init();
