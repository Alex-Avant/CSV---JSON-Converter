/* csv2json — lógica de la interfaz web */
"use strict";

const $ = (sel) => document.querySelector(sel);

const state = {
  path: null,
  analysis: null,
  format: "objects",
  browseMode: "file",
  shortcuts: [],
};

/* -------------------------------------------------
 * API
 * ------------------------------------------------- */

async function api(url, options = {}) {
  const res = await fetch(url, options);
  let body = null;

  try {
    body = await res.json();
  } catch {
    body = { ok: false, error: "Respuesta inválida del servidor" };
  }

  return { status: res.status, body };
}

/* -------------------------------------------------
 * Toasts
 * ------------------------------------------------- */

function toast(message, type = "info", ms = 3400) {
  const box = $("#toast-box");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  box.appendChild(el);
  setTimeout(() => el.remove(), ms);
}

/* -------------------------------------------------
 * Paso 1: archivo
 * ------------------------------------------------- */

function currentOptions() {
  const delimSel = $("#opt-delimiter").value;
  const headerSel = $("#opt-header").value;

  return {
    encoding: $("#opt-encoding").value.trim() || null,
    delimiter: delimSel === "" ? null : (delimSel === "\\t" ? "\t" : delimSel),
    header_row: headerSel === "" ? null : parseInt(headerSel, 10),
    cast: $("#opt-cast").value === "1",
  };
}

async function analyze() {
  const path = $("#input-path").value.trim();

  if (!path) {
    toast("Escribe una ruta o selecciona un archivo", "warn");
    return;
  }

  const opts = currentOptions();
  const payload = { path, ...opts };

  const { body } = await api("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!body.ok) {
    toast(body.error || "No se pudo analizar el archivo", "err");
    return;
  }

  state.path = path;
  state.analysis = body;
  renderAnalysis(body);
  toast(`Detectado: ${body.n_rows} filas × ${body.n_cols} columnas`, "ok");
}

function renderAnalysis(a) {
  $("#card-detect").classList.remove("hidden");
  $("#card-format").classList.remove("hidden");
  $("#card-save").classList.remove("hidden");

  $("#detect-summary").textContent =
    `${a.n_rows} filas × ${a.n_cols} columnas`;

  $("#opt-encoding").value = a.encoding;

  const delimSel = $("#opt-delimiter");
  if (delimSel.value === "" || !delimSel.value) {
    for (const opt of delimSel.options) {
      const v = opt.value === "\\t" ? "\t" : opt.value;
      if (v === a.delimiter) { opt.selected = true; break; }
    }
  }

  const headerSel = $("#opt-header");
  headerSel.innerHTML = '<option value="">Automática</option>';
  const maxScan = Math.min(a.header_row === null ? 9 : a.header_row + 3, 24);
  for (let i = 0; i <= maxScan; i++) {
    const opt = document.createElement("option");
    opt.value = String(i);
    opt.textContent = `Fila ${i}`;
    headerSel.appendChild(opt);
  }
  if (a.header_row !== null) headerSel.value = String(a.header_row);

  const colsBox = $("#columns-box");
  colsBox.innerHTML = "";
  for (const col of a.columns) {
    const chip = document.createElement("span");
    chip.className = "col-chip";
    const label = col.name === "" ? "(sin nombre)" : col.name;
    chip.innerHTML = "";
    chip.append(label);
    const t = document.createElement("span");
    t.className = `t t-${col.type}`;
    t.textContent = col.type;
    chip.appendChild(t);
    colsBox.appendChild(chip);
  }

  const table = $("#preview-table");

  if (a.preview.length === 0) {
    table.innerHTML =
      '<tr><td style="padding:14px">Sin filas de datos</td></tr>';
  } else {
    const thead = "<thead><tr>" +
      a.columns.map((c) => `<th>${escapeHtml(c.name || "(sin nombre)")}</th>`).join("") +
      "</tr></thead>";

    const tbody = "<tbody>" + a.preview.map((row) =>
      "<tr>" + row.map((cell) =>
        `<td>${escapeHtml(cell === null ? "—" : cell)}</td>`
      ).join("") + "</tr>"
    ).join("") + "</tbody>";

    table.innerHTML = thead + tbody;
  }

  $("#preview-note").textContent = a.truncated
    ? `Mostrando las primeras ${a.preview.length} de ${a.n_rows} filas`
    : `Mostrando ${a.preview.length} filas`;

  const name = a.name.replace(/\.csv$/i, "") + ".json";
  $("#input-filename").value = name;
  updateSavePreview();
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text);
  return div.innerHTML;
}

/* -------------------------------------------------
 * Paso 3: formato
 * ------------------------------------------------- */

function selectFormat(card) {
  document.querySelectorAll(".format-card").forEach((c) =>
    c.classList.remove("selected"));
  card.classList.add("selected");
  state.format = card.dataset.format;
}

/* -------------------------------------------------
 * Paso 4: guardar
 * ------------------------------------------------- */

function updateSavePreview() {
  const dir = $("#input-outdir").value.trim().replace(/\/+$/, "");
  const name = $("#input-filename").value.trim();
  const file = name ? (name.endsWith(".json") ? name : name + ".json") : "…";
  $("#save-preview").textContent = dir ? `${dir}/${file}` : file;
}

function renderShortcutChips(container, onPick) {
  container.innerHTML = "";
  for (const sc of state.shortcuts) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = sc.label;
    chip.addEventListener("click", () => onPick(sc.path));
    container.appendChild(chip);
  }
}

async function convert(overwrite = false) {
  const outDir = $("#input-outdir").value.trim();
  const filename = $("#input-filename").value.trim();

  if (!outDir) {
    toast("Elige la carpeta de destino", "warn");
    return;
  }
  if (!filename) {
    toast("Escribe un nombre para el JSON", "warn");
    return;
  }

  const opts = currentOptions();
  const indentSel = $("#opt-indent").value;

  const payload = {
    path: state.path || $("#input-path").value.trim(),
    format: state.format,
    indent: indentSel === "0" ? 0 : (indentSel === "tab" ? "tab" : parseInt(indentSel, 10)),
    overwrite,
    output_dir: outDir,
    filename: filename.endsWith(".json") ? filename : filename + ".json",
    encoding: opts.encoding,
    delimiter: opts.delimiter,
    header_row: opts.header_row,
    cast: opts.cast,
  };

  const { status, body } = await api("/api/convert", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (status === 409 && body.error === "exists") {
    if (confirm(`${body.message}\n\n¿Sobrescribir?`)) {
      $("#opt-overwrite").checked = true;
      await convert(true);
    }
    return;
  }

  if (!body.ok) {
    toast(body.error || "Error al convertir", "err");
    return;
  }

  const kb = (body.size / 1024).toFixed(1);
  $("#result-title").textContent = `JSON generado · ${body.count} registros`;
  $("#result-meta").textContent = `${body.output} · ${kb} KB · ${body.format}`;
  $("#result-preview").textContent = body.preview || "{}";
  $("#card-result").classList.remove("hidden");
  $("#card-result").scrollIntoView({ behavior: "smooth", block: "start" });

  toast("Guardado correctamente", "ok");
}

/* -------------------------------------------------
 * Explorador de carpetas
 * ------------------------------------------------- */

function openBrowse(mode) {
  state.browseMode = mode;
  $("#browse-title").textContent =
    mode === "dir" ? "Elegir carpeta de destino" : "Seleccionar archivo CSV";
  $("#btn-browse-use").classList.toggle("hidden", mode !== "dir");
  $("#btn-browse-mkdir").classList.toggle("hidden", mode !== "dir");
  renderShortcutChips($("#browse-shortcuts"), browseNavigate);
  $("#modal-browse").classList.remove("hidden");

  const start = mode === "dir"
    ? ($("#input-outdir").value.trim() || $("#input-path").value.trim())
    : $("#input-path").value.trim();

  browseNavigate(start || "");
}

function browseNavigate(path) {
  const url = "/api/browse?mode=" + state.browseMode +
    "&path=" + encodeURIComponent(path);

  api(url).then(({ body }) => {
    if (!body.ok) {
      toast(body.error || "No se pudo abrir la carpeta", "err");
      return;
    }
    renderBrowse(body);
  });
}

function renderBrowse(data) {
  $("#browse-path").textContent = data.path;
  $("#browse-path").dataset.path = data.path;
  $("#browse-path").dataset.parent = data.parent || "";
  $("#btn-browse-up").disabled = !data.parent;

  const warn = $("#browse-warn");
  const notWritable = state.browseMode === "dir" && data.writable === false;
  warn.classList.toggle("hidden", !notWritable);
  $("#btn-browse-mkdir").disabled = notWritable;

  const list = $("#browse-list");
  list.innerHTML = "";

  if (data.entries.length === 0) {
    list.innerHTML = state.browseMode === "dir"
      ? '<div class="empty-list">Sin subcarpetas. Pulsa «Usar esta carpeta» para elegir la actual.</div>'
      : '<div class="empty-list">Carpeta vacía</div>';
    return;
  }

  const icons = { dir: "📁", csv: "📄", json: "🧾", file: "📄" };

  for (const entry of data.entries) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "browse-item";

    const selectable =
      state.browseMode === "dir" ? entry.kind === "dir" : entry.kind === "csv";

    if (!selectable) btn.classList.add("disabled");

    const ico = document.createElement("span");
    ico.className = "ico";
    ico.textContent = icons[entry.kind] || "📄";
    btn.appendChild(ico);

    const name = document.createElement("span");
    name.textContent = entry.name;
    btn.appendChild(name);

    if (entry.kind !== "dir") {
      const sz = document.createElement("span");
      sz.className = "sz";
      sz.textContent = formatSize(entry.size);
      btn.appendChild(sz);
    }

    if (state.browseMode === "dir" && entry.kind === "dir") {
      const pick = document.createElement("span");
      pick.className = "pick-dir";
      pick.textContent = "Elegir";
      pick.addEventListener("click", (e) => {
        e.stopPropagation();
        chooseOutDir(entry.path);
      });
      btn.appendChild(pick);
    }

    if (selectable) {
      btn.addEventListener("click", () => {
        if (entry.kind === "dir") {
          browseNavigate(entry.path);
        } else {
          $("#input-path").value = entry.path;
          $("#modal-browse").classList.add("hidden");
          analyze();
        }
      });
    } else if (entry.kind === "dir") {
      /* en modo file los directorios sí navegan */
      btn.classList.remove("disabled");
      btn.addEventListener("click", () => browseNavigate(entry.path));
    }

    list.appendChild(btn);
  }
}

function chooseOutDir(path) {
  $("#input-outdir").value = path;
  updateSavePreview();
  $("#modal-browse").classList.add("hidden");
  toast(`Destino: ${path}`, "ok");
}

async function createFolder() {
  const parent = $("#browse-path").dataset.path || "";
  const name = prompt(`Nombre de la nueva carpeta (se crea en ${parent}):`);
  if (name === null) return;

  const trimmed = name.trim();
  if (!trimmed) return;

  const { body } = await api("/api/mkdir", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path: parent, name: trimmed }),
  });

  if (!body.ok) {
    toast(body.error || "No se pudo crear la carpeta", "err");
    return;
  }

  renderBrowse(body);
}

function formatSize(bytes) {
  if (bytes === null || bytes === undefined) return "";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

/* -------------------------------------------------
 * Historial
 * ------------------------------------------------- */

async function openHistory() {
  $("#modal-history").classList.remove("hidden");
  const { body } = await api("/api/history");
  const list = $("#history-list");
  list.innerHTML = "";

  if (!body.history || body.history.length === 0) {
    list.innerHTML = '<div class="empty-list">Sin conversiones aún</div>';
    return;
  }

  for (const item of body.history) {
    const div = document.createElement("div");
    div.className = "history-item";

    const file = document.createElement("div");
    file.className = "h-file";
    file.textContent = "→ " + item.output;
    div.appendChild(file);

    const meta = document.createElement("div");
    meta.className = "h-meta";
    meta.textContent =
      `${item.ts} · ${item.format} · ${item.count} registros · ${formatSize(item.size)}`;
    div.appendChild(meta);

    list.appendChild(div);
  }
}

/* -------------------------------------------------
 * Init
 * ------------------------------------------------- */

async function init() {
  const { body } = await api("/api/defaults");
  if (body.ok) {
    $("#input-outdir").value = body.defaultOutputDir;
    state.shortcuts = body.shortcuts || [];
    renderShortcutChips($("#shortcut-row"), (path) => {
      $("#input-outdir").value = path;
      updateSavePreview();
    });
  }
  if (!$("#input-filename").value) updateSavePreview();

  /* dropzone */
  const dz = $("#dropzone");

  dz.addEventListener("click", () => $("#file-input").click());

  $("#file-input").addEventListener("change", async (ev) => {
    const file = ev.target.files[0];
    if (file) await uploadFile(file);
    ev.target.value = "";
  });

  ["dragover", "dragenter"].forEach((ev) =>
    dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((ev) =>
    dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));

  dz.addEventListener("drop", async (e) => {
    const file = e.dataTransfer.files[0];
    if (file) await uploadFile(file);
  });

  async function uploadFile(file) {
    const fd = new FormData();
    fd.append("file", file);

    toast("Subiendo archivo…");
    const { body } = await api("/api/upload", { method: "POST", body: fd });

    if (!body.ok) {
      toast(body.error || "No se pudo subir el archivo", "err");
      return;
    }

    $("#input-path").value = body.path;
    await analyze();
  }

  /* botones */
  $("#btn-analyze").addEventListener("click", analyze);
  $("#btn-reanalyze").addEventListener("click", analyze);
  $("#btn-convert").addEventListener("click", () => convert(false));

  $("#btn-browse-file").addEventListener("click", () => openBrowse("file"));
  $("#btn-browse-dir").addEventListener("click", () => openBrowse("dir"));
  $("#btn-browse-close").addEventListener("click", () =>
    $("#modal-browse").classList.add("hidden"));
  $("#btn-browse-up").addEventListener("click", () => {
    const parent = $("#browse-path").dataset.parent;
    if (parent) browseNavigate(parent);
  });
  $("#btn-browse-mkdir").addEventListener("click", createFolder);
  $("#btn-browse-use").addEventListener("click", () => {
    const path = $("#browse-path").dataset.path;
    if (path) chooseOutDir(path);
  });

  $("#input-outdir").addEventListener("input", updateSavePreview);
  $("#input-filename").addEventListener("input", updateSavePreview);

  $("#btn-history").addEventListener("click", openHistory);
  $("#btn-history-close").addEventListener("click", () =>
    $("#modal-history").classList.add("hidden"));
  $("#btn-history-clear").addEventListener("click", async () => {
    await api("/api/history/clear", { method: "POST" });
    $("#modal-history").classList.add("hidden");
    toast("Historial borrado", "ok");
  });

  $("#btn-copy").addEventListener("click", async () => {
    const text = $("#result-preview").textContent;
    try {
      await navigator.clipboard.writeText(text);
      toast("JSON copiado al portapapeles", "ok");
    } catch {
      toast("No se pudo copiar", "err");
    }
  });

  document.querySelectorAll(".format-card").forEach((card) =>
    card.addEventListener("click", () => selectFormat(card)));
  selectFormat(document.querySelector('[data-format="objects"]'));

  document.querySelectorAll(".modal").forEach((modal) =>
    modal.addEventListener("click", (e) => {
      if (e.target === modal) modal.classList.add("hidden");
    }));

  $("#input-path").addEventListener("keydown", (e) => {
    if (e.key === "Enter") analyze();
  });
}

document.addEventListener("DOMContentLoaded", init);
