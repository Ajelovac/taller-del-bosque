"use strict";

// Full-screen photo: tap a photo to open it, tap again to zoom, ✕ to close.
document.addEventListener("click", (event) => {
  const img = event.target.closest("main figure img");
  if (!img) return;
  const view = document.createElement("dialog");
  view.className = "visor";
  view.innerHTML = '<button type="button" aria-label="Cerrar">✕</button><div><img alt=""></div>';
  const big = view.querySelector("img");
  big.src = img.currentSrc || img.src;
  big.alt = img.alt;
  big.addEventListener("click", () => big.classList.toggle("cerca"));
  view.querySelector("button").addEventListener("click", () => view.close());
  view.addEventListener("close", () => view.remove());
  document.body.append(view);
  view.showModal();
});

// Search and chapter folding on the home page.
const search = document.getElementById("buscar");
if (search) {
  const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const chapters = [...document.querySelectorAll("details.toc")];
  let openBefore = null;
  search.addEventListener("input", () => {
    const words = plain(search.value).split(/\s+/).filter(Boolean);
    if (words.length && !openBefore) openBefore = chapters.map((c) => c.open);
    let found = 0;
    chapters.forEach((chapter, i) => {
      let here = 0;
      for (const item of chapter.querySelectorAll("li")) {
        const text = plain(item.dataset.busca);
        item.hidden = !words.every((word) => text.includes(word));
        if (!item.hidden) here += 1;
      }
      chapter.hidden = here === 0;
      if (words.length) chapter.open = here > 0;
      else if (openBefore) chapter.open = openBefore[i];
      found += here;
    });
    if (!words.length) openBefore = null;
    document.getElementById("nada").hidden = found > 0;
  });
  const openTarget = () => {
    const chapter = location.hash && document.getElementById(location.hash.slice(1));
    if (chapter) {
      chapter.open = true;
      chapter.scrollIntoView();
    }
  };
  addEventListener("hashchange", openTarget);
  openTarget();
}

// Offline copy (needs https or localhost).
if ("serviceWorker" in navigator && window.isSecureContext) {
  const root = new URL(".", document.currentScript.src);
  navigator.serviceWorker.register(new URL("sw.js", root));

  const button = document.getElementById("guardar");
  if (button && "caches" in window) {
    const status = document.getElementById("estado");
    const list = async () => (await (await fetch(new URL("fotos.json", root))).json())
      .map((url) => new URL(url, root).href);
    const missing = async (urls, cache) => {
      const saved = new Set((await cache.keys()).map((request) => request.url));
      return urls.filter((url) => !saved.has(url));
    };
    const report = async () => {
      const urls = await list();
      const left = (await missing(urls, await caches.open("fotos"))).length;
      status.textContent = left
        ? `Fotos guardadas: ${urls.length - left} de ${urls.length}.`
        : "✓ Todo el libro está guardado en este dispositivo.";
    };
    document.getElementById("offline").hidden = false;
    report().catch(() => {});

    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await navigator.storage?.persist?.();
        const cache = await caches.open("fotos");
        const todo = await missing(await list(), cache);
        let done = 0;
        let failed = 0;
        const worker = async () => {
          while (todo.length) {
            const url = todo.pop();
            try {
              const response = await fetch(url);
              if (!response.ok) throw new Error(response.status);
              await cache.put(url, response);
              done += 1;
            } catch {
              failed += 1;
            }
            status.textContent = `Guardando… ${done} fotos`;
          }
        };
        await Promise.all([worker(), worker(), worker(), worker()]);
        await report();
        if (failed) status.textContent += ` No se pudieron guardar ${failed}: inténtalo otra vez.`;
      } catch {
        status.textContent = "No se ha podido guardar. Comprueba la conexión e inténtalo otra vez.";
      }
      button.disabled = false;
    });
  }
}
