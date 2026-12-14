(() => {
  const tools = document.querySelector("#setup-tools");
  if (tools) {
    const search = tools.querySelector("input");
    document.querySelector("#open-tools").onclick = () => {
      search.value = "";
      search.dispatchEvent(new Event("input"));
      tools.showModal();
      search.focus();
    };
    tools.querySelector("button").onclick = () => tools.close();
    tools.addEventListener("click", event => {
      const rect = tools.getBoundingClientRect();
      if (event.target.closest("a") || event.clientX < rect.left || event.clientX > rect.right ||
          event.clientY < rect.top || event.clientY > rect.bottom) tools.close();
    });
    const profile = document.querySelector(".pn-profile");
    document.addEventListener("click", event => {
      if (!profile.contains(event.target)) profile.open = false;
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && profile.open) {
        profile.open = false;
        profile.querySelector("summary").focus();
      }
    });
  }

  document.querySelectorAll(".tool-search").forEach(search => {
    const groups = search.closest("dialog, #content").querySelector(".tool-groups");
    search.addEventListener("input", () => {
      const term = search.value.trim().toLowerCase();
      for (const row of groups.querySelectorAll(".tool-row")) {
        row.hidden = !(row.textContent + " " + row.dataset.keywords).toLowerCase().includes(term);
      }
      for (const group of groups.querySelectorAll("section")) {
        group.hidden = !group.querySelector(".tool-row:not([hidden])");
      }
      groups.querySelector(".no-tools").hidden = !!groups.querySelector("section:not([hidden])");
    });
  });

  const listTitle = document.querySelector(".list-title");
  const actions = document.querySelector("#content-main > .object-tools");
  if (listTitle && actions) listTitle.append(actions);
  const searchBar = document.querySelector("#searchbar");
  if (searchBar) searchBar.placeholder = "Search records";

  const compact = matchMedia("(max-width: 56rem)");
  const filters = document.querySelector("#changelist-filter");
  if (filters) {
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "pn-control filter-toggle";
    toggle.setAttribute("aria-controls", filters.id);
    toggle.textContent = filters.querySelector("li.selected:not(:first-child), #changelist-filter-extra-actions h3:last-child a:not(.viewlink,.hidelink)") ?
      "Filters applied" : "Filters";
    function show(visible) {
      filters.hidden = !visible;
      toggle.setAttribute("aria-expanded", String(visible));
    }
    toggle.onclick = () => show(filters.hidden);
    filters.closest("#changelist").before(toggle);
    compact.addEventListener("change", () => show(!compact.matches));
    show(!compact.matches);
  }

  // Use the existing column headings, including those from third-party admin pages.
  for (const table of document.querySelectorAll("#result_list, #change-history table")) {
    if (!table.tHead || !table.tBodies.length) continue;
    const headers = [...table.tHead.rows[0].cells];
    for (const row of table.tBodies[0].rows) {
      for (const cell of row.cells) {
        const header = headers[cell.cellIndex];
        if (!header || cell.colSpan > 1) continue;
        const label = header.querySelector(".text") || header;
        cell.dataset.heading = label.textContent.trim() || "Select";
      }
    }
    if (table.id === "result_list" && table.querySelector("th.sortable")) {
      const sort = document.createElement("button");
      sort.type = "button";
      sort.className = "pn-control sort-toggle";
      sort.textContent = "Sort";
      sort.setAttribute("aria-expanded", "false");
      sort.setAttribute("aria-controls", "result_list");
      sort.onclick = () => {
        sort.setAttribute("aria-expanded", String(table.classList.toggle("sort-open")));
      };
      const row = document.createElement("div");
      row.className = "list-options";
      const filter = document.querySelector(".filter-toggle");
      table.closest("#changelist").before(row);
      if (filter) row.append(filter);
      row.append(sort);
    }
    table.classList.add("stackable");
  }
})();
