// Run with NODE_PATH set to the directory containing playwright; never starts a render.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const base = process.argv[2] || 'http://127.0.0.1:8770';
const capture = (page, name) => process.env.SCREENSHOTS
  ? page.screenshot({ path: path.join(process.env.SCREENSHOTS, name + '.png') }) : undefined;
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', args: ['--disable-gpu'] });
  try {
    const page = await browser.newPage({ viewport: { width: 1500, height: 940 } });
    const errors = [];
    page.on('pageerror', err => { errors.push(err.message); console.error(err.stack); });
    page.setDefaultTimeout(8000);
    await page.route('**/api/jobs', route => route.abort());
    await page.route('**/api/history', route => route.fulfill({ json: { items: [] } }));
    await page.route('**/api/announce', route => route.fulfill({ json: { items: [] } }));
    await page.route('**/api/promo', route => route.fulfill({ json: { enabled: false } }));
    await page.goto(base);
    await page.waitForSelector('#gen');
    await page.waitForFunction(() => STATUS.tela.new && CFG.checkpoints.length);
    assert.equal(await page.locator('#timeline').isVisible(), false);
    await page.click('[data-tab="long"].tab');
    await page.waitForFunction(() => document.querySelector('#stage video')?.readyState >= 2);
    assert.equal(await page.locator('#stage video').evaluate(v => v.paused), true);
    await capture(page, 'timeline-empty');
    await page.click('[data-pane=history]');
    assert.equal(await page.locator('.reel').isVisible(), true);
    await page.click('[data-pane=assets]');
    await page.locator('[data-time="0"]').click({ position: { x: 8, y: 10 } });
    assert.ok(await page.locator('#stage video').evaluate(v => v.currentTime < 1));
    await page.click('[data-mode=shots]');
    await page.fill('#prompt', '一艘船在湖面向前行驶，保持广角固定机位。');
    await page.fill('[data-number=total]', '30');
    await page.click('[data-act=split]');
    const build = () => page.evaluate(() => buildJobs()[0]);
    assert.equal((await build()).request.frames, 720);
    assert.equal((await build()).request.shots.length, 3);
    await page.fill('#tl-text', '远处的雾逐渐散开。');
    await page.click('[data-clip="1"]');
    await page.fill('#tl-text', '船经过岸边的红色灯塔。');
    await page.click('[data-join=redraw]');
    const job = await build();
    assert.deepEqual(job.handoffs.map(x => x.overlap), [0, 22, 22]);
    assert.equal(job.handoffs[1].redraw, .1);
    assert.ok(job.request.shots[1].prompt.includes('红色灯塔'));
    assert.ok(!job.request.shots[0].prompt.includes('红色灯塔'));
    await page.click('[data-clip="2"]');
    await page.fill('#tl-text', '帆船向右转弯，船帆逐渐收起。');
    await page.click('[data-clip="1"]');
    for (const [width, height] of [[1500,940], [1280,720], [1024,768]]) {
      await page.setViewportSize({ width, height });
      await page.waitForTimeout(350);
      await capture(page, `timeline-${width}`);
      assert.ok(await page.evaluate(() => $('#timeline').scrollWidth <= $('#timeline').clientWidth + 1));
      assert.ok(await page.evaluate(() => Math.abs($('.tl-playhead').getBoundingClientRect().left
        - $('[data-time="1"]').getBoundingClientRect().left) <= 2));
    }
    await page.setViewportSize({ width: 1500, height: 940 });
    await page.click('#bTheme');
    await page.waitForTimeout(650);
    await capture(page, 'timeline-light');
    assert.equal(await page.evaluate(() => getComputedStyle($('.stage-wrap')).backgroundColor), 'rgb(20, 20, 28)');
    await page.click('#bTheme');
    await page.click('[data-act=apply]');
    assert.equal((await build()).handoffs[2].redraw, .1);
    await page.click('[data-join=cut]');
    assert.equal((await build()).handoffs[1].overlap, 0);
    await page.click('[data-act=copy]');
    assert.equal((await build()).request.shots.length, 4);
    await page.click('[data-act=prev]');
    await page.fill('#tl-text', '');
    await page.click('[data-act=remove]');
    await page.click('[data-mode=windows]');
    await page.fill('[data-number=seconds]', '35');
    await page.locator('[data-number=seconds]').blur();
    await page.selectOption('[data-opt=wf]', '124');
    await page.selectOption('[data-opt=blend]', 'warmup');
    const windows = await build();
    assert.equal(windows.request.window_frames, 124);
    assert.equal(windows.request.window_overlap, 22);
    assert.equal(windows.request.window_blend, 'warmup');
    assert.equal(windows.request.prompt.split(' || ').length, await page.locator('[data-clip][aria-pressed]').count());
    await page.evaluate(() => {
      S().assets.pics = ['one', 'two'].map(x => ({kind:'image', path:`${x}.png`}));
      renderComposerBar();
    });
    await page.click('[data-ref="0"]');
    assert.match((await build()).request.refs[0], /:w1,2/);
    await page.click('[data-mode=shots]');
    await page.click('[data-ref="0"]');
    await page.fill('#tl-text', '<Picture 2> 在岸边');
    assert.equal((await build()).request.shots[0].ref.length, 1);
    assert.ok((await build()).request.shots[0].prompt.includes('<Picture 1>'));
    await page.waitForTimeout(250);
    await page.reload();
    await page.waitForSelector('#tl-text');
    assert.equal(await page.inputValue('#tl-text'), '<Picture 2> 在岸边');
    const restored = await page.evaluate(() => {
      S().timeline = { mode: 'shots', shots: [null, { sec: 55, join: 'bad', overlap: -1 }], index: 99 };
      renderComposerBar();
      return Timeline.plan().row.c;
    });
    assert.deepEqual(restored, { sec: 15, text: '', join: 'guide', overlap: 22, strength: .1, omit: [] });
    await page.fill('#tl-text', '恢复后编辑');
    assert.equal(await page.evaluate(() => Timeline.plan().row.c.text), '恢复后编辑');
    await page.click('[data-tab="img"].tab');
    assert.equal(await page.locator('#timeline').isVisible(), false);
    for (const tab of ['ref','fl','img','t2v']) {
      await page.click(`[data-tab="${tab}"].tab`);
      assert.equal(await page.locator('#timeline').isVisible(), false);
      assert.equal(await page.locator('#gen').isVisible(), true);
    }
    await page.click('[data-tab="t2v"].tab');
    await page.fill('#prompt', 'Single clip');
    assert.equal((await build()).request.shots, undefined);
    assert.deepEqual(errors, []);
    console.log('Timeline: duration, overlap, redraw, cuts, ordering, per-clip media, windows, persistence and single mode OK.');
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
