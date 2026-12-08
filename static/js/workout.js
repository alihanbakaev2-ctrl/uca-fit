function csrfToken() {
  try {
    return JSON.parse(document.body.getAttribute("hx-headers") || "{}")["X-CSRFToken"] || "";
  } catch (error) {
    return "";
  }
}

async function postForm(url, fields) {
  const body = new URLSearchParams();
  Object.entries(fields || {}).forEach(([key, value]) => {
    body.set(key, value == null ? "" : String(value));
  });
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "X-CSRFToken": csrfToken(),
      Accept: "application/json",
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body,
  });
  if (!response.ok) {
    throw new Error(String(response.status));
  }
  return response.json();
}

function loadWorkout(server) {
  let stored = null;
  try {
    stored = JSON.parse(localStorage.getItem("uca-workout") || "null");
  } catch (error) {
    stored = null;
  }
  if (stored && stored.session && stored.session.id === server.session.id) {
    const fresh = {};
    (server.exercises || []).forEach((exercise) => {
      fresh[exercise.id] = exercise;
    });
    (stored.exercises || []).forEach((exercise) => {
      const current = fresh[exercise.id];
      if (current && current.loading) {
        exercise.loading = current.loading;
      }
    });
    return stored;
  }
  return {
    session: server.session,
    exercises: server.exercises,
    queue: [],
    localSummary: false,
    pendingNotes: "",
    pendingTemplate: false,
  };
}

function createWorkoutStore(server) {
  const saved = loadWorkout(server);
  return {
    urls: server.urls,
    labels: server.labels,
    session: saved.session,
    exercises: saved.exercises || [],
    queue: saved.queue || [],
    localSummary: Boolean(saved.localSummary),
    pendingNotes: saved.pendingNotes || "",
    pendingTemplate: Boolean(saved.pendingTemplate),
    now: Date.now(),
    restUntil: 0,
    restDone: true,
    toast: "",
    replaceId: null,
    flushing: false,
    finishUrl: "",
    timers: {},

    persist() {
      const snapshot = {
        session: this.session,
        exercises: this.exercises,
        queue: this.queue,
        localSummary: this.localSummary,
        pendingNotes: this.pendingNotes,
        pendingTemplate: this.pendingTemplate,
      };
      try {
        localStorage.setItem("uca-workout", JSON.stringify(snapshot));
      } catch (error) {}
    },

    enqueue(item) {
      if (item.kind === "order" || item.kind === "name" || item.kind === "finish") {
        this.queue = this.queue.filter((entry) => entry.kind !== item.kind);
      }
      if (item.kind === "set") {
        this.queue = this.queue.filter(
          (entry) =>
            !(
              entry.kind === "set" &&
              entry.exerciseId === item.exerciseId &&
              entry.setNumber === item.setNumber
            ),
        );
      }
      this.queue.push(item);
      this.persist();
    },

    get clock() {
      const start = Date.parse(this.session.started_at);
      const seconds = Math.max(0, Math.floor((this.now - start) / 1000));
      const hours = Math.floor(seconds / 3600);
      const minutes = Math.floor((seconds % 3600) / 60);
      const secs = seconds % 60;
      const mm = String(minutes).padStart(2, "0");
      const ss = String(secs).padStart(2, "0");
      if (hours) {
        return hours + ":" + mm + ":" + ss;
      }
      return minutes + ":" + ss;
    },

    get restLeft() {
      if (!this.restUntil) {
        return 0;
      }
      return Math.max(0, Math.ceil((this.restUntil - this.now) / 1000));
    },

    get restLabel() {
      const left = this.restLeft;
      const minutes = Math.floor(left / 60);
      const seconds = left % 60;
      return minutes + ":" + String(seconds).padStart(2, "0");
    },

    get doneSets() {
      let count = 0;
      this.exercises.forEach((exercise) => {
        exercise.sets.forEach((set) => {
          if (set.done && !set.warmup) {
            count += 1;
          }
        });
      });
      return count;
    },

    get volumeLabel() {
      let total = 0;
      this.exercises.forEach((exercise) => {
        if (exercise.loading && exercise.loading.mode === "cardio") {
          return;
        }
        exercise.sets.forEach((set) => {
          if (set.done && !set.warmup) {
            total += (Number(String(set.weight).replace(",", ".")) || 0) * (Number(set.reps) || 0);
          }
        });
      });
      return String(Math.round(total * 100) / 100);
    },

    get muscleLabel() {
      const names = [];
      this.exercises.forEach((exercise) => {
        const trained = exercise.sets.some((set) => set.done && !set.warmup);
        if (trained && exercise.muscle && names.indexOf(exercise.muscle) === -1) {
          names.push(exercise.muscle);
        }
      });
      return names.join(", ");
    },

    tick() {
      this.now = Date.now();
      if (this.restUntil && this.now >= this.restUntil && !this.restDone) {
        this.restDone = true;
        this.beep();
        this.vibrate([160, 80, 160]);
      }
    },

    startRest(seconds) {
      const length = Number(seconds) > 0 ? Number(seconds) : 90;
      this.restUntil = Date.now() + length * 1000;
      this.restDone = false;
      this.now = Date.now();
      Alpine.store("sheet").open("rest-timer");
    },

    adjustRest(seconds) {
      const base = this.restUntil && this.restUntil > Date.now() ? this.restUntil : Date.now();
      this.restUntil = Math.max(Date.now(), base + seconds * 1000);
      this.restDone = false;
      this.now = Date.now();
    },

    skipRest() {
      this.restUntil = 0;
      this.restDone = true;
      Alpine.store("sheet").close();
    },

    vibrate(pattern) {
      if (navigator.vibrate) {
        navigator.vibrate(pattern);
      }
    },

    beep() {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) {
        return;
      }
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
      osc.stop(ctx.currentTime + 0.4);
    },

    celebrate(name) {
      this.toast = this.labels.pr + " · " + name;
      const toast = this.toast;
      window.setTimeout(() => {
        if (this.toast === toast) {
          this.toast = "";
        }
      }, 2800);
      const colors = ["#ff7a1a", "#0b3d91", "#ffffff", "#ffd166", "#06d6a0"];
      for (let index = 0; index < 28; index += 1) {
        const piece = document.createElement("span");
        piece.className = "confetti-piece";
        piece.style.left = Math.random() * 100 + "vw";
        piece.style.background = colors[index % colors.length];
        piece.style.animationDelay = Math.random() * 0.25 + "s";
        document.body.appendChild(piece);
        window.setTimeout(() => piece.remove(), 1800);
      }
    },

    findSet(exerciseId, setNumber) {
      const exercise = this.exercises.find((item) => item.id === Number(exerciseId));
      if (!exercise) {
        return null;
      }
      const set = exercise.sets.find((item) => item.set_number === Number(setNumber));
      if (!set) {
        return null;
      }
      return { exercise, set };
    },

    setFields(exercise, set) {
      return {
        id: set.id || "",
        exercise: exercise.id,
        set_number: set.set_number,
        weight: String(set.weight || "0").replace(",", "."),
        reps: set.reps || 0,
        rpe: String(set.rpe || "").replace(",", "."),
        warmup: set.warmup ? "1" : "0",
        done: set.done ? "1" : "0",
        bar: set.bar || "",
        per_side: set.per_side || "",
        duration: set.duration || "",
        distance: set.distance || "",
        incline: set.incline || "",
        load_kind: set.load_kind || "",
      };
    },

    async syncSet(exercise, set, quiet) {
      try {
        const wasPr = Boolean(set.is_pr);
        const payload = await postForm(this.urls.sets, this.setFields(exercise, set));
        set.id = payload.id;
        set.is_pr = payload.is_pr;
        if (payload.weight) {
          set.weight = String(payload.weight).replace(/\.00$/, "").replace(/(\.\d)0$/, "$1");
        }
        set.notice = payload.notice || "";
        set.plate_label = payload.plate_label || "";
        set.plates = payload.plates || [];
        if (payload.is_pr && !wasPr && set.done) {
          this.celebrate(exercise.name);
        }
        this.persist();
        return true;
      } catch (error) {
        if (!quiet) {
          this.enqueue({
            kind: "set",
            exerciseId: exercise.id,
            setNumber: set.set_number,
          });
        }
        return false;
      }
    },

    onEdit(exercise, set) {
      this.persist();
      if (!set.done) {
        return;
      }
      const key = exercise.id + ":" + set.set_number;
      window.clearTimeout(this.timers[key]);
      this.timers[key] = window.setTimeout(() => this.syncSet(exercise, set), 350);
    },

    stepWeight(exercise, set, direction) {
      const step = Number((exercise.loading && exercise.loading.step) || 2.5) || 2.5;
      const current = Number(String(set.weight || "0").replace(",", ".")) || 0;
      const next = Math.max(0, current + direction * step);
      set.weight = String(Math.round(next * 100) / 100);
      if (exercise.loading && exercise.loading.mode === "leg_press") {
        set.per_side = "";
      }
      this.onEdit(exercise, set);
    },

    rememberKind(exercise, set) {
      const match = (exercise.loading.options || []).find(
        (option) => String(option.value) === String(set.weight),
      );
      set.load_kind = match ? match.kind : "";
      this.onEdit(exercise, set);
    },

    stepReps(exercise, set, direction) {
      const current = Number(set.reps) || 0;
      set.reps = Math.max(1, current + direction);
      this.onEdit(exercise, set);
    },

    markWarmup(exercise, set) {
      set.warmup = !set.warmup;
      this.onEdit(exercise, set);
      if (!set.done) {
        this.persist();
      }
    },

    async toggle(exercise, set) {
      set.done = !set.done;
      if (set.done && !Number(set.reps)) {
        set.reps = 8;
      }
      this.persist();
      if (set.done) {
        this.vibrate(20);
        this.startRest(exercise.rest_seconds || 90);
      }
      await this.syncSet(exercise, set);
    },

    async addSet(exercise) {
      const last = exercise.sets[exercise.sets.length - 1];
      const set = {
        id: null,
        set_number: exercise.sets.length + 1,
        weight: last ? last.weight : "",
        reps: last ? last.reps : 8,
        rpe: "",
        warmup: false,
        done: false,
        is_pr: false,
      };
      exercise.sets.push(set);
      this.persist();
      try {
        const payload = await postForm(this.urls.add_set, { exercise: exercise.id });
        set.id = payload.id;
        set.set_number = payload.set_number;
        this.persist();
      } catch (error) {
        this.enqueue({ kind: "add-set", exerciseId: exercise.id });
      }
    },

    async removeSet(exercise, set) {
      if (set.done || exercise.sets.length <= 1) {
        return;
      }
      const id = set.id;
      exercise.sets = exercise.sets.filter((item) => item !== set);
      exercise.sets.forEach((item, index) => {
        item.set_number = index + 1;
      });
      this.persist();
      if (!id) {
        return;
      }
      try {
        await postForm(this.urls.delete_set.replace("/0/", "/" + id + "/"), {});
      } catch (error) {
        this.enqueue({ kind: "delete", id });
      }
    },

    async removeExercise(exercise) {
      const ids = exercise.sets.map((set) => set.id).filter(Boolean);
      this.exercises = this.exercises.filter((item) => item.id !== exercise.id);
      this.persist();
      try {
        for (let index = 0; index < ids.length; index += 1) {
          await postForm(this.urls.delete_set.replace("/0/", "/" + ids[index] + "/"), {
            force: "1",
          });
        }
        await this.syncOrder();
      } catch (error) {
        ids.forEach((id) => this.enqueue({ kind: "delete", id, force: true }));
        this.enqueue({ kind: "order" });
      }
    },

    move(exercise, direction) {
      const index = this.exercises.findIndex((item) => item.id === exercise.id);
      const next = index + direction;
      if (index < 0 || next < 0 || next >= this.exercises.length) {
        return;
      }
      const copy = this.exercises.slice();
      const moved = copy.splice(index, 1)[0];
      copy.splice(next, 0, moved);
      this.exercises = copy;
      this.persist();
      this.syncOrder();
    },

    applyOrder(ids) {
      const copy = [];
      ids.forEach((id) => {
        const found = this.exercises.find((item) => item.id === id);
        if (found) {
          copy.push(found);
        }
      });
      this.exercises.forEach((item) => {
        if (copy.indexOf(item) === -1) {
          copy.push(item);
        }
      });
      this.exercises = copy;
      this.persist();
      this.syncOrder();
    },

    async syncOrder() {
      const order = this.exercises.map((item) => item.id).join(",");
      try {
        await postForm(this.urls.order, { order });
      } catch (error) {
        this.enqueue({ kind: "order" });
      }
    },

    async saveName() {
      const name = String(this.session.name || "").trim();
      if (!name) {
        return;
      }
      this.session.name = name;
      this.persist();
      try {
        await postForm(this.urls.name, { name });
      } catch (error) {
        this.enqueue({ kind: "name" });
      }
    },

    openAdd() {
      this.replaceId = null;
      Alpine.store("sheet").open("exercise-picker");
    },

    openReplace(exercise) {
      this.replaceId = exercise.id;
      Alpine.store("sheet").open("exercise-picker");
    },

    pickFromEvent(event) {
      const button = event.target.closest("[data-pick-id]");
      if (!button) {
        return;
      }
      this.pick(
        Number(button.dataset.pickId),
        button.dataset.pickName,
        button.dataset.pickMuscle,
      );
    },

    pick(id, name, muscle) {
      if (this.replaceId) {
        this.replace(this.replaceId, id, name, muscle);
      } else {
        this.addExercise(id, name, muscle);
      }
    },

    adoptPlan(plan) {
      if (!plan) {
        return;
      }
      if (!this.queue.length) {
        this.exercises = plan.exercises;
        return;
      }
      plan.exercises.forEach((incoming) => {
        const local = this.exercises.find((item) => item.id === incoming.id);
        if (!local) {
          this.exercises.push(incoming);
          return;
        }
        incoming.sets.forEach((row) => {
          const set = local.sets.find((item) => item.set_number === row.set_number);
          if (set && !set.id) {
            set.id = row.id;
          }
        });
      });
    },

    async addExercise(id, name, muscle) {
      if (this.exercises.some((item) => item.id === id)) {
        Alpine.store("sheet").close();
        return;
      }
      this.exercises.push({
        id,
        name,
        muscle,
        rest_seconds: 90,
        previous: null,
        sets: [
          {
            id: null,
            set_number: 1,
            weight: "",
            reps: 8,
            rpe: "",
            warmup: false,
            done: false,
            is_pr: false,
          },
        ],
      });
      Alpine.store("sheet").close();
      this.persist();
      try {
        const payload = await postForm(this.urls.add_exercise, { exercise: id });
        this.adoptPlan(payload.plan);
        this.persist();
      } catch (error) {
        this.enqueue({ kind: "add-exercise", exerciseId: id });
      }
    },

    async replace(sourceId, targetId, name, muscle) {
      const card = this.exercises.find((item) => item.id === sourceId);
      if (!card || sourceId === targetId) {
        Alpine.store("sheet").close();
        return;
      }
      card.id = targetId;
      card.name = name;
      card.muscle = muscle;
      Alpine.store("sheet").close();
      this.persist();
      try {
        const payload = await postForm(this.urls.replace, {
          from: sourceId,
          exercise: targetId,
        });
        this.adoptPlan(payload.plan);
        this.persist();
      } catch (error) {
        this.enqueue({ kind: "replace", from: sourceId, to: targetId });
      }
    },

    rememberFinish() {
      const item = this.queue.find((entry) => entry.kind === "finish");
      if (item) {
        item.notes = this.pendingNotes;
        item.saveTemplate = this.pendingTemplate ? "1" : "0";
      }
      this.persist();
    },

    async finish() {
      await this.flush();
      if (this.queue.length || !navigator.onLine) {
        this.localSummary = true;
        this.enqueue({
          kind: "finish",
          notes: this.pendingNotes || "",
          saveTemplate: this.pendingTemplate ? "1" : "0",
        });
        return;
      }
      window.location = this.urls.finish;
    },

    clearLocal(event) {
      const message = this.labels.discard || "Discard this workout?";
      if (!window.confirm(message)) {
        event.preventDefault();
        return;
      }
      try {
        localStorage.removeItem("uca-workout");
      } catch (error) {}
    },

    async dispatch(item) {
      if (item.kind === "set") {
        const found = this.findSet(item.exerciseId, item.setNumber);
        if (!found) {
          return true;
        }
        return this.syncSet(found.exercise, found.set, true);
      }
      if (item.kind === "add-set") {
        const payload = await postForm(this.urls.add_set, { exercise: item.exerciseId });
        const exercise = this.exercises.find((entry) => entry.id === item.exerciseId);
        if (exercise) {
          const blank = exercise.sets.find((set) => !set.id);
          if (blank) {
            blank.id = payload.id;
            blank.set_number = payload.set_number;
          }
        }
        return true;
      }
      if (item.kind === "delete") {
        await postForm(this.urls.delete_set.replace("/0/", "/" + item.id + "/"), {
          force: item.force ? "1" : "",
        });
        return true;
      }
      if (item.kind === "add-exercise") {
        const payload = await postForm(this.urls.add_exercise, { exercise: item.exerciseId });
        this.adoptPlan(payload.plan);
        return true;
      }
      if (item.kind === "replace") {
        const payload = await postForm(this.urls.replace, {
          from: item.from,
          exercise: item.to,
        });
        this.adoptPlan(payload.plan);
        return true;
      }
      if (item.kind === "order") {
        await postForm(this.urls.order, {
          order: this.exercises.map((entry) => entry.id).join(","),
        });
        return true;
      }
      if (item.kind === "name") {
        await postForm(this.urls.name, { name: this.session.name });
        return true;
      }
      if (item.kind === "finish") {
        const payload = await postForm(this.urls.finish, {
          notes: item.notes || this.pendingNotes || "",
          save_template: item.saveTemplate || (this.pendingTemplate ? "1" : "0"),
        });
        this.finishUrl = payload.url;
        return true;
      }
      return true;
    },

    async flush() {
      if (this.flushing || !this.queue.length) {
        return;
      }
      this.flushing = true;
      const pending = this.queue.slice();
      this.queue = [];
      for (let index = 0; index < pending.length; index += 1) {
        let ok = false;
        try {
          ok = await this.dispatch(pending[index]);
        } catch (error) {
          ok = false;
        }
        if (!ok) {
          this.queue = pending.slice(index).concat(this.queue);
          break;
        }
      }
      this.flushing = false;
      this.persist();
      if (!this.queue.length && this.finishUrl) {
        window.location = this.finishUrl;
      }
    },
  };
}

function initWorkoutSortable() {
  const list = document.getElementById("exercise-list");
  if (!list || typeof Sortable === "undefined") {
    return;
  }
  if (list._sortable) {
    list._sortable.destroy();
  }
  list._sortable = Sortable.create(list, {
    handle: "[data-drag-handle]",
    draggable: "[data-exercise-id]",
    animation: 150,
    onEnd(event) {
      const ids = [...list.querySelectorAll("[data-exercise-id]")].map((el) =>
        Number(el.dataset.exerciseId),
      );
      const item = event.item;
      if (item.parentNode === list) {
        list.removeChild(item);
        const siblings = [...list.querySelectorAll("[data-exercise-id]")];
        const marker = siblings[event.oldIndex] || null;
        if (marker) {
          list.insertBefore(item, marker);
        } else {
          list.appendChild(item);
        }
      }
      const store = Alpine.store("workout");
      if (store) {
        store.applyOrder(ids);
      }
    },
  });
}

async function keepAwake() {
  if (!navigator.wakeLock) {
    return;
  }
  async function request() {
    try {
      await navigator.wakeLock.request("screen");
    } catch (error) {}
  }
  await request();
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      request();
    }
  });
}

document.addEventListener("alpine:init", () => {
  const node = document.getElementById("workout-plan");
  if (!node || !window.Alpine) {
    return;
  }
  const server = JSON.parse(node.textContent);
  Alpine.store("workout", createWorkoutStore(server));
  const store = Alpine.store("workout");
  store.labels.discard = store.labels.discard || "Discard this workout?";
  window.setInterval(() => {
    const current = Alpine.store("workout");
    if (current) {
      current.tick();
    }
  }, 1000);
  window.addEventListener("online", () => {
    const current = Alpine.store("workout");
    if (current) {
      current.flush();
    }
  });
  keepAwake();
  store.flush();
});

document.addEventListener("alpine:initialized", () => {
  initWorkoutSortable();
});
