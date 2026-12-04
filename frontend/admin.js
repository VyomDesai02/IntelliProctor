// Automatically switch between local development and deployed Render production URL
const API_URL = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1"
  ? "http://localhost:8000/api"
  : "https://intelliproctor-backend.onrender.com/api"; // REPLACE with your deployed Render service URL


const ADMIN_TOKEN_KEY = "intelliproctor_admin_token";

let allSessions = [];
let activeSessionId = null;
let scoreChart = null;

// Initialize on page load: enforce admin login gate
window.addEventListener("DOMContentLoaded", () => {
  const token = sessionStorage.getItem(ADMIN_TOKEN_KEY);
  if (token) {
    unlockDashboard();
  } else {
    showLoginScreen();
  }
});

function showLoginScreen() {
  document.getElementById("admin-login-screen").classList.remove("hidden");
  document.getElementById("admin-dashboard").classList.add("hidden");
  const passwordInput = document.getElementById("admin-password");
  if (passwordInput) {
    passwordInput.value = "";
    passwordInput.focus();
  }
}

function unlockDashboard() {
  document.getElementById("admin-login-screen").classList.add("hidden");
  document.getElementById("admin-dashboard").classList.remove("hidden");
  fetchSessions();
}

async function handleAdminLogin(event) {
  event.preventDefault();
  const password = document.getElementById("admin-password").value;
  const errorEl = document.getElementById("admin-login-error");
  const loginBtn = document.getElementById("admin-login-btn");

  errorEl.classList.add("hidden");
  loginBtn.setAttribute("disabled", "");
  loginBtn.textContent = "Verifying...";

  try {
    const res = await fetch(`${API_URL}/admin/auth`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password })
    });

    if (!res.ok) {
      errorEl.textContent = res.status === 401
        ? "Invalid admin password. Please try again."
        : "Authentication failed. Please try again.";
      errorEl.classList.remove("hidden");
      return;
    }

    const data = await res.json();
    if (data.authenticated && data.token) {
      sessionStorage.setItem(ADMIN_TOKEN_KEY, data.token);
      unlockDashboard();
    } else {
      errorEl.textContent = "Invalid admin password. Please try again.";
      errorEl.classList.remove("hidden");
    }
  } catch (error) {
    console.error("handleAdminLogin error:", error);
    errorEl.textContent = "Cannot connect to backend server.";
    errorEl.classList.remove("hidden");
  } finally {
    loginBtn.removeAttribute("disabled");
    loginBtn.textContent = "Unlock Dashboard";
  }
}

function logoutAdmin() {
  sessionStorage.removeItem(ADMIN_TOKEN_KEY);
  activeSessionId = null;
  showLoginScreen();
}

// Fetch all past sessions
async function fetchSessions() {
  try {
    const token = sessionStorage.getItem(ADMIN_TOKEN_KEY) || "";
    const res = await fetch(`${API_URL}/sessions`, {
      headers: { "X-Admin-Token": token }
    });
    if (res.status === 401) {
      logoutAdmin();
      return;
    }
    if (!res.ok) throw new Error("Failed to load sessions");
    allSessions = await res.json();
    
    // Sort sessions by start_time descending (newest first)
    allSessions.sort((a, b) => parseLocalDate(b.start_time) - parseLocalDate(a.start_time));
    
    filterSessions();
  } catch (error) {
    console.error("fetchSessions error:", error);
    document.getElementById("sessions-list").innerHTML = 
      `<li style="color: var(--red); padding: 12px; font-size: 13px; text-align: center;">Error loading sessions. Make sure backend is running!</li>`;
  }
}

// Map cheating score to status category
function getStatus(score) {
  if (score >= 10) return "Violation";
  if (score >= 5) return "Suspicious";
  return "Normal";
}

// Clean and build full URL for static snapshots
function getSnapshotUrl(path) {
  if (!path) return "";
  // Get filename from path, handling both Windows (\) and Unix (/) slashes
  const filename = path.replace(/^.*[\\\/]/, '');
  // Dynamically derive the server base URL from API_URL
  const serverBase = API_URL.replace(/\/api$/, "");
  return `${serverBase}/snapshots/${filename}`;
}

// Filter and render sidebar list
function filterSessions() {
  const nameQuery = document.getElementById("search-student").value.toLowerCase().trim();
  const examQuery = document.getElementById("search-exam").value.toLowerCase().trim();
  const cleanIdQuery = examQuery.replace(/^#/, "");
  const statusFilter = document.getElementById("filter-status").value;
  
  const filtered = allSessions.filter(s => {
    const studentName = String(s.student_name || "").toLowerCase();
    const examId = String(s.exam_id || "").toLowerCase();
    const sessionIdStr = String(s.id || "");

    const matchesName = !nameQuery || studentName.includes(nameQuery);
    const matchesExam = !examQuery || examId.includes(examQuery) || (cleanIdQuery !== "" && sessionIdStr === cleanIdQuery);
    
    const status = getStatus(s.final_score);
    const matchesStatus = (statusFilter === "ALL") || (status === statusFilter);
    
    return matchesName && matchesExam && matchesStatus;
  });
  
  document.getElementById("sessions-count").textContent = filtered.length;
  renderSidebarList(filtered);
}

// Render the sidebar session cards
function renderSidebarList(sessions) {
  const listEl = document.getElementById("sessions-list");
  if (sessions.length === 0) {
    listEl.innerHTML = `<li style="color: var(--muted); text-align: center; padding: 20px; font-size: 13px;">No matching sessions found</li>`;
    return;
  }
  
  listEl.innerHTML = sessions.map(s => {
    const status = getStatus(s.final_score);
    // Parse as local time and format with IST label
    const date = parseLocalDate(s.start_time).toLocaleDateString('en-IN', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    }) + " IST";
    
    const activeClass = (s.id === activeSessionId) ? "active" : "";
    const termLabel = s.terminated ? `<span style="color: var(--red); font-size: 10px; font-weight: bold;">[TERMINATED]</span>` : "";
    
    return `
      <li class="session-item-card ${activeClass}" onclick="selectSession(${s.id})">
        <div class="session-card-header">
          <span class="student-name-title">${escapeHTML(s.student_name)}</span>
          <span class="session-badge ${status.toLowerCase()}">${status}</span>
        </div>
        <div class="session-card-details">
          <span>Exam: ${escapeHTML(s.exam_id)}</span>
          <span>Started: ${date}</span>
        </div>
        <div class="session-card-footer">
          <span>Final Score: <strong>${s.final_score}/20</strong></span>
          ${termLabel}
        </div>
      </li>
    `;
  }).join("");
}

// Select a session and fetch full details
async function selectSession(sessionId) {
  activeSessionId = sessionId;
  
  // Highlight active session in sidebar
  const cards = document.querySelectorAll(".session-item-card");
  cards.forEach(card => card.classList.remove("active"));
  
  // Reload sidebar to apply styling state cleanly
  filterSessions();
  
  try {
    const token = sessionStorage.getItem(ADMIN_TOKEN_KEY) || "";
    const res = await fetch(`${API_URL}/session/${sessionId}`, {
      headers: { "X-Admin-Token": token }
    });
    if (res.status === 401) {
      logoutAdmin();
      return;
    }
    if (!res.ok) throw new Error("Failed to load session details");
    const session = await res.json();
    
    displaySessionDetails(session);
  } catch (error) {
    console.error("selectSession error:", error);
    alert("Error fetching session details: " + error.message);
  }
}

// Update the right panel details panel
function displaySessionDetails(session) {
  document.getElementById("empty-state").classList.add("hidden");
  document.getElementById("details-content").classList.remove("hidden");
  
  // Render score progression graph
  renderScoreChart(session);
  
  const status = getStatus(session.final_score);
  
  document.getElementById("details-student-name").textContent = session.student_name;
  document.getElementById("details-exam-id").textContent = `Exam ID: ${session.exam_id}`;
  document.getElementById("details-session-id").textContent = `Session Ref: #${session.id}`;
  
  const badge = document.getElementById("details-status-badge");
  badge.textContent = status;
  badge.className = `session-badge ${status.toLowerCase()}`;
  
  document.getElementById("details-final-score").textContent = `${session.final_score} / 20`;
  document.getElementById("details-violation-count").textContent = session.violations.length;
  
  // Format dates explicitly in local system time (IST)
  const startTime = parseLocalDate(session.start_time);
  document.getElementById("details-start-time").textContent = startTime.toLocaleTimeString('en-IN') + " IST";
  
  if (session.end_time) {
    const endTime = parseLocalDate(session.end_time);
    const durationSec = Math.floor((endTime - startTime) / 1000);
    const mins = String(Math.floor(durationSec / 60)).padStart(2, "0");
    const secs = String(durationSec % 60).padStart(2, "0");
    document.getElementById("details-duration").textContent = `${mins}:${secs} (Ended)`;
  } else {
    document.getElementById("details-duration").textContent = "Active / Stopped";
  }
  
  // Render timeline
  const timelineContainer = document.getElementById("timeline-container");
  if (session.violations.length === 0) {
    timelineContainer.innerHTML = `<div style="color: var(--muted); text-align: center; padding: 40px; font-size: 14px;">No violation events logged for this session.</div>`;
    return;
  }
  
  timelineContainer.innerHTML = session.violations.map(v => {
    const timeStr = parseLocalDate(v.timestamp).toLocaleTimeString('en-IN') + " IST";
    const isSuspicious = v.status === "Suspicious";
    const statusClass = isSuspicious ? "suspicious" : "violation";
    
    let snapshotHtml = "";
    if (v.snapshot_path) {
      const imgUrl = getSnapshotUrl(v.snapshot_path);
      snapshotHtml = `
        <div class="timeline-snapshot-container">
          <img class="timeline-snapshot" src="${imgUrl}" alt="Violation Snapshot" onclick="zoomImage('${imgUrl}')" />
        </div>
      `;
    }
    
    return `
      <div class="timeline-item ${statusClass}">
        <div class="timeline-item-header">
          <span class="timeline-item-title ${statusClass}">
            ${isSuspicious ? "⚠️ Suspicious Event" : "🚫 Critical Violation"} (Score: ${v.score})
          </span>
          <span class="timeline-item-time">${timeStr}</span>
        </div>
        <div class="timeline-item-reasons">
          <strong>Triggers:</strong> ${escapeHTML(v.reasons.join(", "))}
        </div>
        ${snapshotHtml}
      </div>
    `;
  }).join("");
}

// Image Zoom Handler
function zoomImage(src) {
  const modal = document.getElementById("zoom-modal");
  const modalImg = document.getElementById("zoom-modal-img");
  modalImg.src = src;
  modal.classList.remove("hidden");
}

function closeZoomModal() {
  document.getElementById("zoom-modal").classList.add("hidden");
}

// Helper to escape HTML tags to prevent XSS
function escapeHTML(str) {
  if (!str) return "";
  return str.replace(/[&<>'"]/g, 
    tag => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      "'": '&#39;',
      '"': '&quot;'
    }[tag] || tag)
  );
}

// Render cheating score progression timeline chart using Chart.js
function renderScoreChart(session) {
  const ctx = document.getElementById("score-chart").getContext("2d");

  // Build labels and data points. Start with 0 at session start time
  const labels = ["Start"];
  const data = [0];

  // Sort violations chronologically
  const sortedViolations = [...session.violations].sort((a, b) => {
    return parseLocalDate(a.timestamp) - parseLocalDate(b.timestamp);
  });

  sortedViolations.forEach(v => {
    const timeStr = parseLocalDate(v.timestamp).toLocaleTimeString('en-IN', {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit"
    }) + " IST";
    labels.push(timeStr);
    data.push(v.score);
  });

  // If session has ended, add a final end state data point
  if (session.end_time) {
    const endTimeStr = parseLocalDate(session.end_time).toLocaleTimeString('en-IN', {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit"
    }) + " IST";
    labels.push(endTimeStr + " (End)");
    data.push(session.final_score);
  }

  // Destroy previous chart instance if it exists to avoid overlapping canvases
  if (scoreChart) {
    scoreChart.destroy();
  }

  // Draw chart
  scoreChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: labels,
      datasets: [{
        label: "Cheating Score",
        data: data,
        borderColor: "var(--red)",
        backgroundColor: "rgba(239, 68, 68, 0.15)",
        borderWidth: 2,
        tension: 0.3,
        fill: true,
        pointBackgroundColor: "var(--yellow)",
        pointBorderColor: "var(--surface)",
        pointHoverBackgroundColor: "var(--red)",
        pointRadius: 4,
        pointHoverRadius: 6
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false }
      },
      scales: {
        y: {
          min: 0,
          max: 20,
          grid: { color: "var(--border)" },
          ticks: { color: "var(--muted)", font: { size: 11 }, stepSize: 5 }
        },
        x: {
          grid: { display: false },
          ticks: { color: "var(--muted)", font: { size: 10 } }
        }
      }
    }
  });
}

// Parses database naive datetime strings as local browser system time datetimes.
// Replaces space separators with 'T' for ISO conformity, and removes trailing 'Z' if present.
function parseLocalDate(dateStr) {
  if (!dateStr) return new Date();
  const cleanStr = dateStr.replace(" ", "T");
  const localStr = cleanStr.endsWith("Z") ? cleanStr.slice(0, -1) : cleanStr;
  return new Date(localStr);
}
