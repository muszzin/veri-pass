const state = {
  token: localStorage.getItem("fid_token") || "",
  user: null,
  scannerStream: null,
  enrollStream: null,
  liveBlob: null,
  cardBlob: null,
  enrollFaceBlob: null,
  allStudents: [],
};

const $ = (id) => document.getElementById(id);

function notify(msg, kind = "info") {
  const stack = $("toastStack");
  const el = document.createElement("div");
  el.className = `toast ${kind === "error" ? "toast-error" : kind === "success" ? "toast-success" : ""}`;
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3600);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const resp = await fetch(path, { ...options, headers });
  const isJson = (resp.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await resp.json() : await resp.text();
  if (!resp.ok) {
    const msg = typeof data === "object" && data.detail ? data.detail : String(data);
    throw new Error(msg || `Request failed (${resp.status})`);
  }
  return data;
}

function showAlert(el, msg, kind = "red") {
  el.className = `alert alert-${kind}`;
  el.textContent = msg;
  el.style.display = "block";
}

function hideAlert(el) {
  el.style.display = "none";
}

function setSession(token, user) {
  state.token = token;
  state.user = user;
  if (token) localStorage.setItem("fid_token", token);
  else localStorage.removeItem("fid_token");
}

async function refreshHealth() {
  try {
    const h = await api("/api/health");
    const badge = $("dbStatusBadge");
    const noDataBanner = $("noDataBanner");
    const readyPill = $("scannerReadyPill");
    if ($("kpiEnrolled")) $("kpiEnrolled").textContent = h.enrolled_count;

    if (h.has_data) {
      badge.className = "chip chip-green";
      badge.textContent = `DB Active: ${h.enrolled_count} Enrolled`;
      noDataBanner.style.display = "none";
      readyPill.className = "chip chip-cyan";
      readyPill.textContent = "YuNet + SFace Ready";
    } else {
      badge.className = "chip chip-amber";
      badge.textContent = "DB Empty: 0 Enrolled";
      noDataBanner.style.display = "block";
      readyPill.className = "chip chip-amber";
      readyPill.textContent = "Awaiting Enrollment";
    }
  } catch (err) {
    console.warn("Health check error:", err);
  }
}

function renderAuthUI() {
  const loggedIn = Boolean(state.user && state.token);
  $("loginView").style.display = loggedIn ? "none" : "grid";
  $("appView").style.display = loggedIn ? "grid" : "none";

  if (!loggedIn) {
    stopStream("scannerStream", $("scannerVideo"));
    stopStream("enrollStream", $("enrollVideo"));
    return;
  }

  $("userBadgeName").textContent = state.user.username;
  $("userBadgeRole").textContent = state.user.role.toUpperCase();
  $("userAvatar").textContent = state.user.username.slice(0, 1).toUpperCase();

  const isAdmin = state.user.role === "admin";
  document.querySelectorAll(".admin-only").forEach((el) => {
    el.style.display = isAdmin ? "" : "none";
  });

  if (!isAdmin) {
    switchTab("scannerTab");
  }
  refreshHealth();
  if (isAdmin) {
    loadStudents();
    loadOperators();
    loadSettings();
    loadLogs();
  }
}

const TAB_TITLES = {
  scannerTab: "Real-Time Gate Verification",
  studentsTab: "Student & Staff Biometric Vault",
  operatorsTab: "Security Operator Access Control",
  logsTab: "Audit Logs & Adafruit IO Cloud",
};

function switchTab(tabId) {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === tabId);
  });
  $("pageTitle").textContent = TAB_TITLES[tabId] || "Sentinel-ID";
}

// ---------------- Auth Handlers ----------------
$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideAlert($("loginError"));
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: $("loginUsername").value.trim(),
        password: $("loginPassword").value,
      }),
    });
    setSession(res.access_token, res.user);
    $("loginPassword").value = "";
    renderAuthUI();
    notify(`Signed in as ${res.user.username}`, "success");
  } catch (err) {
    showAlert($("loginError"), err.message, "red");
  }
});

$("btnLogout").addEventListener("click", () => {
  setSession("", null);
  renderAuthUI();
});

$("btnOpenResetModal").addEventListener("click", () => {
  hideAlert($("resetMsg"));
  $("resetModal").style.display = "grid";
});
$("btnCloseResetModal").addEventListener("click", () => {
  $("resetModal").style.display = "none";
});

$("resetAdminForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/api/auth/reset-admin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: $("resetAdminUser").value.trim(),
        org_key: $("resetOrgKey").value.trim(),
        new_password: $("resetNewPass").value,
      }),
    });
    showAlert($("resetMsg"), res.message, "green");
    $("resetOrgKey").value = "";
    $("resetNewPass").value = "";
  } catch (err) {
    showAlert($("resetMsg"), err.message, "red");
  }
});

$("btnChangePass").addEventListener("click", () => {
  hideAlert($("cpMsg"));
  $("changePassModal").style.display = "grid";
});
$("btnCloseCpModal").addEventListener("click", () => {
  $("changePassModal").style.display = "none";
});
$("changePassForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/api/auth/change-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        current_password: $("cpCurrent").value,
        new_password: $("cpNew").value,
      }),
    });
    showAlert($("cpMsg"), res.message, "green");
    $("cpCurrent").value = "";
    $("cpNew").value = "";
  } catch (err) {
    showAlert($("cpMsg"), err.message, "red");
  }
});

// ---------------- Tab Navigation ----------------
document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

// ---------------- Webcam Helpers ----------------
async function startStream(key, videoEl) {
  if (state[key]) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error("Webcam API requires localhost/HTTPS. Use Upload or the Raspberry Pi app.");
  }
  const stream = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: "user", width: { ideal: 960 }, height: { ideal: 720 } },
    audio: false,
  });
  state[key] = stream;
  videoEl.srcObject = stream;
}

function stopStream(key, videoEl) {
  if (state[key]) {
    state[key].getTracks().forEach((t) => t.stop());
    state[key] = null;
  }
  if (videoEl) videoEl.srcObject = null;
}

function captureFromVideo(videoEl) {
  return new Promise((resolve, reject) => {
    if (!videoEl.srcObject || !videoEl.videoWidth) {
      reject(new Error("Webcam not active. Click 'Start Cam' or use Upload."));
      return;
    }
    const canvas = $("scannerCanvas");
    canvas.width = videoEl.videoWidth;
    canvas.height = videoEl.videoHeight;
    canvas.getContext("2d").drawImage(videoEl, 0, 0);
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("Failed to capture frame."));
    }, "image/jpeg", 0.92);
  });
}

function showPreview(boxEl, blobOrFile) {
  const url = URL.createObjectURL(blobOrFile);
  boxEl.innerHTML = `<img src="${url}" alt="preview" />`;
}

// ---------------- Scanner Logic ----------------
$("btnStartCam").addEventListener("click", async () => {
  try {
    await startStream("scannerStream", $("scannerVideo"));
    notify("Camera started", "success");
  } catch (err) {
    notify(err.message, "error");
  }
});

$("btnStopCam").addEventListener("click", () => {
  stopStream("scannerStream", $("scannerVideo"));
});

$("btnCapLive").addEventListener("click", async () => {
  try {
    const blob = await captureFromVideo($("scannerVideo"));
    state.liveBlob = blob;
    showPreview($("livePreviewBox"), blob);
  } catch (err) {
    notify(err.message, "error");
  }
});

$("btnCapCard").addEventListener("click", async () => {
  try {
    const blob = await captureFromVideo($("scannerVideo"));
    state.cardBlob = blob;
    showPreview($("cardPreviewBox"), blob);
  } catch (err) {
    notify(err.message, "error");
  }
});

$("fileLiveInput").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (file) {
    state.liveBlob = file;
    showPreview($("livePreviewBox"), file);
  }
});

$("fileCardInput").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (file) {
    state.cardBlob = file;
    showPreview($("cardPreviewBox"), file);
  }
});

$("btnVerifyNow").addEventListener("click", async () => {
  if (!state.liveBlob || !state.cardBlob) {
    notify("Capture or upload BOTH Live Face and ID Card images first.", "error");
    return;
  }
  const btn = $("btnVerifyNow");
  btn.disabled = true;
  btn.textContent = "VERIFYING BIOMETRICS & QR...";
  try {
    const fd = new FormData();
    fd.append("live_image", state.liveBlob, "live.jpg");
    fd.append("id_card_image", state.cardBlob, "card.jpg");
    fd.append("claimed_student_id", $("claimedStudentId").value.trim());

    const res = await api("/api/scanner/verify", { method: "POST", body: fd });
    renderVerifyResult(res);
    if (state.user && state.user.role === "admin") {
      loadLogs();
    }
  } catch (err) {
    $("verifyResultBox").innerHTML = `<div class="alert alert-red">${err.message}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "RUN BIOMETRIC & ID VERIFICATION";
  }
});

function renderVerifyResult(res) {
  let cls = "result-invalid";
  let headline = "INVALID / FAKE ID DETECTED";
  if (res.status === "VALID") {
    cls = "result-valid";
    headline = `${res.name} (${res.student_id})`;
  } else if (res.status === "NO_DATA") {
    cls = "result-nodata";
    headline = "NO REFERENCE DATA ENROLLED";
  }

  const pctNum = (v) => Math.round(Math.max(0, Math.min(1, v)) * 100);

  $("verifyResultBox").innerHTML = `
    <div class="result-banner ${cls}">
      <span class="result-badge">${res.status}</span>
      <h2>${headline}</h2>
      <p style="margin:0; opacity:0.9;">${res.department ? `${res.role_type} • ${res.department}` : ""}</p>
      <p style="margin:10px 0 0;"><strong>Decision:</strong> ${res.reason}</p>

      <div class="meter-stack">
        <div class="meter-row">
          <div class="meter-top"><span>Overall Biometric Confidence</span><span>${res.overall_confidence}%</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:${res.overall_confidence}%; background:#34d399;"></div></div>
        </div>
        <div class="meter-row">
          <div class="meter-top"><span>Live Face ↔ ID Card Portrait</span><span>${pctNum(res.live_vs_card_score)}%</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:${pctNum(res.live_vs_card_score)}%;"></div></div>
        </div>
        <div class="meter-row">
          <div class="meter-top"><span>Live Face ↔ Enrolled Reference</span><span>${pctNum(res.live_vs_ref_score)}%</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:${pctNum(res.live_vs_ref_score)}%;"></div></div>
        </div>
        <div class="meter-row">
          <div class="meter-top"><span>ID Card Portrait ↔ Enrolled Reference</span><span>${pctNum(res.card_vs_ref_score)}%</span></div>
          <div class="meter-track"><div class="meter-fill" style="width:${pctNum(res.card_vs_ref_score)}%;"></div></div>
        </div>
      </div>

      <p style="font-size:12px; margin:14px 0 0; opacity:0.9;">
        QR Integrity: <strong>${res.qr_verified}</strong> &nbsp;|&nbsp; Enrolled Vault Size: <strong>${res.enrolled_count}</strong>
      </p>
    </div>
  `;
}

// ---------------- Admin: Students ----------------
$("btnEnrollWebcam").addEventListener("click", async () => {
  try {
    await startStream("enrollStream", $("enrollVideo"));
    $("enrollVideo").style.display = "block";
    $("btnEnrollSnap").style.display = "inline-flex";
  } catch (err) {
    notify(err.message, "error");
  }
});

$("btnEnrollSnap").addEventListener("click", async () => {
  try {
    const blob = await captureFromVideo($("enrollVideo"));
    state.enrollFaceBlob = blob;
    const url = URL.createObjectURL(blob);
    $("enrollFacePreview").innerHTML = `<img src="${url}" alt="captured face" />`;
    stopStream("enrollStream", $("enrollVideo"));
    $("enrollVideo").style.display = "none";
    $("btnEnrollSnap").style.display = "none";
  } catch (err) {
    notify(err.message, "error");
  }
});

$("stuFaceFile").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (f) {
    state.enrollFaceBlob = f;
    const url = URL.createObjectURL(f);
    $("enrollFacePreview").innerHTML = `<img src="${url}" alt="face file" />`;
  }
});

$("addStudentForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideAlert($("enrollMsg"));
  const faceFile = state.enrollFaceBlob || $("stuFaceFile").files[0];
  if (!faceFile) {
    showAlert($("enrollMsg"), "Please upload or capture a Reference Face Photo.", "red");
    return;
  }

  const fd = new FormData();
  fd.append("student_id", $("stuId").value.trim());
  fd.append("name", $("stuName").value.trim());
  fd.append("department", $("stuDept").value.trim());
  fd.append("role_type", $("stuRole").value);
  fd.append("face_image", faceFile, "face.jpg");
  if ($("stuCardFile").files[0]) {
    fd.append("id_card_image", $("stuCardFile").files[0]);
  }

  try {
    const res = await api("/api/admin/students", { method: "POST", body: fd });
    showAlert($("enrollMsg"), res.message, "green");
    notify(res.message, "success");
    $("addStudentForm").reset();
    state.enrollFaceBlob = null;
    $("enrollFacePreview").innerHTML = "";
    await loadStudents();
    await refreshHealth();
  } catch (err) {
    showAlert($("enrollMsg"), err.message, "red");
  }
});

function renderStudentsGrid(students) {
  const list = $("studentsList");
  if (!students.length) {
    list.innerHTML = `<div class="alert alert-amber" style="grid-column:1/-1;">No matching student/staff records. Enroll records on the left.</div>`;
    return;
  }
  list.innerHTML = students
    .map(
      (s) => `
      <div class="student-card">
        <div class="student-top">
          <img src="${s.face_image_url}" alt="${s.name}" />
          <div>
            <strong>${s.name}</strong><br />
            <span class="muted">${s.student_id} • ${s.role_type}</span><br />
            <span class="muted">${s.department || "General"}</span>
          </div>
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-ghost btn-sm" onclick="previewCard('${s.student_id.replace(/'/g, "\\'")}', '${s.name.replace(/'/g, "\\'")}')">
            View QR Card
          </button>
          <button type="button" class="btn btn-danger-soft btn-sm" onclick="removeStudent('${s.student_id.replace(/'/g, "\\'")}')">
            Delete
          </button>
        </div>
      </div>
    `
    )
    .join("");
}

async function loadStudents() {
  const data = await api("/api/admin/students");
  state.allStudents = data.students;
  $("studentCountText").textContent = data.count;
  filterAndRenderStudents();
}

function filterAndRenderStudents() {
  const q = ($("studentSearch")?.value || "").trim().toLowerCase();
  const filtered = q
    ? state.allStudents.filter(
        (s) =>
          s.name.toLowerCase().includes(q) ||
          s.student_id.toLowerCase().includes(q) ||
          (s.department || "").toLowerCase().includes(q)
      )
    : state.allStudents;
  renderStudentsGrid(filtered);
}

$("studentSearch").addEventListener("input", filterAndRenderStudents);

window.previewCard = (studentId, name) => {
  const url = `/api/admin/students/${encodeURIComponent(studentId)}/id-card?token=${encodeURIComponent(state.token)}`;
  $("cardModalTitle").textContent = `${name} (${studentId}) — Signed QR ID Card`;
  $("cardModalImg").src = url;
  $("cardModalDownload").href = url;
  $("cardPreviewModal").style.display = "grid";
};

$("btnCloseCardModal").addEventListener("click", () => {
  $("cardPreviewModal").style.display = "none";
});

window.removeStudent = async (studentId) => {
  if (!confirm(`Delete '${studentId}' from enrolled database?`)) return;
  await api(`/api/admin/students/${encodeURIComponent(studentId)}`, { method: "DELETE" });
  notify(`Removed ${studentId}`, "success");
  await loadStudents();
  await refreshHealth();
};

$("btnClearAllStudents").addEventListener("click", async () => {
  if (!confirm("Delete ALL enrolled students/staff? (Use this to shuffle a fresh batch of 5)")) return;
  await api("/api/admin/students", { method: "DELETE" });
  notify("Cleared all enrolled records", "success");
  await loadStudents();
  await refreshHealth();
});

// ---------------- Admin: Security Operators ----------------
$("createOpForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideAlert($("opMsg"));
  try {
    await api("/api/admin/operators", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: $("opUsername").value.trim(),
        full_name: $("opFullName").value.trim(),
        password: $("opPassword").value,
      }),
    });
    showAlert($("opMsg"), "Security operator provisioned.", "green");
    $("createOpForm").reset();
    loadOperators();
  } catch (err) {
    showAlert($("opMsg"), err.message, "red");
  }
});

async function loadOperators() {
  const data = await api("/api/admin/operators");
  const list = $("operatorsList");
  if (!data.operators.length) {
    list.innerHTML = `<p class="muted">No security operators created yet.</p>`;
    return;
  }
  list.innerHTML = data.operators
    .map(
      (op) => `
      <div class="operator-row">
        <div>
          <strong>${op.username}</strong> <span class="muted">(${op.full_name})</span><br />
          <span class="pill ${op.is_active ? "pill-green" : "pill-red"}">${op.is_active ? "ACTIVE" : "DISABLED"}</span>
          <span class="muted" style="margin-left:6px;">${op.created_at}</span>
        </div>
        <div class="btn-row">
          <button class="btn btn-ghost btn-sm" onclick="resetOpPass('${op.username}')">Reset Pass</button>
          <button class="btn btn-ghost btn-sm" onclick="toggleOp('${op.username}', ${!op.is_active})">
            ${op.is_active ? "Disable" : "Enable"}
          </button>
          <button class="btn btn-danger-soft btn-sm" onclick="deleteOp('${op.username}')">Delete</button>
        </div>
      </div>
    `
    )
    .join("");
}

window.resetOpPass = async (username) => {
  const np = prompt(`Enter new password for operator '${username}':`);
  if (!np) return;
  await api(`/api/admin/operators/${encodeURIComponent(username)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ new_password: np }),
  });
  notify(`Password updated for ${username}`, "success");
};

window.toggleOp = async (username, nextActive) => {
  await api(`/api/admin/operators/${encodeURIComponent(username)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ is_active: nextActive }),
  });
  loadOperators();
};

window.deleteOp = async (username) => {
  if (!confirm(`Delete operator '${username}'?`)) return;
  await api(`/api/admin/operators/${encodeURIComponent(username)}`, { method: "DELETE" });
  loadOperators();
};

// ---------------- Admin: Settings & Logs ----------------
async function loadSettings() {
  const s = await api("/api/admin/settings");
  $("aioEnabled").checked = s.aio_enabled;
  $("aioUsername").value = s.aio_username;
  $("aioPrefix").value = s.aio_feed_prefix;
  $("aioKeyHint").textContent = s.aio_has_key ? `Saved Key: ${s.aio_key_masked}` : "No key saved yet.";
  $("threshFace").value = s.face_match_threshold;
  $("threshCardLive").value = s.card_to_live_threshold;
  $("threshCardRef").value = s.card_to_ref_threshold;
  if ($("kpiAioStatus")) {
    $("kpiAioStatus").textContent = s.aio_enabled ? "Enabled" : "Standby";
    $("kpiAioStatus").className = `kpi-val ${s.aio_enabled ? "text-green" : ""}`;
  }
}

$("settingsForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideAlert($("settingsMsg"));
  try {
    await api("/api/admin/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        aio_enabled: $("aioEnabled").checked,
        aio_username: $("aioUsername").value.trim(),
        aio_key: $("aioKey").value.trim() || null,
        aio_feed_prefix: $("aioPrefix").value.trim(),
        face_match_threshold: parseFloat($("threshFace").value),
        card_to_live_threshold: parseFloat($("threshCardLive").value),
        card_to_ref_threshold: parseFloat($("threshCardRef").value),
      }),
    });
    $("aioKey").value = "";
    await loadSettings();
    showAlert($("settingsMsg"), "Configuration saved.", "green");
    notify("Configuration saved", "success");
  } catch (err) {
    showAlert($("settingsMsg"), err.message, "red");
  }
});

$("btnTestAio").addEventListener("click", async () => {
  hideAlert($("settingsMsg"));
  try {
    const res = await api("/api/admin/adafruit/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        aio_username: $("aioUsername").value.trim(),
        aio_key: $("aioKey").value.trim(),
        aio_feed_prefix: $("aioPrefix").value.trim(),
      }),
    });
    showAlert($("settingsMsg"), res.message, res.ok ? "green" : "red");
  } catch (err) {
    showAlert($("settingsMsg"), err.message, "red");
  }
});

async function loadLogs() {
  const data = await api("/api/admin/logs?limit=50");
  const logs = data.logs;

  if ($("kpiTotalScans")) {
    $("kpiTotalScans").textContent = logs.length;
    $("kpiValidScans").textContent = logs.filter((l) => l.status === "VALID").length;
    $("kpiInvalidScans").textContent = logs.filter((l) => l.status === "INVALID").length;
  }

  const tbody = $("logsTbody");
  if (!logs.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="muted">No scans recorded yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = logs
    .map((l) => {
      const badgeCls = l.status === "VALID" ? "pill-green" : l.status === "NO_DATA" ? "pill-amber" : "pill-red";
      const pct = (v) => `${Math.round(Math.max(0, v) * 100)}%`;
      return `
        <tr>
          <td>${l.created_at}<br /><span class="muted">by ${l.operator_username}</span></td>
          <td><span class="pill ${badgeCls}">${l.status}</span></td>
          <td>${l.matched_name ? `<strong>${l.matched_name}</strong><br/><span class="muted">${l.matched_student_id}</span>` : "<span class='muted'>—</span>"}</td>
          <td>${pct(l.live_vs_ref_score)} / ${pct(l.card_vs_ref_score)} / ${pct(l.live_vs_card_score)}</td>
          <td>${l.qr_verified}</td>
          <td>${l.adafruit_synced}</td>
          <td>${l.reason}</td>
        </tr>
      `;
    })
    .join("");
}

$("btnRefreshLogs").addEventListener("click", loadLogs);

// ---------------- Boot ----------------
(async function init() {
  if (state.token) {
    try {
      const me = await api("/api/auth/me");
      state.user = me.user;
    } catch {
      setSession("", null);
    }
  }
  renderAuthUI();
})();
