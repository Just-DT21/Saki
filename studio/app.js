"use strict";
const $ = (id) => document.getElementById(id),
  all = (q) => Array.from(document.querySelectorAll(q)),
  key = document.querySelector("meta[name=session]").content;
let data,
  busy = false,
  fileRef = "",
  removeRef = false,
  source = "",
  pending = "",
  shown = "",
  ticket = 0,
  groups = new Map(),
  timeout = 0;
const inputs = all("[data-field]"),
  field = (k) => document.querySelector('[data-field="' + k + '"]');
function el(tag, txt, cls) {
  const n = document.createElement(tag);
  if (txt !== undefined) n.textContent = txt;
  if (cls) n.className = cls;
  return n;
}
function warn(s) {
  clearTimeout(timeout);
  if ($("editor").open) {
    $("formError").textContent = s;
    return;
  }
  $("alert").hidden = !s;
  $("alert").textContent = s;
  if (s) timeout = setTimeout(() => warn(""), 9700);
}
async function post(path, d = {}) {
  const r = await fetch("/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Session": key },
    body: JSON.stringify({ id: data?.active, ...d }),
  });
  const j = await r.json();
  if (!r.ok) throw Error(j.error || "Reload the local tab.");
  return j;
}
window.addEventListener("unhandledrejection", (e) => {
  e.preventDefault();
  warn(e.reason?.message || "Check your local console.");
});
function page() {
  const gallery = location.hash === "#images";
  $("chat").hidden = gallery;
  $("images").hidden = !gallery;
  $("chatTab").classList.toggle("active", !gallery);
  $("imageTab").classList.toggle("active", gallery);
}
onhashchange = page;
page();
function openViewer(f) {
  $("large").src = $("fullDownload").href = "/wai/" + f;
  $("fullDownload").download = f;
  $("fullMotion").href = "/media?source=" + f;
  $("viewer").showModal();
}
function bubble(m, live = false) {
  let box = el("div", undefined, "msg" + (m.role === "user" ? " me" : ""));
  let name = el("div", m.role === "user" ? "You" : data.p.name, "by");
  if (m.when)
    name.append(
      el(
        "time",
        new Date(m.when * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      ),
    );
  box.append(name);
  if (m.image) {
    let img = el("img");
    img.src = "/wai/" + m.image;
    img.alt = "Character illustration";
    img.onclick = () => openViewer(m.image);
    img.onload = () => {
      if (box === box.parentNode?.lastChild) scrollEnd();
    };
    box.append(img);
  } else {
    let b = el("div", m.text, "bubble");
    if (live) b.id = "live";
    box.append(b);
  }
  $("messages").append(box);
  return box;
}
function scrollEnd() {
  $("messages").scrollTop = $("messages").scrollHeight;
}
function chat() {
  $("messages").replaceChildren(el("div", "Conversation", "divider"));
  if (data.p.greeting) bubble({ role: "assistant", text: data.p.greeting });
  data.history.forEach((m, i) => {
    const b = bubble(m);
    if (i === data.history.length - 1 && !busy && m.role === "assistant") {
      if (!m.image) {
        let retry = el("button", "↻  New reply");
        retry.onclick = () => start("message", { retry: true });
        b.append(retry);
      } else {
        let a = el("button", "Animate / 3D");
        a.onclick = () => (location.href = "/media?source=" + m.image);
        b.append(a);
      }
    }
  });
  if (pending) bubble({ role: "user", text: pending });
  if (busy && data.task.kind === "message")
    bubble({ role: "assistant", text: data.task.partial || "…" }, true);
  $("ideas").hidden = data.history.length > 0 || busy;
  scrollEnd();
}
function render(d) {
  data = d;
  busy = d.status.busy;
  const p = d.p;
  $("name").textContent = $("title").textContent = p.name;
  $("age").textContent = p.age;
  $("desc").textContent = p.persona;
  $("text").placeholder = "Message " + p.name + "…";
  $("mode").textContent = p.adult ? "Adult roleplay · 18+" : "Companion chat";
  $("modelLabel").textContent = d.models[p.model].title;
  $("characters").replaceChildren(
    ...Object.entries(d.chars).map(([id, n]) => new Option(n, id, false, id === d.active)),
  );
  $("refView").hidden = !p.reference || !!p.loop;
  $("portrait").hidden = p.reference || !!p.loop;
  $("liveClip").hidden = !p.loop;
  if (p.loop) {
    $("liveClip").src = "/item/" + p.loop + "/result.mp4";
    $("liveClip").muted = true;
    $("liveClip")
      .play()
      .catch(() => {});
  } else {
    $("liveClip").pause();
    $("liveClip").removeAttribute("src");
  }
  if (p.reference) $("refView").src = "/portrait?v=" + d.active + "-" + d.task.revision;
  else drawAvatar($("portrait"), p);
  const m = data.models[p.model];
  $("starter").textContent =
    p.name === "Mira" ? "What are you sketching?" : "Tell me something unexpected";
  $("starter").title = m.ready
    ? "Local chat"
    : "First message downloads " + (m.size / 1e9).toFixed(2) + " GB";
  $("weightInfo").textContent = d.imageReady
    ? "Image model on disk · NVIDIA GPU"
    : "First use needs NVIDIA and up to 10 GB of downloads.";
  $("gallery").replaceChildren();
  for (const f of d.files) {
    let b = el("img");
    b.src = "/wai/" + f.name;
    b.alt = "Image " + f.options.seed;
    b.tabIndex = 0;
    b.onclick = () => pick(f);
    b.onkeydown = (e) => {
      if (e.key === "Enter") pick(f);
    };
    $("gallery").append(b);
  }
  const best = d.files.find((x) => x.name === (d.task.last || shown)) || d.files[0];
  if (best) pick(best);
  chat();
  progress(d);
}
function progress(d) {
  busy = d.status.busy;
  $("job").hidden = !busy;
  $("jobLabel").textContent = d.status.label;
  $("bar").value = d.status.percent;
  const live = $("live");
  if (live) {
    live.textContent = d.task.partial || d.status.label + "…";
    scrollEnd();
  }
  $("portrait").classList.toggle("talking", busy && !!d.task.partial);
  for (const id of [
    "models",
    "edit",
    "new",
    "characters",
    "voice",
    "memory",
    "more",
    "send",
    "camera",
    "generate",
    "saveProfile",
    "analyse",
    "clear",
    "delete",
    "adopt",
  ])
    $(id).disabled = busy;
  if ($("editor").open && d.task.kind === "style") {
    $("styleState").textContent = busy
      ? d.status.label + " · " + d.status.percent + "%"
      : d.task.suggestion
        ? "Review the notes below, then save."
        : "";
  }
}
async function monitor() {
  const t = ++ticket;
  while (t === ticket && busy) {
    await new Promise((r) => setTimeout(r, 440));
    if (t !== ticket) return;
    try {
      let d = await post("progress");
      progress(d);
      if (!busy) {
        if (d.status.error && pending) $("text").value = pending;
        pending = "";
        render(await post("desk"));
        if (d.task.kind === "style" && d.task.suggestion && $("editor").open)
          field("style").value = d.task.suggestion;
        if (d.status.error) warn(d.status.error);
        else if (d.status.label === "Stopped") warn("Stopped. You can try again.");
      }
    } catch (e) {
      warn("Connection lost. Reopen the address in your Saki console.");
      return;
    }
  }
}
async function start(kind, d) {
  if (busy) return;
  warn("");
  busy = true;
  try {
    let j = await post(kind, d);
    data.task = j.task;
    if (kind === "message" && !d.retry) {
      pending = d.text;
      $("text").value = "";
      $("text").style.height = "auto";
    }
    progress(j);
    chat();
    if (busy) monitor();
    else {
      pending = "";
      render(await post("desk"));
      if (j.status.error) warn(j.status.error);
    }
  } catch (e) {
    busy = false;
    warn(e.message);
    progress(data);
  }
}
async function change(path, d = {}) {
  if (busy) return false;
  try {
    render(await post(path, d));
    return true;
  } catch (e) {
    warn(e.message);
    return false;
  }
}
function consentModel() {
  const m = data.models[data.p.model];
  return (
    m.ready ||
    confirm(
      "First use downloads " +
        m.title +
        " (" +
        (m.size / 1e9).toFixed(2) +
        " GB) and the local runtime. No chat data is sent. Continue?",
    )
  );
}
function send() {
  if (busy) return;
  const t = $("text").value.trim();
  if (!t) return;
  const pic =
    /^\/(pic|image|selfie)\b|\b(pic|pictures?|photos?|selfies?|images?|portraits?|tasveer)\b/i.test(t);
  if (!pic && !consentModel()) return;
  if (
    pic &&
    !data.imageReady &&
    !confirm("A first picture can download up to 10 GB for the NVIDIA image tools. Continue?")
  )
    return;
  start("message", { text: t });
}
$("write").onsubmit = (e) => {
  e.preventDefault();
  send();
};
$("text").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send();
  }
};
$("text").oninput = () => {
  $("text").style.height = "auto";
  $("text").style.height = $("text").scrollHeight + "px";
};
$("starter").onclick = () => {
  $("text").value = $("starter").textContent;
  send();
};
$("shot").onclick = () => {
  $("text").value = "Send me a selfie";
  send();
};
$("camera").onclick = () => {
  $("text").value = "/pic " + $("text").value.replace(/^\/pic\s*/, "");
  $("text").focus();
};
$("stop").onclick = () => post("pause");
$("characters").onchange = () => change("switch", { to: $("characters").value });
$("new").onclick = async () => {
  if (await change("new")) editor("profile");
};
$("alert").onclick = () => warn("");
function tab(v) {
  for (const b of all("[data-tab]")) {
    const active = v === b.dataset.tab;
    b.classList.toggle("active", active);
    $(b.dataset.tab).hidden = !active;
  }
  document.querySelector("#editor .inner").scrollTop = 0;
}
for (const b of all("[data-tab]")) b.onclick = () => tab(b.dataset.tab);
for (const b of all("[data-close]")) b.onclick = () => b.closest("dialog").close();
function values() {
  const p = {};
  for (const e of inputs)
    p[e.dataset.field] =
      e.type === "checkbox" ? e.checked : ["number", "range"].includes(e.type) ? +e.value : e.value;
  return p;
}
function preview() {
  const p = values();
  drawAvatar($("miniAvatar"), p);
  let image = !!fileRef || (data.p.reference && !removeRef);
  $("draftRef").hidden = !image;
  $("miniAvatar").hidden = image;
  if (image) $("draftRef").src = fileRef ? "data:image/jpeg;base64," + fileRef : $("refView").src;
  $("remove").hidden = !image;
  $("permitWrap").hidden = !fileRef;
  $("strengthOut").textContent = Math.round(p.strength * 100) + "%";
}
function editor(v) {
  $("formError").textContent = "";
  fileRef = "";
  removeRef = false;
  $("clearLoopWrap").hidden = !data.p.loop;
  $("clearLoop").checked = false;
  $("permit").checked = false;
  $("ref").value = "";
  for (const e of inputs) {
    const x = data.p[e.dataset.field];
    if (e.type === "checkbox") e.checked = x;
    else e.value = x;
  }
  preview();
  tab(v);
  $("editor").showModal();
}
for (const id of ["hair", "eyes", "skin", "cut", "cloth", "strength"]) field(id).oninput = preview;
$("edit").onclick = () => editor("profile");
$("voice").onclick = () => editor("import");
$("memory").onclick = () => editor("notes");
$("more").onclick = () => editor("tone");
$("profileForm").oninvalid = (e) => tab(e.target.closest("section").id);
$("profileForm").addEventListener("invalid", (e) => tab(e.target.closest("section").id), true);
$("profileForm").onsubmit = async (e) => {
  e.preventDefault();
  if (fileRef && !$("permit").checked) {
    tab("profile");
    warn("Confirm permission for the reference.");
    return;
  }
  if (
    await change("save", {
      p: values(),
      ref: fileRef,
      permitted: $("permit").checked,
      clearLoop: $("clearLoop").checked,
      remove: removeRef,
    })
  )
    $("editor").close();
};
$("clear").onclick = async () => {
  if (
    confirm("Permanently clear this chat? Pinned notes and images will remain.") &&
    (await change("clear"))
  )
    $("editor").close();
};
$("delete").onclick = async () => {
  if (
    confirm("Delete this character, chat and portrait? Exported renders will remain.") &&
    (await change("delete"))
  )
    $("editor").close();
};
async function fileData(f) {
  if (!f || f.size > 15 * 1024 * 1024 || !["image/png", "image/jpeg", "image/webp"].includes(f.type))
    throw Error("Use a PNG, JPG or WebP up to 15 MB.");
  const img = await createImageBitmap(f);
  if (img.width * img.height > 16000000 || Math.min(img.width, img.height) < 64) {
    img.close();
    throw Error("Use an image from 64 px to 16 megapixels.");
  }
  const s = Math.min(1, 1152 / Math.max(img.width, img.height)),
    c = el("canvas");
  c.width = Math.round(img.width * s);
  c.height = Math.round(img.height * s);
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#49384d";
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(img, 0, 0, c.width, c.height);
  img.close();
  return c.toDataURL("image/jpeg", 0.95).split(",")[1];
}
$("ref").onchange = async (e) => {
  if (e.target.files.length) {
    fileRef = await fileData(e.target.files[0]);
    removeRef = false;
    preview();
  }
};
$("remove").onclick = () => {
  fileRef = "";
  removeRef = true;
  $("ref").value = "";
  preview();
};
function extract(text, json) {
  let out = new Map();
  function add(k, v) {
    k = String(k || "Plain text").slice(0, 80);
    if (
      typeof v !== "string" ||
      !v.trim() ||
      /omitted>|deleted this message|^<media|^https?:\/\//i.test(v)
    )
      return;
    if (!out.has(k)) {
      if (out.size >= 500) return;
      out.set(k, []);
    }
    out.get(k).push(v.trim());
  }
  if (json) {
    const t = JSON.parse(text);
    const list = Array.isArray(t) ? t : t.messages;
    if (!Array.isArray(list)) throw Error("Use a JSON array or an export with a messages array.");
    for (const m of list) {
      if (!m || typeof m !== "object") continue;
      let content = m.text ?? m.content ?? m.message;
      if (Array.isArray(content))
        content = content.map((s) => (typeof s === "string" ? s : s?.text || "")).join("");
      add(m.from || m.sender_name || m.sender || m.author?.name || m.author || m.role, content);
    }
  } else {
    let prev = "",
      timestamped = false;
    for (const raw of text.split(/\r?\n/)) {
      const s = raw.replace(/[\u200e\u200f\u202a-\u202e]/g, "").trim();
      const stamp =
        /^\[?\d{1,4}[.\/-]\d{1,2}[.\/-]\d{1,4},?\s+\d{1,2}:\d\d(?::\d\d)?(?:\s*[ap]\.?m\.?)?\]?\s*(?:-\s*)?/i;
      const timed = stamp.test(s);
      timestamped ||= timed;
      const m = s.replace(stamp, "").match(/^([^:\n]{1,64}):\s+(.+)$/);
      if (m) {
        prev = m[1];
        add(prev, m[2]);
      } else if (!timed) add(timestamped && prev ? prev : "Plain text", s);
    }
  }
  return out;
}
function stats() {
  const lines = $("sample").value.split(/\n/).filter(Boolean);
  $("stats").textContent = lines.length
    ? lines.length +
      " lines · " +
      Math.round(lines.join("").length / lines.length) +
      " characters per line · " +
      (lines.join("").match(/\p{Extended_Pictographic}/gu) || []).length +
      " emoji"
    : "";
}
$("log").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  if (file.size > 16 * 1024 ** 2) throw Error("Export a section under 16 MB.");
  groups = extract(await file.text(), /\.json$/i.test(file.name));
  if (!groups.size) throw Error("No readable messages found.");
  $("speaker").replaceChildren(
    ...Array.from(groups, ([name, list]) => new Option(name + " (" + list.length + ")", name)),
  );
  $("speaker").onchange();
};
$("speaker").onchange = () => {
  const lines = groups.get($("speaker").value) || [];
  const sample =
    lines.length > 100
      ? Array.from({ length: 100 }, (_, i) => lines[Math.floor((i * lines.length) / 100)])
      : lines;
  $("sample").value = sample
    .join("\n")
    .replace(/https?:\/\/\S+|\S+@\S+|\+?\d[\d ()-]{4,}\d/g, "…")
    .slice(-3600);
  stats();
};
$("sample").oninput = stats;
$("analyse").onclick = () => {
  if (!$("allowStyle").checked) return warn("Confirm permission for the sample.");
  if ($("sample").value.trim().length < 15) return warn("Add at least a few short messages.");
  if (consentModel()) start("style", { text: $("sample").value });
};
$("editor").onclose = () => {
  groups.clear();
  $("log").value = $("sample").value = $("ref").value = $("styleState").textContent = "";
  $("speaker").replaceChildren();
  $("allowStyle").checked = false;
  fileRef = "";
  $("draftRef").removeAttribute("src");
  stats();
};
$("models").onclick = () => {
  $("choices").replaceChildren();
  data.models.forEach((m, i) => {
    const label = el("label"),
      radio = el("input"),
      name = el("span", m.title),
      a = el("a", "Model card ↗");
    radio.type = "radio";
    radio.name = "model";
    radio.value = i;
    radio.checked = i === data.p.model;
    name.append(
      el("small", m.notes + " · " + (m.ready ? "Downloaded" : (m.size / 1e9).toFixed(2) + " GB")),
    );
    a.href = "https://huggingface.co/" + m.repo;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    label.append(radio, name, a);
    $("choices").append(label);
  });
  $("modelBox").showModal();
};
async function selectModel(install) {
  const i = +document.querySelector("input[name=model]:checked").value;
  if (await change("save", { p: { model: i } })) {
    $("modelBox").close();
    if (install) start("install", {});
  }
}
$("useModel").onclick = () => selectModel(false);
$("install").onclick = () => selectModel(true);
function pick(item) {
  const o = item.options;
  shown = item.name;
  $("actions").hidden = $("output").hidden = false;
  $("empty").hidden = true;
  $("output").src = $("download").href = "/wai/" + shown;
  $("download").download = shown;
  $("animate").href = "/media?source=" + shown;
  $("details").textContent =
    o.width + " × " + o.height + " · Seed " + o.seed + " · " + item.seconds + "s";
  $("reuse").onclick = () => {
    $("scene").value = o.prompt;
    $("negative").value = o.negative;
    $("seed").value = o.seed;
    $("size").value = o.width + "x" + o.height;
    $("steps").value = o.steps;
    $("cfg").value = o.cfg;
    $("removeInput").click();
    if (o.reference_used) warn("Re-select your reference image to reproduce this result.");
  };
}
$("adopt").onclick = async () => {
  if (await change("picture-ref", { name: shown })) location.hash = "#chat";
};
$("output").onclick = () => openViewer(shown);
$("example").onclick = () => {
  $("scene").value =
    "A little red robot in a rainy alley, neon lanterns, illustrated city at night, deep purple reflections";
};
$("useLook").onclick = () => {
  $("scene").value = "anime illustration, adult woman, " + data.p.look + ", " + $("scene").value;
  $("seed").value = data.p.seed;
};
$("inputRef").onchange = async (e) => {
  if (!e.target.files.length) return;
  source = await fileData(e.target.files[0]);
  $("refTools").hidden = false;
  $("refThumb").src = "data:image/jpeg;base64," + source;
};
$("removeInput").onclick = () => {
  source = "";
  $("inputRef").value = "";
  $("refTools").hidden = true;
};
$("imgStrength").oninput = () => {
  $("amount").textContent = (+$("imgStrength").value).toFixed(2);
};
$("imgStrength").oninput();
$("paint").onsubmit = (e) => {
  e.preventDefault();
  const [width, height] = $("size").value.split("x").map(Number);
  const options = {
    prompt: $("scene").value,
    negative: $("negative").value,
    width,
    height,
    steps: +$("steps").value,
    cfg: +$("cfg").value,
    seed: $("seed").value === "" ? null : +$("seed").value,
  };
  if (source) {
    options.reference = source;
    options.strength = +$("imgStrength").value;
  }
  start("paint", { options });
};
(async () => {
  render(await post("desk"));
  if (busy) monitor();
})();
