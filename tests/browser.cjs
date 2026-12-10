/* Optional end-to-end checks. Start the local app before running this script. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROME_PATH || undefined});
  try {
    const page = await browser.newPage({viewport:{width:1400,height:930},deviceScaleFactor:1});
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    await page.goto(process.env.FAIRMED_URL || 'http://127.0.0.1:8765/');
    await page.locator('h1').waitFor();
    assert.equal(await page.locator('tbody tr').count(), 5);
    await fs.mkdir('.build/screens', {recursive:true});
    await page.screenshot({path:'.build/screens/overview.png'});
    await page.locator('nav [data-page=compare]').click();
    const audit = await (await page.request.get(new URL('/api/experiment', page.url()).href)).json();
    for (const part of ['test','selection']) {
      await page.selectOption('#part',part);
      const expectedTitle = part === 'test' ? 'ציון תועלת בבדיקה' : 'ציון בחירה';
      assert.equal(await page.locator('#metrics th').last().innerText(), expectedTitle);
      assert.equal(await page.locator('#metrics tbody tr').count(), 5);
      for (const metric of ['recall','precision','accuracy','f1','ap','auc']) {
        await page.selectOption('#performance-metric',metric);
        const bars = await page.locator('#performance-plot li b').allTextContents();
        const expected = Object.values(audit[part]).map(m => (100*m[metric]).toFixed(2)+'%');
        assert.deepEqual(bars,expected);
      }
      for (const metric of ['equalized_odds','demographic_parity']) {
        await page.selectOption('#fairness-metric',metric);
        const bars = await page.locator('#fairness-plot li b').allTextContents();
        const expected = Object.values(audit[part]).map(m => (100*m['gap_'+metric]).toFixed(2));
        assert.deepEqual(bars,expected);
      }
    }
    await page.selectOption('#performance-metric','recall');
    await page.selectOption('#part','test');
    await page.screenshot({path:'.build/screens/comparison.png'});
    await page.locator('nav [data-page=groups]').click();
    await page.selectOption('#attr','intersection');
    await page.selectOption('#method','post');
    assert.equal(await page.locator('#groupmetrics tbody tr').count(),6);
    const note = await page.locator('#groupmetrics .note').innerText();
    for (const key of ['equalized_odds','demographic_parity']) {
      assert.ok(note.includes((100*audit.test.post.gaps.intersection[key]).toFixed(1)));
    }
    await page.locator('nav [data-page=predict]').click();
    await page.click('[type=submit]');
    await page.getByText('התיק מתחת לסף הסימון').waitFor();
    await page.click('[data-example="1"]');
    await page.click('[type=submit]');
    await page.getByText('התיק סומן לבדיקת מעקב').waitFor();
    await page.screenshot({path:'.build/screens/prediction.png'});
    await page.locator('[name=time_in_hospital]').fill('15');
    assert.equal(await page.locator('form').evaluate(f=>f.checkValidity()),false);
    assert.equal(await page.locator('#result .decision').count(),0);
    await page.setViewportSize({width:390,height:844});
    for (const name of ['overview','compare','groups','predict']) {
      await page.locator('nav [data-page='+name+']').click();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),name);
    }
    await page.screenshot({path:'.build/screens/mobile.png'});
    assert.deepEqual(errors,[]);
    console.log('PASS desktop navigation, tables, example decisions, validation, 4 mobile layouts and browser console');
  } finally { await browser.close(); }
})().catch(err=>{console.error(err);process.exitCode=1;});
