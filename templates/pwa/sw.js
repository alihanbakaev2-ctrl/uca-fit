{% load static %}
const CACHE_NAME = "uca-fit-shell-v9";
const PRECACHE_URLS = [
  "{% url 'core:home' %}",
  "{% url 'workouts:active' %}",
  "/workout/active/",
  "{% static 'css/app.css' %}",
  "{% static 'fonts/rajdhani-latin-500-normal.woff2' %}",
  "{% static 'fonts/rajdhani-latin-600-normal.woff2' %}",
  "{% static 'fonts/rajdhani-latin-700-normal.woff2' %}",
  "{% static 'js/app.js' %}",
  "{% static 'js/workout.js' %}",
  "{% static 'vendor/htmx.min.js' %}",
  "{% static 'vendor/alpine.min.js' %}",
  "{% static 'vendor/chart.umd.min.js' %}",
  "{% static 'vendor/sortable.min.js' %}",
  "{% static 'icons/favicon-32.png' %}",
  "{% static 'icons/icon-192.png' %}",
  "{% static 'icons/icon-512.png' %}",
  "{% static 'icons/icon-maskable-512.png' %}",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") {
    return;
  }
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }
  if (isVideoRequest(url)) {
    return;
  }
  if (
    url.pathname.startsWith("/admin") ||
    url.pathname.startsWith("/accounts") ||
    url.pathname === "/sw.js"
  ) {
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(cacheFirst(request));
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith(networkFirst(request));
  }
});

function isVideoRequest(url) {
  // Demo files (.mp4 and .webm) stay on the network.
  const path = url.pathname.toLowerCase();
  return (
    path.includes("/exercise_videos/") ||
    path.endsWith(".mp4") ||
    path.endsWith(".webm")
  );
}

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) {
    return cached;
  }
  const response = await fetch(request);
  if (response.ok) {
    const cache = await caches.open(CACHE_NAME);
    cache.put(request, response.clone());
  }
  return response;
}

async function networkFirst(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(CACHE_NAME);
      cache.put(request, response.clone());
    }
    return response;
  } catch (error) {
    const cached = await caches.match(request);
    if (cached) {
      return cached;
    }
    const home = await caches.match("{% url 'core:home' %}");
    if (home) {
      return home;
    }
    throw error;
  }
}
