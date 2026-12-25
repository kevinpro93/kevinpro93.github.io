/* Gameplay video: plays muted while on screen. Without this script the browser's own controls stay. */
(function () {
  var v = document.getElementById('gameplay'), bar = document.querySelector('.trailer-controls');
  var play = document.getElementById('play-toggle'), sound = document.getElementById('sound-toggle');
  if (!v || !bar || !v.play || !('IntersectionObserver' in window)) return;
  var calm = matchMedia('(prefers-reduced-motion: reduce)').matches || (navigator.connection && navigator.connection.saveData);
  var wanted = !calm, visible = false;
  function sync() {
    play.textContent = v.paused ? 'Play video' : 'Pause';
    sound.textContent = v.muted ? 'Turn sound on' : 'Mute';
  }
  function start() { var p = v.play(); if (p) p.catch(sync); }
  v.controls = false; v.muted = true; bar.hidden = false;
  play.onclick = function () { wanted = v.paused; if (wanted) start(); else v.pause(); };
  sound.onclick = function () { v.muted = !v.muted; if (!v.muted && v.paused) { wanted = true; start(); } sync(); };
  ['play', 'pause', 'volumechange'].forEach(function (e) { v.addEventListener(e, sync); });
  function watch() {
    new IntersectionObserver(function (es) {
      visible = es[es.length - 1].isIntersecting;
      if (visible && wanted) start(); else if (!visible) v.pause();
    }, { threshold: 0.25 }).observe(v);
  }
  /* the page first, the video after */
  if (document.readyState === 'complete') watch(); else addEventListener('load', watch);
  sync();
})();
