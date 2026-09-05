"use strict";
/*
 * Choco Pet — app wiring.
 *
 * Reads config (from Rust via invoke, or from config.json in a plain-browser
 * preview), exchanges the shared secret for a session token, then polls the
 * pet-state endpoint and feeds the mood into the Pet renderer.
 */

const DEFAULT_CONFIG = {
  apiUrl: "http://localhost:8000",
  apiSecret: "",
  telegramId: null,
  pollMs: 30000,
};

let config = { ...DEFAULT_CONFIG };
let token = null;
let lastState = null;

const isTauri = typeof window !== "undefined" && "__TAURI__" in window;

const el = {
  stage: document.getElementById("stage"),
  dot: document.getElementById("status-dot"),
  chip: document.getElementById("mood-chip"),
  bubble: document.getElementById("bubble"),
  stripLabel: document.getElementById("strip-label"),
  dragHelp: document.getElementById("drag-help"),
};

function setOnline(online) {
  el.dot.classList.toggle("online", online);
  el.dot.classList.toggle("offline", !online);
}

function setChip(text) {
  el.chip.textContent = text || "";
}

function showBubble(text) {
  el.bubble.textContent = text;
  el.bubble.classList.remove("hidden");
  clearTimeout(el.bubble._t);
  el.bubble._t = setTimeout(() => el.bubble.classList.add("hidden"), 3400);
}

function hideBubble() {
  el.bubble.classList.add("hidden");
}

window.addEventListener("choco:mood", (e) => {
  const label = MoodChipLabel[e.detail.mood];
  setChip(label || "");
});

window.addEventListener("choco:bubble", (e) => {
  if (e.detail.hide) {
    hideBubble();
  } else if (e.detail.text) {
    showBubble(e.detail.text);
  }
});

async function loadConfig() {
  if (!isTauri) {
    try {
      const res = await fetch("config.json", { cache: "no-store" });
      if (res.ok) config = { ...DEFAULT_CONFIG, ...(await res.json()) };
    } catch (_) {
      /* preview mode, keep defaults */
    }
    return;
  }
  try {
    const { invoke } = window.__TAURI__.core;
    config = { ...DEFAULT_CONFIG, ...(await invoke("get_config")) };
  } catch (err) {
    console.error("failed to load config from Tauri", err);
  }
}

async function acquireToken() {
  if (!config.apiSecret || !config.telegramId) return false;
  try {
    const res = await fetch(`${config.apiUrl}/app/api/pet-token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ secret: config.apiSecret, telegram_id: config.telegramId }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    token = data.token;
    return true;
  } catch (_) {
    return false;
  }
}

async function pollState() {
  if (!token) return;
  try {
    const res = await fetch(`${config.apiUrl}/app/api/pet-state`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!res.ok) {
      if (res.status === 401) {
        // token expired — refresh it and try once more
        if (await acquireToken()) {
          const retry = await fetch(`${config.apiUrl}/app/api/pet-state`, {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
          });
          if (retry.ok) lastState = await retry.json();
        }
      }
      return;
    }
    lastState = await res.json();
    applyState(lastState);
    setOnline(true);
  } catch (_) {
    setOnline(false);
  }
}

function applyState(state) {
  Pet.setMood(state.mood || "idle");
  if (state.summary) {
    el.stripLabel.textContent = "";
    const info = document.createElement("span");
    info.textContent = state.summary;
    info.style.opacity = "0.75";
    info.style.fontWeight = "400";
    info.style.overflow = "hidden";
    info.style.textOverflow = "ellipsis";
    info.style.whiteSpace = "nowrap";
    info.style.flex = "1";
    el.stripLabel.replaceWith(info);
    el.stripLabel = info;
  }
}

// --- interactions ------------------------------------------------------

function onStageClick() {
  Pet.pet();
}

function onStageContext(e) {
  e.preventDefault();
  Pet.poke();
}

el.stage.addEventListener("click", onStageClick);
el.stage.addEventListener("contextmenu", onStageContext);

document.getElementById("quit-btn").addEventListener("click", () => {
  if (isTauri) {
    window.__TAURI__.core.invoke("quit");
  } else {
    window.close();
  }
});

el.stripLabel.addEventListener("mouseenter", () => {
  el.dragHelp.classList.remove("hidden");
});
el.stripLabel.addEventListener("mouseleave", () => {
  el.dragHelp.classList.add("hidden");
});

// --- boot --------------------------------------------------------------

async function bootPreviewDemo() {
  // In a plain browser we can't move a real window, so just bring the strip
  // into view and cycle the mood so the animation is visible.
  el.dragHelp.textContent = "browser preview · moods cycle";
  el.dragHelp.classList.remove("hidden");
  const moods = ["idle", "happy", "busy", "alert", "sleepy"];
  let i = 0;
  setInterval(() => {
    Pet.setMood(moods[i % moods.length]);
    i += 1;
  }, 5000);
}

async function boot() {
  await loadConfig();
  Pet.init(el.stage);

  if (!config.apiSecret || !config.telegramId) {
    setOnline(false);
    bootPreviewDemo();
    return;
  }

  setOnline(await acquireToken());
  await pollState();
  setInterval(pollState, config.pollMs || 30000);
}

boot();