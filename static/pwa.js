const installButton = document.querySelector('#install');
let installPrompt;

if (installButton) {
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    installPrompt = event;
    installButton.hidden = false;
  });
  installButton.addEventListener('click', () => {
    const prompt = installPrompt;
    installPrompt = null;
    installButton.hidden = true;
    prompt?.prompt();
  });
  window.addEventListener('appinstalled', () => { installButton.hidden = true; });
}

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/service-worker.js').catch(() => {});
}
