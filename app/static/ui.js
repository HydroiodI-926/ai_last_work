import {heading} from './controls.js';

export const $ = id => document.getElementById(id);

export function message(text = '', id = 'error') {
  $(id).textContent = text;
  $(id).hidden = !text;
}

let timer;
export function notice(text, warning = false) {
  clearTimeout(timer);
  $('toast').classList.toggle('caution', warning);
  message(text, 'toast');
  timer = setTimeout(() => message('', 'toast'), 2200);
}

const dialog = $('detail');
const body = $('detailBody');
const titles = {
  story:'帖子详情', evidence:'推荐依据', agenda:'社团日程', photos:'校园影像',
  audit:'审核详情', draft:'替换当前草稿？',
};
const trail = [];
let replaceDraft = null;

function showPanel(kind, content) {
  dialog.dataset.panel = kind;
  $('detailTitle').innerHTML = heading(kind, titles[kind]);
  $('back').hidden = !trail.length;
  if (typeof content === 'string') body.innerHTML = content;
  else body.replaceChildren(content);
  if (!dialog.open) dialog.showModal();
  body.scrollTop = 0;
  $('detailTitle').focus({preventScroll:true});
}

// 只保留当前弹窗链路，连同列表的展开状态一起还原。关闭或退出时释放全部内容。
export function openDialog(kind, content) {
  if (dialog.open) {
    const previous = {
      kind:dialog.dataset.panel, content:document.createDocumentFragment(),
      scroll:body.scrollTop, focus:document.activeElement,
    };
    previous.content.append(...body.childNodes);
    trail.push(previous);
  }
  showPanel(kind, content);
}

$('back').onclick = () => {
  const previous = trail.pop();
  if (!previous) return;
  showPanel(previous.kind, previous.content);
  body.scrollTop = previous.scroll;
  if (body.contains(previous.focus)) previous.focus.focus({preventScroll:true});
};

export function closeDialog() {
  if (dialog.open) dialog.close();
  trail.length = 0;
  replaceDraft = null;
  body.replaceChildren();
  $('detailTitle').textContent = '';
  $('back').hidden = true;
}

export function confirmDraft(onReplace) {
  openDialog('draft', `
    <p id="draftMessage">编辑框里还有未提交的文字。换成这条投稿的原文后，当前草稿会被覆盖。</p>
    <div class="draftChoices">
      <button class="key" id="keepDraft">保留草稿</button>
      <button class="primary" id="replaceDraft">替换草稿</button>
    </div>`);
  replaceDraft = onReplace;
  $('keepDraft').focus();
}

body.addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button || !replaceDraft) return;
  if (button.id === 'keepDraft') closeDialog();
  if (button.id === 'replaceDraft') {
    const apply = replaceDraft;
    closeDialog();
    apply();
  }
});

$('close').onclick = closeDialog;
dialog.oncancel = event => {
  event.preventDefault();
  closeDialog();
};
dialog.onclick = event => {
  if (event.target !== dialog) return;
  const box = dialog.getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right ||
      event.clientY < box.top || event.clientY > box.bottom) closeDialog();
};

// 图片不可用时不保留大块破图占位。帖子、证据和署名仍可阅读。
document.addEventListener('error', event => {
  const img = event.target;
  if (!(img instanceof HTMLImageElement)) return;
  if (img.matches('.photo img')) img.closest('.photo').remove();
  if (img.matches('img.hero')) {
    img.hidden = true;
    const note = document.createElement('p');
    note.className = 'warning';
    note.textContent = '图片暂时无法显示';
    img.after(note);
  }
}, true);

// 在首屏播放前读取偏好。系统要求减少动效时，保留用户先前的选择。
const motionToggle = $('noMotion');
const systemMotion = matchMedia('(prefers-reduced-motion: reduce)');
const motionKey = 'campus.reduceMotion';
let reduce = false;
try { reduce = localStorage.getItem(motionKey) === '1'; }
catch { /* 浏览器禁用存储时，偏好在当前页面内生效。 */ }

function syncMotion() {
  const disabled = systemMotion.matches || reduce;
  motionToggle.checked = disabled;
  motionToggle.disabled = systemMotion.matches;
  motionToggle.parentElement.title = systemMotion.matches ? '已跟随系统减少动效' : '';
  document.documentElement.classList.toggle('reduce', disabled);
}

function changeMotion() {
  syncMotion();
  // 恢复动效时结束当前已显示元素的入场动画，下次交互正常播放。
  if (!motionToggle.checked) {
    for (const animation of document.getAnimations()) {
      if (animation instanceof CSSAnimation) animation.finish();
    }
  }
}

motionToggle.onchange = () => {
  reduce = motionToggle.checked;
  try { localStorage.setItem(motionKey, reduce ? '1' : '0'); }
  catch { /* 继续使用当前页的偏好。 */ }
  changeMotion();
};
systemMotion.addEventListener('change', changeMotion);
syncMotion();
