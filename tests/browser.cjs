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
    await page.selectOption('#part','selection');
    assert.equal(await page.locator('#metrics tbody tr').count(),5);
    await page.locator('nav [data-page=groups]').click();
    await page.selectOption('#attr','intersection');
    await page.selectOption('#method','post');
    assert.equal(await page.locator('#groupmetrics tbody tr').count(),6);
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
