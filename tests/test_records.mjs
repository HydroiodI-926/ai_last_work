import {test} from 'node:test';
import assert from 'node:assert/strict';
import {auditFullText, renderRecord, renderStats, renderAudit} from '../app/static/records.js';
import {renderPostCard, renderPostDetail, selectPosts, renderWhy} from '../app/static/feed.js';
import {readFileSync, existsSync} from 'node:fs';
import {channelKey, heading} from '../app/static/controls.js';

test('按后端码点定位证据，表情不影响高亮，用户内容仍为纯文本', () => {
  const html = auditFullText('📚资料代写<b>', [3,5], '代写');
  assert.ok(html.includes('📚资料<mark class="ev">代写</mark>&lt;b&gt;'));
  assert.doesNotMatch(html, /<b>/);
  for (const span of [[-1,1], [0,3], [5,7], null]) {
    const bad = auditFullText('禁止代写', span, '代写');
    assert.match(bad, /越界或与原文不符/);
    assert.doesNotMatch(bad, /<mark/);
  }
});

test('分类正常但已降级也不得标为已发布，技术信息可展开', () => {
  const record = {
    author_id: 'u0025', text: '图书馆自习', label: 'normal', confidence: 0.62,
    evidence: '', evidence_span: null, status: 'degraded', error: 'transport_error',
    published: false, attempts: 3, created_at:'2026-10-01T01:01:01Z',
  };
  const html = renderRecord(record);
  assert.match(html, /审核异常 · 未发布/);
  assert.match(html, /transport_error/);
  assert.match(html, /<details>/);
  assert.doesNotMatch(html, /已发布|u0025/);
  assert.match(renderRecord(record, true), /u0025/);
});

test('审核统计无分母时不显示虚假百分比', () => {
  const html = renderStats({total:0, authors:0, published:0, blocked:0, degraded:0, labels:{}, errors:{}});
  assert.doesNotMatch(html, /NaN|Infinity|undefined|0%/);
});

test('动态作者及后续新增的依据类型可以安全展示', () => {
  const html = renderPostCard({title:'课后自习', owner_id:'u0025', item_id:'i0061',
    reason:'新依据', reason_basis:[{type:'example', note:'<示例>'}]}, {});
  assert.match(html, /用户0025/);
  assert.match(html, /example/);
  assert.match(html, /查看推荐依据/);
  assert.doesNotMatch(html, /按内容编号排序/);
  assert.match(html, /&lt;示例&gt;/);
  assert.doesNotMatch(html, /<示例>/);
});

test('搜索按标题、正文及作者筛选，不改变原始顺序', () => {
  const posts = {i0007:{title:'摄影协会周末校园外拍招募',body:'银杏道集合'}};
  const list = [
    {item_id:'i0007',category:'社团活动',owner_id:'u0100'},
    {item_id:'i0061',category:'用户投稿',title:'银杏道跑步',owner_id:'u0025'},
  ];
  assert.deepEqual(selectPosts(list,posts,'银杏道','全部'), list);
  assert.deepEqual(selectPosts(list,posts,'银杏道','用户投稿'), list.slice(1));
  assert.deepEqual(selectPosts(list,posts,'摄影','社团活动'), list.slice(0,1));
  assert.deepEqual(selectPosts(list,posts,'U0025','全部'), list.slice(1));
  assert.deepEqual(selectPosts(list,posts,'摄影','讲座信息'), []);
});

test('照片有来源和本地文件，素材不可用时仍显示正文', () => {
  const base = new URL('../app/static/', import.meta.url);
  const credits = JSON.parse(readFileSync(new URL('photos/credits.json',base)));
  const posts = JSON.parse(readFileSync(new URL('posts.json',base)));
  for (const [key, credit] of Object.entries(credits)) {
    assert.ok(credit.author && credit.device && credit.published);
    assert.ok(credit.source.startsWith('https://unsplash.com/photos/'));
    assert.ok(existsSync(new URL('photos/' + key + '.jpg',base)));
  }
  const item = {item_id:'i0007', category:'社团活动'};
  const illustrated = renderPostCard(item,posts,{credits, saved:true});
  const fallback = renderPostCard(item,posts,{});
  assert.ok(illustrated.includes('/static/photos/camera.jpg'));
  assert.ok(illustrated.includes('取消收藏'));
  assert.ok(!fallback.includes('<img'));
  assert.ok(fallback.includes(posts.i0007.body));
});

test('修改重发只在本人的未发布历史出现', () => {
  const row = {
    id: 18, author_id: 'u0025', text: '寻人代写期末报告', label: 'ad',
    evidence: '代写', evidence_span: [2,4], status: 'ok', published: false,
    confidence: 0.96, attempts:1, created_at:'2026-12-30T11:12:00Z',
  };
  assert.match(renderRecord(row, false, true), /data-revise="18"/);
  assert.match(renderRecord({...row,status:'degraded'}, false, true), /修改重发/);
  assert.doesNotMatch(renderRecord(row), /修改重发/);
  assert.doesNotMatch(renderRecord(row, true, true), /修改重发/);
  assert.doesNotMatch(renderRecord({...row,published:true}, false, true), /修改重发/);
});

test('每个频道有本地图标，关闭图片加载仍能展开推荐来源', () => {
  const svg = readFileSync(new URL('../app/static/channels.svg', import.meta.url),'utf8');
  for (const symbol of ['recommend','study','club','trade','more','lost','talk','pen','all']) {
    assert.ok(svg.includes('<symbol id="' + symbol + '"'));
  }
  const card = renderPostCard({
    item_id:'i0007', title:'内容7', category:'社团活动', score:1,
    reason:'测试依据', reason_basis:[{type:'itemknn_similarity', source_item_id:'i0022',
      source_title:'话剧排练', similarity:1, contribution:1}],
  }, {i0007:{title:'校园外拍',body:'周六在图书馆集合'}}, {featured:true});
  assert.doesNotMatch(card, /<img/);
  assert.match(card, /周六在图书馆集合/);
  assert.match(card, /channels\.svg#club/);
  assert.match(card, /为什么推荐/);
  assert.match(card, /话剧排练/);
  assert.match(card, /贡献值 1/);
});

test('推荐摘要按接口来源绘制，零贡献和新内容不虚构相似度', () => {
  const row = {item_id:'i0007', title:'内容7', score:1.2, reason:'有 2 条依据'};
  const posts = {i0007:{title:'周末外拍'}, i0001:{title:'图书馆 & 湖畔'}};
  const sources = [
    {type:'itemknn_similarity', source_item_id:'i0001', similarity:0.7, contribution:0.7},
    {type:'itemknn_similarity', source_item_id:'i0002', similarity:0.5, contribution:0.5},
  ];
  const side = renderWhy({...row, reason_basis:sources}, posts);
  assert.match(side, /图书馆 &amp; 湖畔/);
  assert.match(side, /0\.7000/);
  assert.match(side, /查看全部 2 条依据/);
  assert.doesNotMatch(side, /undefined|内容7/);
  for (const basis of [
    {...sources[0],similarity:0,contribution:0}, {...sources[0],source_item_id:null},
    {type:'new_item_fallback',source_item_id:'i0001',fallback_score:1.25},
    {type:'new_rule',source_item_id:'i0001',similarity:1},
  ]) {
    const html = renderWhy({...row,reason_basis:[basis]}, posts);
    assert.doesNotMatch(html, /最高相似度|class="bar"/);
  }
  assert.doesNotMatch(renderWhy(row,posts), /为什么推荐|最高相似度/);
});

test('列表与详情使用同一份原始证据，拦截原因中的 HTML 不执行', () => {
  const r = {id:13,text:'📚<b>代写</b>',evidence:'代写',evidence_span:[4,6],
    status:'ok',published:false,author_id:'u0025',created_at:'2026-12-29T02:20:30Z',
    label:'ad',confidence:0.93,attempts:1};
  for (const html of [renderRecord(r,false,true),renderAudit(r,false),renderAudit(r,true,true)]) {
    assert.match(html,/&lt;b&gt;<mark class="ev">代写<\/mark>&lt;\/b&gt;/);
    assert.doesNotMatch(html,/<b>代写/);
  }
  assert.match(renderAudit(r,false),/\[4, 6\)/);
  assert.doesNotMatch(renderAudit(r,true),/data-revise/);
});

test('公用组件直接排印文字，保留原生按钮和无障碍名称', () => {
  const base = new URL('../app/static/',import.meta.url);
  const button = channelKey(['课程资料','课程','study'], 2);
  assert.match(button, /<button type="button"/);
  assert.match(button, /aria-label="课程资料"/);
  assert.match(button, /class="short">课程<\/span>/);
  assert.match(heading('feed','推荐流'), /<span>推荐流<\/span>/);
  const row = {id:12, text:'样例', status:'ok', published:false, created_at:'2026-12-29T01:10:00Z'};
  const html = renderRecord(row,false,true);
  assert.match(html, /data-revise="12"><span>修改重发<\/span>/);
  assert.doesNotMatch(html + button, /labels\.svg|<canvas|data:image/);
  const css = readFileSync(new URL('controls.css',base),'utf8');
  assert.match(css, /font-display:\s*swap/);
  for (const [,file] of css.matchAll(/url\(["']\/static\/([^"']+)["']\)/g)) {
    assert.ok(existsSync(new URL(file,base)), file);
  }
});

test('固定键面只使用本地图片，交互与可变文案保留原生控件', () => {
  const base = new URL('../app/static/', import.meta.url);
  const css = readFileSync(new URL('pieces.css', base), 'utf8');
  const parts = [...css.matchAll(/url\(["']\/static\/pieces\/([^"']+\.png)["']\)/g)].map(m => m[1]);
  for (const key of ['enter', 'enter-admin', 'enter-register', 'send', 'revise', 'roles', 'roles-admin',
    'states', 'topic-pick', 'topic-study', 'title-bookmarks', 'title-admin', 'title-audit',
    'title-story', 'title-evidence', 'title-account', 'title-info',
    'keep-draft', 'replace-draft', 'dismiss', 'back', 'empty-search', 'empty-saved',
    'empty-history', 'retry', 'browse', 'load-more']) {
    assert.ok(parts.includes(key + '.png'), key);
  }
  for (const name of new Set(parts)) {
    const buffer = readFileSync(new URL('pieces/' + name, base));
    assert.equal(buffer.toString('ascii', 1, 4), 'PNG');
    assert.ok(buffer.readUInt32BE(16) > 0 && buffer.readUInt32BE(20) > 0);
  }
  assert.match(css, /#enter\[data-mode=student\]/);
  assert.match(css, /#enter\[data-mode=admin\]/);
  assert.match(css, /#enter\[data-mode=register\]/);
  assert.match(css, /#send:enabled/);
  const page = readFileSync(new URL('index.html', base), 'utf8');
  for (const [,key] of css.matchAll(/url\(#([\w-]+)\)/g)) {
    assert.ok(page.includes('<filter id="' + key + '"'), key);
  }
  const script = readFileSync(new URL('community.js', base), 'utf8');
  for (const [,name] of css.matchAll(/\.has-([\w-]+)/g)) {
    assert.ok(script.includes("'" + name + "'"), name + ' 缺少解码检查');
  }
});

test('无效证据只给出核查提示，所有视图同步撤下高亮和命中标签', () => {
  const item = {id:19, text:'📚资料代写', label:'ad', status:'ok', published:false,
    evidence:'代写', confidence:0.81, attempts:1, created_at:'2026-12-29T02:20:30Z'};
  for (const span of [null, [1,3], [3,6], [3,5,6], ['3',5], [0,0], {start:3,end:5}]) {
    const row = {...item, evidence_span:span};
    const views = [renderRecord(row), renderRecord(row,false,true), renderAudit(row),
      renderAudit(row,false,true), renderAudit(row,true,true)];
    for (const html of views) {
      assert.match(html, /📚资料代写/);
      assert.match(html, /越界或与原文不符/);
      assert.doesNotMatch(html, /<mark|命中片段|检查高亮/);
    }
    assert.match(renderAudit(row), /证据位置<\/dt><dd>未通过校验/);
  }
});

test('展示的相似度保留四位小数，展开后仍能核对原始贡献值', () => {
  const card = renderPostCard({item_id:'i0007',title:'摄影',reason:'历史互动',score:0.987654,
    reason_basis:[{type:'itemknn_similarity',source_item_id:'i0002',source_title:'摄影作品',
      similarity:0.6466457,contribution:0.987654}]}, {});
  assert.match(card, /<strong>0\.6466<\/strong>/);
  assert.match(card, /核对数值/);
  assert.match(card, /相似度 0\.6466457 · 贡献值 0\.987654/);
});

test('预置帖保留公开状态、原始作者和真实复核证据，不虚构投稿日期', () => {
  const item = {id:-7, item_id:'i0007', source:'preset', author_id:'u0100', category:'社团活动',
    text:'摄影招募\n请勿代写', label:'ad', confidence:0.62, evidence:'代写', evidence_span:[7,9],
    status:'ok', published:true, created_at:null, attempts:1};
  const row = renderRecord(item,true,true);
  assert.match(row,/i0007 · 社团活动/);
  assert.match(row,/预置帖/);
  assert.match(row,/已发布/);
  assert.doesNotMatch(row,/1970|datetime=|data-revise/);
  const detail = renderAudit(item,false,true);
  assert.match(detail,/离线复核/);
  assert.match(detail,/u0100/);
  assert.match(detail,/请勿<mark class="ev">代写/);
  assert.doesNotMatch(detail,/已拦截|修改重发/);
  const stats = renderStats({total:61,authors:53,published:60,presets:60,blocked:1,degraded:0,labels:{},errors:{}});
  assert.match(stats,/预置 60 · 新发 0/);
  assert.doesNotMatch(stats,/通过率/);
});

test('新投稿的标题与正文分别显示，按正文也能找到，图片只引用服务器编号', () => {
  const row = {item_id:'i0061', owner_id:'u0025', category:'用户投稿', image_id:17,
    title:'周六 <慢跑>', body:'约在图书馆集合。\n银杏道 & 操场。'};
  assert.deepEqual(selectPosts([row],{},'银杏道','全部'),[row]);
  assert.deepEqual(selectPosts([row],{},'慢跑','用户投稿'),[row]);
  const card = renderPostCard(row,{});
  const detail = renderPostDetail(row);
  assert.match(card,/周六 &lt;慢跑&gt;/);
  assert.match(card,/class="body">约在图书馆集合/);
  assert.match(card,/<post-photo data-id="17" small/);
  assert.match(detail,/<h3>周六 &lt;慢跑&gt;<\/h3>/);
  assert.match(detail,/银杏道 &amp; 操场/);
  assert.match(detail,/<post-photo data-id="17">/);
  assert.doesNotMatch(card+detail,/data:image|<慢跑>|Unsplash/);
  assert.doesNotMatch(renderPostCard({...row,image_id:'17" onclick="x'},{}),/post-photo|onclick/);
});

test('推荐依据按来源区分个性化、新帖优先和无历史回退', () => {
  const row = {item_id:'i0007',title:'活动安排',category:'社团活动',score:1};
  for (const [basis,method] of [
    [{type:'itemknn_similarity',similarity:0.5,contribution:0.5,source_item_id:'i0002'},'ItemKNN'],
    [{type:'new_item_fallback',fallback_score:1,fallback_rule:'new_item_priority'},'新帖优先'],
    [{type:'itemknn_similarity',source_item_id:null,similarity:0,contribution:0},'按编号排序']
  ]) {
    const item = {...row,reason_basis:[basis]};
    for (const html of [renderWhy(item,{}),renderPostCard(item,{})]) {
      assert.ok(html.includes('class="rankMethod">'+method));
    }
  }
});

test('管理员统计标题区分全站、预置帖子和用户投稿', () => {
  const counts = {total:2,authors:1,published:1,presets:0,blocked:1,degraded:0,labels:{},errors:{}};
  for (const [source,expected] of [['all','全站记录'],['submission','用户投稿'],['preset','预置帖子']]) {
    const html = renderStats(counts, source);
    assert.ok(html.includes('<span>' + expected + '</span><strong>2</strong>'));
  }
});
