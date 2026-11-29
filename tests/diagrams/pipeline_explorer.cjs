/** Browser regression checks for the generated, standalone offline file map.
 * Set PLAYWRIGHT_MODULE and optionally PIPELINE_BROWSER to installed paths.
 * No packages are downloaded and no dataset/tracker code is executed.
 */
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const fs = require('node:fs');
const assert = require('node:assert/strict');

(async () => {
  const root = path.resolve(__dirname, '../..');
  const inventory = JSON.parse(fs.readFileSync(path.join(root, 'docs/diagrams/pipeline_file_inventory.json'), 'utf8'));
  const address = pathToFileURL(path.join(root, 'docs/diagrams/pipeline_explorer.html')).href;
  const browser = await chromium.launch({headless: true, ...(process.env.PIPELINE_BROWSER ? {executablePath: process.env.PIPELINE_BROWSER} : {})});
  try {
    const page = await browser.newPage({viewport: {width: 1500, height: 1000}});
    const errors = [];
    const externalRequests = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => { if (/^https?:/.test(request.url())) externalRequests.push(request.url()); });
    await page.goto(address);
    assert.equal(await page.locator('html').getAttribute('data-interactive'), 'ready');
    assert.equal(await page.locator('#data .node').count(), inventory.data_files);
    assert.equal(await page.locator('#tracking .node').count(), inventory.tracking_files);
    const descriptions = await page.locator('.node').evaluateAll(nodes => nodes.map(node => ({path: node.dataset.path, summary: node.querySelector('.file-summary')?.textContent, tooltip: node.querySelector('title')?.textContent})));
    descriptions.forEach(node => {
      assert.ok(node.summary, 'Missing card summary: ' + node.path);
      assert.ok(node.tooltip.includes(inventory.file_details[node.path].description), 'Missing tooltip role: ' + node.path);
    });
    assert.equal(await page.locator('#in').isEnabled(), true);
    await page.locator('#tracking-tab').click();
    assert.equal(await page.locator('#tracking').isVisible(), true);
    assert.equal(await page.locator('#data').isVisible(), false);
    await page.locator('#search').fill('physical.py');
    assert.match(await page.locator('#detail').textContent(), /1 file/);
    const physical = page.locator('#tracking .node[data-path="src/tracking/physical.py"]');
    await physical.click();
    assert.equal(await page.locator('#detail').textContent(), 'src/tracking/physical.py');
    assert.equal(await physical.evaluate(node => node.classList.contains('selected')), true);
    assert.equal(await page.locator('#file-description').textContent(), inventory.file_details['src/tracking/physical.py'].description);
    await page.locator('#file-function details summary').click();
    assert.ok((await page.locator('#definitions code').allTextContents()).includes('scan_focal()'));
    assert.equal(await page.locator('#definitions code').count(), inventory.file_details['src/tracking/physical.py'].definitions.length);
    assert.equal(await page.locator('#relations button').count() > 0, true);
    await page.locator('#relations button').first().click();
    assert.notEqual(await page.locator('#detail').textContent(), 'src/tracking/physical.py');
    const relatedPath = await page.locator('#detail').textContent();
    assert.equal(await page.locator('#file-description').textContent(), inventory.file_details[relatedPath].description);
    await page.locator('#search').fill('scan_focal');
    assert.match(await page.locator('#detail').textContent(), /1 file/);
    assert.equal(await physical.evaluate(node => node.style.opacity), '1');
    assert.equal(await page.locator('#file-function').isHidden(), true);
    await page.locator('#search').fill('QC horizon');
    assert.match(await page.locator('#detail').textContent(), /1 file/);
    await page.locator('#reset').click();
    assert.equal(await page.locator('#search').inputValue(), '');
    const drawing = page.locator('#tracking svg');
    const width = () => drawing.evaluate(node => parseFloat(node.style.width));
    const before = await width();
    await page.locator('#in').click();
    assert.equal(await width() > before, true);
    await page.locator('#out').click();
    assert.equal(Math.abs(await width() - before) < 1, true);
    const canvas = page.locator('#tracking .canvas');
    let bounds = await canvas.boundingBox();
    await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
    await page.mouse.wheel(0, -150);
    await page.waitForFunction(previous => parseFloat(document.querySelector('#tracking svg').style.width) > previous, before);
    for (let index = 0; index < 6; index++) await page.locator('#in').click();
    bounds = await canvas.boundingBox();
    const previousScroll = await canvas.evaluate(node => node.scrollLeft);
    await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
    await page.mouse.down();
    await page.mouse.move(bounds.x + bounds.width / 2 - 170, bounds.y + bounds.height / 2 - 40, {steps: 8});
    await page.mouse.up();
    assert.equal(await canvas.evaluate(node => node.scrollLeft) > previousScroll, true);
    await page.locator('#fit').click();
    assert.equal(await canvas.evaluate(node => node.scrollLeft), 0);
    await physical.focus();
    await physical.press('Enter');
    assert.equal(await page.locator('#detail').textContent(), 'src/tracking/physical.py');
    if (process.env.PIPELINE_SCREENSHOT) await page.screenshot({path: process.env.PIPELINE_SCREENSHOT});
    await page.locator('#data-tab').click();
    assert.equal(await page.locator('#data').isVisible(), true);
    const ids = await page.locator('[id]').evaluateAll(nodes => nodes.map(node => node.id));
    assert.equal(ids.length, new Set(ids).size);
    assert.deepEqual(errors, []);
    assert.deepEqual(externalRequests, []);

    // A blocked script must not silently leave a page of dead controls.
    const blocked = await browser.newContext({javaScriptEnabled: false});
    const fallback = await blocked.newPage();
    await fallback.goto(address);
    assert.equal(await fallback.locator('#data').isVisible(), true);
    await fallback.locator('#tracking-tab').click();
    assert.equal(await fallback.locator('#tracking').isVisible(), true);
    assert.equal(await fallback.locator('#data').isVisible(), false);
    assert.equal(await fallback.locator('#in').isDisabled(), true);
    assert.match(await fallback.locator('#status').textContent(), /JavaScript chưa chạy/);
    await blocked.close();
    console.log('PASS: descriptions/tooltips on every file, AST definitions, function/role search, refreshed details, native tabs, dependency navigation, zoom/pan, keyboard, offline and JavaScript-disabled fallback.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
