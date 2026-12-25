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
let quizState = { total: 0, answered: 0, correct: 0 };

document.addEventListener("DOMContentLoaded", () => {
  initDropzone();
  fetchHealth();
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
    // keep default label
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

async function refreshDocuments() {
  const res = await fetch("/api/documents");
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
      document.getElementById("activeScope").innerHTML = `
        <span>Scope: All Documents</span>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="6 9 12 15 18 9"/></svg>
      `;
    }
    await refreshDocuments();
  }
}

function switchTab(tabName, btnEl) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");
  document.getElementById(`tab-${tabName}`).classList.add("active");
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
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        document_id: selectedDocumentId,
        top_k: 5,
      }),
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
      <div class="citation-chip">
        <strong>${escapeHtml(c.filename)} &bull; Page ${c.page_number}</strong>
        <span class="muted"> (score: ${c.similarity})</span>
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
    if (!res.ok) throw new Error(data.detail || "Failed to generate flashcards");

    const cards = data.cards || [];
    if (!cards.length) {
      container.innerHTML = `<div class="empty-state">No flashcards could be extracted from this document.</div>`;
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
    if (!res.ok) throw new Error(data.detail || "Failed to generate quiz");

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
          if (optIdx === q.answer_index) {
            quizState.correct += 1;
          } else {
            btn.classList.add("wrong");
          }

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
    if (!res.ok) throw new Error(data.detail || "Failed to generate mind-map");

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
  if (!lastMermaidCode) return;
  navigator.clipboard.writeText(lastMermaidCode);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
