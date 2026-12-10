"use strict";
const main = document.querySelector("main");
const icons = {
  overview: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  compare: '<path d="M4 20h16M6 16V9m6 7V4m6 12v-5"/>',
  groups: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2m1-15a3 3 0 0 1 0 6m2 3a5 5 0 0 1 3 5"/>',
  predict: '<path d="M2 12h5l3-8 4 16 3-8h5"/>'
};
document.querySelectorAll("[data-icon]").forEach(el => {
  el.innerHTML = `<svg aria-hidden="true" class="ico" viewBox="0 0 24 24">${icons[el.dataset.icon]}</svg>`;
});
let data;
const pct = n => (100 * n).toFixed(1) + "%";
const pp = n => (100 * n).toFixed(1);
const num = n => new Intl.NumberFormat("en-US").format(n);
const keys = ["baseline", "over", "under", "weighted", "post"];
const names = {Female:"נשים", Male:"גברים"};
const groupName = g => g.split("/").map(v => names[v] || v).join(" / ");
const options = (items, selected) => Object.entries(items).map(([k,v]) =>
  `<option value="${k}" ${k === selected ? "selected" : ""}>${v}</option>`).join("");
const heading = (title, desc) => `<h1>${title}</h1><p class="sub">${desc}</p>`;
const card = (label, value, note) => `<div class="card">${label}<b class="number">${value}</b><small>${note}</small></div>`;
const table = (headers, rows) => `<div class="scroll"><table><thead><tr>${headers.map(h => "<th scope='col'>"+h+"</th>").join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
function row(values, selected=false) {
  return `<tr class="${selected?"selected":""}">${values.map(v=>"<td>"+v+"</td>").join("")}</tr>`;
}
const fairnessNames = {equalized_odds:"Equalized Odds", demographic_parity:"Demographic Parity"};
const performanceNames = {recall:"רגישות", precision:"ערך מנבא חיובי", f1:"F1", accuracy:"דיוק כולל", ap:"Average Precision", auc:"AUROC"};

function fairnessGap(audit, metric, attribute) {
  if (!attribute) {
    return audit["gap_" + metric] ?? Math.max(fairnessGap(audit, metric, "age"), fairnessGap(audit, metric, "sex"));
  }
  const gaps = audit.gaps[attribute];
  // Earlier experiment files store all three components without named disparities.
  return gaps[metric] ?? (metric === "equalized_odds" ? Math.max(gaps.recall, gaps.fpr) : gaps.load);
}

function comparisonPlot(part, metric, isGap) {
  const read = policy => 100 * (isGap ? fairnessGap(policy, metric) : policy[metric]);
  // Keep the same axis when switching partitions and start every bar at zero.
  const step = isGap ? 5 : 10;
  const highest = Math.max(...["selection", "test"].flatMap(split => keys.map(k => read(data[split][k]))));
  const limit = Math.max(step, Math.ceil(highest / step) * step);
  const bars = keys.map(k => {
    const value = read(data[part][k]);
    return `<li data-method="${k}" class="${k === data.winner ? "chosen-bar" : ""}">
      <span>${data.methods[k]}</span><span class="plot-track" aria-hidden="true"><span style="width:${100 * value / limit}%"></span></span>
      <b dir="ltr">${value.toFixed(2)}${isGap ? "" : "%"}</b></li>`;
  }).join("");
  return `<p class="plot-scale">טווח הציר <bdi>0–${limit}</bdi> ${isGap ? "נקודות אחוז" : "אחוזים"}</p><ol class="plot-bars">${bars}</ol>`;
}

function comparison(part, full) {
  const heads = ["שיטה", "דיוק כולל", "ערך מנבא חיובי", "רגישות", "פער רגישות (נ״א)"];
  if (full) heads.push("פער FPR (נ״א)", "שיעור סימון", "F1", "AP", "AUROC", "פער EO (נ״א)", "פער DP (נ״א)", part === "selection" ? "ציון בחירה" : "ציון תועלת בבדיקה");
  return table(heads, keys.map(key => {
    const r = data[part][key];
    const values = [data.methods[key] + (key === data.winner ? '<span class="win">נבחרה</span>' : ""),
      pct(r.accuracy), pct(r.precision), pct(r.recall), pp(r.gap_recall)];
    if (full) values.push(pp(r.gap_fpr),pct(r.load),r.f1.toFixed(3),r.ap.toFixed(3),r.auc.toFixed(3),pp(fairnessGap(r,"equalized_odds")),pp(fairnessGap(r,"demographic_parity")),r.utility.toFixed(3));
    return row(values, key === data.winner);
  }).join(""));
}
function overview(){
  const r = data.test[data.winner], cohort = data.cohort.all;
  const bars = Object.entries(r.groups.age).map(([g,m])=>`<div class="hrow"><b dir="ltr">${g}</b><div class="track"><div class="fill" style="width:${pct(m.recall)}"></div></div><span class="v">${pct(m.recall)}</span></div>`).join("");
  main.innerHTML = heading("מעבדת הוגנות","חיזוי אשפוז חוזר בתוך 30 יום לאחר שחרור לבית בקרב מטופלים עם סוכרת.") +
    `<section class="hero"><div><small>מדיניות המעקב שנבחרה</small><h2>${data.methods[data.winner]}</h2><p>כך משתנה הסיכוי לסמן תיק למעקב בין קבוצות גיל, בקרב מטופלים שאושפזו שוב בפועל.</p><a class="cta" href="#predict">להדגמת חיזוי <span aria-hidden="true">←</span></a></div><div class="herofigure"><h3>רגישות לפי גיל · סט הבדיקה</h3>${bars}</div></section>
    <div class="cards">${card("מטופלים בעוקבה",num(cohort.n),"רשומה כשירה אחת לכל מטופל") + card("אשפוז חוזר מתועד",pct(cohort.prevalence),"מכלל העוקבה האנליטית") + card("פער רגישות מרבי",pp(r.gap_recall),"נקודות אחוז · גיל ומין בבדיקה")}</div>
    <section class="panel"><div class="panelhead"><h2>תוצאות על סט הבדיקה</h2><a href="#compare">להשוואה המלאה ←</a></div>${comparison("test",false)}</section>
    <p class="note">מקור הנתונים · <a class="source" href="https://doi.org/10.24432/C5230J" target="_blank" rel="noreferrer">UCI Diabetes 130-US Hospitals</a> · ארצות הברית, 1999–2008.</p>`;
}
function compare(){
  main.innerHTML = heading("השוואת שיטות","חמש מדיניות החלטה נבדקו על אותן מחיצות מטופלים. כל הספים נקבעו בסט הכיול.") +
    `<section class="panel"><div class="panelhead"><h2>ביצועים והוגנות</h2><label>מחיצה <select id="part">${options({test:"בדיקה סופית",selection:"בחירת השיטה"},"test")}</select></label></div><div class="comparison-figures">
      <figure><figcaption><h3>ביצועים לפי שיטה</h3><label>מדד <select id="performance-metric">${options(performanceNames,"recall")}</select></label></figcaption><div id="performance-plot"></div></figure>
      <figure><figcaption><h3>פער הוגנות לפי שיטה</h3><label>מדד <select id="fairness-metric">${options(fairnessNames,"equalized_odds")}</select></label></figcaption><div id="fairness-plot"></div></figure>
    </div><p class="note">גרף ההוגנות מציג את הפער הגדול מבין גיל ומין. ערך קטן יותר מציין פער קטן יותר. הצבע הכהה מציין את השיטה שנבחרה במחיצת הבחירה.</p>
    <div id="metrics"></div><p class="note">נ״א = נקודות אחוז. Equalized Odds ‏(EO) הוא הגדול מבין פער הרגישות ופער שיעור התראות השווא. Demographic Parity ‏(DP) הוא הפער בשיעור הסימון בין הקבוצות. ציון התועלת בבדיקה נועד לתיאור לאחר נעילת השיטה.</p></section>
    <section class="panel"><h2>השפעת הדגימה על הייצוג באימון</h2><p class="note">בדגימת יתר מספר השורות כולל עותקים של רשומות קיימות.</p>${table(["שיטה","שורות אימון","תווית חיובית","גיל 20–49","גיל 50–69","גיל 70–99","נשים","גברים"], ["baseline","over","under"].map(k=>{
      const d=data.training_mix[k];return row([data.methods[k],num(d.all.n),pct(d.all.prevalence),...Object.values(d.age).map(x=>pct(x.n/d.all.n)),...Object.values(d.sex).map(x=>pct(x.n/d.all.n))]);}).join(""))}</section>`;
  const select=document.querySelector("#part");
  const performance = document.querySelector("#performance-metric");
  const fairness = document.querySelector("#fairness-metric");
  function update() {
    document.querySelector("#performance-plot").innerHTML = comparisonPlot(select.value, performance.value, false);
    document.querySelector("#fairness-plot").innerHTML = comparisonPlot(select.value, fairness.value, true);
    document.querySelector("#metrics").innerHTML = comparison(select.value, true);
  }
  [select, performance, fairness].forEach(control => control.onchange = update);
  update();
}
function groups(){
  main.innerHTML=heading("הוגנות לפי קבוצה","השוואת רגישות, התראות שווא ושיעור סימון בקרב מטופלי הבדיקה.")+
    `<section class="panel"><div class="filter"><label>שיטה<select id="method">${options(data.methods,data.winner)}</select></label><label>חתך אוכלוסייה<select id="attr">${options({age:"קבוצת גיל",sex:"מין מתועד",intersection:"גיל ומין"},"age")}</select></label></div><div id="groupmetrics"></div><p class="note">רגישות נמדדת מתוך האשפוזים החוזרים המתועדים. שיעור התראות שווא נמדד מתוך יתר המטופלים.</p></section>`;
  const method=document.querySelector("#method"), attr=document.querySelector("#attr");
  function update(){const m=data.test[method.value], rows=m.groups[attr.value];
    document.querySelector("#groupmetrics").innerHTML=table(["קבוצה","מטופלים","חזרו לאשפוז","החמצות","רגישות","שיעור התראות שווא","שיעור סימון"],Object.entries(rows).map(([g,r])=>row([groupName(g),num(r.n),r.positive,r.fn,pct(r.recall),pct(r.fpr),pct(r.load)])).join(""))+
    `<p class="note">בחתך זה פער הרגישות הוא <b>${pp(m.gaps[attr.value].recall)}</b> נ״א. פער Equalized Odds הוא <b>${pp(fairnessGap(m,"equalized_odds",attr.value))}</b> נ״א ופער Demographic Parity הוא <b>${pp(fairnessGap(m,"demographic_parity",attr.value))}</b> נ״א.</p>`;
  }method.onchange=attr.onchange=update;update();
}
function predictPage(){
  const fields=Object.entries(data.schema.fields);
  main.innerHTML=heading("הדגמת חיזוי","הזנת נתוני שחרור וקבלת החלטת המודל שנבחר. הדוגמאות נטענות מתוך מחיצת האימון.")+
    `<div class="predictgrid"><form class="panel" id="form"><h2>נתוני שחרור לבית</h2><div class="actions"><button class="soft" type="button" data-example="0">דוגמה א׳</button><button class="soft" type="button" data-example="1">דוגמה ב׳</button></div><div class="formgrid">
    <label class="field">קבוצת גיל<select dir="ltr" name="age_group">${data.schema.ages.map(v=>`<option>${v}</option>`).join("")}</select></label>
    <label class="field">מין מתועד<select name="gender">${options(names,"Female")}</select></label>
    ${fields.map(([key,[label,min,max]])=>`<label class="field">${label}<input required type="number" name="${key}" min="${min}" max="${max}" step="1"></label>`).join("")}</div><div class="actions"><button class="primary" type="submit">חישוב חיזוי ←</button></div></form>
    <section class="panel result" aria-live="polite" id="result"></section></div>`;
  const form=document.querySelector("#form"), output=document.querySelector("#result");
  let revision=0;
  function invalidate(){revision++;output.innerHTML="<h2>תוצאת החיזוי</h2><p class='note'>לחצו על חישוב חיזוי להצגת ההחלטה עבור הערכים שבטופס.</p>";}
  function fill(i){Object.entries(data.examples[i]).forEach(([key,v])=>form.elements[key].value=v);invalidate();}
  document.querySelectorAll("[data-example]").forEach(btn=>btn.onclick=()=>fill(Number(btn.dataset.example)));
  form.oninput=invalidate;fill(0);
  form.onsubmit=async e=>{
    e.preventDefault();
    const current=++revision, payload=Object.fromEntries(new FormData(form));
    fields.forEach(([k])=>payload[k]=Number(payload[k]));
    try{
      const response=await fetch("/api/predict",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
      const result=await response.json();if(current!==revision)return;
      if(!response.ok)throw Error(result.error);
      const direction=v=>v>=0?"+":"−";
      output.innerHTML=`<p class="legend">${data.methods[result.method]}</p><h2 class="decision">${result.flag?"התיק סומן לבדיקת מעקב":"התיק מתחת לסף הסימון"}</h2><div class="numbers"><div>ציון מודל<strong>${result.score.toFixed(4)}</strong></div><div>סף סימון<strong>${result.threshold.toFixed(4)}</strong></div></div><h3>התרומות הגדולות לציון</h3><p class="note">תרומה ללוג־יחס הסיכויים לעומת ממוצע האימון. סימן חיובי מעלה את הציון.</p>
      ${result.effects.slice(0,3).map(v=>`<div class="effect">${v.label}<b dir="ltr">${direction(v.effect)}${Math.abs(v.effect).toFixed(3)}</b></div>`).join("")}<p class="note">הסימון מופעל כאשר הציון מגיע לסף. הציון אינו הסתברות קלינית מכוילת.</p>`;
    }catch(err){if(current===revision)output.textContent="שגיאה בחישוב. "+err.message;}
  };
}
const pages={overview,compare,groups,predict:predictPage};
function render(){let page=location.hash.slice(1);if(!Object.hasOwn(pages,page))page="overview";
  document.querySelectorAll("nav a").forEach(a=>{if(a.dataset.page===page)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
  pages[page]();window.scrollTo(0,0);
}
fetch("/api/experiment").then(r=>{if(!r.ok)throw Error(r.status);return r.json();}).then(d=>{data=d;render();window.addEventListener("hashchange",render);})
.catch(()=>main.innerHTML='<p class="error">טעינת תוצאות הניסוי נכשלה. יש לבדוק שהשרת המקומי פעיל ולרענן את הדף.</p>');
