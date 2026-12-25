mermaid.initialize({
  startOnLoad: false,
  theme: "base",
  themeVariables: {
    primaryColor: "#eff6ff",
    primaryTextColor: "#0f172a",
    primaryBorderColor: "#0f62fe",
    lineColor: "#0f62fe",
    secondaryColor: "#dbeafe",
    tertiaryColor: "#f8fbff",
    fontFamily: "Inter, sans-serif",
  },
  securityLevel: "loose",
});

let selectedDocumentId = null;
let selectedDocumentName = "All Documents";
let lastMermaidCode = "";
let lastArtifacts = { flashcards: null, quiz: null, mindmap: null };
let quizState = { total: 0, answered: 0, correct: 0 };
let authMode = "login";
let artifactsChartInstance = null;
let currentReaderDocId = null;
let currentReaderPage = 1;

function showToast(msg, type = "info") {
  const wrap = document.getElementById("toastContainer");
  if (!wrap) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    document.getElementById("questionInput")?.focus();
  }
  if (e.key === "Escape") {
    closeModal("readerModal");
    closeModal("authModal");
  }
});

document.addEventListener("DOMContentLoaded", () => {
  initDropzone();
  fetchHealth();
  loadSettings();
});

async function fetchHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const el = document.getElementById("engineBadge");
    if (el && data.embedding_backend) {
      el.textContent = "pgvector (dim=384)";
      el.title = data.embedding_backend;
    }
  } catch {
    // ignore
  }
}

function initDropzone() {
  const dz = document.getElementById("dropzone");
  const input = document.getElementById("fileInput");

  dz.addEventListener("click", () => input.click());
  dz.addEventListener("dragover", (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    if (e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]);
  });
  input.addEventListener("change", () => {
    if (input.files.length) uploadFile(input.files[0]);
    input.value = "";
  });
}

async function uploadFile(file) {
  const status = document.getElementById("uploadStatus");
  status.style.color = "#0f62fe";
  status.textContent = `Indexing ${file.name}...`;

  const form = new FormData();
  form.append("file", file);

  try {
    const res = await fetch("/api/upload", { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Upload failed");

    status.style.color = "#15803d";
    status.textContent = `Indexed ${data.document.filename} (${data.document.chunk_count} chunks)`;
    await refreshDocuments();
  } catch (err) {
    status.style.color = "#dc2626";
    status.textContent = err.message;
  }
}

async function refreshDocuments(folderId = null) {
  const url = folderId ? `/api/documents?folder_id=${folderId}` : "/api/documents";
  const res = await fetch(url);
  const data = await res.json();
  const docs = data.documents || [];
  const totalPages = docs.reduce((acc, d) => acc + (Number(d.page_count) || 0), 0);

  document.getElementById("docCountBadge").textContent = docs.length;
  const sideCount = document.getElementById("sidebarDocCount");
  if (sideCount) sideCount.textContent = docs.length;
  const statDocs = document.getElementById("statDocCount");
  if (statDocs) statDocs.textContent = docs.length;
  const statPages = document.getElementById("statPageCount");
  if (statPages) statPages.textContent = totalPages;
  const bar = document.getElementById("kbProgressBar");
  if (bar) bar.style.width = docs.length > 0 ? "100%" : "12%";

  const list = document.getElementById("docList");
  list.innerHTML = docs
    .map(
      (doc) => `
      <div class="doc-row" data-id="${doc.id}">
        <button class="doc-item ${selectedDocumentId === doc.id ? "active" : ""}" data-doc-id="${doc.id}" onclick="selectDocument(${doc.id}, this)">
          <div class="doc-title" title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</div>
          <div class="doc-meta">${escapeHtml(doc.file_type.toUpperCase())} &bull; ${doc.page_count} pages &bull; ${doc.chunk_count} chunks</div>
        </button>
        <button class="icon-btn" title="Open Reader" onclick="openReader(${doc.id}, 1)">&#128196;</button>
        <button class="icon-btn danger" title="Delete document" onclick="deleteDocument(${doc.id})">&times;</button>
      </div>`
    )
    .join("");
}

function selectDocument(docId, btnEl) {
  selectedDocumentId = docId;
  document.querySelectorAll(".doc-item, .nav-pill").forEach((el) => el.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");

  selectedDocumentName = docId ? btnEl.querySelector(".doc-title").textContent : "All Documents";
  document.getElementById("activeScope").innerHTML = `
    <span>Scope: ${escapeHtml(selectedDocumentName)}</span>
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="6 9 12 15 18 9"/></svg>
  `;
}

async function deleteDocument(docId) {
  if (!confirm("Delete this document and its vector embeddings?")) return;
  const res = await fetch(`/api/documents/${docId}`, { method: "DELETE" });
  if (res.ok) {
    if (selectedDocumentId === docId) {
      selectedDocumentId = null;
      document.getElementById("activeScope").innerHTML = `<span>Scope: All Documents</span>`;
    }
    await refreshDocuments();
  }
}

async function promptCreateFolder() {
  const name = prompt("New collection / folder name:");
  if (!name || !name.trim()) return;
  const res = await fetch("/api/folders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: name.trim() }),
  });
  if (res.ok) {
    const data = await res.json();
    const wrap = document.getElementById("folderList");
    const btn = document.createElement("button");
    btn.className = "folder-chip";
    btn.textContent = data.folder.name;
    btn.onclick = () => filterByFolder(data.folder.id, data.folder.name);
    wrap.prepend(btn);
  }
}

function filterByFolder(folderId, name) {
  refreshDocuments(folderId);
  document.getElementById("activeScope").innerHTML = `<span>Collection: ${escapeHtml(name)}</span>`;
}

function switchTab(tabName, btnEl) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");
  document.getElementById(`tab-${tabName}`).classList.add("active");
  if (tabName === "analytics") loadAnalytics();
  if (tabName === "settings") loadSettings();
  if (tabName === "history") loadHistory();
}

function switchTabByName(tabName) {
  const btn = document.querySelector(`.tab[data-tab="${tabName}"]`);
  switchTab(tabName, btn);
}

// --- Ask & Cite ---
async function handleAsk(e) {
  e.preventDefault();
  const input = document.getElementById("questionInput");
  const question = input.value.trim();
  if (!question) return;

  appendMessage("user", question);
  input.value = "";
  const loadingCard = appendMessage("assistant", "Searching Neon pgvector index...");

  try {
    const topK = Number(document.getElementById("setTopK")?.value || 5);
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, document_id: selectedDocumentId, top_k: topK }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Query failed");
    renderAssistantMessage(loadingCard, data);
  } catch (err) {
    loadingCard.querySelector(".msg-body").textContent = `Error: ${err.message}`;
  }
}

function appendMessage(role, text) {
  const container = document.getElementById("chatMessages");
  const card = document.createElement("div");
  card.className = `msg-card ${role}`;
  card.innerHTML = `<div class="msg-body">${escapeHtml(text)}</div>`;
  container.appendChild(card);
  container.scrollTop = container.scrollHeight;
  return card;
}

function renderAssistantMessage(card, data) {
  const citationsHtml = (data.citations || [])
    .map(
      (c) => `
      <div class="citation-chip" onclick="openReader(${c.document_id}, ${c.page_number})" title="Click to open Page ${c.page_number}">
        <strong>${escapeHtml(c.filename)} &bull; Page ${c.page_number}</strong>
        <span class="muted"> (score: ${c.similarity}) &bull; Click to inspect page</span>
        <div>${escapeHtml(c.excerpt)}</div>
      </div>`
    )
    .join("");

  card.innerHTML = `
    <div class="msg-body">${escapeHtml(data.answer)}</div>
    ${citationsHtml ? `<div class="citations-wrap">${citationsHtml}</div>` : ""}
  `;
}

// --- Flashcards ---
async function handleGenerateFlashcards() {
  if (!selectedDocumentId) {
    alert("Please select a specific document from the sidebar first.");
    return;
  }
  const container = document.getElementById("flashcardsContainer");
  container.innerHTML = `<div class="empty-state">Generating flashcards...</div>`;

  try {
    const res = await fetch("/api/study/flashcards", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_id: selectedDocumentId, count: 8 }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");
    lastArtifacts.flashcards = data.artifact_id;

    const cards = data.cards || [];
    if (!cards.length) {
      container.innerHTML = `<div class="empty-state">No flashcards extracted.</div>`;
      return;
    }

    container.innerHTML = "";
    cards.forEach((card, idx) => {
      const el = document.createElement("div");
      el.className = "flashcard";
      el.dataset.flipped = "false";
      el.innerHTML = `
        <div class="flashcard-label">Question #${idx + 1}</div>
        <div class="flashcard-content">${escapeHtml(card.front)}</div>
        <div class="flashcard-footer"><span>Page ${card.page}</span><span>Click to flip</span></div>
      `;
      el.addEventListener("click", () => {
        const flipped = el.dataset.flipped === "true";
        el.dataset.flipped = flipped ? "false" : "true";
        el.classList.toggle("flipped", !flipped);
        el.querySelector(".flashcard-label").textContent = flipped ? `Question #${idx + 1}` : "Answer";
        el.querySelector(".flashcard-content").textContent = flipped ? card.front : card.back;
      });
      container.appendChild(el);
    });
  } catch (err) {
    container.innerHTML = `<div class="empty-state">Error: ${escapeHtml(err.message)}</div>`;
  }
}

// --- Quiz ---
async function handleGenerateQuiz() {
  if (!selectedDocumentId) {
    alert("Please select a specific document from the sidebar first.");
    return;
  }
  const container = document.getElementById("quizContainer");
  const banner = document.getElementById("quizScoreBanner");
  banner.classList.add("hidden");
  container.innerHTML = `<div class="empty-state">Generating quiz...</div>`;

  try {
    const res = await fetch("/api/study/quiz", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_id: selectedDocumentId, count: 5 }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");
    lastArtifacts.quiz = data.artifact_id;

    const questions = data.questions || [];
    quizState = { total: questions.length, answered: 0, correct: 0 };
    if (!questions.length) {
      container.innerHTML = `<div class="empty-state">Not enough text to build quiz questions.</div>`;
      return;
    }

    container.innerHTML = "";
    questions.forEach((q, qIdx) => {
      const card = document.createElement("div");
      card.className = "quiz-card";
      card.innerHTML = `
        <div><strong>Q${qIdx + 1}.</strong> ${escapeHtml(q.question)}</div>
        <div class="quiz-options"></div>
        <div class="quiz-explanation hidden"></div>
      `;
      const optsWrap = card.querySelector(".quiz-options");
      const expEl = card.querySelector(".quiz-explanation");

      q.options.forEach((opt, optIdx) => {
        const btn = document.createElement("button");
        btn.className = "quiz-opt";
        btn.textContent = opt;
        btn.addEventListener("click", () => {
          if (card.dataset.answered) return;
          card.dataset.answered = "true";
          quizState.answered += 1;

          const allBtns = optsWrap.querySelectorAll(".quiz-opt");
          allBtns[q.answer_index]?.classList.add("correct");
          if (optIdx === q.answer_index) quizState.correct += 1;
          else btn.classList.add("wrong");

          expEl.textContent = q.explanation || `Source: Page ${q.page}`;
          expEl.classList.remove("hidden");

          banner.textContent = `Score: ${quizState.correct} / ${quizState.total} (${quizState.answered} answered)`;
          banner.classList.remove("hidden");
        });
        optsWrap.appendChild(btn);
      });
      container.appendChild(card);
    });
  } catch (err) {
    container.innerHTML = `<div class="empty-state">Error: ${escapeHtml(err.message)}</div>`;
  }
}

// --- Mind-Map ---
async function handleGenerateMindmap() {
  if (!selectedDocumentId) {
    alert("Please select a specific document from the sidebar first.");
    return;
  }
  const stage = document.getElementById("mindmapStage");
  const codeBox = document.getElementById("mindmapCode");
  stage.innerHTML = `<div class="empty-state">Generating Mermaid.js mind-map...</div>`;
  codeBox.classList.add("hidden");

  try {
    const res = await fetch("/api/study/mindmap", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_id: selectedDocumentId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");
    lastArtifacts.mindmap = data.artifact_id;

    lastMermaidCode = data.mermaid || "";
    codeBox.textContent = lastMermaidCode;
    codeBox.classList.remove("hidden");

    const { svg } = await mermaid.render(`mm-${Date.now()}`, lastMermaidCode);
    stage.innerHTML = svg;
  } catch (err) {
    stage.innerHTML = `<div class="empty-state">Error: ${escapeHtml(err.message)}</div>`;
  }
}

function copyMindmapCode() {
  if (lastMermaidCode) navigator.clipboard.writeText(lastMermaidCode);
}

function downloadMindmapSvg() {
  const svg = document.querySelector("#mindmapStage svg");
  if (!svg) return showToast("Generate a mind-map first.", "error");
  const blob = new Blob([svg.outerHTML], { type: "image/svg+xml" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "documind-mindmap.svg";
  a.click();
  showToast("Mind-map SVG downloaded.", "success");
}

function downloadMindmapPng() {
  const svg = document.querySelector("#mindmapStage svg");
  if (!svg) return showToast("Generate a mind-map first.", "error");
  const svgData = new XMLSerializer().serializeToString(svg);
  const img = new Image();
  img.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = img.width * 2 || 1200;
    canvas.height = img.height * 2 || 800;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/png");
    a.download = "documind-mindmap.png";
    a.click();
    showToast("Mind-map PNG downloaded.", "success");
  };
  img.src = "data:image/svg+xml;base64," + btoa(unescape(encodeURIComponent(svgData)));
}

async function loadHistory() {
  const [hRes, bRes, nRes] = await Promise.all([
    fetch("/api/history"),
    fetch("/api/bookmarks"),
    fetch("/api/notes"),
  ]);
  const h = await hRes.json();
  const b = await bRes.json();
  const n = await nRes.json();

  const artEl = document.getElementById("historyArtifacts");
  artEl.innerHTML = (h.artifacts || []).length
    ? h.artifacts.map((a) => `
        <div class="recent-item" style="display:flex;justify-content:space-between;align-items:center">
          <div><strong>${escapeHtml(a.title)}</strong><div class="muted">${escapeHtml(a.artifact_type.toUpperCase())}</div></div>
          <a class="tiny-link" href="/api/study/artifacts/${a.id}/export?fmt=pdf">PDF</a>
        </div>`).join("")
    : `<div class="muted">No saved artifacts yet.</div>`;

  const bmEl = document.getElementById("historyBookmarks");
  const combined = [
    ...(b.bookmarks || []).map((x) => `<div class="recent-item" style="cursor:pointer" onclick="openReader(${x.document_id}, ${x.page_number})"><strong>Bookmark: ${escapeHtml(x.label)}</strong><div class="muted">Page ${x.page_number}</div></div>`),
    ...(n.notes || []).map((x) => `<div class="recent-item" style="cursor:pointer" onclick="openReader(${x.document_id}, ${x.page_number})"><strong>Note (Page ${x.page_number})</strong><div class="muted">${escapeHtml(x.content)}</div></div>`),
  ];
  bmEl.innerHTML = combined.length ? combined.join("") : `<div class="muted">No bookmarks or notes yet. Open any document to add them.</div>`;
}

async function bookmarkCurrentPage() {
  if (!currentReaderDocId) return;
  const res = await fetch("/api/bookmarks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ document_id: currentReaderDocId, page_number: currentReaderPage }),
  });
  if (res.ok) showToast(`Bookmarked Page ${currentReaderPage}.`, "success");
}

async function runOcrCurrentDoc() {
  if (!currentReaderDocId) return;
  showToast("Running offline high-precision OCR scan...", "info");
  const res = await fetch(`/api/documents/${currentReaderDocId}/ocr`, { method: "POST" });
  const d = await res.json();
  if (!res.ok) return showToast(d.detail || "OCR scan failed.", "error");
  showToast(`OCR complete: ${d.pages_scanned} pages, ${d.chunks_indexed} chunks (conf: ${d.avg_confidence})`, "success");
  await refreshDocuments();
}

async function addNoteCurrentPage() {
  if (!currentReaderDocId) return;
  const text = prompt(`Add note for Page ${currentReaderPage}:`);
  if (!text || !text.trim()) return;
  const res = await fetch("/api/notes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ document_id: currentReaderDocId, page_number: currentReaderPage, content: text.trim() }),
  });
  if (res.ok) showToast(`Saved note on Page ${currentReaderPage}.`, "success");
}

function exportLastArtifact(type, fmt) {
  const id = lastArtifacts[type];
  if (!id) return alert(`Generate ${type} first before exporting.`);
  window.location.href = `/api/study/artifacts/${id}/export?fmt=${fmt}`;
}

// --- Semantic Search ---
async function handleSemanticSearch(e) {
  e.preventDefault();
  const q = document.getElementById("semanticQueryInput").value.trim();
  const fileType = document.getElementById("searchFileType").value || null;
  const wrap = document.getElementById("semanticResults");
  wrap.innerHTML = `<div class="empty-state">Searching pgvector...</div>`;

  const res = await fetch("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: q, file_type: fileType, top_k: 10 }),
  });
  const data = await res.json();
  const results = data.results || [];
  if (!results.length) {
    wrap.innerHTML = `<div class="empty-state">No semantic matches found.</div>`;
    return;
  }
  wrap.innerHTML = results
    .map(
      (r) => `
      <div class="quiz-card" style="cursor:pointer" onclick="openReader(${r.document_id}, ${r.page_number})">
        <div style="display:flex;justify-content:space-between;margin-bottom:6px">
          <strong>${escapeHtml(r.filename)} &bull; Page ${r.page_number}</strong>
          <span class="count-chip">Similarity ${r.similarity}</span>
        </div>
        <div class="muted">${escapeHtml(r.excerpt)}</div>
      </div>`
    )
    .join("");
}

// --- Analytics ---
async function loadAnalytics() {
  const res = await fetch("/api/analytics");
  const d = await res.json();
  const mb = (d.storage_bytes / (1024 * 1024)).toFixed(2);

  document.getElementById("analyticsMetrics").innerHTML = `
    <div class="stat-card"><div><div class="stat-value">${d.documents_count}</div><div class="stat-label">Documents</div></div></div>
    <div class="stat-card"><div><div class="stat-value">${d.indexed_chunks}</div><div class="stat-label">Vector Chunks</div></div></div>
    <div class="stat-card"><div><div class="stat-value">${d.total_queries}</div><div class="stat-label">RAG Queries (${d.avg_latency_ms} ms)</div></div></div>
    <div class="stat-card"><div><div class="stat-value">${mb} MB</div><div class="stat-label">Storage Used</div></div></div>
  `;

  const ctx = document.getElementById("artifactsChart");
  if (ctx && window.Chart) {
    if (artifactsChartInstance) artifactsChartInstance.destroy();
    artifactsChartInstance = new Chart(ctx, {
      type: "bar",
      data: {
        labels: ["Flashcards", "Quizzes", "Mind-Maps"],
        datasets: [{
          label: "Generated Artifacts",
          data: [d.artifacts.flashcards, d.artifacts.quiz, d.artifacts.mindmap],
          backgroundColor: ["#0f62fe", "#38bdf8", "#2563eb"],
          borderRadius: 8,
        }],
      },
      options: { plugins: { legend: { display: false } } },
    });
  }

  const list = document.getElementById("recentQueriesList");
  list.innerHTML = (d.recent_queries || []).length
    ? d.recent_queries.map((q) => `<div class="recent-item"><strong>${escapeHtml(q.question)}</strong><div class="muted">${q.citations_count} citations &bull; ${q.latency_ms} ms</div></div>`).join("")
    : `<div class="muted">No queries recorded yet.</div>`;
}

// --- Settings ---
async function loadSettings() {
  try {
    const res = await fetch("/api/settings");
    const { settings } = await res.json();
    if (!settings) return;
    document.getElementById("setTopK").value = settings.retrieval_depth;
    document.getElementById("setChunkSize").value = settings.chunk_size;
    document.getElementById("setChunkOverlap").value = settings.chunk_overlap;
    document.getElementById("setSimThreshold").value = settings.similarity_threshold;
    document.getElementById("setCitationFmt").value = settings.citation_format;
    document.getElementById("setExportFmt").value = settings.export_format;
  } catch {
    // ignore
  }
}

async function saveSettings() {
  const status = document.getElementById("settingsStatus");
  const res = await fetch("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      retrieval_depth: Number(document.getElementById("setTopK").value),
      chunk_size: Number(document.getElementById("setChunkSize").value),
      chunk_overlap: Number(document.getElementById("setChunkOverlap").value),
      similarity_threshold: Number(document.getElementById("setSimThreshold").value),
      citation_format: document.getElementById("setCitationFmt").value,
      export_format: document.getElementById("setExportFmt").value,
    }),
  });
  status.style.color = res.ok ? "#15803d" : "#dc2626";
  status.textContent = res.ok ? "Settings saved to Neon PostgreSQL." : "Failed to save settings.";
}

// --- Synchronized Document Reader ---
async function openReader(documentId, targetPage = 1) {
  const modal = document.getElementById("readerModal");
  modal.classList.remove("hidden");
  const contentEl = document.getElementById("readerContent");
  contentEl.textContent = "Loading document pages...";

  const res = await fetch(`/api/documents/${documentId}/pages`);
  const data = await res.json();
  const doc = data.document;
  const ftype = (doc.file_type || "").toLowerCase();
  const isPdf = ftype === "pdf" && data.has_original_file;
  const isImage = ["png", "jpg", "jpeg", "webp", "gif", "bmp"].includes(ftype) && data.has_original_file;

  document.getElementById("readerTitle").textContent = doc.filename;

  const thumbs = document.getElementById("readerThumbs");
  const pages = data.pages || [];
  thumbs.innerHTML = "";

  const showPage = (pageNum) => {
    const found = pages.find((p) => p.page_number === pageNum) || pages[0];
    if (!found) return;
    currentReaderDocId = documentId;
    currentReaderPage = found.page_number;
    document.getElementById("readerPageIndicator").textContent = `Page ${found.page_number} of ${pages.length}`;
    thumbs.querySelectorAll(".thumb-btn").forEach((b) => b.classList.toggle("active", Number(b.dataset.page) === found.page_number));

    if (isPdf) {
      contentEl.style.padding = "0";
      contentEl.innerHTML = `<iframe src="${data.file_url}#page=${found.page_number}" style="width:100%;height:100%;border:none;border-radius:10px;" title="${escapeHtml(doc.filename)}"></iframe>`;
    } else if (isImage) {
      contentEl.style.padding = "12px";
      contentEl.innerHTML = `<img src="${data.file_url}" alt="${escapeHtml(doc.filename)}" style="max-width:100%;max-height:100%;border-radius:10px;display:block;margin:auto;" />`;
    } else {
      contentEl.style.padding = "18px";
      contentEl.textContent = found.content;
    }
  };

  pages.forEach((p) => {
    const b = document.createElement("button");
    b.className = "thumb-btn";
    b.dataset.page = p.page_number;
    b.textContent = `Page ${p.page_number}`;
    b.onclick = () => showPage(p.page_number);
    thumbs.appendChild(b);
  });
  showPage(targetPage);
}

// --- Auth Modal ---
function openAuthModal() {
  document.getElementById("authModal").classList.remove("hidden");
}

function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

async function handleAuthSubmit(e) {
  e.preventDefault();
  const status = document.getElementById("authStatus");
  const email = document.getElementById("authEmail").value.trim();
  const password = document.getElementById("authPassword").value;
  const fullName = document.getElementById("authName").value.trim() || email.split("@")[0];

  const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
  const body = authMode === "register" ? { email, password, full_name: fullName } : { email, password };

  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) {
    status.style.color = "#dc2626";
    status.textContent = data.detail || "Authentication failed.";
    return;
  }
  window.location.reload();
}

async function handleLogout() {
  await fetch("/api/auth/logout", { method: "POST" });
  window.location.reload();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// --- Advanced Enterprise AI Studio ---
async function buildKnowledgeGraphUI() {
  const stage = document.getElementById("kgStage");
  stage.innerHTML = `<span class="muted">Extracting entities &amp; relationships...</span>`;
  const url = selectedDocumentId
    ? `/api/advanced/knowledge-graph/build?document_id=${selectedDocumentId}`
    : "/api/advanced/knowledge-graph/build";
  const res = await fetch(url, { method: "POST" });
  const data = await res.json();
  try {
    const { svg } = await mermaid.render(`kg-${Date.now()}`, data.mermaid);
    stage.innerHTML = svg;
    showToast(`Knowledge Graph built (${data.nodes.length} nodes, ${data.edges.length} edges).`, "success");
  } catch {
    stage.textContent = data.mermaid;
  }
}

async function runTutorStep(e) {
  e.preventDefault();
  const topic = document.getElementById("tutorTopic").value.trim();
  const userAnswer = document.getElementById("tutorAnswer").value.trim() || null;
  const out = document.getElementById("tutorOutput");
  out.textContent = "Preparing Socratic tutor step...";
  const res = await fetch("/api/advanced/tutor/step", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic, user_answer: userAnswer, document_id: selectedDocumentId }),
  });
  const d = await res.json();
  out.innerHTML = `
    ${d.feedback ? `<div style="color:#15803d;font-weight:600;margin-bottom:6px">${escapeHtml(d.feedback)}</div>` : ""}
    <div style="white-space:pre-wrap;margin-bottom:8px">${escapeHtml(d.explanation)}</div>
    <div class="muted"><strong>Hint:</strong> ${escapeHtml(d.hint)}</div>
    <div style="margin-top:6px"><strong>Check-in Question:</strong> ${escapeHtml(d.question)}</div>
    <div class="muted" style="margin-top:4px">Mastery Score: ${d.mastery_score}%</div>
  `;
}

async function runResearchCompare(e) {
  e.preventDefault();
  const question = document.getElementById("researchQuery").value.trim();
  const out = document.getElementById("researchOutput");
  out.textContent = "Comparing evidence across documents...";
  const res = await fetch("/api/advanced/research/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const d = await res.json();
  out.innerHTML = `<div style="white-space:pre-wrap">${escapeHtml(d.synthesis)}</div>`;
}

async function generateLearningPathUI() {
  if (!selectedDocumentId) return showToast("Select a document in the sidebar first.", "error");
  const out = document.getElementById("learningPathOutput");
  out.innerHTML = `<span class="muted">Generating roadmap...</span>`;
  const res = await fetch("/api/advanced/learning-path/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ document_id: selectedDocumentId }),
  });
  const d = await res.json();
  out.innerHTML = (d.milestones || [])
    .map(
      (m) => `
      <div class="recent-item" style="display:flex;justify-content:space-between;align-items:center">
        <div><strong>${escapeHtml(m.title)}</strong><div class="muted">Page ${m.page_number} &bull; ~${m.estimated_minutes} min</div></div>
        <button class="tiny-link" onclick="openReader(${selectedDocumentId}, ${m.page_number})">Study</button>
      </div>`
    )
    .join("");
  showToast("Learning roadmap generated.", "success");
}

async function runExplainVisual(e) {
  e.preventDefault();
  const topic = document.getElementById("visualTopic").value.trim();
  const stage = document.getElementById("visualStage");
  stage.innerHTML = `<span class="muted">Generating Mermaid diagram...</span>`;
  const res = await fetch("/api/advanced/explain-visual", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic, document_id: selectedDocumentId }),
  });
  const d = await res.json();
  try {
    const { svg } = await mermaid.render(`vis-${Date.now()}`, d.mermaid);
    stage.innerHTML = svg;
  } catch {
    stage.textContent = d.mermaid;
  }
}

async function clusterWorkspacesUI() {
  const out = document.getElementById("workspaceTimelineOutput");
  const res = await fetch("/api/advanced/workspaces/cluster", { method: "POST" });
  const d = await res.json();
  out.innerHTML = (d.workspaces || []).length
    ? d.workspaces.map((w) => `<div class="recent-item"><strong>${escapeHtml(w.name)}</strong><div class="muted">${w.document_ids.length} docs &bull; ${escapeHtml(w.keywords)}</div></div>`).join("")
    : `<span class="muted">Upload documents first to auto-cluster.</span>`;
  showToast("Semantic workspaces clustered.", "success");
}

async function loadTimelineUI() {
  if (!selectedDocumentId) return showToast("Select a document in the sidebar first.", "error");
  const out = document.getElementById("workspaceTimelineOutput");
  const res = await fetch(`/api/advanced/timeline/${selectedDocumentId}`);
  const d = await res.json();
  out.innerHTML = (d.versions || [])
    .map((v) => `<div class="recent-item"><strong>v${v.version_number} — ${escapeHtml(v.change_summary)}</strong><div class="muted">${v.page_count} pages &bull; ${v.chunk_count} chunks</div></div>`)
    .join("");
}

async function loadOfflineEngineStatus() {
  const banner = document.getElementById("engineStatusBanner");
  const res = await fetch("/api/advanced/engine/status");
  const d = await res.json();
  banner.textContent = `Mode: ${d.mode.toUpperCase()} | Embeddings: ${d.embedding_backend} | LLM: ${d.active_llm} | ${d.hardware}`;
  banner.classList.remove("hidden");
}
