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
  timer = setTimeout(() => message('', 'toast'), 4400);
}

const dialog = $('detail');
const body = $('detailBody');
const titles = {
  story:'帖子详情', evidence:'推荐依据', delete:'删除帖子？',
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
    <p id="draftMessage">当前草稿还没有提交。替换后，将恢复原帖的标题、正文和图片。</p>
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

export function confirmDelete(itemId, onConfirm) {
  openDialog('delete', `
    <p class="deleteMessage">删除 <strong id="deleteId"></strong> 后，帖子会从推荐流、搜索和所有人的收藏中移除。作者和管理员仍可查看审核记录。</p>
    <div class="deleteChoices">
      <button type="button" class="key" id="cancelDelete">取消</button>
      <button type="button" id="confirmDelete">确认删除</button>
    </div>`);
  $('deleteId').textContent = itemId;
  $('cancelDelete').onclick = () => {
    if (trail.length) $('back').click();
    else closeDialog();
  };
  $('confirmDelete').onclick = () => {
    closeDialog();
    onConfirm();
  };
  $('cancelDelete').focus();
}
