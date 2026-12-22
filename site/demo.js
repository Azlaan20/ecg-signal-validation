"use strict";
// Shows data.json. All signals and beats were calculated by scripts/build_demo.py.

const NOTES = {
  normal: "A clean signal. Both detectors find every beat.",
  ectopic: "The wide beats come early from the ventricle. They have a different shape, and both detectors find them.",
  noisy: "Noise from a loose electrode, 6 dB signal-to-noise ratio. Both detectors still find every beat here.",
  very_noisy: "At 0 dB the noise is as strong as the signal. The improved detector misses nothing but invents beats. The simple one misses some and invents fewer. The heart rate is far too high, and the quality rating notices it in only 4 of 20 windows. Both are known weaknesses.",
  gaps: "A gap of 0.02 s is bridged. After a longer gap the detector starts again and learns for two seconds, so the first beats appear late. No beat is reported inside a gap.",
  difficult: "A passage in which the improved detector fails: small beats, a changing baseline and noise. The simple detector is a little better here. It is shown on purpose.",
};
const WINDOW = 8; // seconds on the screen
const $ = (id) => document.getElementById(id);
const canvas = $("plot");
const g = canvas.getContext("2d");
let data, current, t = 0, last = null;
let playing = !matchMedia("(prefers-reduced-motion: reduce)").matches;

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function choose(key) {
  current = data.cases.find((c) => c.key === key);
  for (const b of $("cases").children) b.setAttribute("aria-pressed", String(b.dataset.key === key));
  $("origin").textContent = `${current.origin}. Record ${current.record}, lead ${current.lead}.`;
  $("note").textContent = NOTES[key];
  t = playing ? 0 : WINDOW;
  history.replaceState(null, "", `#${key}`);
  draw();
}

function lastBefore(rows, time) {
  let found = null;
  for (const r of rows) {
    if (r[0] > time) break;
    found = r;
  }
  return found;
}

function trace(values, start, top, height, width, scale, middle, colour) {
  g.strokeStyle = colour;
  g.lineWidth = 1.4;
  g.beginPath();
  let pen = false;
  const a = Math.max(0, Math.floor(start * current.fs));
  const b = Math.min(values.length, Math.ceil(Math.min(start + WINDOW, t) * current.fs));
  for (let i = a; i < b; i++) {
    if (values[i] === null) { pen = false; continue; }
    const x = ((i / current.fs - start) / WINDOW) * width;
    const y = top + height / 2 - (values[i] - middle) * scale;
    if (pen) g.lineTo(x, y); else g.moveTo(x, y);
    pen = true;
  }
  g.stroke();
}

function range(values) {
  const v = values.filter((x) => x !== null).sort((a, b) => a - b);
  const lo = v[Math.floor(v.length * 0.001)], hi = v[Math.floor(v.length * 0.999)];
  return { middle: (lo + hi) / 2, size: Math.max(hi - lo, 0.5) };
}

function draw() {
  const ratio = devicePixelRatio || 1;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  g.setTransform(ratio, 0, 0, ratio, 0, 0);
  g.clearRect(0, 0, width, height);
  const start = Math.max(0, t - WINDOW);
  const x = (s) => ((s - start) / WINDOW) * width;
  const shown = (s) => s >= start && s <= start + WINDOW && s <= t;

  g.font = "13px system-ui, sans-serif";
  g.fillStyle = css("--muted");
  g.strokeStyle = css("--line");
  g.lineWidth = 1;
  for (let s = Math.ceil(start); s <= start + WINDOW; s++) {
    g.beginPath(); g.moveTo(x(s), 0); g.lineTo(x(s), height - 20); g.stroke();
    if (x(s) > 12 && x(s) < width - 30) g.fillText(`${s} s`, x(s) - 9, height - 5);
  }
  for (const [a, b] of current.gaps) {
    if (a > t || b < start) continue;
    g.fillStyle = css("--gap");
    g.fillRect(x(a), 0, Math.max(2, x(Math.min(b, t)) - x(a)), height - 20);
  }

  const zero = $("zero").checked;
  const strips = [
    ["Raw", current.raw, 22, 165],
    [zero ? "Filtered, zero-phase (offline only)" : "Filtered, causal", zero ? current.zero_phase : current.filtered, 200, 140],
  ];
  for (const [label, values, top, h] of strips) {
    const r = range(values);
    const scale = (h * 0.9) / r.size;
    trace(values, start, top, h, width, scale, r.middle, css("--signal"));
    g.fillStyle = css("--muted");
    g.fillText(label, 8, top - 6);
    g.strokeStyle = css("--muted"); // 1 mV
    g.lineWidth = 2;
    g.beginPath(); g.moveTo(width - 10, top + h / 2 - scale / 2); g.lineTo(width - 10, top + h / 2 + scale / 2); g.stroke();
    g.fillText("1 mV", width - 46, top + h / 2 + 4);
  }

  const det = current.detectors[$("detector").value];
  g.strokeStyle = css("--ref");
  g.lineWidth = 2;
  for (const s of current.reference) {
    if (!shown(s)) continue;
    g.beginPath(); g.moveTo(x(s), 372); g.lineTo(x(s), 384); g.stroke();
  }
  for (const [s, decided, ok] of det.beats) {
    if (!shown(s) || decided > t) continue;
    const c = x(s);
    g.beginPath();
    if (ok) {
      g.fillStyle = css("--hit");
      g.moveTo(c - 5, 354); g.lineTo(c + 5, 354); g.lineTo(c, 364); g.fill();
    } else {
      g.strokeStyle = css("--bad");
      g.moveTo(c - 4, 354); g.lineTo(c + 4, 363); g.moveTo(c + 4, 354); g.lineTo(c - 4, 363); g.stroke();
    }
  }
  g.strokeStyle = css("--bad");
  for (const s of det.missed) {
    if (!shown(s) || s + 0.5 > t) continue;
    g.beginPath(); g.arc(x(s), 359, 5, 0, 2 * Math.PI); g.stroke();
  }

  const done = det.beats.filter((b) => b[1] <= t);
  const hits = done.filter((b) => b[2]).length;
  const missed = det.missed.filter((s) => s + 0.5 <= t).length;
  $("counts").textContent = `${hits} / ${missed} / ${done.length - hits}`;
  // the heart rate belongs to the improved detector
  const hr = $("detector").value === "improved" ? lastBefore(current.heart_rate, t) : null;
  $("hr").textContent = hr && hr[1] !== null ? `${Math.round(hr[1])} /min` : "not available";
  const q = lastBefore(current.quality, t - 2);
  $("quality").textContent = q ? q[1] : "–";
  $("quality").title = q ? q[2] : "";
  const recent = done[done.length - 1];
  $("delay").textContent = recent ? `${Math.round(1000 * (recent[1] - recent[0]))} ms` : "–";
  $("position").value = String(t);
}

function setPlaying(on) {
  playing = on;
  $("play").textContent = on ? "Pause" : "Play";
  last = null;
  if (on) requestAnimationFrame(step);
}

function step(now) {
  if (!playing) return;
  if (last !== null) t += (Math.min(now - last, 100) / 1000) * Number($("speed").value);
  last = now;
  if (t >= data.seconds) { t = data.seconds; draw(); setPlaying(false); return; }
  draw();
  requestAnimationFrame(step);
}

async function main() {
  const answer = await fetch("data.json");
  if (!answer.ok) throw new Error(String(answer.status));
  data = await answer.json();
  for (const c of data.cases) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = c.title;
    b.dataset.key = c.key;
    b.addEventListener("click", () => choose(c.key));
    $("cases").append(b);
    for (const [name, d] of Object.entries(c.detectors)) {
      const row = $("table").tBodies[0].insertRow();
      for (const v of [c.title, name === "improved" ? "improved" : "simple baseline", d.tp, d.fn, d.fp]) row.insertCell().textContent = v;
    }
  }
  $("position").max = String(data.seconds);
  $("position").addEventListener("input", (e) => { setPlaying(false); t = Number(e.target.value); draw(); });
  $("play").addEventListener("click", () => { if (!playing && t >= data.seconds) t = 0; setPlaying(!playing); });
  for (const id of ["detector", "zero"]) $(id).addEventListener("change", draw);
  addEventListener("resize", draw);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", draw);
  const wanted = location.hash.slice(1);
  choose(data.cases.some((c) => c.key === wanted) ? wanted : data.cases[0].key);
  setPlaying(playing);
}

main().catch(() => { $("origin").textContent = "The recordings could not be loaded. Please reload the page."; });
