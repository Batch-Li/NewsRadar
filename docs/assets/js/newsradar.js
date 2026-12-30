(() => {
  "use strict";

  const root = new URL(document.body.dataset.root || "./", document.baseURI);
  const preference = "newsradar.reader.language";
  const languageLinks = document.querySelectorAll(".versions [data-lang]");

  function remembered() {
    try {
      return localStorage.getItem(preference);
    } catch {
      return null;
    }
  }

  function remember(code) {
    try {
      localStorage.setItem(preference, code);
    } catch {
      // Private browsing can restrict storage. Fragment links still work.
    }
  }

  function openLibrary(sections) {
    const editions = new Map(sections.map(section => [section.dataset.edition, section]));
    const matched = navigator.languages
      .flatMap(tag => [tag, tag.split("-")[0]])
      .find(tag => editions.get(tag)?.querySelector(".latest"));
    const first = sections.find(section => section.querySelector(".latest")) || sections[0];

    function activate(code) {
      const selection = editions.get(code);
      for (const section of sections) section.hidden = section !== selection;
      for (const link of languageLinks) {
        if (link.dataset.lang === code) link.setAttribute("aria-current", "true");
        else link.removeAttribute("aria-current");
      }
      document.documentElement.lang = code;
      document.documentElement.dir = selection.dir;
      document.querySelector(".wordmark").hash = code;
      document.querySelector(".skip").textContent = selection.dataset.jump;
      document.querySelector(".end a").textContent = selection.dataset.top;
      document.querySelector(".versions").setAttribute("aria-label", selection.dataset.choose);
    }

    function fromLocation() {
      const query = new URLSearchParams(location.search).get("lang");
      const anchor = location.hash.slice(1).replace(/^lang[-=]/, "");
      if (["main", "top"].includes(anchor) && sections.some(section => section.hidden)) return;
      const code = [anchor, query, remembered(), matched, first.dataset.edition]
        .find(candidate => editions.has(candidate));
      activate(code);
    }

    for (const link of languageLinks) {
      link.addEventListener("click", event => {
        if (event.button || event.metaKey || event.altKey || event.ctrlKey || event.shiftKey) return;
        event.preventDefault();
        const code = link.dataset.lang;
        if (location.hash !== link.hash) history.pushState(null, "", link.hash);
        activate(code);
        remember(code);
      });
    }
    window.addEventListener("hashchange", fromLocation);
    fromLocation();

    for (const history of document.querySelectorAll(".history")) {
      const rows = [...history.querySelectorAll("li")].map(row => ({
        row, text: row.textContent.toLowerCase()
      }));
      const message = history.querySelector(".empty-search");
      const finder = history.querySelector(".finder");
      const input = finder.querySelector("input");
      function search() {
        const terms = input.value.trim().toLowerCase().split(/\s+/);
        let matches = 0;
        for (const { row, text } of rows) {
          row.hidden = !terms.every(term => text.includes(term));
          if (!row.hidden) matches++;
        }
        message.hidden = matches !== 0;
      }
      finder.hidden = false;
      input.addEventListener("input", search);
      search();
    }
  }

  // An unsharded site keeps every issue in lang-index.json. A shard, when
  // present, owns all the entries for its month.
  async function entriesFor(day, signal) {
    const paths = ["lang-index/" + day.slice(0, 7) + ".json", "lang-index.json"];
    for (const path of paths) {
      try {
        const response = await fetch(new URL(path, root), { signal });
        if (!response.ok) continue;
        const catalog = await response.json();
        if (Array.isArray(catalog.posts)) return catalog.posts;
      } catch (error) {
        if (signal.aborted) throw error;
      }
    }
    throw new Error("Index unavailable");
  }

  function enableDateLookup(form) {
    const input = form.querySelector("input");
    const status = form.querySelector("[role=status]");
    const empty = status.textContent;
    let active;

    input.addEventListener("input", () => {
      active?.abort();
      status.hidden = true;
      form.removeAttribute("aria-busy");
    });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const day = input.value;
      if (!/^\d{4}-\d\d-\d\d$/.test(day)) return;
      active?.abort();
      active = new AbortController();
      const { signal } = active;
      status.hidden = true;
      form.setAttribute("aria-busy", "true");
      try {
        const rows = await entriesFor(day, signal);
        if (signal.aborted) return;
        const item = rows.find(row => Array.isArray(row) &&
          row[0] === day && row[1] === document.documentElement.lang);
        if (item && typeof item[2] === "string" && item[2]) {
          const target = new URL(item[2], root);
          if (target.origin === root.origin && target.pathname.startsWith(root.pathname)
              && !target.username && !target.password) {
            location.assign(target.href);
            return;
          }
        }
        status.textContent = empty;
        status.hidden = false;
      } catch {
        if (!signal.aborted) {
          status.textContent = form.dataset.failure;
          status.hidden = false;
        }
      } finally {
        if (!signal.aborted) form.removeAttribute("aria-busy");
      }
    });
    form.hidden = false;
  }

  function decorateStory(story) {
    for (const paragraph of story.querySelectorAll("p")) {
      if (/^[a-z][\w.+/-]*\s+·/i.test(paragraph.textContent.trim())) {
        paragraph.classList.add("byline");
      }
    }
    for (const heading of story.querySelectorAll("h2, h3")) {
      const tail = heading.lastChild;
      if (!tail || tail.nodeType !== Node.TEXT_NODE) continue;
      const score = tail.data.match(/\s*⭐\uFE0F?\s*(\d+(?:\.\d+)?\/10)\s*$/u);
      if (!score) continue;
      tail.data = tail.data.slice(0, score.index);
      const badge = document.createElement("bdi");
      badge.className = "score";
      badge.textContent = score[1];
      heading.append(badge);
    }
  }

  const sections = [...document.querySelectorAll("[data-edition]")];
  if (sections.length) openLibrary(sections);
  else {
    for (const link of languageLinks) {
      link.addEventListener("click", () => remember(link.dataset.lang));
    }
  }
  const story = document.querySelector(".story");
  if (story) decorateStory(story);
  const form = document.querySelector(".date-jump");
  if (form) enableDateLookup(form);
})();
