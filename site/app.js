(() => {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 1. Hero Tile-Yard Canvas (dark server tiles with live status dots reacting to pointer)
  const canvas = document.getElementById('yard-canvas');
  if (canvas && !reduced) {
    const ctx = canvas.getContext('2d');
    let w = 0, h = 0, raf = 0, visible = true;
    const pointer = { x: -999, y: -999 };
    const tiles = [];

    function resize() {
      const rect = canvas.parentElement.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = rect.width;
      h = rect.height;
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      tiles.length = 0;
      const step = 92;
      const cols = Math.ceil(w / step) + 1;
      const rows = Math.ceil(h / step) + 1;
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          tiles.push({
            x: c * step + 12,
            y: r * step + 12,
            phase: (r * 7 + c * 13) % 24,
            kind: (r + c * 3) % 11 === 0 ? 'brand' : 'tile',
          });
        }
      }
    }

    function draw(now) {
      if (!visible) return;
      ctx.clearRect(0, 0, w, h);
      const t = now * 0.0012;
      for (const tile of tiles) {
        const cx = tile.x + 34;
        const cy = tile.y + 24;
        const dist = Math.hypot(pointer.x - cx, pointer.y - cy);
        const prox = Math.max(0, 1 - dist / 240);
        const alpha = 0.06 + prox * 0.22;

        ctx.strokeStyle = tile.kind === 'brand'
          ? `rgba(76, 141, 255, ${0.14 + prox * 0.45})`
          : `rgba(154, 163, 181, ${alpha})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(tile.x, tile.y, 68, 48, 8);
        ctx.stroke();

        const pulse = 0.35 + 0.65 * Math.abs(Math.sin(t + tile.phase));
        if (tile.kind === 'brand' || prox > 0.25) {
          ctx.fillStyle = tile.kind === 'brand'
            ? `rgba(61, 220, 151, ${0.35 + pulse * 0.45})`
            : `rgba(76, 141, 255, ${prox * 0.8})`;
          ctx.beginPath();
          ctx.arc(tile.x + 56, tile.y + 12, 3, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      raf = requestAnimationFrame(draw);
    }

    const obs = new IntersectionObserver((entries) => {
      visible = entries[0]?.isIntersecting ?? true;
      if (visible) raf = requestAnimationFrame(draw);
      else cancelAnimationFrame(raf);
    });
    obs.observe(canvas);
    document.addEventListener('visibilitychange', () => {
      visible = !document.hidden;
      if (visible) raf = requestAnimationFrame(draw);
      else cancelAnimationFrame(raf);
    });
    window.addEventListener('mousemove', (e) => {
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
    }, { passive: true });
    window.addEventListener('resize', resize, { passive: true });
    resize();
    raf = requestAnimationFrame(draw);
  }

  // 2. Hero Swapping Word
  const swapEl = document.getElementById('swap-word');
  const words = ['glance', 'click', 'tap', 'check'];
  let wIdx = 0;
  if (swapEl && !reduced) {
    setInterval(() => {
      if (document.hidden) return;
      swapEl.classList.add('out');
      setTimeout(() => {
        wIdx = (wIdx + 1) % words.length;
        swapEl.textContent = words[wIdx];
        swapEl.classList.remove('out');
        swapEl.classList.add('in');
        requestAnimationFrame(() => swapEl.classList.remove('in'));
      }, 220);
    }, 2600);
  }

  // 3. Interactive Live Mock Window
  const mockCardsEl = document.getElementById('mock-cards');
  const mockSumEl = document.getElementById('mock-summary');
  const mockToastEl = document.getElementById('mock-toast');
  const mockCheckBtn = document.getElementById('mock-check-btn');
  const mockWindow = document.getElementById('hero-mock');

  const apps = [
    { id: 'surflex', name: 'Surflex', port: ':8830', color: '#E5484D', state: 'up', ms: 18, spark: [1,1,1,1,1,1,1,1,1,1,1,1,1,1] },
    { id: 'gallery', name: 'Photo Gallery', port: ':8842', color: '#3E63DD', state: 'up', ms: 24, spark: [1,1,1,1,1,1,1,1,1,1,1,1,1,1] },
    { id: 'jukebox', name: 'Jukebox', port: ':8845', color: '#8E4EC6', state: 'slow', ms: 1820, spark: [1,1,1,1,1,0.7,1,1,1,0.7,1,0.7,0.7,0.7] },
    { id: 'notebook', name: 'Notebook', port: ':8800', color: '#30A46C', state: 'up', ms: 14, spark: [1,1,1,1,1,1,1,1,1,1,1,1,1,1] },
    { id: 'wiki', name: 'Wiki', port: ':8852', color: '#4C8DFF', state: 'up', ms: 31, spark: [1,1,1,1,1,1,1,1,1,1,0,0,1,1] },
    { id: 'toolbox', name: 'Toolbox', port: ':8864', color: '#F5A524', state: 'up', ms: 12, spark: [1,1,1,1,1,1,1,1,1,1,1,1,1,1] },
  ];

  function renderMock() {
    if (!mockCardsEl) return;
    const up = apps.filter(a => a.state === 'up').length;
    const slow = apps.filter(a => a.state === 'slow').length;
    const down = apps.filter(a => a.state === 'down').length;
    if (mockSumEl) mockSumEl.textContent = `${up} up · ${slow} slow · ${down} down`;

    mockCardsEl.innerHTML = apps.map(a => {
      const bars = a.spark.map(v => {
        const cls = v === 0 ? 'd' : v < 1 ? 's' : '';
        const h = v === 0 ? 60 : v < 1 ? 75 : 100;
        return `<i class="${cls}" style="height:${h}%"></i>`;
      }).join('');
      const stWord = a.state === 'up' ? 'Up' : a.state === 'slow' ? 'Slow' : 'Down · 503';
      const msTxt = a.state === 'down' ? '—' : `${a.ms} ms`;
      return `
        <div class="mcard" data-id="${a.id}" data-state="${a.state}">
          <div class="mcard-top">
            <div class="mcard-ico" style="background:${a.color}26;color:${a.color}">${a.name[0]}</div>
            <div style="min-width:0">
              <div class="mcard-name">${a.name}</div>
              <div class="mcard-port">100.64.0.1${a.port}</div>
            </div>
          </div>
          <div class="mcard-st">
            <span class="mdot"></span>
            <span>${stWord}</span>
            <span class="mcard-ms">${msTxt}</span>
          </div>
          <div class="mspark">${bars}</div>
        </div>`;
    }).join('');
  }

  function setToast(msg) {
    if (mockToastEl) mockToastEl.textContent = msg;
  }

  renderMock();
  setToast('SSE stream connected · checking every 30 s');

  if (mockCardsEl) {
    mockCardsEl.addEventListener('click', (e) => {
      const card = e.target.closest('.mcard');
      if (!card) return;
      const app = apps.find(a => a.id === card.dataset.id);
      if (!app) return;
      app.ms = Math.floor(11 + Math.random() * 28);
      app.state = 'up';
      app.spark.push(1);
      app.spark.shift();
      renderMock();
      setToast(`Checked ${app.name} → HTTP 200 (${app.ms} ms)`);
    });
  }

  if (mockCheckBtn) {
    mockCheckBtn.addEventListener('click', () => {
      apps.forEach(a => {
        if (a.state !== 'down') a.ms = Math.max(9, a.ms + Math.floor(Math.random() * 9 - 4));
      });
      renderMock();
      setToast('Checked all 6 apps · SSE status updated');
    });
  }

  // Scripted live demo cycle in the mock
  let step = 0;
  if (!reduced) {
    setInterval(() => {
      if (document.hidden) return;
      step = (step + 1) % 4;
      const wiki = apps.find(a => a.id === 'wiki');
      const juke = apps.find(a => a.id === 'jukebox');
      if (step === 1 && wiki) {
        wiki.state = 'down';
        wiki.spark.push(0); wiki.spark.shift();
        setToast('Event: Wiki went Up → Down (HTTP 503)');
      } else if (step === 2 && juke) {
        juke.state = 'up'; juke.ms = 42;
        juke.spark.push(1); juke.spark.shift();
        setToast('MCP: discover_sites() found :8810 Print Server');
      } else if (step === 3 && wiki) {
        wiki.state = 'up'; wiki.ms = 22;
        wiki.spark.push(1); wiki.spark.shift();
        setToast('Event: Wiki recovered Down → Up (22 ms)');
      } else if (juke) {
        juke.state = 'slow'; juke.ms = 1810;
        juke.spark.push(0.7); juke.spark.shift();
        setToast('SSE stream connected · checking every 30 s');
      }
      renderMock();
    }, 3400);
  }

  // Subtle tilt on hero mock & spotlight on feature cards
  if (mockWindow && !reduced) {
    mockWindow.addEventListener('mousemove', (e) => {
      const r = mockWindow.getBoundingClientRect();
      const dx = (e.clientX - r.left) / r.width - 0.5;
      const dy = (e.clientY - r.top) / r.height - 0.5;
      mockWindow.style.transform = `rotateX(${-dy * 5}deg) rotateY(${dx * 6}deg)`;
    });
    mockWindow.addEventListener('mouseleave', () => {
      mockWindow.style.transform = '';
    });
  }

  document.querySelectorAll('.fcard').forEach((card) => {
    card.addEventListener('mousemove', (e) => {
      const r = card.getBoundingClientRect();
      card.style.setProperty('--mx', `${e.clientX - r.left}px`);
      card.style.setProperty('--my', `${e.clientY - r.top}px`);
    });
  });

  // 4. Screenshot Tabs
  const tabs = document.querySelectorAll('.tab');
  const panels = document.querySelectorAll('.shot-panel');
  tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      const id = tab.dataset.shot;
      tabs.forEach(t => t.setAttribute('aria-selected', String(t === tab)));
      panels.forEach(p => p.classList.toggle('active', p.dataset.panel === id));
    });
  });

  // 5. Copy buttons with textarea fallback
  document.querySelectorAll('.copy-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const text = btn.dataset.copy || '';
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
        } else {
          const ta = document.createElement('textarea');
          ta.value = text;
          ta.style.position = 'fixed';
          ta.style.opacity = '0';
          document.body.appendChild(ta);
          ta.select();
          document.execCommand('copy');
          ta.remove();
        }
        const prev = btn.textContent;
        btn.textContent = 'Copied';
        setTimeout(() => { btn.textContent = prev; }, 1400);
      } catch (_) {}
    });
  });
})();
