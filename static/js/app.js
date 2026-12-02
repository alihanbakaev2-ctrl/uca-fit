document.addEventListener("alpine:init", () => {
  Alpine.store("sheet", {
    name: "",
    open(name) {
      this.name = name;
      document.body.classList.add("overflow-hidden");
    },
    close() {
      this.name = "";
      document.body.classList.remove("overflow-hidden");
    },
    is(name) {
      return this.name === name;
    },
  });
});

function initTemplateSortable() {
  if (typeof Sortable === "undefined") {
    return;
  }
  document.querySelectorAll("[data-sortable='template-exercises']").forEach((list) => {
    if (list.dataset.sortableReady === "1") {
      return;
    }
    list.dataset.sortableReady = "1";
    let token = "";
    try {
      token = JSON.parse(document.body.getAttribute("hx-headers") || "{}")["X-CSRFToken"] || "";
    } catch (error) {
      token = "";
    }
    Sortable.create(list, {
      handle: "[data-drag-handle]",
      draggable: "[data-row-id]",
      animation: 150,
      onEnd() {
        if (typeof htmx === "undefined" || !list.dataset.reorderUrl) {
          return;
        }
        const order = Array.from(list.querySelectorAll("[data-row-id]"))
          .map((row) => row.dataset.rowId)
          .join(",");
        htmx.ajax("POST", list.dataset.reorderUrl, {
          source: list,
          target: "#template-exercises",
          swap: "outerHTML",
          values: { order: order },
          headers: { "X-CSRFToken": token },
        });
      },
    });
  });
}

function initCharts(root) {
  if (typeof Chart === "undefined") {
    return;
  }
  const scope = root || document;
  scope.querySelectorAll("[data-chart-payload]").forEach((canvas) => {
    if (canvas.dataset.chartReady === "1") {
      return;
    }
    const raw = canvas.getAttribute("data-chart-payload");
    if (!raw) {
      return;
    }
    canvas.dataset.chartReady = "1";
    canvas._chart = new Chart(canvas, JSON.parse(raw));
    canvas.hidden = false;
  });
  scope.querySelectorAll("[data-chart-url]").forEach((canvas) => {
    if (canvas.dataset.chartReady === "1") {
      return;
    }
    canvas.dataset.chartReady = "1";
    fetch(canvas.dataset.chartUrl, { headers: { Accept: "application/json" } })
      .then((response) => response.json())
      .then((payload) => {
        if (canvas._chart) {
          canvas._chart.destroy();
        }
        canvas._chart = new Chart(canvas, payload);
        canvas.hidden = false;
      })
      .catch(() => {
        canvas.dataset.chartReady = "";
      });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initTemplateSortable();
  const themeToggle = document.getElementById("theme-toggle");
  if (themeToggle) {
    themeToggle.setAttribute(
      "aria-pressed",
      document.documentElement.classList.contains("dark") ? "true" : "false",
    );
  }
  initCharts(document);
});

document.addEventListener("htmx:afterSwap", () => {
  initTemplateSortable();
  initCharts(document);
});
