// Solli front end: record, send, render. No framework, no build step.
const $ = (id) => document.getElementById(id);

const el = {
  record: $("record"),
  meter: $("meter"),
  status: $("status"),
  hint: $("hint"),
  banner: $("banner"),
  result: $("result"),
  transcript: $("transcript-text"),
  transcriptNote: $("transcript-note"),
  tasks: $("tasks"),
  emptyPlan: $("empty-plan"),
  confidence: $("confidence"),
  speak: $("speak"),
  copy: $("copy"),
  player: $("player"),
  models: $("models"),
  pasteForm: $("paste-form"),
  pasteText: $("paste-text"),
};

const state = {
  recording: false,
  busy: false,
  chunks: [],
  recorder: null,
  stream: null,
  audioCtx: null,
  analyser: null,
  raf: null,
  startedAt: 0,
  timer: null,
  views: { codemix: "", english: "" },
  mode: "codemix",
  tasks: [],
  ready: false,
};

const MAX_SECONDS = 30;

function setStatus(text) {
  el.status.textContent = text;
}

function showBanner(html) {
  el.banner.innerHTML = html;
  el.banner.hidden = false;
}

function setBusy(busy, message) {
  state.busy = busy;
  el.record.disabled = busy;
  el.record.classList.toggle("is-live", false);
  if (busy && message) setStatus(message);
}

function pickMime() {
  const options = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/mp4",
    "audio/ogg;codecs=opus",
  ];
  for (const type of options) {
    if (window.MediaRecorder && MediaRecorder.isTypeSupported(type)) return type;
  }
  return "";
}

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    el.models.textContent = `${data.stt_model} · ${data.chat_model} · ${data.tts_model}`;
    if (!data.key_configured) {
      showBanner(
        "<strong>No Sarvam key on this server.</strong> Add <code>SARVAM_API_KEY</code> to <code>.env</code> and restart. The page works; the mic will not."
      );
      el.record.disabled = true;
      setStatus("Waiting for a Sarvam API key.");
    } else {
      state.ready = true;
    }
  } catch (err) {
    showBanner("Could not reach the server. Is it running?");
  }
}

async function startRecording() {
  if (state.recording || state.busy || !state.ready) return;
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    showBanner("This browser cannot record audio. Chrome, Edge or Safari on desktop work.");
    return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
    });
  } catch (err) {
    showBanner("Microphone blocked. Allow mic access for this page and try again.");
    return;
  }

  state.stream = stream;
  state.chunks = [];
  const mime = pickMime();
  state.recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  state.recorder.ondataavailable = (event) => {
    if (event.data && event.data.size) state.chunks.push(event.data);
  };
  state.recorder.onstop = () => finishRecording(mime);
  state.recorder.start(250);

  state.recording = true;
  state.startedAt = Date.now();
  el.record.classList.add("is-live");
  el.meter.classList.add("is-live");
  el.hint.textContent = "Tap again to stop. Up to 30 seconds.";
  setStatus("Listening…");
  startMeter(stream);
  state.timer = setInterval(() => {
    const seconds = (Date.now() - state.startedAt) / 1000;
    setStatus(`Listening… ${seconds.toFixed(0)}s`);
    if (seconds >= MAX_SECONDS) stopRecording();
  }, 250);
}

function stopRecording() {
  if (!state.recording) return;
  state.recording = false;
  clearInterval(state.timer);
  el.record.classList.remove("is-live");
  el.meter.classList.remove("is-live");
  stopMeter();
  if (state.recorder && state.recorder.state !== "inactive") state.recorder.stop();
}

function startMeter(stream) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return;
  state.audioCtx = new Ctx();
  const source = state.audioCtx.createMediaStreamSource(stream);
  state.analyser = state.audioCtx.createAnalyser();
  state.analyser.fftSize = 512;
  source.connect(state.analyser);
  const bars = [...el.meter.querySelectorAll("i")];
  const data = new Uint8Array(state.analyser.frequencyBinCount);

  const draw = () => {
    state.analyser.getByteTimeDomainData(data);
    let sum = 0;
    for (let i = 0; i < data.length; i += 1) {
      const v = (data[i] - 128) / 128;
      sum += v * v;
    }
    const rms = Math.sqrt(sum / data.length);
    bars.forEach((bar, index) => {
      const jitter = 0.6 + Math.abs(Math.sin(index * 1.7 + Date.now() / 180)) * 0.4;
      const height = Math.max(4, Math.min(26, rms * 190 * jitter));
      bar.style.height = `${height}px`;
    });
    state.raf = requestAnimationFrame(draw);
  };
  draw();
}

function stopMeter() {
  if (state.raf) cancelAnimationFrame(state.raf);
  state.raf = null;
  if (state.audioCtx) state.audioCtx.close().catch(() => {});
  state.audioCtx = null;
  el.meter.querySelectorAll("i").forEach((bar) => { bar.style.height = "0.35rem"; });
  if (state.stream) state.stream.getTracks().forEach((track) => track.stop());
  state.stream = null;
}

async function finishRecording(mime) {
  const blob = new Blob(state.chunks, { type: mime || "audio/webm" });
  state.chunks = [];
  el.hint.innerHTML = "Up to 30 seconds. <kbd>Space</kbd> also starts and stops.";
  if (!blob.size) {
    setStatus("Nothing was recorded. Try again.");
    return;
  }
  setBusy(true, "Listening, then thinking…");
  try {
    const form = new FormData();
    form.append("audio", blob, mime.includes("mp4") ? "clip.mp4" : "clip.webm");
    const res = await fetch("/api/process", { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "The server could not process that clip.");
    render(data);
    const ms = data.timings || {};
    const total = (ms.codemix_ms || 0) + (ms.extract_ms || 0);
    setStatus(`Done in ${(total / 1000).toFixed(1)}s. Talk again whenever.`);
  } catch (err) {
    setStatus("That did not go through.");
    showBanner(err.message);
  } finally {
    setBusy(false);
  }
}

function render(data) {
  state.views.codemix = data.codemix || "";
  state.views.english = data.english || "";
  state.tasks = data.tasks || [];
  el.result.hidden = false;
  el.transcriptNote.textContent = state.views.english
    ? "Both transcripts come from the same clip: one in codemix, one translated to English."
    : "Translated view unavailable for this clip; the codemix transcript is what was used.";
  showTranscript(state.mode);
  renderTasks();

  const confidence = data.confidence || "medium";
  el.confidence.textContent = `confidence: ${confidence}`;
  el.confidence.classList.toggle("is-low", confidence === "low");
  el.speak.disabled = state.tasks.length === 0;

  if (data.warning) showBanner(data.warning);
  el.result.scrollIntoView({ behavior: "smooth", block: "start" });
}

function showTranscript(mode) {
  state.mode = mode;
  const text = state.views[mode];
  el.transcript.textContent = text || "—";
  el.transcript.lang = mode === "codemix" ? "ta" : "en";
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("is-active", tab.dataset.mode === mode);
  });
}

function renderTasks() {
  el.tasks.innerHTML = "";
  el.emptyPlan.hidden = state.tasks.length > 0;

  state.tasks.forEach((task, index) => {
    const li = document.createElement("li");
    li.className = "task";

    const box = document.createElement("input");
    box.type = "checkbox";
    box.id = `task-${index}`;
    box.addEventListener("change", () => li.classList.toggle("is-done", box.checked));

    const body = document.createElement("div");
    const title = document.createElement("div");
    title.className = "task-title";
    title.textContent = task.title;
    body.appendChild(title);

    if (task.title_ta) {
      const ta = document.createElement("div");
      ta.className = "task-ta";
      ta.lang = "ta";
      ta.textContent = task.title_ta;
      body.appendChild(ta);
    }

    const chips = document.createElement("div");
    chips.className = "chips";
    if (task.when_date) {
      const due = document.createElement("span");
      due.className = "chip due";
      due.textContent = [humanDate(task.when_date), task.when_time].filter(Boolean).join(" · ");
      chips.appendChild(due);
    } else if (task.when_time) {
      const due = document.createElement("span");
      due.className = "chip due";
      due.textContent = task.when_time;
      chips.appendChild(due);
    }
    if (task.person) chips.appendChild(chip(task.person, "person"));
    if (task.place) chips.appendChild(chip(task.place, ""));
    if (task.priority === "high") chips.appendChild(chip("urgent", "high"));
    if (chips.children.length) body.appendChild(chips);

    li.append(box, body);
    el.tasks.appendChild(li);
  });
}

function chip(text, kind) {
  const span = document.createElement("span");
  span.className = `chip ${kind}`.trim();
  span.textContent = text;
  return span;
}

function humanDate(iso) {
  const today = new Date();
  const parsed = new Date(`${iso}T00:00:00`);
  const days = Math.round((parsed - new Date(today.toDateString())) / 86400000);
  if (days === 0) return "Today";
  if (days === 1) return "Tomorrow";
  if (days === -1) return "Yesterday";
  return parsed.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
}

async function readBack() {
  if (!state.tasks.length) return;
  el.speak.disabled = true;
  const original = el.speak.textContent;
  el.speak.textContent = "Recording the voice…";
  try {
    const lines = state.tasks.map((task, index) => {
      const when = [task.when_date ? humanDate(task.when_date) : "", task.when_time].filter(Boolean).join(" ");
      const label = task.title_ta || task.title;
      return `${index + 1}. ${label}${when ? `, ${when}` : ""}`;
    });
    const text = `உங்க plan: ${lines.join(". ")}`;
    const res = await fetch("/api/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "Text to speech failed.");
    }
    const blob = await res.blob();
    el.player.src = URL.createObjectURL(blob);
    el.player.hidden = false;
    await el.player.play();
  } catch (err) {
    showBanner(err.message);
  } finally {
    el.speak.textContent = original;
    el.speak.disabled = false;
  }
}

async function copyList() {
  const lines = state.tasks.map((task, index) => {
    const when = [task.when_date, task.when_time].filter(Boolean).join(" ");
    return `${index + 1}. ${task.title}${when ? ` — ${when}` : ""}`;
  });
  const text = lines.join("\n");
  try {
    await navigator.clipboard.writeText(text);
    const original = el.copy.textContent;
    el.copy.textContent = "Copied";
    setTimeout(() => { el.copy.textContent = original; }, 1400);
  } catch (err) {
    showBanner("Copy failed. Select the list and copy it yourself.");
  }
}

async function pasteSubmit(event) {
  event.preventDefault();
  const transcript = el.pasteText.value.trim();
  if (!transcript) return;
  setBusy(true, "Thinking…");
  try {
    const res = await fetch("/api/structure", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not structure that text.");
    render({ codemix: transcript, english: "", tasks: data.tasks, confidence: data.confidence });
    setStatus("Done. Talk again whenever.");
  } catch (err) {
    showBanner(err.message);
  } finally {
    setBusy(false);
  }
}

el.record.addEventListener("click", () => (state.recording ? stopRecording() : startRecording()));
document.addEventListener("keydown", (event) => {
  const tag = (event.target.tagName || "").toLowerCase();
  if (event.code === "Space" && tag !== "textarea" && tag !== "input") {
    event.preventDefault();
    state.recording ? stopRecording() : startRecording();
  }
});
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => showTranscript(tab.dataset.mode));
});
el.speak.addEventListener("click", readBack);
el.copy.addEventListener("click", copyList);
el.pasteForm.addEventListener("submit", pasteSubmit);

loadHealth();
