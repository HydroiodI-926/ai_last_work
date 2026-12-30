import {$} from './ui.js';
import {esc} from './feed.js';
import {auditFullText, labels} from './records.js';
import {panelState, retryState} from './controls.js';

const name = value => esc(labels[value] || value || '未标注');
const differs = r => r.status === 'ok' && r.label !== r.prediction;
const disagree = r => r.annotator_a && r.annotator_b && r.annotator_a !== r.annotator_b;

const comparisons = {
  different: differs,
  miss: r => differs(r) && r.prediction === 'normal',
  extra: r => differs(r) && r.label === 'normal',
  cross: r => differs(r) && r.label !== 'normal' && r.prediction !== 'normal',
  disagree,
};

function card(row) {
  const blind = row.sampled
    ? `<span class="blindResult">盲标 A · ${name(row.annotator_a)}　B · ${name(row.annotator_b)}</span>` : '';
  const result = row.status === 'ok' ? name(row.prediction) : '复核异常';
  return `<article class="corpusRow">
    <div class="corpusMeta"><b>${esc(row.text_id)}</b><span>${esc(row.label_source)}</span>${blind}</div>
    ${auditFullText(row.text, row.evidence_span, row.evidence)}
    <div class="pair"><span>原标签 · ${name(row.label)}</span>
      <span>离线规则 · ${result}</span>
      ${differs(row) ? '<b>与原标签不同</b>' : ''}
      ${disagree(row) ? '<b>盲标有分歧</b>' : ''}
    </div></article>`;
}

export function createCorpus(api) {
  let rows = [], sequence = 0, limit = 20;
  function render() {
    const scope = rows.filter(r => (!$('sample').value || r.sampled) &&
      (!$('textGroup').value || r.label_source === $('textGroup').value));
    const tiles = [
      ['群消息', scope.length, 'all'],
      ['原标签为风险', scope.filter(r => r.label !== 'normal').length, 'stop'],
      ['规则标记风险', scope.filter(r => r.status === 'ok' && r.prediction !== 'normal').length, 'warn'],
      ['规则与原标签不同', scope.filter(differs).length, 'all'],
    ];
    $('corpusSummary').innerHTML = `<div class="tiles">${tiles.map(([title,n,style]) =>
      `<div class="tile ${style}"><span>${title}</span><strong>${n}</strong></div>`).join('')}</div>
      <p class="corpusNote">D2 群消息来自 texts.csv，独立于推荐流。groupA / groupB 是标签来源。箭头表示原标签 → 离线规则。</p>`;
    const query = $('textQuery').value.trim().toLowerCase();
    const label = $('textLabel').value, match = $('comparison').value;
    const results = scope.filter(row => (!label || row.label === label) &&
      (!match || comparisons[match](row)) &&
      (!query || [row.text_id, row.text].some(v => v.toLowerCase().includes(query))));
    $('matches').textContent = `找到 ${results.length} 条 · 已显示 ${Math.min(limit,results.length)} 条`;
    $('examples').innerHTML = results.slice(0,limit).map(card).join('') ||
      panelState('search','没有匹配的群消息','试试其他关键词或重置筛选条件。');
    $('moreTexts').hidden = results.length <= limit;
  }

  function filter(){ limit = 20; render(); }
  function reset() {
    for (const input of $('corpusFilters').querySelectorAll('input,select')) input.value = '';
    limit = 20;
  }
  async function load() {
    const current = ++sequence;
    $('corpusFilters').hidden = $('moreTexts').hidden = true;
    $('corpusSummary').replaceChildren();
    $('matches').textContent = '';
    $('examples').innerHTML = panelState('loading','正在核对标注语料…');
    try {
      const response = await api('admin/corpus');
      if (current !== sequence) return;
      rows = response;
      $('corpusFilters').hidden = false;
      filter();
    } catch {
      if (current === sequence) $('examples').innerHTML = retryState('标注语料');
    }
  }
  $('corpusFilters').oninput = filter;
  $('resetCorpus').onclick = () => { reset(); render(); };
  $('moreTexts').onclick = () => { limit += 20; render(); };
  $('corpus').onclick = e => { if (e.target.closest('[data-retry]')) load(); };
  return {
    load,
    clear() {
      sequence++;
      rows = [];
      reset();
      $('examples').replaceChildren();
      $('corpusSummary').replaceChildren();
      $('matches').textContent = '';
    },
  };
}
