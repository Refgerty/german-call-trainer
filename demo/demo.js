const sound = document.getElementById("sound");
const play = document.getElementById("play");
const seek = document.getElementById("seek");
const clock = document.getElementById("clock");
const now = document.getElementById("now");
const said = document.getElementById("said");
const lines = [...said.querySelectorAll("button")].map((button) => ({ button, at: Number(button.dataset.at) }));
const calm = matchMedia("(prefers-reduced-motion: reduce)");

const asTime = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

function keepInView(button) {
  const top = button.offsetTop - said.clientHeight / 3;
  said.scrollTo({ top, behavior: calm.matches ? "auto" : "smooth" });
}

function show() {
  const at = sound.currentTime;
  clock.textContent = asTime(at);
  seek.value = at;
  seek.setAttribute("aria-valuetext", asTime(at));
  const current = lines.findLast((line) => line.at <= at + 0.05);
  for (const line of lines) {
    const active = line === current;
    if (active === line.button.hasAttribute("aria-current")) continue;
    if (!active) line.button.removeAttribute("aria-current");
    else {
      line.button.setAttribute("aria-current", "true");
      now.textContent = line.button.dataset.who;
      keepInView(line.button);
    }
  }
}

async function start(at) {
  if (at !== undefined) sound.currentTime = at;
  try {
    await sound.play();
  } catch {
    now.textContent = "Your browser did not start the sound. Press Play again.";
  }
}

play.addEventListener("click", () => (sound.paused ? start() : sound.pause()));
seek.addEventListener("input", () => { sound.currentTime = Number(seek.value); });
for (const button of document.querySelectorAll("[data-at]")) {
  button.addEventListener("click", () => start(Number(button.dataset.at)));
}
sound.addEventListener("timeupdate", show);
sound.addEventListener("play", () => { play.textContent = "Pause"; });
sound.addEventListener("pause", () => { play.textContent = "Go on"; });
sound.addEventListener("ended", () => { play.textContent = "Play again"; });
sound.addEventListener("error", () => { now.textContent = "The recording could not be loaded."; });
