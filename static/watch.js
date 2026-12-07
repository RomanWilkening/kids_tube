const video = document.querySelector('#video');
const play = document.querySelector('#big-play');
const error = document.querySelector('#player-error');

play.hidden = false;
play.addEventListener('click', () => {
  video.play().catch(() => { error.hidden = false; });
});
video.addEventListener('play', () => {
  play.hidden = true;
  error.hidden = true;
});
video.addEventListener('pause', () => { play.hidden = false; });
video.addEventListener('error', () => {
  play.hidden = true;
  error.hidden = false;
});
video.addEventListener('ended', () => {
  window.location.replace(video.dataset.library);
});
