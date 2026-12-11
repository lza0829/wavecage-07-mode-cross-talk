// 弦笼 07-mode-cross-talk 前端核验：红态/绿态取证 + 前端读数与接口当轮相等核验
// 运行：node fe_verify.mjs  （需先起 backend:13040 与 vite:8040）
import puppeteer from 'puppeteer';
import fs from 'node:fs';

const EV = '/workspace/evidence/frontend';
fs.mkdirSync(EV, { recursive: true });
const CHROME = '/tmp/pptr-cache/chrome-headless-shell/linux-161.0.8213.0/chrome-headless-shell-linux64/chrome-headless-shell';
const PAGE = 'http://127.0.0.1:8040/';
const API = 'http://127.0.0.1:13040';

const now = () => new Date().toISOString();
const log = (...a) => console.log(now(), ...a);

async function apiLast() {
  const r = await fetch(API + '/api/last');
  return r.json();
}
async function apiStatus() {
  const r = await fetch(API + '/api/status');
  return r.json();
}

// 由 SVG path 的 y 坐标数波峰（鼓包）数：偏离中线 y=70 的符号段数
function humpsFromPath(d) {
  const ys = [...d.matchAll(/[ML]([\d.]+),([\d.]+)/g)].map((m) => parseFloat(m[2]));
  const signs = [];
  for (const y of ys) {
    const v = 70 - y;
    if (Math.abs(v) < 0.6) continue; // 容差，忽略贴线点
    signs.push(v > 0 ? 1 : -1);
  }
  if (!signs.length) return 0;
  let seg = 1;
  for (let i = 1; i < signs.length; i++) if (signs[i] !== signs[i - 1]) seg++;
  return seg;
}

const results = { 记录: [] };
function rec(name, data) {
  results.记录.push({ 项目: name, 时间: now(), ...data });
  log(name, JSON.stringify(data));
}

const browser = await puppeteer.launch({
  executablePath: CHROME,
  protocolTimeout: 600000,
  args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage'],
  env: {
    ...process.env,
    LD_LIBRARY_PATH: '/tmp/sysroot/usr/lib/x86_64-linux-gnu:/tmp/sysroot/lib/x86_64-linux-gnu',
    FONTCONFIG_FILE: '/tmp/sysroot/etc/fonts/fonts.conf',
  },
});
const page = await browser.newPage();
await page.setViewport({ width: 1500, height: 950 });
page.on('console', (m) => log('[页面]', m.text().slice(0, 120)));
page.on('pageerror', (e) => log('[页面错误]', String(e).slice(0, 200)));

async function clickButtonByText(text) {
  const ok = await page.evaluate((t) => {
    const b = [...document.querySelectorAll('button')].find((x) => x.textContent.trim() === t);
    if (!b) return false;
    b.click();
    return true;
  }, text);
  if (!ok) throw new Error('按钮未找到: ' + text);
}
async function clickCaseByTitle(title) {
  const ok = await page.evaluate((t) => {
    const b = [...document.querySelectorAll('.case-list button')].find(
      (x) => x.querySelector('.t')?.textContent.trim() === t,
    );
    if (!b) return false;
    b.click();
    return true;
  }, title);
  if (!ok) throw new Error('工况未找到: ' + title);
}
async function waitSummary(text, timeout = 300000) {
  await page.waitForFunction(
    (t) => [...document.querySelectorAll('.bench .note')].some((n) => n.textContent.includes(t)),
    { timeout, polling: 1000 },
    text,
  );
}
async function snap() {
  return page.evaluate(() => {
    const meter = (name) => {
      const m = [...document.querySelectorAll('.gates .meter')].find((x) =>
        x.querySelector('.lab-row span')?.textContent.trim() === name,
      );
      if (!m) return null;
      return {
        读数: m.querySelector('.val')?.textContent.trim(),
        灯: m.querySelector('.lamp')?.textContent.trim(),
        样式: m.className,
      };
    };
    const path = document.querySelector('.wave-svg path')?.getAttribute('d') || '';
    return {
      弦册当前标题: document.querySelector('.bench-head h2')?.textContent.trim(),
      弦床说明: document.querySelector('.bench-head p')?.textContent.trim(),
      弦床路径: path,
      闸列: {
        稳定比: meter('稳定比'),
        能量漂移: meter('能量漂移'),
        对照误差: meter('对照误差'),
        内存安检: meter('内存安检'),
        求解耗时: meter('求解耗时'),
      },
      弦况摘要: document.querySelector('.foot pre')?.textContent || '',
      演练结果: document.querySelector('.foot .checks')?.textContent || '',
      演练结论: [...document.querySelectorAll('.foot .note')]
        .map((n) => n.textContent.trim())
        .filter((t) => t.includes('通过') || t.includes('未过')),
    };
  });
}

log('打开前端页面');
for (let attempt = 1; attempt <= 3; attempt++) {
  try {
    await page.goto(PAGE, { waitUntil: 'domcontentloaded', timeout: 60000 });
    break;
  } catch (e) {
    log('页面加载重试', attempt, String(e).slice(0, 120));
    if (attempt === 3) throw e;
    await new Promise((r) => setTimeout(r, 2000));
  }
}
// vite 开发服务器可能因依赖优化触发整页刷新，等待应用就绪需容忍帧分离
let ready = false;
for (let i = 0; i < 6 && !ready; i++) {
  try {
    await page.waitForSelector('.case-list button', { timeout: 60000 });
    ready = true;
  } catch (e) {
    log('等待应用就绪重试', i + 1, String(e).slice(0, 80));
  }
}
if (!ready) throw new Error('前端应用未就绪');

// —— 第一步：二阶正弦推进求解（二阶独立过关证据）——
await clickCaseByTitle('二阶正弦弦');
await clickButtonByText('推进求解');
await waitSummary('二阶正弦弦');
const s2 = await snap();
const h2 = humpsFromPath(s2.弦床路径);
rec('二阶独立过关', {
  标题: s2.弦册当前标题,
  对照误差读数: s2.闸列.对照误差?.读数,
  波峰数: h2,
  摘要首行: s2.弦况摘要.split('\n')[1],
  通过: s2.弦册当前标题 === '二阶正弦弦' && h2 === 2 && s2.闸列.对照误差?.读数 === '0.000419',
});

// —— 第二步：只改选一阶（不重新推进）→ 红态取证 ——
await clickCaseByTitle('正弦安全弦');
await new Promise((r) => setTimeout(r, 800)); // 等标题渲染
const redSnap = await snap();
const redHumps = humpsFromPath(redSnap.弦床路径);
const redLast = await apiLast();
const red = {
  类型: '红态',
  现象: '切回一阶（仅改弦册标题、未重新推进求解）后，对照量级与波峰数目仍残留二阶特征',
  弦册当前标题: redSnap.弦册当前标题,
  闸列对照误差读数: redSnap.闸列.对照误差?.读数,
  弦床波峰数: redHumps,
  底栏摘要工况行: redSnap.弦况摘要.split('\n')[1],
  接口最近求解工况: redLast.最近求解?.工况编号,
  判据: '标题为一阶但闸列对照读数/弦床峰数/底栏摘要仍为二阶',
};
red.成立 =
  red.弦册当前标题 === '正弦安全弦' &&
  red.闸列对照误差读数 === '0.000419' &&
  red.弦床波峰数 === 2 &&
  (red.底栏摘要工况行 || '').includes('二阶正弦弦');
rec('红态记录', red);
await page.screenshot({ path: EV + '/red_state.png', fullPage: true });
fs.writeFileSync(EV + '/red_record.json', JSON.stringify({ 时间: now(), ...red, 快照: redSnap }, null, 2));

// —— 第三步：重新推进求解 → 绿态取证（五处同轮对齐）——
await clickButtonByText('推进求解');
await waitSummary('正弦安全弦');
const greenSnap = await snap();
const greenHumps = humpsFromPath(greenSnap.弦床路径);
const greenLast = await apiLast();
const gl = greenLast.最近求解 || {};
const fmt = {
  稳定比: Number(gl.稳定比).toFixed(4),
  能量漂移: Number(gl.能量漂移).toFixed(5),
  对照误差: Number(gl.最大对照误差).toFixed(6),
  求解耗时: Number(gl.耗时毫秒).toFixed(1) + ' ms',
};
const equality = {
  稳定比: { 页面: greenSnap.闸列.稳定比?.读数, 接口: fmt.稳定比, 相等: greenSnap.闸列.稳定比?.读数 === fmt.稳定比 },
  能量漂移: { 页面: greenSnap.闸列.能量漂移?.读数, 接口: fmt.能量漂移, 相等: greenSnap.闸列.能量漂移?.读数 === fmt.能量漂移 },
  对照误差: { 页面: greenSnap.闸列.对照误差?.读数, 接口: fmt.对照误差, 相等: greenSnap.闸列.对照误差?.读数 === fmt.对照误差 },
  求解耗时: { 页面: greenSnap.闸列.求解耗时?.读数, 接口: fmt.求解耗时, 相等: greenSnap.闸列.求解耗时?.读数 === fmt.求解耗时 },
  摘要: { 页面含接口摘要: greenSnap.弦况摘要.includes(gl.摘要 || '∅'), 接口摘要: gl.摘要 },
};
const green = {
  类型: '绿态',
  现象: '重新推进求解后，弦册标题、弦床峰形、闸列指标、弦况摘要同轮对齐为一阶，且与接口读数当轮相等',
  弦册当前标题: greenSnap.弦册当前标题,
  闸列对照误差读数: greenSnap.闸列.对照误差?.读数,
  弦床波峰数: greenHumps,
  底栏摘要工况行: greenSnap.弦况摘要.split('\n')[1],
  接口最近求解工况: gl.工况编号,
  前端与接口当轮相等: equality,
};
green.成立 =
  green.弦册当前标题 === '正弦安全弦' &&
  green.闸列对照误差读数 === '0.000473' &&
  green.弦床波峰数 === 1 &&
  (green.底栏摘要工况行 || '').includes('正弦安全弦') &&
  gl.工况编号 === 'sine_safe' &&
  equality.稳定比.相等 && equality.能量漂移.相等 && equality.对照误差.相等 && equality.求解耗时.相等 &&
  equality.摘要.页面含接口摘要 === true;
rec('绿态记录', green);
await page.screenshot({ path: EV + '/green_state.png', fullPage: true });

// —— 第四步：同轮跑「对照合取」演练，补齐五处对齐之演练结果 ——
await page.select('.drill-row select', 'drill_compare');
await clickButtonByText('跑演练');
await page.waitForFunction(
  () => [...document.querySelectorAll('.foot .note')].some((n) => n.textContent.includes('「对照合取」通过')),
  { timeout: 300000, polling: 1000 },
);
const drillSnap = await snap();
const drillLast = await apiLast();
const 演练对齐 = {
  演练结果文本: drillSnap.演练结论,
  演练核对: drillSnap.演练结果,
  演练后闸列对照读数: drillSnap.闸列.对照误差?.读数,
  接口同轮对照误差: Number(drillLast.最近求解?.最大对照误差).toFixed(6),
  演练后摘要仍为一阶: drillSnap.弦况摘要.includes('正弦安全弦') && !drillSnap.弦况摘要.includes('二阶'),
};
演练对齐.同轮相等 = 演练对齐.演练后闸列对照读数 === 演练对齐.接口同轮对照误差;
rec('演练结果同轮对齐', 演练对齐);

green.演练结果 = 演练对齐;
green.五处对齐 =
  green.成立 && 演练对齐.同轮相等 && 演练对齐.演练后摘要仍为一阶 &&
  (drillSnap.演练结论 || []).some((t) => t.includes('通过'));
fs.writeFileSync(EV + '/green_record.json', JSON.stringify({ 时间: now(), ...green, 快照: { ...greenSnap, 弦床路径: '<见截图>' } }, null, 2));

const st = await apiStatus();
rec('收尾计数', { 求解次数: st.求解次数, 安检次数: st.安检次数, 演练次数: st.演练次数, 进程异常: st.进程异常 });

results.红态成立 = red.成立;
results.绿态成立 = green.成立;
results.五处对齐 = green.五处对齐;
results.时间顺序 = '红态记录时间早于绿态记录时间';
fs.writeFileSync(EV + '/fe_verdicts.json', JSON.stringify(results, null, 2));
log('红态成立=', red.成立, '绿态成立=', green.成立, '五处对齐=', green.五处对齐);
await browser.close();
process.exit(red.成立 && green.成立 && green.五处对齐 ? 0 : 1);
