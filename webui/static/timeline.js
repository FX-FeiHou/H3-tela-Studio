/* Timeline drafts reference Studio assets by path, never by copied media data. */
'use strict';
const Timeline = (() => {
  const clip = (sec = 5) => ({ sec, text: '', join: 'guide', overlap: 22, strength: 0.10, omit: [] });
  const joins = { guide: '引导', redraw: '引导＋重绘', cut: '硬切' };
  const overlap = (c, i) => i && c.join !== 'cut' ? c.overlap : 0;
  const active = () => tab === 'long';
  const sampleUrl = '/static/timeline/lake.mp4';
  const stamp = f => `${String(Math.floor(f / 1440)).padStart(2, '0')}:${(f / 24 % 60).toFixed(1).padStart(4, '0')}`;
  const pad = n => String(n).padStart(2, '0');
  const num = (v, min, max) => clamp(Math.round(+v || min), min, max);
  const field = (id, name, value, max, min = 1) =>
    `<label>${name}<input type="number" class="num" data-number="${id}" value="${value}" min="${min}" max="${max}" step="1" aria-label="${name}">秒</label>`;
  const icon = (action, name, title, disabled = false) =>
    `<button type="button" data-act="${action}" title="${title}" aria-label="${title}" ${disabled ? 'disabled' : ''}>${ic(name)}</button>`;
  const select = (id, label, value, list) =>
    `<label>${label}<select data-opt="${id}" aria-label="${label}">${list.map(([k, n]) => `<option value="${k}" ${k == value ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`;
  function distribute(total) {
    const n = total <= 15 ? 1 : Math.ceil((total - 1) / 14);
    return Array.from({ length: n }, (_, i) => clip(Math.floor(total / n) + (i < total % n ? 1 : 0)));
  }
  function create() {
    return {
      mode: 'shots', seconds: 18, wf: 124, ov: 22, blend: 'pin',
      shots: [clip(6), clip(6), clip(6)], windows: [], index: 1,
    };
  }
  // Drafts can also arrive from embedded MP4 metadata or the agent API.
  const knownDrafts = new WeakSet();
  function draft() {
    const t = S().timeline;
    if (knownDrafts.has(t)) return t;
    const safe = create();
    const pick = (v, choices, fallback) => choices.includes(v) ? v : fallback;
    const clean = c => ({
      sec: num(c?.sec, 1, 15),
      text: typeof c?.text === 'string' ? c.text : '',
      join: pick(c?.join, Object.keys(joins), 'guide'),
      overlap: pick(c?.overlap, [5, 22, 39, 56], 22),
      strength: Number.isFinite(c?.strength) ? clamp(c.strength, 0, .95) : .1,
      omit: Array.isArray(c?.omit) ? c.omit.filter(k => typeof k === 'string') : [],
    });
    if (t && typeof t === 'object') {
      safe.mode = t.mode === 'windows' ? 'windows' : 'shots';
      safe.seconds = num(t.seconds, 1, MAX_SEC);
      safe.wf = pick(t.wf, [73, 90, 124, 141, 192, 243, 362], 124);
      safe.ov = pick(t.ov, [5, 22, 39, 56], 22);
      safe.blend = pick(t.blend, ['pin', 'warmup', 'average', 'auto'], 'pin');
      if (Array.isArray(t.shots) && t.shots.length) safe.shots = t.shots.slice(0, 64).map(clean);
      if (Array.isArray(t.windows)) safe.windows = t.windows.slice(0, 850).map(clean);
      safe.index = num(t.index, 0, 849);
      if (typeof t.job === 'string') safe.job = t.job;
    }
    knownDrafts.add(safe);
    return S().timeline = safe;
  }
  function sources() {
    const s = S(), tags = tokens(), list = [];
    for (const key of ['pics', 'vids', 'audio']) {
      const slot = TABS.long.slots.find(x => x.key === key);
      s.assets[key].slice(0, slotMax(slot)).forEach((x, i) => {
        const tag = tags[key][i], id = `${key}:${x.path}`;
        const spec = key === 'pics' ? (s.refSize === 'max' ? ':max' : '') + (x.promptOnly ? ':prompt' : '')
          : key === 'vids' && x.mp ? ':' + x.mp : '';
        list.push({ tag, id, path: x.path, spec, kind: x.kind, poster: x.poster || (x.kind === 'image' && x.path) });
      });
    }
    return list;
  }
  // Store independent timelines so switching modes or shortening a window run preserves notes.
  function plan() {
    const t = draft(), shots = t.mode === 'shots', refs = sources();
    let end = 0;
    const ranges = shots ? t.shots.map(c => c.sec * FPS)
      : winList(framesFor(t.seconds), t.wf, t.ov).map(([a, b], i, wins) => b - (i ? wins[i - 1][1] : 0));
    const rows = ranges.map((frames, i) => {
      const c = t[t.mode][i] ||= clip();
      const start = end;
      end += frames;
      const tail = shots ? overlap(c, i) : 0;
      return { c, i, frames, start, end, tail, refs: refs.filter(x => (!shots && x.kind === 'audio') || !c.omit.includes(x.id)) };
    });
    t.index = num(t.index, 0, rows.length - 1);
    return { t, shots, refs, rows, frames: end, duration: end / FPS, row: rows[t.index] };
  }
  function promptFor(row, p) {
    let text = [S().prompt.trim(), row.c.text.trim()].filter(Boolean).join('\n\n');
    if (!text) throw new Error(`第 ${row.i + 1} 段：请填写公共提示词或本段提示词`);
    if (text.includes('||') || /\s\|\s/.test(text)) throw new Error('时间线会自动分段，请把 || 两侧的内容分配到各段');
    // --shots renumbers per-shot assets; :w scoping keeps global numbering.
    text = text.replace(/<(Picture|Video|Audio) (\d+)>/g, (token, kind, n) => {
      const same = row.refs.filter(r => r.tag.startsWith(kind + ' '));
      const idx = same.findIndex(r => r.tag === `${kind} ${n}`);
      if (idx < 0) throw new Error(`第 ${row.i + 1} 段引用了未选中的 ${kind} ${n}`);
      return p.shots ? `<${kind} ${idx + 1}>` : token;
    });
    return text;
  }
  function build() {
    const s = S(), p = plan(), { t, shots, rows } = p;
    const target = $('[data-number=total]', root);
    if (shots && target && +target.value !== p.duration) throw new Error('目标时长已修改，先点「均分」更新分镜');
    if (shots && p.duration > MAX_SEC) throw new Error('时间线超过 10 分钟，请缩短或分批生成');
    if (inpMode() || s.cn.on || s.autoFix || presetOf().id === 'remake' || upMode()) {
      throw new Error('时间线请先关闭重绘、自动修脸、ControlNet、Remake 和超分。可在成片上单独处理。');
    }
    const texts = rows.map(r => promptFor(r, p));
    const [job] = baseJobs({ prompt: texts[0], len: t.seconds, win: false });
    const r = job.request;
    job.form = deep(s);
    delete job.form.timeline.job;
    job.expand = false;
    r.frames = p.frames;
    delete r.refs;
    if ((s.assets.first.length || s.assets.last.length) && /ref2va/i.test(baseName(job.profile.checkpoint))) {
      throw new Error('首尾帧需要 FL2VA 主模型。当前为 Ref2VA，请改用参考图，或切换主模型和匹配的 LoRA');
    }
    if (s.assets.first.length) r.first_frame = s.assets.first[0].path;
    if (s.assets.last.length) r.last_frame = s.assets.last[0].path;
    if (shots) {
      if (+r.cfg > 1 && !r.prompt_neg) throw new Error('CFG 大于 1 时需要反向提示词');
      job.handoffs = rows.map(({ i, c, frames, tail }) => {
        if (tail && tail > rows[i - 1].frames) throw new Error(`第 ${i+1} 镜：上镜长度不足 ${tail} 帧，请减少重叠`);
        if (frames + tail > 362) throw new Error(`第 ${i+1} 镜：含重叠后超过 362 帧，请缩短至 ${Math.floor((362-tail)/FPS)} 秒或更少`);
        return { keep: frames, overlap: tail, redraw: i && c.join === 'redraw' ? c.strength : 0 };
      });
      r.shots = rows.map(({ i, frames, tail, refs }) => {
        const shot = { prompt: texts[i], frames: framesFor((frames + tail) / FPS), chain: !!tail };
        if (refs.length) shot.ref = refs.map(x => x.path + x.spec);
        if (!i && r.first_frame) shot.first_frame = r.first_frame;
        if (i === rows.length - 1 && r.last_frame) shot.last_frame = r.last_frame;
        return shot;
      });
      delete r.first_frame;
      delete r.last_frame;
    } else {
      const included = p.refs.map(x => rows.filter(row => row.refs.includes(x)).map(row => row.i));
      const unused = included.findIndex(a => !a.length);
      if (unused >= 0) throw new Error(`${p.refs[unused].tag} 未在任何窗口使用，请从素材栏移除或为它选择窗口`);
      if (p.refs.length) r.refs = p.refs.map((x, i) => {
        const suffix = included[i].length === rows.length ? '' : ':w' + included[i].join(',');
        return x.path + x.spec.replace(/:prompt$/, '') + suffix + (x.spec.endsWith(':prompt') ? ':prompt' : '');
      });
      r.prompt = texts.join(' || ');
      if (rows.length > 1) {
        r.window_frames = t.wf;
        r.window_overlap = t.ov;
        r.window_blend = MULTISTEP.includes(r.sampler) ? 'pin' : t.blend;
        r.cfg = 1;
        delete r.prompt_neg;
        r.options = (r.options || []).filter(o => !/^(guidance|slg)=/.test(o));
      }
    }
    return job;
  }
  function stage() {
    const visual = plan().row.refs.find(x => x.kind !== 'audio') || S().assets.first[0] || S().assets.last[0];
    if (visual) return mediaPane(visual.path, '参考预览', false);
    if (sources().length) return `<div class="pane"><div class="pane-label">本段无画面参考</div>${ic('video')}</div>`;
    return `<div class="pane tl-sample"><div class="pane-label">示例片 · 湖畔</div>${playerHtml(sampleUrl, 'muted poster="/static/timeline/1.jpg"')}</div>`;
  }
  function updatePosters() {
    if (!active()) return;
    const result = selItem();
    $$('.tl-cell [data-demo]', root).forEach(img => {
      if (result?.poster) img.src = fileUrl(result.poster);
      else img.src = img.dataset.demo;
    });
  }
  function clipHtml(row, p, demo) {
    const { i, c, frames, start, end } = row, label = `${stamp(start)} – ${stamp(end)}`;
    const pic = row.refs.find(r => r.poster);
    const title = c.text.trim() || '沿用全片提示词';
    const sample = `/static/timeline/${(i % 3) + 1}.jpg`;
    const source = pic ? fileUrl(pic.poster) : demo ? fileUrl(selItem()?.poster) || sample : '';
    const carry = p.shots ? row.tail : i ? p.t.wf - frames : 0;
    return `<div class="tl-cell" style="flex:${frames} 0 0">
      <small class="num" data-time="${i}">${stamp(start)}</small>
      <button data-clip="${i}" draggable="${p.shots}" aria-pressed="${i === p.t.index}" title="${label} · ${esc(title)}">
        ${source ? `<img alt="" src="${source}" ${demo ? `data-demo="${sample}"` : ''}>` : `<span class="tl-placeholder">${ic('video')}</span>`}
        <span><b>${p.shots ? '分镜' : '窗口'} ${pad(i + 1)}
        <strong class="num">${+(frames / FPS).toFixed(1)}s</strong></b><span data-caption>${esc(title)}</span></span>
      </button>
      <div class="tl-join-lane">${carry ? `<button data-clip="${i}" class="tl-seam" title="接缝 ${i} · ${carry} 帧">
          <i></i>${p.shots ? joins[c.join] : '重叠'} · ${carry}f</button>` : i ? `<button class="tl-seam" data-clip="${i}" title="编辑接缝 ${i}">${ic('scissors', 's')} 硬切</button>` : ''}</div>
    </div>`;
  }
  function header(mode) {
    return `<div class="tl-head"><b>${ic('frames')} 时间线</b><div class="tl-modes">
      ${[['shots', '分镜接续'], ['windows', '连续分窗']].map(([k, name]) =>
        `<button data-mode="${k}" aria-pressed="${k === mode}">${name}</button>`).join('')}</div>
      <span class="grow"></span><span class="tl-summary num"></span></div>`;
  }
  function render() {
    const el = $('#timeline'), s = S();
    const enabled = active();
    for (const id of ['#timeline', '#tl-editor', '#tl-library', '#tl-global']) $(id).hidden = !enabled;
    $('.main').classList.toggle('tl-open', enabled);
    $('#prompt').placeholder = enabled ? '公共提示词 · 角色、场景、风格与声音' : TABS[tab].ph;
    $('#prompt').setAttribute('aria-label', enabled ? '公共提示词' : '提示词');
    if (!enabled) {
      el.innerHTML = '';
      return null;
    }
    const editor = $('#tl-editor');
    const writer = $('.tl-writer'), top = writer.scrollTop;
    $('#tl-global').innerHTML = `<b>${ic('doc')} 全片提示词</b><span>公共</span>`;
    if (!$('#tl-library').children.length) {
      $('#tl-library').innerHTML = `<button data-pane="assets" aria-pressed="true">${ic('layers')} 素材</button>
        <button data-pane="history" aria-pressed="false">${ic('clock')} 历史</button>`;
      $('#tl-library').onclick = e => {
        const b = e.target.closest('button');
        if (!b) return;
        $('.app').classList.toggle('tl-history', b.dataset.pane === 'history');
        $$('#tl-library button').forEach(x => x.setAttribute('aria-pressed', x === b));
        fitCast();
      };
    }
    const p = plan(), { t, row, shots, rows } = p, n = rows.length;
    const scroll = $('.tl-strip', el)?.scrollLeft || 0;
    const total = shots ? t.shots.reduce((sum, c) => sum + c.sec, 0) : t.seconds;
    const multi = MULTISTEP.includes(s.sampler || presetOf().sampler);
    const controls = shots ? `
      ${field('total', '目标时长', total, MAX_SEC)}<button data-act="split" title="重新均分目标时长">${ic('scissors', 's')} 均分</button>
      <i></i>${icon('prev', 'chevR', '左移一镜', !t.index)}${icon('next', 'chevR', '右移一镜', t.index === n - 1)}
      ${icon('copy', 'copy', '复制本镜', n >= 64)}${icon('remove', 'trash', '删除本镜', n === 1)}
      <button data-act="add" ${n >= 64 ? 'disabled' : ''}>${ic('plus', 's')} 添加分镜</button>` : `
      ${field('seconds', '总长', t.seconds, MAX_SEC)}
      ${select('wf', '窗口', t.wf, [...new Set([73, 90, 124, 141, 192, 243, 362, t.wf])].sort((a,b) => a-b).map(f => [f, f + ' 帧']) )}
      ${select('ov', '重叠', t.ov, [5, 22, 39, 56].map(f => [f, f + ' 帧']))}
      ${select('blend', '衔接', multi ? 'pin' : t.blend, [['pin', '接续'], ...multi ? [] : [['warmup', '预热融合'], ['average', '平均融合'], ['auto', '自动']]])}
      <span class="grow"></span><span class="tl-muted">${n > 1 ? 'CFG 1' : '单窗口'}</span>`;
    const group = (k, values, current) => `<div class="tl-choices">${values.map(([v,label]) =>
      `<button data-${k}="${v}" aria-pressed="${v === current}">${label}</button>`).join('')}</div>`;
    const handoff = shots && t.index ? `<div class="tl-handoff">
      <div class="tl-section"><b>${ic('frames')} 镜头衔接</b><button data-act="apply" title="同步衔接方式、重叠帧和重绘幅度">应用到全部</button></div>
      ${group('join', Object.entries(joins), row.c.join)}
      ${row.tail ? `<div class="tl-overlap"><span>重叠帧</span>${group('overlap', [5,22,39,56].map(f => [f,f]), row.tail)}</div>` : ''}
      ${row.c.join === 'redraw' ? `<label title="Tela 遮罩二次采样，仅重绘接缝；0 为硬锁">重绘幅度
        <input aria-label="重绘幅度" type="range" min="0" max="0.95" step="0.01" value="${row.c.strength}" data-strength>
        <output class="num">${row.c.strength.toFixed(2)}</output></label>` : ''}
      </div>` : '';
    const demo = !p.refs.length && !s.assets.first.length && !s.assets.last.length;
    const minWidth = Math.max(...rows.map(r => 162 * p.frames / r.frames));
    el.innerHTML = `<div class="tl-toolbar">${header(t.mode)}<div class="tl-ops">${controls}${icon('preview', 'doc', '查看提交计划')}</div></div>
      <div class="tl-tracks"><div class="tl-labels"><small class="num">24 FPS</small><b>${ic('video')} 画面</b><b>${ic('frames')} 衔接</b></div>
      <div class="tl-strip"><div class="tl-ruler" style="min-width:${Math.ceil(minWidth)}px">
      ${rows.map(r => clipHtml(r, p, demo)).join('')}<small class="tl-end num">${stamp(p.frames)}</small>
      <div class="tl-playhead" style="left:${row.start / p.frames * 100}%"></div></div></div></div>
      <div id="tl-progress" hidden><span></span><progress max="100"></progress><b class="num"></b></div>`;
    editor.innerHTML = `<div class="tl-detail"><div class="tl-section"><b>${ic('video')} ${shots ? '分镜' : '窗口'} ${pad(t.index + 1)}</b>
      ${shots ? field('sec', '时长', row.c.sec, 15) : `<span class="num">${stamp(row.start)} – ${stamp(row.end)}</span>`}</div>
      <textarea rows="3" id="tl-text" aria-label="本段提示词" spellcheck="false" placeholder="本段动作、运镜与对白（可选）">${esc(row.c.text)}</textarea></div>
      ${p.refs.length ? `<div class="tl-refs"><span>本段素材</span>${p.refs.map((r, i) =>
        `<button data-ref="${i}" aria-pressed="${row.refs.includes(r)}" title="${esc(baseName(r.path))}" ${!shots && r.kind === 'audio' ? 'disabled' : ''}>
        ${r.poster ? `<img src="${fileUrl(r.poster)}" alt="">` : ic('music', 's')}${r.tag}${!shots && r.kind === 'audio' ? ' · 全程' : ''}</button>`).join('')}</div>` : ''}
      ${handoff}`;
    writer.scrollTop = top;
    $('.tl-summary', el).textContent = `${n} ${shots ? '镜' : '窗'} · ${p.frames} 帧 · ${+p.duration.toFixed(1)} 秒`;
    $('.tl-strip', el).scrollLeft = scroll;
    const strength = $('[data-strength]', editor);
    if (strength) strength.oninput = () => {
      row.c.strength = +strength.value;
      $('output', editor).textContent = row.c.strength.toFixed(2);
      save();
    };
    $('#tl-text').oninput = e => {
      row.c.text = e.target.value;
      $('[data-clip][aria-pressed=true] [data-caption]', el).textContent = row.c.text.trim() || '沿用全片提示词';
      save();
    };
    progress();
    return p;
  }
  function refresh() {
    save();
    closeSheet();
    renderComposerBar();
    renderInspector();
    const scroller = $('.tl-strip'), selected = $('#timeline [data-clip][aria-pressed=true]');
    if (selected && scroller) {
      const a = selected.getBoundingClientRect(), b = scroller.getBoundingClientRect();
      if (a.left < b.left || a.right > b.right) scroller.scrollLeft += (a.left + a.right - b.left - b.right) / 2;
    }
  }
  function move(from, to) {
    const t = S().timeline;
    if (t.mode !== 'shots' || from < 0 || to < 0 || from >= t.shots.length || to >= t.shots.length) return;
    t.shots.splice(to, 0, ...t.shots.splice(from, 1));
    t.index = to;
    refresh();
  }
  function preview() {
    try {
      const j = build(), r = j.request;
      openText('整片提交计划 · Tela /v1/videos', JSON.stringify({ ...j.profile, ...r, handoffs: j.handoffs }, null, 2));
    } catch (e) { jobErr(e); }
  }
  async function click(e) {
    const btn = e.target.closest('button');
    if (!btn || btn.disabled) return;
    const d = btn.dataset, t = draft();
    if ('mode' in d) {
      if (d.mode === t.mode) return;
      t.mode = d.mode;
      t.index = 0;
      refresh();
      return;
    }
    const { row, refs } = plan(), i = t.index;
    if ('join' in d) row.c.join = d.join;
    else if ('overlap' in d) row.c.overlap = +d.overlap;
    else if ('clip' in d) {
      t.index = +d.clip;
      seek(plan().row.start / FPS);
    } else if ('ref' in d) {
      const key = refs[+d.ref].id;
      row.c.omit = row.c.omit.includes(key) ? row.c.omit.filter(k => k !== key) : [...row.c.omit, key];
    } else switch (d.act) {
      case 'apply': {
        const { join, overlap, strength } = row.c;
        t.shots.forEach(c => Object.assign(c, { join, overlap, strength }));
        break;
      }
      case 'add': case 'copy':
        t.shots.splice(i + 1, 0, d.act === 'copy' ? deep(row.c) : clip(row.c.sec)); t.index++; break;
      case 'remove':
        if (row.c.text && !await askBox('删除本镜？', { sub: row.c.text.slice(0, 100), ok: '删除', danger: true })) return;
        t.shots.splice(i, 1); break;
      case 'prev': return move(i, i - 1);
      case 'next': return move(i, i + 1);
      case 'preview': return preview();
      case 'split': {
        const next = distribute(num($('[data-number=total]').value, 1, MAX_SEC));
        if (t.shots.slice(next.length).some(c => c.text || c.omit.length || c.join !== 'guide') &&
            !await askBox('缩短时间线？', { sub: `第 ${next.length + 1} 镜起的编辑将被移除。`, ok: '缩短' })) return;
        t.shots = next.map((c, k) => ({ ...(t.shots[k] || c), sec: c.sec }));
        t.index = 0; break;
      }
      default: return;
    }
    refresh();
    if (('ref' in d || 'clip' in d) && !selItem() && refs.length) renderStage();
  }
  const root = document.getElementById('timeline');
  root.addEventListener('click', click);
  document.getElementById('tl-editor').addEventListener('click', click);
  function change(e) {
    const el = e.target, { number, opt } = el.dataset;
    if (!number && !opt) return;
    const { t, row } = plan();
    if (number === 'total') { el.value = num(el.value, 1, MAX_SEC); return; }
    if (number === 'sec') row.c.sec = num(el.value, 1, 15);
    else if (number === 'seconds') t.seconds = num(el.value, 1, MAX_SEC);
    else if (opt) t[opt] = opt === 'blend' ? el.value : +el.value;
    refresh();
  }
  root.addEventListener('change', change);
  document.getElementById('tl-editor').addEventListener('change', change);
  root.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target.type === 'number') {
      e.preventDefault(); e.stopPropagation();
      if (e.target.dataset.number === 'total') $('[data-act=split]', root).click();
      else e.target.blur();
    }
  });
  let dragging = null;
  root.addEventListener('dragstart', e => {
    const btn = e.target.closest('[data-clip]');
    if (!btn?.draggable) { e.preventDefault(); return; }
    dragging = +btn.dataset.clip;
    e.dataTransfer.setData('text/plain', String(dragging));
    e.dataTransfer.effectAllowed = 'move';
  });
  root.addEventListener('dragover', e => {
    if (dragging !== null) { e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = 'move'; }
  });
  root.addEventListener('drop', e => {
    if (dragging === null) return;
    e.preventDefault(); e.stopPropagation();
    const btn = e.target.closest('[data-clip]');
    if (btn) move(dragging, +btn.dataset.clip);
    dragging = null;
  });
  root.addEventListener('dragend', () => { dragging = null; });
  function seek(time) {
    const result = $('#stage video:not([data-guide])');
    if (result && Number.isFinite(result.duration)) result.currentTime = Math.min(time, result.duration);
  }
  root.addEventListener('pointerdown', e => {
    if (!e.target.closest('[data-time]')) return;
    const ruler = $('.tl-ruler', root);
    const total = plan().duration;
    const scrub = event => {
      const rect = ruler.getBoundingClientRect();
      const fraction = clamp((event.clientX - rect.left) / rect.width, 0, 1);
      $('.tl-playhead', ruler).style.left = fraction * 100 + '%';
      seek(fraction * total);
    };
    e.preventDefault();
    ruler.setPointerCapture(e.pointerId);
    ruler.onpointermove = scrub;
    ruler.onlostpointercapture = () => { ruler.onpointermove = null; };
    scrub(e);
  });
  document.addEventListener('timeupdate', e => {
    const line = $('.tl-playhead', root);
    if (!line || !active() || !e.target.matches?.('#stage video:not([data-guide])')) return;
    line.style.left = `${clamp(e.target.currentTime / plan().duration, 0, 1) * 100}%`;
  }, true);
  function queued(job, id) {
    if (!active() || !job.form?.timeline?.mode) return;
    S().timeline.job = id;
    save();
  }
  function progress() {
    const bar = $('#tl-progress');
    if (!bar || !active()) return;
    const id = STATUS.current?.tab === 'long' ? STATUS.current.id : S().timeline.job;
    const cur = id && STATUS.current?.id === id ? STATUS.current : null;
    const record = id && hItem(id);
    const waiting = id && STATUS.queue.some(j => j.id === id);
    bar.hidden = !(cur || record || waiting);
    if (bar.hidden) return;
    const win = cur?.win, done = record?.status === 'done';
    const track = cur?.timeline;
    const percent = done ? 100 : track?.percent ?? cur?.tela_pct ?? (win ? Math.round(win.frac * 100) : null);
    const text = done ? '整片完成' : waiting ? '等待生成' : record ? (record.status === 'failed' ? '生成失败' : '已取消')
      : track?.index ? `第 ${track.index}/${track.count} 镜 · ${track.phase}`
      : win?.w ? `窗口 ${win.w}/${win.n} · ${win.s}/${win.steps} 步` : `整片 · ${cur.stage || '准备'}`;
    $$('.tl-cell', root).forEach((cell, i) => {
      const index = track?.index || win?.w;
      cell.classList.toggle('tl-running', !!index && i + 1 === index);
      cell.classList.toggle('tl-finished', !!done || !!index && i + 1 < index);
    });
    $('span', bar).textContent = text;
    $('b', bar).textContent = percent == null ? '' : `${percent}%`;
    if (percent == null && cur) $('progress', bar).removeAttribute('value');
    else $('progress', bar).value = percent ?? 0;
  }
  return { create, render, active, plan, build, queued, progress, stage, updatePosters };
})();
