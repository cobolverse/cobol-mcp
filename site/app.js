// SPDX-License-Identifier: MIT
// Without this script the page shows every question, one after another.
(() => {
  "use strict";
  const links = [...document.querySelectorAll(".choices a")];
  const scenes = [...document.querySelectorAll(".scene")];

  function show(id) {
    const at = Math.max(0, scenes.findIndex((s) => s.id === id));
    scenes.forEach((s, i) => s.classList.toggle("on", i === at));
    links.forEach((a, i) => {
      if (i === at) a.setAttribute("aria-current", "true");
      else a.removeAttribute("aria-current");
    });
    // On a narrow screen the questions are one scrolling row.
    const row = links[at].closest("ol");
    row.scrollLeft = links[at].offsetLeft - (row.clientWidth
      - links[at].offsetWidth) / 2;
  }

  document.documentElement.classList.add("js");
  show(location.hash.slice(1));
  links.forEach((a) => a.addEventListener("click", (e) => {
    e.preventDefault();
    const id = a.hash.slice(1);
    history.replaceState(null, "", a.hash);
    show(id);
  }));
  addEventListener("hashchange", () => {
    if (/^#q\d+$/.test(location.hash)) show(location.hash.slice(1));
  });

  document.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", async () => {
      const text = button.parentElement.querySelector("code").textContent;
      try {
        await navigator.clipboard.writeText(text);
        button.textContent = "Copied";
      } catch {
        getSelection().selectAllChildren(button.previousElementSibling);
        button.textContent = "Selected";
      }
      setTimeout(() => { button.textContent = "Copy"; }, 1600);
    });
  });
})();
