'use strict';
const $ = id => document.getElementById(id);
const form = $('form'), question = $('question'), engine = $('engine'), upload = $('upload');
const prompts = {
  demo: 'How does Optimized_beta compare with Equal_weight_beta across the sample?',
  papers: 'Portfolio diversification and systematic risk in emerging markets',
  file: ''
};
const hints = {
  demo: 'Six synthetic portfolio observations. No market data.',
  file: 'One CSV, TXT or text-based PDF, up to 2 MiB. Use UTF-8.',
  papers: 'Sends search terms to Crossref. Use public keywords only.'
};
let current = 'demo', result, config;
function switchMode() {
  if (question.value !== prompts[current]) prompts[current] = question.value;
  current = form.elements.mode.value;
  question.value = prompts[current];
  question.placeholder = 'What would you like to investigate?';
  $('hint').textContent = hints[current];
  upload.hidden = current !== 'file';
  upload.required = !upload.hidden;
}
function explain() {
  const ai = engine.value === 'ai';
  $('badge').textContent = ai ? config.model : 'No model needed';
  $('explain').textContent = ai ? 'All four agents use the same local model. Verify its interpretation.' :
    'Ranks and checks evidence without generating AI text.';
}
function status(step, label) {
  $('state').textContent = label;
  document.querySelectorAll('ol li').forEach((li,i) => {
    li.className = step > i+1 ? 'done' : step === i+1 ? 'active' : '';
    li.querySelector('b').textContent = step > i+1 ? '✓' : '0'+(i+1);
  });
}
function fail(message) {
  $('error').textContent = message;
  $('error').hidden = false;
  status(0,'Stopped');
}
function node(tag,text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}
function show(r) {
  result = r;
  const src = r.source, rows = r.review.accepted;
  $('title').textContent = r.question;
  $('meta').textContent = [src.origin,r.engine,r.created].join('   ·   ');
  $('summary').textContent = r.summary;
  $('evidence').replaceChildren();
  for (const row of rows) {
    const section = document.createElement('section');
    section.append(node('b',row.id+'   ·   '));
    if (src.origin === 'Crossref' && row.locator.startsWith('https://doi.org/')) {
      const link = node('a',row.locator);
      link.href = row.locator;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      section.append(link);
    } else section.append(node('b',row.locator));
    section.append(node('p',row.text));
    $('evidence').append(section);
  }
  $('coverage').textContent = rows.length+' of '+r.total+' records retained after ranking and source checks. '+
    'Review the original evidence before citing. Search focus · '+src.focus;
  $('limits').replaceChildren(...src.notes.map(t => node('li',t)));
  $('checksum').textContent = src.sha256 ? 'Source SHA-256 · '+src.sha256 : '';
  $('output').hidden = false;
  $('output').scrollIntoView({block:'start'});
  status(5,'Complete');
}
function save(ext,text) {
  const a = node('a','');
  a.href = URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
  a.download = 'LIMBIRD-report.'+ext;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
$('md').onclick = ()=>save('md',result.markdown);
$('json').onclick = ()=>save('json',JSON.stringify(result,null,2));
$('print').onclick = ()=>window.print();
form.querySelectorAll('input[type=radio]').forEach(el=>el.onchange=switchMode);
engine.onchange = explain;
form.onsubmit = async event => {
  event.preventDefault();
  const data = new FormData(form);
  if (current === 'file') data.append('file',upload.files[0]);
  $('error').hidden = $('output').hidden = $('inputs').disabled = true;
  result = null;
  status(0,'Starting');
  try {
    const res = await fetch('/run',{method:'POST',headers:{'X-Limbird':'research'},body:data});
    if (!res.ok) throw new Error((await res.json()).detail || 'Invalid request.');
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    while (true) {
      const part = await reader.read();
      if (part.done) break;
      buffer += part.value;
      const lines = buffer.split('\n');
      buffer = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        if (event.error) throw new Error(event.error);
        if (event.step) status(event.step,'Step '+event.step+' / 4');
        if (event.result) show(event.result);
      }
    }
    if (!result) throw new Error('Incomplete response. Please try again.');
  } catch(err) { fail(err.message); }
  finally { $('inputs').disabled = false; }
};
async function init() {
  config = await (await fetch('/config')).json();
  $('env').textContent = config.demo ? 'Public demo' : 'Local · v1.1';
  if (config.demo) {
    $('filetab').hidden = true;
    engine.options[1].remove();
  }
  question.value = prompts.demo;
  switchMode();
  explain();
  $('inputs').disabled = false;
}
init().catch(()=>fail('Start the app with python app.py and open the local address.'));
