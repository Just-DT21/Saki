"use strict";
const $ = (id) => document.getElementById(id);
const session = document.querySelector("meta[name=session]").content;
let state = null,
  kind = "video",
  seconds = 3,
  source = null,
  selected = null,
  lastWai = "",
  lastProjects = "",
  prevBusy = false;
let pending = false,
  version = 0,
  viewer = null,
  orbitTick = 0,
  submitting = false;
const ideas = [
  "A gentle breeze moves the hair and fabric. The character blinks and turns slightly toward the viewer. The camera remains steady. Hand-drawn anime style.",
  "The camera moves in a smooth, shallow arc around the subject. Subtle changes in light and reflections. The background stays consistent.",
  "The small robot tilts its head and waves. The camera slowly moves closer. Fluid movement, soft afternoon light.",
];
let example = 0;
function warn(message) {
  $("error").hidden = !message;
  $("error").textContent = message || "";
}
function config() {
  $("model").textContent = kind === "video" ? "LTX-Video 2B" : "TripoSR";
  $("modelBadge").textContent = kind === "video" ? "DISTILLED" : "CPU · INT8";
  $("movie").classList.toggle("active", kind === "video");
  $("mesh").classList.toggle("active", kind === "mesh");
  $("movie").setAttribute("aria-pressed", String(kind === "video"));
  $("mesh").setAttribute("aria-pressed", String(kind === "mesh"));
  $("videoFields").hidden = kind !== "video";
  $("meshFields").hidden = kind === "video";
  $("generate").textContent = kind === "video" ? "Generate " + seconds + "s video" : "Build 3D mesh";
  $("generate").disabled = !!state?.busy || pending || !state;
  const size = kind === "video" ? "11.27 GB" : "about 730 MB";
  $("cost").textContent = state?.installed[kind]
    ? "Model on this PC · Local processing"
    : "First use downloads " + size + " for this mode.";
  $("count").textContent = seconds === 3 ? "1 shot" : seconds / 3 + " shots";
  document
    .querySelectorAll("[data-seconds]")
    .forEach((b) => b.classList.toggle("active", +b.dataset.seconds === seconds));
  $("sequenceHint").textContent =
    $("style").value === "shots"
      ? "Each shot starts from the original image. Expect a cut every 3 seconds."
      : "Each shot starts from the last frame. Details can drift in longer clips.";
}
function show(elem) {
  orbitTick++;
  $("play").pause();
  for (const id of ["blank", "still", "play", "orbit"]) $(id).hidden = elem !== id;
  $("back").hidden = !["play", "orbit"].includes(elem);
  $("back").textContent = "Show source";
}
function hilite() {
  document
    .querySelectorAll("#images button")
    .forEach((b) => b.classList.toggle("active", source?.wai === b.dataset.name));
  document
    .querySelectorAll("#projects button")
    .forEach((b) => b.classList.toggle("active", selected?.id === b.dataset.name));
}
function displaySource() {
  $("heading").textContent = "Source image";
  if (!source) {
    show("blank");
    return;
  }
  show("still");
  $("still").src = source.url;
  $("mini").src = source.url;
  $("add").hidden = true;
  $("mini").hidden = false;
  $("sourceName").textContent = source.name;
  $("sourceStat").textContent = source.wai
    ? "Saki output · Click to replace"
    : "Local image · Click to replace";
  $("details").textContent = kind === "video" ? "24 fps · Silent MP4" : "GLB · Colored mesh";
  hilite();
}
function choose(s) {
  if (state?.busy) return;
  selected = null;
  source = s;
  $("asLoop").hidden = $("download").hidden = $("resume").hidden = true;
  warn("");
  displaySource();
  config();
}
function handleFile(file) {
  if (!file || state?.busy) return;
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > 15 * 1024 * 1024)
    return warn("Select a PNG, JPG or WebP up to 15 MB.");
  const reader = new FileReader();
  reader.onload = () => choose({ name: file.name, url: reader.result });
  reader.onerror = () => warn("Could not read that image.");
  reader.readAsDataURL(file);
}
function changeMode(m) {
  if (state?.busy) return;
  kind = m;
  selected = null;
  config();
  $("asLoop").hidden = $("download").hidden = $("resume").hidden = true;
  warn("");
  displaySource();
  hilite();
}
function fill(o) {
  kind = o.kind;
  if (kind === "video") {
    seconds = o.seconds;
    $("prompt").value = o.text;
    $("seed").value = o.seed;
    $("style").value = o.style;
    $("size").value = o.size;
  } else {
    $("cutout").checked = o.cutout;
    $("resolution").value = o.resolution;
  }
  config();
}
async function project(record) {
  if (!record) return;
  selected = record;
  fill(record.options);
  source = { url: "/item/" + record.id + "/source.png", name: "Project source", id: record.id };
  displaySource();
  $("asLoop").hidden = !(record.done && record.ext === "mp4");
  $("download").hidden = !record.done;
  $("resume").hidden = record.done || !!state?.busy;
  if (!record.done) {
    $("details").textContent = state?.busy
      ? "Working locally"
      : record.shots + " completed shots · Resume uses saved settings";
    return;
  }
  const path = "/item/" + record.id + "/result.";
  $("details").textContent = record.detail;
  $("download").href = path + record.ext;
  $("download").download = "saki-" + record.id + "." + record.ext;
  $("download").textContent = "Save " + record.ext.toUpperCase();
  if (record.ext === "mp4") {
    $("heading").textContent = "Video preview";
    show("play");
    $("play").src = path + "mp4";
  } else {
    $("heading").textContent = "3D preview · Drag to rotate";
    show("orbit");
    const current = orbitTick;
    try {
      const r = await fetch(path + "orbit");
      if (!r.ok) throw Error("Could not load preview. Open the GLB in Blender.");
      const buf = await r.arrayBuffer();
      if (current !== orbitTick) return;
      if (!viewer) viewer = orbitViewer($("orbit"));
      viewer(buf);
    } catch (e) {
      if (current === orbitTick) {
        displaySource();
        warn(e.message);
      }
    }
  }
}
function tile(url, label, id, fn, desc) {
  const b = document.createElement("button"),
    i = new Image();
  b.dataset.name = id;
  b.title = desc;
  i.alt = desc;
  i.loading = "lazy";
  i.src = url;
  b.append(i);
  if (label) {
    const tag = document.createElement("span");
    tag.textContent = label;
    b.append(tag);
  }
  b.onclick = fn;
  return b;
}
function paint(s) {
  const first = state === null,
    finished = !s.busy && (prevBusy || (!first && s.job && state.job !== s.job));
  state = s;
  prevBusy = s.busy;
  $("status").textContent = s.busy ? "Working locally" : "Local studio";
  $("generate").hidden = s.busy;
  $("working").hidden = $("pause").hidden = !s.busy;
  $("pause").disabled = s.label.startsWith("Stopping");
  $("pause").textContent = s.stage === "download" ? "Pause setup" : "Pause render";
  for (const id of [
    "movie",
    "mesh",
    "pick",
    "choose",
    "drop",
    "prompt",
    "size",
    "style",
    "seed",
    "resolution",
    "cutout",
    "example",
    "refresh",
  ])
    $(id).disabled = s.busy;
  document.querySelectorAll("[data-seconds]").forEach((b) => (b.disabled = s.busy));
  if (s.busy) {
    $("task").textContent = s.label;
    $("progress").value = s.percent;
    $("pct").textContent = s.percent + "%";
    $("phase").textContent =
      s.stage === "download"
        ? "Preparing local files"
        : kind === "mesh"
          ? "Reconstructing mesh"
          : "Rendering video";
    $("elapsed").textContent =
      Math.floor(s.elapsed / 60) + "m " + String(s.elapsed % 60).padStart(2, "0") + "s";
  }
  const w = s.wai.join();
  if (w !== lastWai || first) {
    lastWai = w;
    $("recent").hidden = !w;
    $("images").replaceChildren();
    for (const name of s.wai)
      $("images").append(
        tile("/wai/" + name, "", name, () => choose({ name, url: "/wai/" + name, wai: name }), name),
      );
  }
  const h = s.busy + JSON.stringify(s.jobs);
  if (h !== lastProjects) {
    lastProjects = h;
    $("projects").replaceChildren();
    if (!s.jobs.length) {
      const p = document.createElement("p");
      p.textContent = "Your videos and 3D models will appear here.";
      $("projects").append(p);
    }
    for (const j of s.jobs) {
      const label = j.done
        ? j.ext === "mp4"
          ? j.options.seconds + "s · MP4"
          : "3D · GLB"
        : j.id === s.job && s.busy
          ? "Working"
          : "Resume";
      $("projects").append(
        tile(
          "/item/" + j.id + "/source.png",
          label,
          j.id,
          () => {
            if (!state.busy) {
              warn("");
              project(j);
            }
          },
          j.detail || label,
        ),
      );
    }
  }
  const from = new URLSearchParams(location.search).get("source");
  if (first && from && !s.busy && /^(saki|wai)-[0-9]{8}-[0-9]{6}-[a-f0-9]{8}\.png$/.test(from)) {
    choose({ name: from, url: "/wai/" + from, wai: from });
  } else if ((s.busy && selected?.id !== s.job) || finished || (first && s.job))
    project(s.jobs.find((j) => j.id === s.job));
  if (finished || first) warn(s.error);
  if (!s.busy && selected && !selected.done) $("resume").hidden = false;
  config();
  hilite();
}
async function request(path, data) {
  const order = ++version;
  const r = await fetch(
    path,
    data === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Session": session },
          body: JSON.stringify(data),
        },
  );
  const s = await r.json();
  if (!r.ok) throw Error(s.error || "Request failed. Reload this page.");
  if (order === version) paint(s);
}
async function post(path, data = {}) {
  if (pending) return;
  pending = true;
  config();
  warn("");
  try {
    await request(path, data);
  } catch (e) {
    warn(e.message);
  } finally {
    pending = false;
    config();
  }
}
async function poll() {
  if (!pending) {
    try {
      await request("/state");
    } catch (e) {
      $("status").textContent = "Disconnected";
      $("generate").disabled = true;
      warn("Console closed or disconnected. Run OPEN.cmd and use its new tab.");
    }
  }
  setTimeout(poll, state?.busy ? 820 : 2500);
}
async function generate() {
  if (submitting || state?.busy) return;
  if (!source) return warn("Choose a Saki image or browse for a PNG, JPG or WebP.");
  if (kind === "video" && !$("prompt").value.trim()) return warn("Add a motion prompt.");
  if (kind === "video" && !$("seed").reportValidity()) return;
  submitting = true;
  const options =
    kind === "video"
      ? {
          kind,
          seconds,
          size: +$("size").value,
          text: $("prompt").value,
          style: $("style").value,
          seed: $("seed").value === "" ? null : +$("seed").value,
        }
      : { kind, cutout: $("cutout").checked, resolution: +$("resolution").value };
  try {
    const data = { options };
    if (source.wai) data.wai = source.wai;
    else if (source.id) data.previous = source.id;
    else data.image = source.url.split(",")[1];
    await post("/start", data);
    if (state?.busy && innerWidth < 790) $("stage").scrollIntoView({ block: "center" });
  } finally {
    submitting = false;
  }
}
$("drop").onclick = $("choose").onclick = () => $("pick").click();
$("pick").onchange = (e) => {
  handleFile(e.target.files[0]);
  e.target.value = "";
};
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => {
  e.preventDefault();
  handleFile(e.dataTransfer.files[0]);
});
$("movie").onclick = () => changeMode("video");
$("mesh").onclick = () => changeMode("mesh");
$("refresh").onclick = () => post("/refresh");
$("style").onchange = config;
$("example").onclick = () => {
  $("prompt").value = ideas[example++ % ideas.length];
};
document.querySelectorAll("[data-seconds]").forEach(
  (b) =>
    (b.onclick = () => {
      seconds = +b.dataset.seconds;
      config();
    }),
);
$("generate").onclick = generate;
$("pause").onclick = () => post("/pause");
$("resume").onclick = () => post("/resume", { id: selected.id });
$("folder").onclick = () => post("/folder", { id: selected?.id });
$("back").onclick = () => {
  if (!selected) return;
  if ($("still").hidden) {
    displaySource();
    $("back").hidden = false;
    $("back").textContent = "Show result";
  } else project(selected);
};
$("asLoop").onclick = async () => {
  try {
    const call = async (path, d) => {
      const resp = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Session": session },
        body: JSON.stringify(d),
      });
      let j = await resp.json();
      if (!resp.ok) throw Error(j.error);
      return j;
    };
    const profile = await call("/desk", {});
    if (
      selected?.done &&
      selected.ext === "mp4" &&
      confirm("Use this video as the looping portrait for " + profile.p.name + "?")
    ) {
      await call("/loop", { id: profile.active, clip: selected.id });
      location.href = "/#chat";
    }
  } catch (e) {
    warn(e.message);
  }
};
config();
poll();
