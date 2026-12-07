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
      if (!input.value && pending.some((item) => states[item.dataset.id] !== item.dataset.state)) {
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
