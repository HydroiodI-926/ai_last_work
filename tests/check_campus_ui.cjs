// 可选的浏览器回归测试。启动临时内存实例，不读取本机演示库或管理员密码。
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {randomUUID} = require('node:crypto');
const path = require('node:path');
const {chromium} = require('playwright');

const password = randomUUID();
const adminPassword = randomUUID();
const server = spawn(process.env.CAMPUS_PYTHON || 'python', [
  '-B', '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '0', '--no-access-log',
], {
  cwd:path.resolve(__dirname, '..'), windowsHide:true,
  env:{...process.env, APP_AUTH_MODE:'strict', LLM_BACKEND:'mock', PERF_SERVER_LOG:'',
    APP_DB_PATH:':memory:', APP_ADMIN_PASSWORD:adminPassword},
});

function listening() {
  return new Promise((resolve, reject) => {
    let log = '';
    const timer = setTimeout(() => reject(new Error('启动超时 ' + log)), 20000);
    server.stderr.on('data', chunk => {
      log += chunk.toString();
      const m = log.match(/Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/);
      if (m) { clearTimeout(timer); resolve(m[1] + '/'); }
    });
    server.once('error', e => { clearTimeout(timer); reject(e); });
    server.once('exit', () => { clearTimeout(timer); reject(new Error(log)); });
  });
}

const widths = [
  [1920,1080],[1536,864],[1440,900],[1366,768],[1280,720],[1081,740],[1024,768],
  [842,768],[768,1024],[720,900],[390,844],[375,812],[320,700],[219,738],
];
let checked = 0;
async function measure(page, name) {
  const positions = [];
  for (const [width,height] of widths) {
    await page.setViewportSize({width,height});
    const stats = await page.evaluate(async () => {
      await document.fonts.ready;
      await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      const bottom = document.querySelector('#nav').getBoundingClientRect();
      const end = bottom.y > innerHeight/2 ? bottom.top : innerHeight;
      const complete = [...document.querySelectorAll('.story')].filter(el =>
        el.offsetHeight > 0 && el.getBoundingClientRect().bottom <= end).length;
      const controls = ['.roles','#password','#enter'].map(selector => {
        const r = document.querySelector(selector).getBoundingClientRect();
        return [r.top,r.width,r.height].map(Math.round);
      });
      const clipped = [...document.querySelectorAll(
        '#detail[open],#detail[open] #detailBody,#detail[open] .dialogTop,#account[open] .menu,.empty'
      )].find(el => el.clientWidth && el.scrollWidth > el.clientWidth + 1);
      return {overflow:document.documentElement.scrollWidth - innerWidth, complete, controls,
        clipped:clipped?.id || clipped?.className};
    });
    assert.ok(stats.overflow <= 0, name + ' 横向溢出，宽度 ' + width);
    assert.ok(!stats.clipped, name + ' 内部溢出 ' + stats.clipped + '，宽度 ' + width);
    checked++;
    if (name === 'feed' && width >= 1280) {
      console.log(width + '×' + height, stats.complete, '条完整帖子');
    }
    positions.push(stats.controls);
  }
  return positions;
}

// 主页面没有滚动条溢出时，内部菜单和对话框仍可能裁掉内容。
async function inspectPanels(p) {
  const phone = {width:375,height:640};
  await p.setViewportSize(phone);
  await p.click('#account summary');
  await measure(p,'account');
  await p.setViewportSize(phone);
  await p.click('#mySaved');
  await p.waitForSelector('#list .empty-saved');
  await measure(p,'no-bookmarks');
  await p.click('#list .stateAction');
  await p.waitForSelector('body[data-view=feed] #list .story');
  await p.setViewportSize(phone);
  await p.click('#searchBtn');
  await p.fill('#query','空搜索000000');
  await measure(p,'no-results');
  await p.setViewportSize(phone);
  await p.click('[data-clear]');
  assert.equal(await p.inputValue('#query'),'');
  await p.click('#searchBtn');
  await p.click('[data-topic="为你推荐"]');

  assert.equal(await p.locator('#agenda,#gallery,#noMotion').count(),0);
  await p.click('.story[data-id=i0007] .headline');
  await measure(p,'story');
  await p.setViewportSize(phone);
  const proof = p.locator('#detail [data-all]');
  await proof.scrollIntoViewIfNeeded();
  const scroll = await p.locator('#detailBody').evaluate(el => el.scrollTop);
  await proof.click();
  await p.waitForSelector('#detail .basis');
  assert.equal(await p.evaluate(() => document.activeElement.id),'detailTitle');
  const count = await p.locator('#detail .basis li').count();
  assert.ok(count > 3);
  assert.match(await p.innerText('.evidenceSummary'), new RegExp(count + ' 条依据'));
  await p.locator('#detail .basis summary').first().click();
  assert.match(await p.locator('#detail .basis details[open]').innerText(), /贡献值/);
  await measure(p,'evidence');
  await p.setViewportSize(phone);
  assert.ok(await p.locator('#detailBody').evaluate(el => {
    el.scrollTop = el.scrollHeight;
    const close = document.getElementById('close').getBoundingClientRect();
    return el.scrollTop > 0 && close.top >= 0 && close.bottom <= el.getBoundingClientRect().top;
  }));
  await p.click('#back');
  assert.ok(await proof.evaluate(el => document.activeElement === el));
  assert.equal(await p.locator('#detailBody').evaluate(el => el.scrollTop), scroll);
  assert.equal(await p.locator('#detail [data-delete-post]').count(),0);
  await p.keyboard.press('Escape');
  assert.ok(await p.locator('.story[data-id=i0007] .headline').evaluate(el => el === document.activeElement));
  await p.route('**/photos/camera.jpg', route => route.abort());
  await p.click('.story[data-id=i0007] .headline');
  await p.waitForSelector('#detail .warning');
  assert.match(await p.innerText('#detail .full'), /图书馆门口集合/);
  await p.unroute('**/photos/camera.jpg');
  await p.click('#close');

  await p.click('nav a[href="#history"]');
  await p.waitForSelector('#logs .empty-history');
  await measure(p,'no-history');
  await p.setViewportSize(phone);
  assert.equal(await p.locator('#logs').evaluate(el => getComputedStyle(el).borderLeftWidth),'0px');
  const fail = route => route.abort();
  await p.route('**/api/recommend?*',fail);
  await p.click('nav a[href="#feed"]');
  await p.waitForSelector('#list .empty-error');
  await measure(p,'retry');
  await p.setViewportSize(phone);
  await p.unroute('**/api/recommend?*',fail);
  await p.click('#reader [data-retry]');
  await p.waitForSelector('#list .story');
  assert.equal(await p.locator('#error:visible,.empty-error:visible').count(),0);
}

async function inspectDraft(p) {
  await p.setViewportSize({width:375,height:812});
  await p.fill('#copy','尚未提交的草稿');
  await p.click('nav a[href="#history"]');
  await p.click('#logs [data-audit]');
  await p.click('#detail .technical summary');
  await measure(p,'audit');
  await p.setViewportSize({width:375,height:812});
  await p.click('#close');
  await p.click('#logs [data-revise]');
  assert.equal(await p.evaluate(() => document.activeElement.id),'keepDraft');
  await measure(p,'draft');
  await p.setViewportSize({width:375,height:812});
  await p.click('#keepDraft');
  assert.equal(await p.inputValue('#copy'),'尚未提交的草稿');
  await p.click('#logs [data-revise]');
  await p.click('#replaceDraft');
  await p.waitForSelector('#copy');
  assert.equal(await p.inputValue('#copy'),'寻人代写期末报告');
}

// 验证系统偏好、鼠标反馈、收藏和搜索引起的列表重绘。
async function inspectMotion(p) {
  await p.setViewportSize({width:1280,height:720});
  async function pressWithoutMoving(selector) {
    const button = p.locator(selector);
    await button.hover();
    await p.mouse.down();
    const transform = await button.evaluate(el => getComputedStyle(el).transform);
    await p.mouse.up();
    assert.equal(transform,'none',selector);
  }
  assert.equal(await p.locator('#noMotion').count(),0);
  await p.click('.story .headline');
  await pressWithoutMoving('#close');
  await p.click('[data-topic="全部"]');
  await pressWithoutMoving('#loadMore');
  await p.emulateMedia({reducedMotion:'no-preference'});
  const key = p.locator('[data-topic=课程资料]');
  await key.hover();
  await p.waitForFunction(() => getComputedStyle(document.querySelector('[data-topic=课程资料]')).transform !== 'none');
  assert.equal(await key.evaluate(el => getComputedStyle(el).transitionDuration),'0.18s');

  await p.click('[data-topic="为你推荐"]');
  const save = p.locator('[data-bookmark=i0007]');
  await p.evaluate(() => {
    window.starCount = 0;
    document.addEventListener('animationstart', e => {
      if (e.animationName === 'star') window.starCount++;
    });
  });
  await save.click();
  await p.waitForFunction(() => window.starCount === 1);
  assert.equal(await save.evaluate(el => getComputedStyle(el, '::after').animationDuration),'0.56s');
  assert.equal(await p.locator('[data-topic=为你推荐]').evaluate(el => getComputedStyle(el,'::after').animationDuration),'0.46s');
  await p.fill('#query','摄影');
  const note = await p.waitForSelector('#why .note');
  await p.fill('#query','摄影协会');
  assert.ok(await note.evaluate(el => el.isConnected));
  assert.equal(await p.evaluate(() => window.starCount),1);
  await save.click();
  await p.waitForSelector('[data-bookmark=i0007][aria-pressed=false]');
  await p.fill('#query','');
  await p.emulateMedia({reducedMotion:'reduce'});
  await p.waitForFunction(() => getComputedStyle(document.querySelector('.flight')).animationName === 'none');
}

// 用浏览器实际收到的 Top-K 验证筛选顺序，搜索和浏览频道仍能看完整目录。
async function verifyPostWorkflow(p,a) {
  await p.setViewportSize({width:1366,height:768});
  const [response] = await Promise.all([
    p.waitForResponse(r => r.url().includes('/api/recommend?')),
    p.click('nav a[href="#feed"]'),
  ]);
  const rec = await response.json();
  const ids = () => p.locator('#list .story').evaluateAll(rows => rows.map(r => r.dataset.id));
  await p.waitForSelector('body[data-view=feed] #list .story');
  assert.deepEqual(await ids(),rec.map(item => item.item_id));
  await p.click('[data-topic="社团活动"]');
  const catalog = await ids();
  assert.equal(catalog.length,12);
  assert.ok(await p.isVisible('#limit'));
  const withProof = () => p.locator('#list [data-why]').evaluateAll(rows => rows.map(r => r.dataset.why));
  const filtered = rec.filter(item => item.category === '社团活动').map(item => item.item_id);
  assert.ok(filtered.length && filtered.length < 12);
  assert.deepEqual(await withProof(), catalog.filter(id => filtered.includes(id)));
  await p.click(`.story[data-id="${filtered[0]}"] .headline`);
  assert.match(await p.innerText('#why'), /为什么推荐/);
  await p.click('#detail [data-all]');
  assert.match(await p.innerText('#detail .rankMethod'), /ItemKNN/);
  await p.click('#close');
  await p.click('#onlyRecommended');
  assert.deepEqual(await ids(),filtered);
  for (const k of ['5','20','10']) {
    const [changed] = await Promise.all([
      p.waitForResponse(r => r.url().endsWith('/api/recommend?k=' + k)),
      p.selectOption('#limit',k),
    ]);
    const selected = (await changed.json()).filter(item => item.category === '社团活动').map(item => item.item_id);
    await p.waitForSelector('#list:not([aria-busy])');
    assert.equal(await p.getAttribute('#onlyRecommended','aria-pressed'),'true');
    assert.deepEqual(await ids(),selected);
    await p.click('#onlyRecommended');
    assert.deepEqual(await ids(),catalog);
    assert.deepEqual(await withProof(),catalog.filter(id => selected.includes(id)));
    await p.click('#onlyRecommended');
  }
  await measure(p,'filtered-recommendations');
  await p.setViewportSize({width:1366,height:768});
  await p.click('#list .story .headline');
  await p.click('#detail [data-all]');
  assert.match(await p.innerText('#detail .rankMethod'), /ItemKNN/);
  await p.click('#close');
  await p.fill('#query','绝对不匹配的正文');
  await p.click('[data-show-all]');
  await p.click('[data-clear]');
  assert.equal((await ids()).length,12);

  await p.click('nav a[href="#post"]');
  const file = path.resolve(__dirname,'../app/static/photos/run.jpg');
  const title = '周末慢跑 · 图书馆前集合';
  const text = '从银杏道跑到西操场。\n新手欢迎参加晨跑。';
  await p.fill('#postTitle','代写报告');
  await p.fill('#copy',text);
  await p.setInputFiles('#imageInput',file);
  await p.waitForSelector('#imagePreview:not([hidden])');
  await p.click('#removeImage');
  assert.ok(await p.isHidden('#imagePreview'));
  await p.setInputFiles('#imageInput',file);
  await p.waitForSelector('#imagePreview:not([hidden])');
  await measure(p,'picture-draft');
  await p.setViewportSize({width:375,height:812});
  await p.click('#send');
  await p.waitForSelector('#feedback [data-verdict=stop] mark.ev');
  assert.equal(await p.innerText('#feedback mark.ev'),'代写');
  // 模拟刷新后从审核记录找回被拦截的原稿。
  await p.reload();
  await p.click('nav a[href="#history"]');
  await p.locator('#logs [data-revise]').first().click();
  await p.waitForSelector('#imagePreview:not([hidden])');
  assert.equal(await p.inputValue('#postTitle'),'代写报告');
  assert.equal(await p.inputValue('#copy'),text);
  await p.fill('#postTitle',title);
  await p.click('#send');
  await p.waitForSelector('#feedback [data-verdict=pass] post-photo img[src]');
  assert.equal(await p.inputValue('#postTitle'),'');
  assert.ok(await p.isHidden('#imagePreview'));
  await p.click('#feedback a[href="#feed"]');
  const row = p.locator('#list .story').filter({hasText:title}).first();
  await row.locator('post-photo img[src]').waitFor();
  assert.equal(await row.locator('.headline').innerText(),title);
  assert.match(await row.locator('.body').innerText(),/西操场/);
  await row.locator('.photo').click();
  await p.waitForSelector('#detail post-photo img[src]');
  assert.ok(await p.locator('#detail post-photo img').evaluate(async el => {await el.decode();return el.naturalWidth > 0;}));
  assert.equal(await p.innerText('#detail .full'),text);
  await measure(p,'picture-detail');
  await p.setViewportSize({width:1366,height:768});
  await p.click('#detail [data-all]');
  assert.equal(await p.innerText('#detail .rankMethod'),'新帖优先');
  await p.click('#close');
  await p.fill('#query','新手欢迎参加晨跑');
  assert.equal((await ids()).length,1);
  assert.deepEqual(await withProof(),['i0062']);
  assert.ok(await p.isVisible('#limit'));
  await p.click('#onlyRecommended');
  assert.equal((await ids()).length,1);
  await a.click('#clearFilters');
  await a.waitForSelector('#logs [data-source=submission] post-photo img[src]');
  assert.match(await a.locator('#logs .receipt').first().innerText(),/周末慢跑/);
}

async function verifyPostReviewAndDelete(p, a) {
  for (const page of [p, a]) {
    assert.equal(await page.locator('#reviewModes, #corpus').count(), 0);
  }
  await a.selectOption('#reviewSource','submission');
  await a.click('#applyFilters');
  // 两次拦截及各自的修改重发都应保留。
  await a.waitForSelector('#logs [data-source=submission]');
  assert.equal(await a.innerText('#overview .tile.all strong'),'4');
  assert.equal(await a.innerText('#overview .tile.pass strong'),'2');
  assert.equal(await a.innerText('#overview .tile.all span'),'用户投稿');
  assert.equal(await a.locator('#logs [data-source=preset]').count(),0);
  assert.equal(await a.locator('#logs [data-source=submission][data-verdict=stop]').count(),2);
  assert.equal(await a.locator('#logs [data-source=submission][data-verdict=pass]').count(),2);
  await measure(a,'submissions');
  await a.setViewportSize({width:375,height:812});
  await a.click('#clearFilters');
  await a.waitForSelector('#logs [data-delete-post=i0007]');

  // 当前学生在上个用例中刚发布了带图的 i0062。
  await p.locator('#list .story[data-id=i0062] .headline').click();
  await p.click('#detail [data-delete-post]');
  assert.equal(await p.evaluate(() => document.activeElement.id),'cancelDelete');
  await measure(p,'delete-confirm');
  await p.setViewportSize({width:375,height:812});
  await p.click('#cancelDelete');
  assert.equal(await p.getAttribute('#detail','data-panel'),'story');
  await p.click('#detail [data-delete-post]');
  await Promise.all([
    p.waitForResponse(r => r.request().method() === 'DELETE' && r.url().endsWith('/api/posts/i0062') && r.ok()),
    p.click('#confirmDelete'),
  ]);
  await p.waitForSelector('#list .story[data-id=i0062]',{state:'detached'});
  await p.waitForSelector('#list [data-show-all]');
  assert.equal(await p.inputValue('#query'),'新手欢迎参加晨跑');
  assert.equal(await p.getAttribute('#onlyRecommended','aria-pressed'),'true');
  await p.click('#list [data-show-all]');
  await p.click('#list [data-clear]');
  await p.waitForSelector('#list .story[data-id=i0061]');
  assert.equal(await p.locator('#list .story[data-id=i0062]').count(),0);
  await p.click('nav a[href="#history"]');
  await p.waitForSelector('#logs .removedBadge');
  const removed = p.locator('#logs [data-verdict=removed]');
  assert.equal(await removed.locator('[data-checked],[data-delete-post],[data-revise]').count(),0);
  await a.click('#reloadLogs');
  await a.waitForSelector('#logs .removedBadge');
  await a.click('#logs [data-delete-post=i0007]');
  await a.click('#confirmDelete');
  await a.waitForFunction(() => document.querySelectorAll('#logs .removedBadge').length === 2);
  await measure(a,'deleted');
}

async function run() {
  const url = await listening();
  const browser = await chromium.launch({
    headless:true, executablePath:process.env.CAMPUS_CHROME || undefined,
  });
  try {
    const ctx = await browser.newContext({reducedMotion:'reduce'});
    const errors = [];
    ctx.on('page', p => p.on('pageerror', e => errors.push(e.message)));
    const p = await ctx.newPage();
    p.setDefaultTimeout(6000);
    await p.goto(url);
    await p.waitForFunction(() => document.documentElement.matches(
      '.has-roles.has-roles-admin.has-enter.has-enter-admin.has-enter-register.has-states'));
    const login = await measure(p, 'login');
    await p.fill('#uid','u0033');
    await p.click('#admin');
    assert.equal(await p.inputValue('#uid'), 'admin');
    assert.equal(await p.locator('#uid').evaluate(el => el.readOnly), true);
    assert.deepEqual(await measure(p, 'admin-login'), login);
    await p.click('#student');
    assert.equal(await p.inputValue('#uid'), 'u0033');
    await p.click('#register');
    assert.deepEqual(await measure(p, 'register'), login);
    await p.fill('#uid','u0025');
    await p.fill('#password',password);
    await p.click('#enter');
    await p.waitForSelector('#list .story');
    await measure(p, 'feed');
    await inspectPanels(p);
    await inspectMotion(p);
    await p.setViewportSize({width:375,height:812});
    await p.click('[data-topic="课程资料"]');
    assert.ok(await p.evaluate(() => {
      const filter = getComputedStyle(document.querySelector('[data-topic="课程资料"]'), ':before').filter;
      return filter.includes('#key-selected') && !!document.querySelector('#key-selected feColorMatrix');
    }));
    await p.click('#extraTopics');
    await p.click('[data-topic="讲座信息"]');
    await p.click('#extraTopics');
    assert.equal(await p.locator('#channels [aria-pressed=true]:visible').count(), 1);
    assert.equal(await p.locator('#moreLabel').textContent(),'更多');
    await p.click('[data-topic="为你推荐"]');
    await p.click('[data-bookmark=i0007]');
    await p.waitForSelector('[data-bookmark=i0007][aria-pressed=true]');
    await p.click('#account summary');
    await p.click('#mySaved');
    await p.waitForSelector('body[data-view=saved] .story');
    assert.equal(await p.getAttribute('#mySaved','aria-current'), 'page');
    assert.equal(await p.locator('nav [aria-current]').count(),0);
    await measure(p, 'saved');

    await p.click('nav a[href="#post"]');
    await p.waitForSelector('#copy');
    await measure(p, 'post');
    await p.setViewportSize({width:375,height:812});
    const send = p.locator('#send');
    const height = (await send.boundingBox()).height;
    let resume;
    const pending = new Promise(r => { resume = r; });
    await p.route('**/api/publish', async route => {
      await pending;
      await route.continue();
    });
    await p.fill('#copy','寻人代写期末报告');
    await send.click();
    await p.waitForSelector('#send:disabled');
    assert.equal((await send.boundingBox()).height, height);
    resume();
    await p.waitForSelector('#feedback mark.ev');
    assert.equal((await send.boundingBox()).height, height);
    await p.click('nav a[href="#history"]');
    await p.waitForSelector('#logs mark.ev');
    await measure(p, 'history');
    await p.click('nav a[href="#post"]');
    await p.waitForSelector('#copy');
    assert.equal(await p.locator('#feedback .receipt').count(),0);
    assert.equal(await p.inputValue('#copy'),'寻人代写期末报告');

    await inspectDraft(p);

    const a = await ctx.newPage();
    await a.route('**/pieces/divider.png', route => route.abort());
    await a.goto(url + '#admin-login');
    await a.waitForFunction(() => document.documentElement.matches('.has-roles-admin.has-enter-admin'));
    assert.equal(await a.getAttribute('#enter','data-mode'),'admin');
    assert.match(await a.locator('#enter').evaluate(el => getComputedStyle(el, ':before').backgroundImage), /enter-admin\.png/);
    await a.fill('#password',password);
    await a.click('#enter');
    await a.waitForSelector('#loginError');
    assert.match(await a.innerText('#loginError'),/管理员密码错误/);
    await a.fill('#password',adminPassword);
    await a.click('#enter');
    await a.waitForSelector('#overview .tile');
    await a.click('[data-state=blocked]');
    await a.waitForSelector('#logs mark.ev');
    await measure(a,'admin');
    assert.equal(await a.locator('[data-revise]').count(),0);
    await a.setViewportSize({width:375,height:812});
    await a.click('[data-state=published]');
    await a.waitForSelector('#logs [data-source=preset]');
    assert.equal(await a.innerText('#overview .tile.pass strong'),'60');
    await a.fill('#author','u0100');
    await a.click('#applyFilters');
    await a.waitForFunction(() => document.querySelectorAll('#logs .receipt').length === 1);
    assert.match(await a.innerText('#logs'), /i0007/);
    await a.click('#logs [data-checked]');
    await a.waitForSelector('#detail .work .hero');
    assert.match(await a.innerText('#detail .by'), /用户0100/);
    assert.match(await a.innerText('#detail .full'), /图书馆门口集合/);
    await a.click('#close');
    await a.fill('#author','i0007');
    await a.click('#applyFilters');
    await a.waitForSelector('#logs [data-source=preset]');
    await a.click('#logs [data-audit]');
    assert.match(await a.innerText('#detail .presetReview'), /离线复核/);
    await a.click('#close');
    await measure(a,'preset-review');
    await a.setViewportSize({width:375,height:812});
    await a.fill('#author','');
    await a.selectOption('#reviewSource','submission');
    await a.click('#applyFilters');
    await a.waitForSelector('#logs .empty-search');
    assert.equal(await a.innerText('#overview .tile.all strong'),'1');
    assert.equal(await a.innerText('#overview .tile.pass strong'),'0');
    assert.equal(await a.getAttribute('#states [data-state=blocked]','title'),'已拦截 1 条');
    await measure(a,'admin-no-results');
    await a.click('#logs [data-reset]');
    await a.waitForSelector('#logs mark.ev');
    // 在同一个学生会话中修改拦截稿，验证审核记录和推荐流都指向这篇新帖。
    const corrected = '阅读交流会的时间安排'.repeat(99) + '图书馆二楼见。';
    await p.fill('#copy',corrected);
    await p.click('#send');
    await p.waitForSelector('#feedback [data-verdict=pass]');
    await p.click('#feedback a[href="#feed"]');
    await p.waitForSelector('#list .headline.original');
    const story = p.locator('#list .story').filter({hasText:corrected}).first();
    await story.locator('.headline').click();
    const detail = await p.innerText('#detail .by');
    assert.equal(await p.innerText('#detail .full'),corrected);
    await p.click('#detail [data-all]');
    assert.match(await p.innerText('#detail .basis'), /new_item_priority/);
    await p.setViewportSize({width:219,height:738});
    assert.ok(await p.locator('#detail .basis').evaluate(el =>
      el.getBoundingClientRect().top < document.getElementById('detailBody').getBoundingClientRect().bottom));
    await p.click('.originalPost summary');
    assert.equal(await p.innerText('.originalPost .full'),corrected);
    await p.setViewportSize({width:375,height:812});
    await p.click('#close');
    await p.click('nav a[href="#history"]');
    await p.click('#logs [data-checked]');
    assert.equal(await p.innerText('#detail .by'),detail);
    assert.equal(await p.innerText('#detail .full'),corrected);
    assert.equal(await p.locator('#logs .receipt').count(),2);
    await p.click('#close');
    await a.click('#reloadLogs');
    await a.waitForSelector('#logs [data-checked]');
    assert.equal(await a.innerText('#overview .tile.all strong'),'62');
    assert.equal(await a.innerText('#overview .tile.pass strong'),'61');
    assert.equal(await a.locator('#logs [data-source=submission]').count(),2);
    assert.equal(await a.locator('#logs [data-source=preset]').count(),18);
    await a.selectOption('#reviewSource','preset');
    await a.click('#applyFilters');
    await a.waitForFunction(() => document.querySelectorAll('#logs [data-source=preset]').length === 20);
    assert.equal(await a.innerText('#overview .tile.all strong'),'60');
    assert.equal(await a.innerText('#overview .tile.all span'),'预置帖子');
    assert.equal(await a.getAttribute('#states [data-state=published]','title'),'已发布 60 条');
    for (const count of [40,60]) {
      await a.click('#more');
      await a.waitForFunction(n => document.querySelectorAll('#logs .receipt').length === n, count);
    }
    const ids = await a.locator('#logs .receipt').evaluateAll(els => els.map(el => el.dataset.row));
    assert.equal(new Set(ids).size,60);
    assert.equal(await a.isVisible('#more'),false);
    await verifyPostWorkflow(p,a);
    await verifyPostReviewAndDelete(p,a);
    assert.deepEqual(errors,[]);
    console.log('浏览器检查通过，共', checked, '组视口与页面组合');
  } finally {
    await browser.close();
  }
}

run().catch(e => { console.error(e); process.exitCode = 1; }).finally(() => server.kill());
