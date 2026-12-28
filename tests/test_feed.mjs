import assert from 'node:assert/strict';
import test from 'node:test';
import {renderPostCard} from '../app/static/feed.js';

const posts = {
  i0007: {title: '周末外拍', body: '图书馆集合', owner_id: 'u0100'},
  i0002: {title: '摄影赛征集'},
  i0020: {title: '建筑讲堂'},
};
const item = {
  item_id: 'i0007', title: '内容7', category: '社团活动', content_version: 0, score: 1.245,
  reason: '你互动过的《内容2》和《内容20》与《内容7》相似。',
  reason_basis: [
    {type: 'itemknn_similarity', source_item_id: 'i0002', source_title: '内容2',
     similarity: 0.645, contribution: 0.645},
    {type: 'itemknn_similarity', source_item_id: 'i0020', source_title: '内容20',
     similarity: 0.6, contribution: 0.6},
  ],
};

test('标题、正文、推荐理由和依据按 ID 对齐，保留原分数与来源', () => {
  const html = renderPostCard(item, posts);
  assert.match(html, /周末外拍/);
  assert.match(html, /图书馆集合/);
  assert.match(html, /用户0100/);
  assert.match(html, /《摄影赛征集》和《建筑讲堂》与《周末外拍》/);
  assert.doesNotMatch(html, /内容\d+/);
  assert.match(html, /i0002/);
  assert.match(html, /i0020/);
  assert.match(html, /1\.245/);
  assert.match(html, /0\.645/);
  assert.equal(item.title, '内容7');
});

test('用户投稿只显示原文，不改写原文里的占位名或执行 HTML', () => {
  const html = renderPostCard({...item, item_id: 'i0061', title: '聊聊《内容7》 & <b>秋游</b>',
    reason_basis: [{type: 'new_item_fallback', fallback_rule: 'new_item_priority', fallback_score: 1.25}],
  }, posts);
  assert.match(html, /聊聊《内容7》 &amp; &lt;b&gt;秋游&lt;\/b&gt;/);
  assert.doesNotMatch(html, /周末外拍|图书馆集合|<b>|用户0100/);
  assert.match(html, /new_item_priority/);
});

test('文案文件不可用时仍能呈现原始标题、理由和依据', () => {
  const html = renderPostCard(item, {});
  assert.ok(html.includes(item.reason));
  assert.match(html, /内容2 <span>i0002/);
  assert.doesNotMatch(html, /undefined|null/);
});

test('无历史用户保留原有回退说明，不编造交互来源', () => {
  const html = renderPostCard({...item, reason: '你还没有历史互动记录，暂按内容编号顺序推荐。',
    reason_basis: [{type: 'itemknn_similarity', source_item_id: null, source_title: null}],
  }, posts);
  assert.match(html, /你还没有历史互动记录/);
  assert.doesNotMatch(html, /undefined|null|摄影赛征集|建筑讲堂/);
});
