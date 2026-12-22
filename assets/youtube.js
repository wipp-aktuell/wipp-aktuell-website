document.addEventListener("click", function (event) {
  const button = event.target.closest(".youtube-load");

  if (!button) return;

  const videoId = button.dataset.videoId;

  if (!/^[A-Za-z0-9_-]{11}$/.test(videoId)) return;

  const player = button.closest(".youtube-player");

  if (!player) return;

  const iframe = document.createElement("iframe");

  iframe.src =
    "https://www.youtube-nocookie.com/embed/" +
    videoId +
    "?autoplay=1";

  iframe.title = "YouTube-Video";
  iframe.allow =
    "autoplay; encrypted-media; picture-in-picture; fullscreen";

  iframe.allowFullscreen = true;
  iframe.referrerPolicy = "strict-origin-when-cross-origin";

  player.replaceChildren(iframe);
});
