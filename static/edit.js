const preview = document.querySelector('#poster-video');
const pick = document.querySelector('#pick-poster');
const time = document.querySelector('#poster-time');
const status = document.querySelector('#poster-status');

function updatePicker() {
  pick.disabled = preview.readyState < 2 || preview.seeking || preview.ended;
}

for (const event of ['loadeddata', 'seeking', 'seeked', 'ended', 'play']) {
  preview.addEventListener(event, updatePicker);
}
updatePicker();

pick.addEventListener('click', () => {
  preview.pause();
  time.value = preview.currentTime.toFixed(3);
  const position = new Date(preview.currentTime * 1000).toISOString().slice(11, 19);
  status.textContent = `Bild bei ${position} ausgewählt`;
});
