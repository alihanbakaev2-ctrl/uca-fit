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

const SYS_DISPLAY_FONT = '"Rajdhani", "Segoe UI", ui-sans-serif, system-ui, sans-serif';
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

function isDarkTheme() {
  return document.documentElement.classList.contains("dark");
}

function withAlpha(color, alpha) {
  if (typeof color !== "string") {
    return color;
  }
  const hex = color.trim().replace("#", "");
  if (/^[0-9a-f]{6}$/i.test(hex)) {
    const value = parseInt(hex, 16);
    return `rgba(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255}, ${alpha})`;
  }
  const rgb = color.match(/rgba?\(([^)]+)\)/);
  if (rgb) {
    const [r, g, b] = rgb[1].split(",").map((part) => part.trim());
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }
  return color;
}

function verticalGradient(color, top, bottom) {
  return (context) => {
    const { chart } = context;
    const area = chart.chartArea;
    if (!area) {
      return withAlpha(color, top);
    }
    const gradient = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
    gradient.addColorStop(0, withAlpha(color, top));
    gradient.addColorStop(1, withAlpha(color, bottom));
    return gradient;
  };
}

// One-time Chart.js setup: display font and a soft neon glow on datasets.
function setupChartTheme() {
  if (typeof Chart === "undefined" || Chart._ucaThemed) {
    return;
  }
  Chart._ucaThemed = true;
  Chart.defaults.font.family = SYS_DISPLAY_FONT;
  Chart.defaults.font.size = 12;
  Chart.defaults.font.weight = "600";
  Chart.register({
    id: "ucaGlow",
    beforeDatasetDraw(chart, args) {
      if (!isDarkTheme() || chart.config.type === "doughnut") {
        return;
      }
      const dataset = chart.data.datasets[args.index] || {};
      const color = dataset._glow || "#4cc9ff";
      chart.ctx.save();
      chart.ctx.shadowColor = withAlpha(color, 0.85);
      chart.ctx.shadowBlur = 14;
    },
    afterDatasetDraw(chart) {
      if (!isDarkTheme() || chart.config.type === "doughnut") {
        return;
      }
      chart.ctx.restore();
    },
  });
}

function shortDay(label) {
  if (typeof label !== "string" || !ISO_DAY.test(label)) {
    return label;
  }
  const day = new Date(`${label}T00:00:00`);
  return day.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

// Restyle a server chart payload in place: neon series, HUD grid, short dates.
function styleChartPayload(payload) {
  const dark = isDarkTheme();
  const tick = dark ? "#7fa6c2" : "#64748b";
  const grid = dark ? "rgba(76, 201, 255, 0.08)" : "rgba(100, 116, 139, 0.15)";
  const edge = dark ? "rgba(76, 201, 255, 0.35)" : "rgba(100, 116, 139, 0.35)";
  const type = payload.type;
  const data = payload.data || {};
  const options = (payload.options = payload.options || {});
  options.plugins = options.plugins || {};

  if (Array.isArray(data.labels)) {
    data.labels = data.labels.map(shortDay);
  }

  const datasets = data.datasets || [];
  datasets.forEach((dataset) => {
    const base = Array.isArray(dataset.backgroundColor)
      ? dataset.backgroundColor
      : dataset.borderColor || dataset.backgroundColor || "#4cc9ff";
    if (type === "line") {
      dataset._glow = base;
      dataset.borderColor = base;
      dataset.borderWidth = 2;
      dataset.fill = datasets.length === 1 ? "origin" : false;
      dataset.backgroundColor = verticalGradient(base, dark ? 0.35 : 0.25, 0);
      dataset.pointRadius = 3;
      dataset.pointHoverRadius = 6;
      dataset.pointBackgroundColor = dark ? "#02050c" : "#ffffff";
      dataset.pointBorderColor = base;
      dataset.pointBorderWidth = 2;
    } else if (type === "bar") {
      dataset._glow = base;
      dataset.borderColor = base;
      dataset.borderWidth = { top: 2, left: 0, right: 0, bottom: 0 };
      dataset.borderSkipped = false;
      dataset.backgroundColor = verticalGradient(base, dark ? 0.85 : 0.9, dark ? 0.12 : 0.35);
      dataset.maxBarThickness = 22;
      dataset.borderRadius = 0;
    } else if (type === "doughnut") {
      dataset.borderColor = dark ? "#02050c" : "#ffffff";
      dataset.borderWidth = 3;
      dataset.hoverOffset = 8;
    }
  });

  if (type === "doughnut") {
    options.cutout = "68%";
    options.plugins.legend = {
      position: "bottom",
      labels: {
        color: tick,
        usePointStyle: true,
        pointStyle: "rectRot",
        boxWidth: 8,
        padding: 12,
      },
    };
  } else {
    if (datasets.length <= 1) {
      options.plugins.legend = { display: false };
    } else {
      options.plugins.legend = {
        labels: { color: tick, usePointStyle: true, pointStyle: "rectRot", boxWidth: 8 },
      };
    }
    options.scales = options.scales || { x: {}, y: {} };
    Object.values(options.scales).forEach((axis) => {
      axis.grid = { ...(axis.grid || {}), color: grid, drawTicks: false };
      axis.border = { color: edge, dash: [] };
      axis.ticks = {
        ...(axis.ticks || {}),
        color: tick,
        padding: 6,
        maxRotation: 0,
        autoSkipPadding: 14,
      };
    });
  }

  options.plugins.tooltip = {
    backgroundColor: dark ? "rgba(3, 11, 26, 0.95)" : "rgba(15, 23, 42, 0.92)",
    borderColor: dark ? "#4cc9ff" : "#0b7fd6",
    borderWidth: 1,
    cornerRadius: 2,
    padding: 10,
    titleColor: dark ? "#bfefff" : "#ffffff",
    bodyColor: "#e6f6ff",
    titleFont: { family: SYS_DISPLAY_FONT, weight: "700", size: 13 },
    bodyFont: { family: SYS_DISPLAY_FONT, weight: "600", size: 13 },
    displayColors: type !== "bar",
  };
  options.animation = { duration: 700, easing: "easeOutQuart" };
  return payload;
}

function initCharts(root) {
  if (typeof Chart === "undefined") {
    return;
  }
  setupChartTheme();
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
    canvas._chart = new Chart(canvas, styleChartPayload(JSON.parse(raw)));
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
        canvas._chart = new Chart(canvas, styleChartPayload(payload));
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
