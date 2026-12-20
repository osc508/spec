// Marks the current section in the contents list, and folds it on small screens.
const toc = document.querySelector(".toc");
const narrow = matchMedia("(max-width: 56rem)");
const fold = () => (toc.querySelector("details").open = !narrow.matches);
narrow.addEventListener("change", fold);
fold();

const links = new Map([...toc.querySelectorAll("a")].map((a) => [a.hash.slice(1), a]));
const headings = [...document.querySelectorAll(".doc h2")];
let current;
function mark() {
  const passed = headings.filter((h) => h.getBoundingClientRect().top < innerHeight / 3);
  const link = links.get(passed.at(-1)?.id);
  if (link === current) return;
  current?.removeAttribute("aria-current");
  link?.setAttribute("aria-current", "true");
  current = link;
  // Keep it in view inside the sidebar without moving the page.
  if (link && toc.scrollHeight > toc.clientHeight) toc.scrollTop = link.offsetTop - toc.clientHeight / 2;
}
addEventListener("scroll", mark, { passive: true });
mark();
