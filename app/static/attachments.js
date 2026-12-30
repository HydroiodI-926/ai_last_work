// 图片取自需登录的接口，不把凭据放进图片路径。离开卡片时释放临时地址。
export function registerPhotos(api) {
  customElements.define('post-photo', class extends HTMLElement {
    async connectedCallback() {
      const request = this.request = Symbol();
      const id = Number(this.dataset.id);
      const img = this.querySelector('img');
      if (!img || !Number.isSafeInteger(id) || id < 1) return;
      try {
        const blob = await api('attachments/' + id + (this.hasAttribute('small') ? '?thumbnail=true' : ''));
        if (this.request === request) img.src = this.url = URL.createObjectURL(blob);
      } catch {
        if (this.request === request) img.dispatchEvent(new Event('error'));
      }
    }
    disconnectedCallback() {
      this.request = null;
      if (this.url) URL.revokeObjectURL(this.url);
      this.url = null;
    }
  });
}

export function photoMarkup(id, small = false) {
  if (!Number.isSafeInteger(id) || id < 1) return '';
  return `<post-photo data-id="${id}"${small ? ' small' : ''}><img class="${small ? '' : 'hero'}" alt="投稿图片"></post-photo>`;
}

export function imageEditor(onEdit, onError) {
  const input = document.getElementById('imageInput');
  const choose = document.getElementById('chooseImage');
  const remove = document.getElementById('removeImage');
  const preview = document.getElementById('previewPhoto');
  let file = null, url = '', origin = null, selection = 0, pending = null;

  function set(next = null, id = null) {
    selection++;
    pending = null;
    if (url) URL.revokeObjectURL(url);
    file = next;
    origin = id;
    url = file ? URL.createObjectURL(file) : '';
    if (url) preview.src = url;
    else preview.removeAttribute('src');
    document.getElementById('imageName').textContent = file ? file.name || '原帖图片' : '';
    document.getElementById('imagePreview').hidden = !file;
    choose.querySelector('span').textContent = file ? '更换图片' : '添加图片';
    input.value = '';
  }

  async function select(files) {
    if (input.disabled || !files.length) return;
    const next = files[0];
    pending = null;
    const stamp = ++selection;
    input.value = '';
    if (files.length !== 1 || !['image/jpeg','image/png','image/webp'].includes(next.type)) {
      onError('请选择一张 JPG、PNG 或 WebP 图片。');
      return;
    }
    if (next.size > 5 * 1024 * 1024) {
      onError('图片不能超过 5 MB。');
      return;
    }
    pending = stamp;
    const temporary = URL.createObjectURL(next);
    const check = new Image();
    check.src = temporary;
    try {
      await check.decode();
      if (stamp !== selection) return;
      if (check.naturalWidth * check.naturalHeight > 20000000) {
        onError('图片超过 2000 万像素，请缩小后再上传。');
        return;
      }
      set(next);
      onEdit();
    } catch {
      if (stamp === selection) onError('图片无法打开，请换一张。');
    } finally {
      if (pending === stamp) pending = null;
      URL.revokeObjectURL(temporary);
    }
  }

  choose.onclick = () => input.click();
  input.onchange = () => select(Array.from(input.files));
  remove.onclick = () => { set(); onEdit(); choose.focus(); };
  const paper = document.querySelector('#editor .paper');
  paper.ondragover = e => { if (e.dataTransfer.types.includes('Files')) e.preventDefault(); };
  paper.ondrop = e => {
    if (!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
    select(Array.from(e.dataTransfer.files));
  };

  return {
    set,
    get present() { return !!file; },
    get busy() { return pending !== null; },
    matches(id) { return file ? id != null && origin === id : !id; },
    mark(id) { origin = id; },
    disable(value) { input.disabled = remove.disabled = choose.disabled = value; },
    encode() {
      if (!file) return null;
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.onerror = () => reject(new Error('无法读取所选图片，请重新选择。'));
        reader.readAsDataURL(file);
      });
    }
  };
}
