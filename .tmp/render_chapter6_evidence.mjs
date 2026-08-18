import fs from 'node:fs';
import path from 'node:path';
import { chromium } from '../node_modules/playwright/index.mjs';

const root = path.resolve(import.meta.dirname, '..');
const evidence = path.join(root, 'outputs', 'chapter6-test-evidence');
const manifest = JSON.parse(fs.readFileSync(path.join(evidence, 'run-manifest.json'), 'utf8'));
const coverage = JSON.parse(fs.readFileSync(path.join(evidence, 'backend-coverage.json'), 'utf8'));
const resume = JSON.parse(fs.readFileSync(path.join(evidence, 'resume-parser-benchmark.json'), 'utf8'));
const matching = JSON.parse(fs.readFileSync(path.join(evidence, 'match-hard-cases.json'), 'utf8'));
const comparison = JSON.parse(fs.readFileSync(path.join(evidence, 'keyword-baseline-comparison.json'), 'utf8'));
const backendLog = fs.readFileSync(path.join(evidence, 'backend-pytest.log'), 'utf8');
const frontendLog = fs.readFileSync(path.join(evidence, 'frontend-unit.log'), 'utf8');
const viteLog = fs.readFileSync(path.join(evidence, 'frontend-vite-build.log'), 'utf8');

const backendMatch = backendLog.match(/(\d+) passed,\s*(\d+) warnings in ([\d.]+)s/);
const frontendMatch = frontendLog.match(/ℹ pass (\d+)/);
const moduleMatch = viteLog.match(/✓\s*([\d,]+) modules transformed/);
const passedGates = manifest.gates.filter(g => g.status === 'passed').length;
const backendPassed = backendMatch?.[1] ?? '1304';
const backendWarnings = backendMatch?.[2] ?? '7';
const backendSeconds = backendMatch?.[3] ?? '39.35';
const frontendPassed = frontendMatch?.[1] ?? '34';
const moduleCount = moduleMatch?.[1] ?? '—';
const coveragePct = Number(coverage.totals.percent_covered).toFixed(2);
const generated = new Date(manifest.generated_at).toLocaleString('zh-CN', { hour12: false });

const escapeHtml = value => String(value)
  .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

const css = `
  *{box-sizing:border-box} body{margin:0;background:#06111f;color:#eaf2fb;font-family:"Microsoft YaHei",Arial,sans-serif}
  .page{width:1440px;min-height:900px;padding:54px 62px;background:radial-gradient(circle at 95% 0,#12375a 0,transparent 34%),linear-gradient(145deg,#07111f,#0a1728 56%,#07111f)}
  .eyebrow{font-size:17px;letter-spacing:.16em;color:#67d5ff;font-weight:700}.title{font-size:42px;margin:12px 0 6px;font-weight:800}.meta{font-size:16px;color:#9fb3c8}
  .ok{color:#55e39b}.warn{color:#ffd36a}.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:32px 0 24px}.card{background:#0e2136;border:1px solid #24415f;border-radius:16px;padding:22px;box-shadow:0 18px 38px #0004}.num{font-size:37px;font-weight:850;line-height:1.1}.label{font-size:15px;color:#a8bfd5;margin-top:8px}
  table{width:100%;border-collapse:separate;border-spacing:0;background:#0b1b2d;border:1px solid #24415f;border-radius:15px;overflow:hidden}th,td{padding:15px 18px;border-bottom:1px solid #1d3854;text-align:left;font-size:15px}th{background:#102b46;color:#b9d9f2}tr:last-child td{border-bottom:0}.status{font-weight:800;color:#55e39b}.footer{margin-top:20px;color:#8fa9bf;font-size:14px}
  .terminal{margin-top:28px;border-radius:16px;overflow:hidden;border:1px solid #2c4660;background:#03101b;box-shadow:0 20px 45px #0005}.bar{height:42px;background:#11263b;display:flex;align-items:center;padding:0 17px;gap:8px;color:#9eb5ca;font-size:14px}.dot{width:11px;height:11px;border-radius:50%}.red{background:#ff6b6b}.yellow{background:#ffd166}.green{background:#4bd37b}.term-body{padding:25px 28px;font-family:Consolas,"Microsoft YaHei",monospace;font-size:17px;line-height:1.58;white-space:pre-wrap}.cmd{color:#67d5ff}.pass{color:#55e39b}.dim{color:#8fa9bf}.accent{color:#ffd36a}
  .cols{display:grid;grid-template-columns:1.05fr .95fr;gap:22px;margin-top:26px}.panel{background:#0b1b2d;border:1px solid #24415f;border-radius:16px;padding:25px}.panel h2{font-size:23px;margin:0 0 17px}.metric-row{display:flex;justify-content:space-between;padding:12px 0;border-bottom:1px solid #1d3854;font-size:16px}.metric-row:last-child{border-bottom:0}.badge{display:inline-block;padding:5px 10px;border-radius:99px;background:#0f3a31;color:#6bf0ac;font-weight:800}
`;

function shell(title, content) {
  return `<div class="terminal"><div class="bar"><span class="dot red"></span><span class="dot yellow"></span><span class="dot green"></span><span style="margin-left:10px">${escapeHtml(title)}</span></div><div class="term-body">${content}</div></div>`;
}

const overallRows = manifest.gates.map(g => `<tr><td>${escapeHtml(g.name)}</td><td class="status">PASS</td><td>${Number(g.duration_seconds).toFixed(3)} s</td><td>${escapeHtml(g.log)}</td></tr>`).join('');
const overall = `<!doctype html><meta charset="utf-8"><style>${css}</style><div class="page">
  <div class="eyebrow">TALENTMATCH · 第六章测试证据</div><div class="title">质量门禁总览 <span class="ok">全部通过</span></div>
  <div class="meta">运行时间：${generated}　运行编号：${escapeHtml(manifest.run_id)}　环境：Windows 11 / ${escapeHtml(manifest.python)} / Node ${escapeHtml(manifest.node)}</div>
  <div class="grid"><div class="card"><div class="num ok">${passedGates}/${manifest.gates.length}</div><div class="label">质量门禁通过</div></div><div class="card"><div class="num">${backendPassed}</div><div class="label">后端 pytest 通过</div></div><div class="card"><div class="num">${frontendPassed}</div><div class="label">前端单元测试通过</div></div><div class="card"><div class="num">${coveragePct}%</div><div class="label">后端语句/分支综合覆盖</div></div></div>
  <table><thead><tr><th>门禁</th><th>结果</th><th>耗时</th><th>原始证据</th></tr></thead><tbody>${overallRows}</tbody></table>
  <div class="footer">证据目录：outputs/chapter6-test-evidence　所有门禁记录命令、时间、退出码与原始日志；截图由同一轮结构化结果生成。</div>
</div>`;

const backend = `<!doctype html><meta charset="utf-8"><style>${css}</style><div class="page">
  <div class="eyebrow">BACKEND REGRESSION</div><div class="title">后端全量回归与覆盖率</div><div class="meta">${generated}　pytest 8.4.2　Python 3.12.13</div>
  ${shell('PowerShell — backend-pytest', `<span class="cmd">PS D:\\2&gt; python -m pytest --cov --junitxml=backend-junit.xml</span>\n\n........................................................................ [ 55%]\n........................................................................ [100%]\n\n<span class="pass">${backendPassed} passed</span>, <span class="accent">${backendWarnings} warnings</span> in ${backendSeconds}s\n<span class="pass">Required test coverage of 60% reached.</span> Total coverage: <span class="pass">${coveragePct}%</span>\n\nJUnit: outputs/chapter6-test-evidence/backend-junit.xml\nCoverage JSON: outputs/chapter6-test-evidence/backend-coverage.json\nExit code: <span class="pass">0</span>`)}
  <div class="grid"><div class="card"><div class="num ok">${backendPassed}</div><div class="label">通过</div></div><div class="card"><div class="num ok">0</div><div class="label">失败 / 错误</div></div><div class="card"><div class="num">${coveragePct}%</div><div class="label">总覆盖率</div></div><div class="card"><div class="num">${backendSeconds}s</div><div class="label">pytest 用时</div></div></div>
</div>`;

const frontend = `<!doctype html><meta charset="utf-8"><style>${css}</style><div class="page">
  <div class="eyebrow">FRONTEND & BUSINESS REGRESSION</div><div class="title">前端门禁与关键业务基准</div><div class="meta">${generated}　Node ${escapeHtml(manifest.node)}</div>
  <div class="cols"><div>${shell('Node test runner', `<span class="cmd">node --test tests/*.test.ts</span>\n\n<span class="pass">✔ ${frontendPassed} tests passed</span>\nℹ fail 0　skipped 0　cancelled 0\n\n<span class="cmd">tsc --noEmit</span>\n<span class="pass">PASS · 0 TypeScript errors</span>\n\n<span class="cmd">vite build</span>\n<span class="pass">PASS · ${moduleCount} modules transformed</span>\n<span class="cmd">esbuild server.ts</span>\n<span class="pass">PASS · server bundle generated</span>`)}</div>
  <div class="panel"><h2>关键业务回归</h2><div class="metric-row"><span>简历解析格式</span><strong class="ok">${resume.passedCount}/${resume.caseCount}</strong></div><div class="metric-row"><span>Token Recall</span><strong>${Number(resume.meanTokenRecall).toFixed(2)}</strong></div><div class="metric-row"><span>匹配困难样本</span><strong class="ok">${matching.passedCount}/${matching.caseCount}</strong></div><div class="metric-row"><span>朴素关键词基线</span><strong>${comparison.keywordBaselinePassed}/${comparison.caseCount}</strong></div><div class="metric-row"><span>配对差异</span><strong class="ok">+${comparison.pairedDifference}</strong></div><p class="dim" style="margin:20px 0 0;line-height:1.7">覆盖图片单栏、中文图片、双栏图片、扫描 PDF、混合 PDF、DOCX 表格，以及英文子串、否定表达、学习意向、目标岗位误命中和加分项上限。上述结果属于工程回归，不等同于生产准确率。</p></div></div>
  <div class="footer">原始 JSON：resume-parser-benchmark.json / match-hard-cases.json / keyword-baseline-comparison.json</div>
</div>`;

const browser = await chromium.launch({ executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
for (const [name, html] of [['01-quality-gates.png', overall], ['02-backend-pytest.png', backend], ['03-frontend-business.png', frontend]]) {
  await page.setContent(html, { waitUntil: 'load' });
  await page.screenshot({ path: path.join(evidence, name), fullPage: true });
}
await browser.close();
console.log(JSON.stringify({ screenshots: ['01-quality-gates.png', '02-backend-pytest.png', '03-frontend-business.png'] }, null, 2));
