import {photoMarkup} from './attachments.js';
import {keyAction} from './controls.js';
import {esc, icon, heading, deleteButton} from './feed.js';

export const labels = {normal:'正常', ad:'广告', abuse:'辱骂', privacy:'隐私'};
const errors = {
  transport_error:'审核服务连接失败', invalid_json:'返回格式错误', invalid_label:'分类无效',
  confidence_out_of_range:'置信度越界', invalid_evidence:'证据无效',
  empty_response:'审核服务未返回结果', missing_field:'缺少必需字段',
};

// Python 按 Unicode 码点计数。高亮、详情和命中条必须使用同一个校验结论。
function evidenceView(text, span, evidence) {
  const chars = Array.from(text);
  const [a, b] = Array.isArray(span) ? span : [];
  const plain = `<div class="full">${esc(text)}</div>`;
  if (!evidence && span == null) return {original:plain, position:'无', value:'无'};
  const verified = Array.isArray(span) && span.length === 2 &&
    Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b > a &&
    b <= chars.length && chars.slice(a, b).join('') === evidence;
  if (!verified) {
    return {
      original:plain + '<p class="warning">evidence_span 越界或与原文不符，请核查审核结果。</p>',
      position:'未通过校验', value:'未通过校验',
    };
  }
  const value = esc(evidence);
  return {
    valid:true, value, position:`[${a}, ${b})`,
    original:`<div class="full">${esc(chars.slice(0,a).join(''))}<mark class="ev">${value}</mark>${esc(chars.slice(b).join(''))}</div>`,
  };
}

export function auditFullText(text, span, evidence) {
  return evidenceView(text, span, evidence).original;
}

function stamp(value) {
  return new Date(value).toLocaleString('zh-CN', {
    year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit',
  });
}

export function recordState(r) {
  if (r.deleted_at) return 'removed';
  if (r.source === 'preset') return 'pass'; // 发布状态来自原始目录，与后续复核分开。
  return r.status === 'degraded' ? 'warn' : r.published ? 'pass' : 'stop';
}

function verdict(r) {
  const state = recordState(r);
  if (state === 'removed') return '<strong class="removedBadge">已删除</strong>';
  const text = {pass:'已发布', stop:'已拦截', warn:'审核异常 · 未发布'}[state];
  const status = state === 'warn'
    ? '<span class="statusTag warn">' + icon('info') + '审核异常</span> · 未发布'
    : `<span class="statusTag ${state}">${icon(state === 'pass' ? 'circle-check' : 'info')}${text}</span>`;
  return `<strong class="verdict" aria-label="${text}">${status}</strong>`;
}

function detailList(r, evidence) {
  const origin = r.source === 'preset'
    ? `<dt>原作者</dt><dd>${esc(r.author_id)}</dd><dt>帖子频道</dt><dd>${esc(r.category)}</dd>`
    : '';
  return `<dl class="auditDetails">
    ${origin}
    <dt>分类</dt><dd>${esc(labels[r.label] || r.label)} · ${esc(r.label)}</dd>
    <dt>置信度</dt><dd>${esc(r.confidence)}</dd>
    ${evidence.strip ? '' : `<dt>原文证据</dt><dd>${evidence.value}</dd>`}
    <dt>证据位置</dt><dd>${evidence.position}</dd>
    <dt>审核服务</dt><dd>${r.source === 'preset' ? '离线复核 · ' : ''}${r.status === 'degraded' ? '已降级' : '运行正常'} · ${esc(r.status)}</dd>
    <dt>尝试次数</dt><dd>${esc(r.attempts)}</dd>
    <dt>错误信息</dt><dd>${r.error ? esc((errors[r.error] || '审核异常') + ' · ' + r.error) : '无'}</dd>
    ${r.item_id ? `<dt>帖子编号</dt><dd>${esc(r.item_id)}</dd>` : ''}
  </dl>`;
}

function explanation(r, evidence) {
  if (r.deleted_at) return '帖子已删除，保留原始审核记录。';
  if (r.status === 'degraded') return '审核服务暂时不可用，帖子未公开。请稍后重试。';
  if (r.published) return '已加入推荐池，可在推荐流或审核记录中查看。';
  return `系统标记为${esc(labels[r.label] || '风险')}内容，未公开。${evidence.valid ? '请检查高亮片段' : '请核对原文'}，修改后再提交。`;
}

function action(r, admin) {
  if (r.deleted_at) return '';
  if (r.published) return `<button class="link" data-checked="${esc(r.id)}">查看帖子 ${icon('chevron-right')}</button>
    ${deleteButton(r.item_id)}`;
  if (admin) return '';
  return keyAction(r.id, '修改重发');
}

function reviewContent(r) {
  const evidence = evidenceView(r.text, r.evidence_span, r.evidence);
  evidence.strip = r.status === 'ok' && !r.published && evidence.valid
    ? `<div class="hit-strip">命中片段 <mark>${evidence.value}</mark></div>` : '';
  return evidence;
}

function recordMarker(r) {
  if (r.source === 'preset') {
    return `<div class="when presetMarker">${esc(r.item_id)} · ${esc(r.category)}</div>`;
  }
  const date = new Date(r.created_at);
  const today = date.toDateString() === new Date().toDateString();
  const shown = today ? date.toLocaleTimeString('zh-CN', {hour:'2-digit',minute:'2-digit',hour12:false}) : stamp(r.created_at);
  return `<time class="when${today ? '' : ' prior'}" title="${stamp(r.created_at)}" datetime="${esc(r.created_at)}">${shown}</time>`;
}

// 表单回执直接展示详情入口，历史记录还可以选中并对照右栏。
export function renderRecord(r, admin = false, inHistory = false) {
  const evidence = reviewContent(r);
  const id = esc(r.id);
  const preset = r.source === 'preset';
  return `<article class="receipt" data-row="${id}" ${r.title ? 'data-titled' : ''} data-verdict="${recordState(r)}" data-source="${preset ? 'preset' : 'submission'}">
    ${recordMarker(r)}
    <div class="slip">
    <div class="logHead">
      ${admin ? `<b>${esc(r.author_id)}</b>` : ''}
      ${verdict(r)}
      ${preset ? '<span class="tag other">预置帖</span>' : ''}${admin ? `<span>${esc(labels[r.label] || r.label)}</span>` : ''}
    </div>
    ${evidence.original}
    ${r.image_id ? `<div class="receiptPhoto">${photoMarkup(r.image_id,true)}<small>投稿图片 · 仅审核文字</small></div>` : ''}
    ${evidence.strip}
    ${inHistory ? `
      <div class="reviewActions">
        <button class="link" data-audit="${id}" aria-controls="audit">审核详情 ${icon('chevron-right')}</button>
        ${action(r, admin)}
      </div>` : `
      <p class="hint">${explanation(r, evidence)}</p>
      <details><summary>审核详情</summary>${detailList(r, evidence)}</details>
      <div class="reviewActions">
        <a class="link" href="#history">查看审核记录 →</a>
        ${r.published ? '<a class="link" href="#feed">返回推荐流 →</a>' : '<button class="link" data-edit>继续编辑 ›</button>'}
      </div>`}
    </div>
  </article>`;
}

export function renderAudit(r, admin, inline = false) {
  const evidence = reviewContent(r);
  const preset = r.source === 'preset';
  const note = r.deleted_at ? `<p class="hint">已于 ${stamp(r.deleted_at)} 删除，保留原始审核记录。</p>` : preset
    ? `<p class="presetReview">预置帖 · ${esc(r.item_id)} · ${esc(r.author_id)}<br>离线复核 · ${r.status === 'degraded' ? '异常' : esc(labels[r.label] || r.label)}。复核不改变原有公开状态。</p>`
    : admin ? '' : `<p class="hint">${explanation(r, evidence)}</p>`;
  const body = `${verdict(r)}<h3 class="originalLabel">原文内容</h3>${evidence.original}${evidence.strip}
    ${r.image_id ? `<figure class="work">${photoMarkup(r.image_id)}<figcaption>投稿图片 · 未进行图片内容审核</figcaption></figure>` : ''}
    ${note}
    <details class="technical" ${inline ? '' : 'open'}><summary>审核数据</summary>
      ${detailList(r, evidence)}
    </details>`;
  if (inline) return body + (r.published ? `<div class="postManage">${deleteButton(r.item_id)}</div>` : '');
  return `<div class="note reveal">
    <h2>${heading('audit','审核详情')}</h2>
    ${body}
    ${action(r, admin)}
  </div>`;
}

export function renderStats(s, source = 'all') {
  const scope = source === 'preset' ? '预置帖子' : source === 'submission' ? '用户投稿' : '全站记录';
  const percent = n => s.total ? (n * 100 / s.total).toFixed(1) + '%' : '—';
  const presets = s.presets ?? 0;
  const tiles = [
    [scope, s.total, s.authors + ' 位作者' + (s.deleted ? ' · 已删除 ' + s.deleted : ''), 'all'],
    ['已发布', s.published, `预置 ${presets} · 新发 ${s.published - presets}`, 'pass'],
    ['已拦截', s.blocked, '占全部 ' + percent(s.blocked), 'stop'],
    ['审核异常', s.degraded, '占全部 ' + percent(s.degraded), 'warn'],
  ];
  const reasons = Object.entries(s.errors).map(([code,n]) =>
    `<span>${esc(errors[code] || code)} · ${n} 次</span>`).join('');
  return `<div class="tiles">${tiles.map(([title,n,note,type]) =>
    `<div class="tile ${type}"><span>${title}</span><strong>${n}</strong><small>${note}</small></div>`).join('')}</div>
    <div class="breakdown">
      <h2>审核分类</h2>
      <div class="distribution" role="img" aria-label="各类占比">
        ${Object.entries(s.labels).map(([key,n]) => `<span class="${esc(key)}" style="flex-grow:${n}"></span>`).join('')}
      </div>
      <div class="legend">${Object.entries(s.labels).map(([key,n]) =>
        `<span><i class="${esc(key)}"></i>${esc(labels[key] || key)} <b>${n}</b></span>`).join('')}</div>
      ${reasons ? `<div class="legend causes"><b>降级原因</b>${reasons}</div>` : ''}
    </div>`;
}
