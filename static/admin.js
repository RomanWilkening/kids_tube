const library = document.querySelector('#admin-library');
const pending = [...library.querySelectorAll('[data-state="queued"], [data-state="running"]')];

for (const form of library.querySelectorAll('.delete-form')) {
  form.addEventListener('submit', (event) => {
    if (!window.confirm('Dieses Video aus der Mediathek entfernen?')) {
      event.preventDefault();
    }
  });
}

async function refreshStatus() {
  try {
    const response = await fetch(library.dataset.statusUrl);
    if (response.status === 401) return;
    if (response.ok) {
      const states = await response.json();
      const input = document.querySelector('#url');
      if (!drag && !input.value && pending.some((item) => states[item.dataset.id] !== item.dataset.state)) {
        window.location.reload();
        return;
      }
    }
  } catch {
    // The next check also covers interrupted network connections.
  }
  window.setTimeout(refreshStatus, 3000);
}

if (pending.length) window.setTimeout(refreshStatus, 3000);

const rows = [...library.querySelectorAll('li[data-state="ready"]')];
const list = library.querySelector('.admin-list');
const sortStatus = document.querySelector('#sort-status');
let drag = null;

function beginSort(row, handle, pointerId = null) {
  drag = { row, handle, pointerId, origin: rows.indexOf(row), target: null, frame: 0 };
  row.classList.add('sort-active');
  handle.setAttribute('aria-pressed', 'true');
}

function markTarget(target, direction) {
  if (drag.target === target && drag.direction === direction) return;
  drag.target?.classList.remove('sort-before', 'sort-after');
  drag.target = target;
  drag.direction = direction;
  target?.classList.add(`sort-${direction}`);
}

function finishSort(save) {
  const { row, handle, target, direction, frame } = drag;
  cancelAnimationFrame(frame);
  row.classList.remove('sort-active');
  handle.setAttribute('aria-pressed', 'false');
  target?.classList.remove('sort-before', 'sort-after');
  drag = null;
  if (save && target) {
    const form = handle.form;
    form.elements.direction.value = direction;
    form.elements.target.value = target.dataset.id;
    form.requestSubmit();
  } else {
    sortStatus.textContent = 'Verschieben abgebrochen.';
  }
}

function updatePointerTarget() {
  const { x, y, row } = drag;
  const bounds = list.getBoundingClientRect();
  const first = rows[0].getBoundingClientRect();
  if (x < bounds.left || x > bounds.right || y < first.top || y > bounds.bottom) {
    markTarget(null);
    return;
  }
  const candidates = rows.filter((item) => item !== row);
  const next = candidates.find((item) => {
    const rect = item.getBoundingClientRect();
    return y < rect.top + rect.height / 2;
  });
  const position = next ? candidates.indexOf(next) : candidates.length;
  if (position === drag.origin) {
    markTarget(null);
  } else {
    markTarget(next || candidates.at(-1), next ? 'before' : 'after');
  }
}

function scrollWhileDragging() {
  const edge = 64;
  let amount = 0;
  if (drag.y < edge) amount = Math.max(-18, (drag.y - edge) / 3);
  if (drag.y > innerHeight - edge) amount = Math.min(18, (drag.y - innerHeight + edge) / 3);
  if (amount) {
    window.scrollBy(0, amount);
    updatePointerTarget();
  }
  drag.frame = requestAnimationFrame(scrollWhileDragging);
}

for (const row of rows) {
  const handle = row.querySelector('.sort-handle');
  if (!handle || !window.PointerEvent) continue;
  handle.form.hidden = false;
  handle.addEventListener('pointerdown', (event) => {
    if (drag || event.button !== 0 || !event.isPrimary) return;
    handle.setPointerCapture(event.pointerId);
    beginSort(row, handle, event.pointerId);
    drag.x = event.clientX;
    drag.y = event.clientY;
  });
  handle.addEventListener('pointermove', (event) => {
    if (drag?.pointerId !== event.pointerId) return;
    drag.x = event.clientX;
    drag.y = event.clientY;
    updatePointerTarget();
    if (!drag.frame) drag.frame = requestAnimationFrame(scrollWhileDragging);
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    handle.addEventListener(name, (event) => {
      if (drag?.pointerId === event.pointerId) finishSort(name === 'pointerup');
    });
  }
  handle.addEventListener('keydown', (event) => {
    if (drag && (drag.handle !== handle || drag.pointerId !== null)) return;
    if (event.key === ' ' || event.key === 'Enter') {
      event.preventDefault();
      if (event.repeat) return;
      if (drag) {
        finishSort(true);
      } else {
        beginSort(row, handle);
        drag.position = drag.origin;
        sortStatus.textContent = `Position ${drag.position + 1} von ${rows.length}`;
      }
    } else if (drag && ['ArrowUp', 'ArrowDown'].includes(event.key)) {
      event.preventDefault();
      const step = event.key === 'ArrowUp' ? -1 : 1;
      drag.position = Math.max(0, Math.min(rows.length - 1, drag.position + step));
      const target = rows[drag.position];
      markTarget(target === row ? null : target, drag.position < drag.origin ? 'before' : 'after');
      target.scrollIntoView({ block: 'nearest' });
      sortStatus.textContent = `Position ${drag.position + 1} von ${rows.length}`;
    }
  });
  handle.addEventListener('blur', () => {
    if (drag?.handle === handle && drag.pointerId === null) finishSort(false);
  });
}

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && drag) finishSort(false);
});

window.addEventListener('pageshow', () => {
  requestAnimationFrame(() => {
    document.getElementById(location.hash.slice(1))?.querySelector('.sort-handle')?.focus({ preventScroll: true });
  });
});
