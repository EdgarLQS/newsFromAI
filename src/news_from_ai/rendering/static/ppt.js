const slides = [...document.querySelectorAll(".slide")];
const indicator = document.getElementById("page-indicator");
let index = 0;
let timer = null;

function show(nextIndex) {
  index = Math.max(0, Math.min(slides.length - 1, nextIndex));
  slides.forEach((slide, i) => slide.classList.toggle("active", i === index));
  indicator.textContent = `${index + 1}/${slides.length}`;
}

function next() { show(index + 1); }
function prev() { show(index - 1); }

document.getElementById("next").addEventListener("click", next);
document.getElementById("prev").addEventListener("click", prev);
document.getElementById("autoplay").addEventListener("click", () => {
  if (timer) {
    clearInterval(timer);
    timer = null;
    return;
  }
  timer = setInterval(() => {
    if (index >= slides.length - 1) {
      clearInterval(timer);
      timer = null;
    } else {
      next();
    }
  }, 8000);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "ArrowRight") next();
  if (event.key === "ArrowLeft") prev();
});
show(0);

