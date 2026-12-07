const video = document.querySelector('#video');
const playback = document.querySelector('#playback');
const surface = playback?.querySelector('.playback-surface') || video;
const play = document.querySelector('#big-play');
const error = document.querySelector('#player-error');
let nativeFullscreen = false;
let startCard = null;

function start() {
  error.hidden = true;
  const playing = video.play();
  if (typeof video.webkitEnterFullscreen === 'function' && !document.fullscreenEnabled) {
    try {
      video.webkitEnterFullscreen();
    } catch {
      // iOS may need the media to load before its native player can open.
      video.addEventListener('loadedmetadata', enterNative, { once: true });
    }
  } else if (surface.requestFullscreen && !document.fullscreenElement) {
    surface.requestFullscreen().catch(enterNative);
  }
  playing.catch(() => {
    if (video.error) fail();
  });
}

function enterNative() {
  if (video.paused || !video.webkitSupportsFullscreen) return;
  try {
    video.webkitEnterFullscreen();
  } catch {
    // The open player still provides native video controls.
  }
}

async function stop() {
  video.removeEventListener('loadedmetadata', enterNative);
  video.pause();
  if (nativeFullscreen || video.webkitDisplayingFullscreen) {
    try {
      video.webkitExitFullscreen?.();
    } catch {
      // The native player may already be closing.
    }
  }
  if (document.fullscreenElement === surface || document.fullscreenElement === video) {
    await document.exitFullscreen().catch(() => {});
  }
  if (playback?.open) playback.close();
}

function fail() {
  error.hidden = false;
  if (playback) stop();
}

if (video) {
  video.addEventListener('webkitbeginfullscreen', () => { nativeFullscreen = true; });
  video.addEventListener('webkitendfullscreen', () => { nativeFullscreen = false; });
  video.addEventListener('error', fail);
  video.addEventListener('ended', async () => {
    await stop();
    if (!playback) window.location.replace(video.dataset.library);
  });
}

if (playback) {
  for (const card of document.querySelectorAll('.video-card')) {
    card.addEventListener('click', (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || !playback.showModal) return;
      event.preventDefault();
      startCard = card;
      video.setAttribute('aria-label', card.querySelector('.card-title').textContent);
      video.src = card.dataset.source;
      playback.showModal();
      start();
    });
  }
  playback.querySelector('.player-close').addEventListener('click', stop);
  playback.addEventListener('cancel', (event) => {
    event.preventDefault();
    stop();
  });
  playback.addEventListener('close', () => {
    video.removeAttribute('src');
    video.load();
    startCard?.focus();
  });
}

if (play) {
  play.hidden = false;
  play.addEventListener('click', start);
  video.addEventListener('play', () => { play.hidden = true; });
  video.addEventListener('pause', () => { if (!video.ended) play.hidden = false; });
}
