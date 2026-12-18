
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];

function toast(message, error = false) {
  const node = $("#toast");
  if (!node) return;

  node.textContent = message;
  node.className = "toast show" + (error ? " error" : "");

  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => {
    node.className = "toast";
  }, 4200);
}

async function api(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    ...options
  });

  const type = response.headers.get("content-type") || "";
  const data = type.includes("application/json")
    ? await response.json()
    : null;

  if (!response.ok) {
    throw new Error(
      data?.detail || "Something went wrong. Please try again."
    );
  }

  return data;
}

function formData(form) {
  return new FormData(form);
}

function make(tag, cls, text) {
  const n = document.createElement(tag);

  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;

  return n;
}

function safeDate(value) {
  if (!value) return "";

  const d = new Date(value.replace(" ", "T") + "Z");

  return isNaN(d) ? value : d.toLocaleString();
}


/* ================= AUTH ================= */

async function handleAuth(form, endpoint) {
  form.addEventListener("submit", async e => {
    e.preventDefault();

    const btn = $("button[type=submit]", form);
    btn.disabled = true;

    try {
      const data = await api(endpoint, {
        method: "POST",
        body: formData(form)
      });

      toast(data.message || "Success");

      setTimeout(() => {
        location.href = data.redirect;
      }, 450);

    } catch (err) {
      toast(err.message, true);

    } finally {
      btn.disabled = false;
    }
  });
}

if ($("#login-form")) {
  handleAuth($("#login-form"), "/api/auth/login");
}

if ($("#register-form")) {
  handleAuth($("#register-form"), "/api/auth/register");
}

$$("[data-logout]").forEach(btn => {
  btn.addEventListener("click", async () => {
    try {
      const d = await api("/api/auth/logout", {
        method: "POST"
      });

      location.href = d.redirect;

    } catch (e) {
      toast(e.message, true);
    }
  });
});


/* ================= APP LAYOUT ================= */

const view = $(".app-shell")?.dataset.view;

const sidebarToggle = $("[data-sidebar-toggle]");

if (sidebarToggle) {
  sidebarToggle.addEventListener("click", () => {
    const shell = $(".app-shell");

    if (shell) {
      shell.classList.toggle("sidebar-collapsed");
    }
  });
}


/* ================= STUDENT SUMMARY ================= */

async function loadStudentSummary() {
  try {
    const d = await api("/api/student/summary");

    if ($("#stat-uploads")) {
      $("#stat-uploads").textContent = `${d.upload_count} / 5`;
    }

    if ($("#stat-remaining")) {
      $("#stat-remaining").textContent =
        `${d.remaining_uploads} upload slots remaining`;
    }

    if ($("#stat-approved")) {
      $("#stat-approved").textContent = d.approved;
    }

    if ($("#stat-pending")) {
      $("#stat-pending").textContent = d.pending;
    }

    if ($("#stat-chats")) {
      $("#stat-chats").textContent = d.conversation_count;
    }

    if ($("#quota-count")) {
      $("#quota-count").textContent =
        `${d.upload_count} / 5 used · ${d.remaining_uploads} remaining`;
    }

  } catch (e) {
    toast(e.message, true);
  }
}

if (view === "dashboard" || view === "upload") {
  loadStudentSummary();
}


/* ================= STUDENT UPLOAD ================= */

if ($("#upload-documents")) {
  const inputs = [
    $("#upload-documents"),
    $("#upload-photos"),
    $("#upload-camera")
  ].filter(Boolean);

  const list = $("#selected-files");

  function selectedUploads() {
    return inputs.flatMap(input => [...input.files]);
  }

  inputs.forEach(input => {
    input.addEventListener("change", () => {
      list.replaceChildren();

      selectedUploads().forEach(f => {
        list.append(
          make(
            "div",
            "file-chip",
            `📄 ${f.name} · ${(f.size / 1048576).toFixed(2)} MB`
          )
        );
      });
    });
  });

  $("#upload-form").addEventListener("submit", async e => {
    e.preventDefault();

    const files = selectedUploads();

    if (!files.length) {
      toast("Choose at least one file.", true);
      return;
    }

    const fd = new FormData();

    files.forEach(f => fd.append("files", f));

    const btn = $("button[type=submit]", e.currentTarget);
    btn.disabled = true;
    btn.textContent = "Uploading…";

    try {
      const d = await api("/api/student/uploads", {
        method: "POST",
        body: fd
      });

      d.messages.forEach(m => {
        toast(
          m,
          !m.toLowerCase().includes("successfully")
        );
      });

      inputs.forEach(i => {
        i.value = "";
      });

      list.replaceChildren();

      await loadStudentSummary();

    } catch (err) {
      toast(err.message, true);

    } finally {
      btn.disabled = false;
      btn.innerHTML = 'Submit for Admin Review <span>→</span>';
    }
  });
}


/* ================= ADMIN OFFICIAL UPLOAD ================= */

if ($("#admin-upload-form")) {
  const input = $("#admin-upload-files");
  const list = $("#admin-selected-files");

  input.addEventListener("change", () => {
    list.replaceChildren();

    [...input.files].forEach(f => {
      list.append(
        make(
          "div",
          "file-chip",
          `📄 ${f.name} · ${(f.size / 1048576).toFixed(2)} MB`
        )
      );
    });
  });

  $("#admin-upload-form").addEventListener("submit", async e => {
    e.preventDefault();

    if (!input.files.length) {
      toast("Select at least one document.", true);
      return;
    }

    const fd = new FormData();

    [...input.files].forEach(f => {
      fd.append("files", f);
    });

    const btn = $("button[type=submit]", e.currentTarget);

    btn.disabled = true;
    btn.textContent = "Uploading…";

    try {
      const d = await api("/api/admin/uploads", {
        method: "POST",
        body: fd
      });

      (d.messages || []).forEach(m => {
        toast(
          m,
          !m.toLowerCase().includes("approved resource")
        );
      });

      input.value = "";
      list.replaceChildren();

    } catch (err) {
      toast(err.message, true);

    } finally {
      btn.disabled = false;
      btn.textContent = "Upload Official Documents";
    }
  });
}


/* ================= CHAT ================= */

let activeConversationId = null;

function appendMessage(role, content, sources = []) {
  const area = $("#chat-messages");

  if (!area) return;

  $(".empty-chat", area)?.remove();

  const row = make("div", `message-row ${role}`);

  const avatar = make(
    "div",
    "message-avatar",
    role === "user" ? "You" : "✦"
  );

  const bubble = make("div", "message-bubble");

  bubble.append(
    make(
      "div",
      "message-role",
      role === "user" ? "You" : "University Companion"
    )
  );

  const body = make("p", "message-content", content);

  bubble.append(body);

  if (sources?.length) {
    const sourceBox = make("div", "source-list");

    sourceBox.append(
      make("b", "source-heading", "Source documents")
    );

    sources.forEach(s => {
      const item = make("div", "source-item");

      const meta = make("div", "source-meta");

      meta.append(
        make("span", "source-file-icon", "▤")
      );

      const details = make("span", "source-details");

      details.append(
        make(
          "b",
          "source-name",
          s.document_name || "BDU document"
        )
      );

      if (
        s.page_number !== undefined &&
        s.page_number !== null &&
        s.page_number !== ""
      ) {
        details.append(
          make("small", "source-page", `Page: ${s.page_number}`)
        );
      }

      meta.append(details);

      const link = make(
        "a",
        "source-link",
        "View Document ↗"
      );

      link.href =
        `/api/student/source/${encodeURIComponent(s.document_id)}`;

      link.target = "_blank";
      link.rel = "noopener";

      item.append(meta, link);
      sourceBox.append(item);
    });

    bubble.append(sourceBox);
  }

  const stamp = make(
    "div",
    "message-time",
    new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit"
    })
  );

  if (role === "user") {
    stamp.append(
      make("span", "message-check", "✓✓")
    );
  }

  bubble.append(stamp);

  row.append(avatar, bubble);
  area.append(row);

  area.scrollTop = area.scrollHeight;
}


async function loadConversation(id) {
  const d = await api(`/api/student/conversations/${id}`);

  activeConversationId = Number(id);

  const area = $("#chat-messages");

  area.replaceChildren();

  d.messages.forEach(m => {
    appendMessage(m.role, m.content, m.sources || []);
  });
}


if ($("#chat-form")) {
  const params = new URLSearchParams(location.search);
  const existing = params.get("conversation");

  if (existing) {
    loadConversation(existing).catch(e => {
      toast(e.message, true);
    });
  }

  $("#chat-form").addEventListener("submit", async e => {
    e.preventDefault();

    const input = $("#chat-question");
    const question = input.value.trim();

    if (!question) return;

    input.value = "";

    appendMessage("user", question);

    const wait = make(
      "div",
      "typing-indicator",
      "University Companion is searching approved BDU documents…"
    );

    $("#chat-messages").append(wait);

    const fd = new FormData();

    fd.append("question", question);

    if (activeConversationId) {
      fd.append("conversation_id", activeConversationId);
    }

    const btn = $(".send-button", e.currentTarget);

    btn.disabled = true;

    try {
      const d = await api("/api/student/chat", {
        method: "POST",
        body: fd
      });

      activeConversationId = d.conversation_id;

      wait.remove();

      appendMessage(
        "assistant",
        d.answer,
        d.sources || []
      );

    } catch (err) {
      wait.remove();

      toast(err.message, true);

      appendMessage(
        "assistant",
        "Sorry, I could not process that message. Please try again."
      );

    } finally {
      btn.disabled = false;
      input.focus();
    }
  });


  $("#new-chat").addEventListener("click", () => {
    activeConversationId = null;

    $("#chat-messages").replaceChildren();

    const empty = make("div", "empty-chat");

    empty.append(
      make("div", "empty-bot", "✧"),
      make("h2", "", "Start a new conversation"),
      make(
        "p",
        "",
        "Ask a question about Bharathidasan University."
      )
    );

    $("#chat-messages").append(empty);

    history.replaceState(null, "", "/chat");
  });


  $$(".suggestion").forEach(b => {
    b.addEventListener("click", () => {
      $("#chat-question").value = b.textContent;
      $("#chat-form").requestSubmit();
    });
  });


  $("#chat-attach").addEventListener("change", async e => {
    const files = [...e.target.files];

    if (!files.length) return;

    const fd = new FormData();

    files.forEach(f => {
      fd.append("files", f);
    });

    try {
      const d = await api("/api/student/uploads", {
        method: "POST",
        body: fd
      });

      d.messages.forEach(m => {
        toast(
          m,
          !m.toLowerCase().includes("successfully")
        );
      });

    } catch (err) {
      toast(err.message, true);

    } finally {
      e.target.value = "";
    }
  });
}


/* ================= CHAT HISTORY ================= */

if (view === "history") {
  (async () => {
    try {
      const d = await api("/api/student/conversations");

      $("#history-count").textContent =
        `${d.conversations.length} conversation${d.conversations.length === 1 ? "" : "s"}`;

      const list = $("#history-list");

      list.replaceChildren();

      if (!d.conversations.length) {
        list.append(
          make(
            "div",
            "empty-state",
            "No conversations yet. Start a new chat to see it here."
          )
        );

        return;
      }

      d.conversations.forEach(c => {
        const card = make("a", "history-card");

        card.href = `/chat?conversation=${c.id}`;

        const icon = make("span", "history-icon", "✧");

        const info = make("div", "history-info");

        info.append(
          make("b", "", c.title),
          make(
            "small",
            "",
            `Last updated ${safeDate(c.updated_at)}`
          )
        );

        card.append(
          icon,
          info,
          make("span", "history-arrow", "→")
        );

        list.append(card);
      });

    } catch (e) {
      toast(e.message, true);
    }
  })();
}


/* ================= ADMIN DATA LOADING ================= */

let studentUploadRows = [];

function renderFilteredUploads() {
  renderStudentUploadTable(studentUploadRows);
}


/* Single Admin Document Renderer */

function renderAdminDocuments(documents, container, type) {
  if (!container) return;

  container.replaceChildren();

  if (!documents || !documents.length) {
    container.append(
      make(
        "div",
        "empty-state",
        type === "pending"
          ? "No documents waiting for review."
          : "No approved documents found."
      )
    );
    return;
  }

  documents.forEach(doc => {
    const card = make("article", "admin-doc compact");
    const top = make("div", "admin-doc-top");
    const info = make("div", "admin-doc-info");

    info.append(
      make("h3", "", doc.original_name || "Untitled document"),
      make(
        "p",
        "",
        `${doc.name || "Unknown"} · ${doc.department || "Department not specified"}`
      ),
      make(
        "p",
        "",
        `${doc.file_type || "File"}${doc.file_size ? " · " + doc.file_size : ""}`
      ),
      make(
        "p",
        "",
        `Uploaded: ${safeDate(doc.uploaded_at) || "—"}`
      )
    );

    if (doc.email) {
      info.append(make("p", "", `Email: ${doc.email}`));
    }

    const statusValue = type === "pending"
      ? "pending"
      : String(doc.index_status || "approved").toLowerCase();

    const allowedStatuses = [
      "pending",
      "approved",
      "indexed",
      "processing",
      "failed",
      "rejected"
    ];

    const statusClass = allowedStatuses.includes(statusValue)
      ? statusValue
      : "approved";

    const badge = make(
      "span",
      `status ${statusClass}`,
      type === "pending"
        ? "Pending Review"
        : statusValue.charAt(0).toUpperCase() + statusValue.slice(1)
    );

    top.append(info, badge);
    card.append(top);

    const actions = make("div", "admin-actions");

    const viewLink = make(
      "a",
      "btn outline small",
      "View Document ↗"
    );

    viewLink.href =
      `/api/admin/documents/${encodeURIComponent(doc.id)}/download`;

    viewLink.target = "_blank";
    viewLink.rel = "noopener";

    actions.append(viewLink);

    if (type === "pending") {
      ["approved", "rejected"].forEach(status => {
        const isApprove = status === "approved";

        const button = make(
          "button",
          isApprove ? "btn primary small" : "btn danger small",
          isApprove ? "✓ Approve" : "✕ Reject"
        );

        button.type = "button";

        button.addEventListener("click", async () => {
          button.disabled = true;

          const fd = new FormData();
          fd.append("status", status);

          try {
            const result = await api(
              `/api/admin/documents/${encodeURIComponent(doc.id)}/review`,
              {
                method: "POST",
                body: fd
              }
            );

            toast(result.message || `Document ${status}.`);
            await loadAdminData();

          } catch (error) {
            toast(error.message, true);
            button.disabled = false;
          }
        });

        actions.append(button);
      });

    } else if (doc.index_error) {
      actions.append(
        make(
          "small",
          "error-text",
          `Indexing error: ${doc.index_error}`
        )
      );
    }

    card.append(actions);
    container.append(card);
  });
}


async function loadAdminData() {
  try {
    const data = await api("/api/admin/summary");

    // Statistics
    if ($("#a-pending")) {
      $("#a-pending").textContent = data.pending_count ?? 0;
    }

    if ($("#a-approved")) {
      $("#a-approved").textContent = data.approved_count ?? 0;
    }

    if ($("#a-rejected")) {
      $("#a-rejected").textContent = data.rejected_count ?? 0;
    }

    if ($("#a-indexed")) {
      $("#a-indexed").textContent = data.indexed_count ?? 0;
    }

    // Pending documents
    renderAdminDocuments(
      data.pending || [],
      $("#pending-list"),
      "pending"
    );

    // Approved documents
    renderAdminDocuments(
      data.approved || [],
      $("#approved-list"),
      "approved"
    );

    // Student uploads table
    const pendingRows = (data.pending || []).map(doc => ({
      ...doc,
      tableStatus: "pending"
    }));

    const approvedRows = (data.approved || []).map(doc => ({
      ...doc,
      tableStatus: "approved"
    }));

    studentUploadRows = [...pendingRows, ...approvedRows];

    renderFilteredUploads();

    if ($("#indexing-result")) {
      $("#indexing-result").textContent =
        data.indexing_message || "Indexing status is up to date.";
    }

  } catch (error) {
    toast("Admin data loading failed: " + error.message, true);
  }
}


// Search student uploads
$("#student-uploads-search")?.addEventListener("input", () => {
  renderFilteredUploads();
});


// Load admin data when Admin page opens
if (view === "admin") {
  loadAdminData();
}


/* ================= ADMIN PAGE NAVIGATION ================= */

if (view === "admin") {
  const overviewView = $("#admin-overview-view");
  const uploadsView = $("#admin-student-uploads-view");
  const contentArea = $(".app-shell.admin-shell .content");

  function showAdminPage(page, shouldScroll = true) {
    const isStudentUploads = page === "student-uploads";

    if (overviewView) {
      overviewView.hidden = isStudentUploads;
    }

    if (uploadsView) {
      uploadsView.hidden = !isStudentUploads;
    }

    $$(".admin-side-nav a").forEach(link => {
      const url = new URL(link.href, location.origin);
      const target = url.hash.replace("#", "");

      const isActive = isStudentUploads
        ? link.dataset.adminNav === "student-uploads"
        : !link.dataset.adminNav &&
          (target === page ||
            (!target && page === "overview"));

      link.classList.toggle("active", isActive);
    });

    const hash = isStudentUploads
      ? "student-uploads"
      : page === "overview"
        ? ""
        : page;

    history.replaceState(
      null,
      "",
      "/admin" + (hash ? `#${hash}` : "")
    );

    if (!shouldScroll || !contentArea) return;

    if (isStudentUploads || page === "overview") {
      contentArea.scrollTo({
        top: 0,
        behavior: "smooth"
      });

      return;
    }

    requestAnimationFrame(() => {
      const target = document.getElementById(page);

      if (!target) return;

      const top =
        target.getBoundingClientRect().top -
        contentArea.getBoundingClientRect().top +
        contentArea.scrollTop -
        18;

      contentArea.scrollTo({
        top: Math.max(0, top),
        behavior: "smooth"
      });
    });
  }


  // All admin sidebar navigation links
  $$(".admin-side-nav a").forEach(link => {
    link.addEventListener("click", e => {
      const url = new URL(link.href, location.origin);

      if (url.pathname !== "/admin") return;

      e.preventDefault();

      const target = url.hash.replace("#", "");

      if (target === "student-uploads") {
        showAdminPage("student-uploads");
      } else {
        showAdminPage(target || "overview");
      }
    });
  });


  // Back button from Student Uploads
  $(".admin-student-uploads-page .admin-back-link")
    ?.addEventListener("click", e => {
      e.preventDefault();
      showAdminPage("overview");
    });


  // Open correct page from URL hash
  const initialHash = location.hash.replace("#", "");

  if (initialHash === "student-uploads") {
    showAdminPage("student-uploads", false);

  } else if (
    ["pending", "approved", "official-upload", "indexing"]
      .includes(initialHash)
  ) {
    showAdminPage(initialHash, false);

    requestAnimationFrame(() => {
      const target = document.getElementById(initialHash);

      if (target && contentArea) {
        const top =
          target.getBoundingClientRect().top -
          contentArea.getBoundingClientRect().top +
          contentArea.scrollTop -
          18;

        contentArea.scrollTo({ top, behavior: "auto" });
      }
    });

  } else {
    showAdminPage("overview", false);
  }
}


/* ================= ADMIN DOCUMENT INDEXING ================= */

$("#run-indexing")?.addEventListener("click", async e => {
  const button = e.currentTarget;
  const result = $("#indexing-result");

  button.disabled = true;
  button.textContent = "Processing documents…";

  if (result) {
    result.textContent =
      "Please wait. Approved documents are being processed.";
  }

  try {
    const data = await api("/api/admin/index", {
      method: "POST"
    });

    const results = data.results || [];

    const successful = results.filter(item => item.success).length;
    const failed = results.length - successful;

    const message =
      `Indexing completed: ${successful} successful, ${failed} failed.`;

    if (result) {
      result.textContent = message;
    }

    toast(message);

    // Refresh admin statistics
    const summary = await api("/api/admin/summary");

    if ($("#a-pending")) {
      $("#a-pending").textContent = summary.pending_count;
    }

    if ($("#a-approved")) {
      $("#a-approved").textContent = summary.approved_count;
    }

    if ($("#a-rejected")) {
      $("#a-rejected").textContent = summary.rejected_count;
    }

    if ($("#a-indexed")) {
      $("#a-indexed").textContent = summary.indexed_count;
    }

  } catch (error) {
    if (result) {
      result.textContent = error.message;
    }

    toast(error.message, true);

  } finally {
    button.disabled = false;
    button.innerHTML =
      "<span>✧</span> Process Approved Documents";
  }
});
