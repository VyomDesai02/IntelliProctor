// Automatically switch between local development and deployed Render production URL
const API_URL = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1"
  ? "http://localhost:8000/api"
  : "https://intelliproctor-backend.onrender.com/api"; // REPLACE with your deployed Render service URL


let stream = null;
let intervalId = null;
let timerInterval = null;
let frameCount = 0;
let violationCount = 0;
let sessionSeconds = 0;
let studentName = "";
let examId = "";
let warningShown = false;
let currentSessionId = null;

// --- Audio / Talking Detection States ---
let audioContext = null;
let audioAnalyser = null;
let audioSource = null;
let audioInterval = null;
let noiseDetectedSinceLastFrame = false;
let consecutiveNoiseTime = 0;
const AUDIO_THRESHOLD = 0.008; // Sensitive threshold for normal conversational speech

// --- Browser Monitoring & Anti-Cheating States ---
let isProctoringActive = false;
let tabSwitchedSinceLastFrame = false;
let isBlockingAlertOpen = false;


function goToExam() {
  studentName = document.getElementById("student-name").value.trim();
  examId = document.getElementById("exam-id").value.trim();

  if (!studentName || !examId) {
    alert("Please enter your name and exam ID.");
    return;
  }

  document.getElementById("setup-screen").classList.add("hidden");
  document.getElementById("exam-screen").classList.remove("hidden");

  document.getElementById("student-info-display").textContent =
    `Student: ${studentName}  |  Exam: ${examId}`;
}


async function startProctoring() {
  try {
    // Hide any leftover overlays
    document.getElementById("terminated-overlay").classList.add("hidden");
    document.getElementById("warning-overlay").classList.add("hidden");
    warningShown = false;

    // Start session in the database and get session_id
    const sessionRes = await fetch(`${API_URL}/session/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        student_name: studentName,
        exam_id: examId
      })
    });
    const sessionData = await sessionRes.json();
    currentSessionId = sessionData.session_id;

    // Reset score display
    document.getElementById("score").textContent = "0";
    document.getElementById("score-bar").style.width = "0%";
    document.getElementById("history-list").innerHTML = "";
    document.getElementById("violation-count").textContent = "0";
    document.getElementById("reasons-list").innerHTML = `<li class="no-issue">No issues detected</li>`;
    document.getElementById("frame-counter").textContent = "Frames analyzed: 0";
    document.getElementById("session-timer").textContent = "00:00";
    violationCount = 0;

    // Request webcam and microphone
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
    } catch (err) {
      console.warn("Microphone access denied or not available. Falling back to video only.", err);
      stream = await navigator.mediaDevices.getUserMedia({ video: true });
    }
    document.getElementById("video").srcObject = stream;

    // Initialize microphone analysis if available
    const audioTracks = stream.getAudioTracks();
    if (audioTracks.length > 0) {
      initAudioMonitoring(stream);
    } else {
      console.warn("Audio monitoring disabled (no microphone track).");
      updateMicBar(0);
    }

    // Update live indicator
    document.querySelector(".live-dot").classList.add("active");
    document.getElementById("live-label").textContent = "Live";

    // Update buttons
    document.getElementById("start-btn").setAttribute("disabled", "");
    document.getElementById("stop-btn").removeAttribute("disabled");

    // Reset counters
    frameCount = 0;
    violationCount = 0;
    sessionSeconds = 0;
    warningShown = false;
    tabSwitchedSinceLastFrame = false;
    isProctoringActive = true;

    // Start session timer
    timerInterval = setInterval(() => {
      sessionSeconds++;
      const mins = String(Math.floor(sessionSeconds / 60)).padStart(2, "0");
      const secs = String(sessionSeconds % 60).padStart(2, "0");
      document.getElementById("session-timer").textContent = `${mins}:${secs}`;
    }, 1000);

    // Send frame every 2 seconds
    intervalId = setInterval(sendFrame, 2000);

  } catch (err) {
    console.error("startProctoring failed:", err);
    alert("Failed to start exam: " + err.message);
  }
}


async function stopProctoring() {
  isProctoringActive = false;
  tabSwitchedSinceLastFrame = false;
  clearInterval(intervalId);
  clearInterval(timerInterval);

  // Clean up audio resources
  if (audioInterval) {
    clearInterval(audioInterval);
    audioInterval = null;
  }
  if (audioContext && audioContext.state !== "closed") {
    audioContext.close();
  }
  audioContext = null;
  audioAnalyser = null;
  audioSource = null;
  noiseDetectedSinceLastFrame = false;
  consecutiveNoiseTime = 0;
  updateMicBar(0);

  if (stream) stream.getTracks().forEach(t => t.stop());

  document.querySelector(".live-dot").classList.remove("active");
  document.getElementById("live-label").textContent = "Offline";
  document.getElementById("start-btn").removeAttribute("disabled");
  document.getElementById("stop-btn").setAttribute("disabled", "");

  if (currentSessionId) {
    try {
      await fetch(`${API_URL}/session/${currentSessionId}/end`, { method: "POST" });
    } catch (e) {
      console.error("Failed to end session:", e);
    }
  }
}


async function sendFrame() {
  if (!stream || !stream.active) {
    clearInterval(intervalId);
    return;
  }
  const video = document.getElementById("video");
  const canvas = document.getElementById("canvas");
  const ctx = canvas.getContext("2d");

  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  ctx.drawImage(video, 0, 0);

  const base64Frame = canvas.toDataURL("image/jpeg", 0.7).split(",")[1];

  const noiseFlagToSend = noiseDetectedSinceLastFrame;
  noiseDetectedSinceLastFrame = false; // Reset immediately to prevent race conditions

  const tabSwitchFlagToSend = tabSwitchedSinceLastFrame;
  tabSwitchedSinceLastFrame = false;

  try {
    const response = await fetch(`${API_URL}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        frame: base64Frame,
        session_id: currentSessionId,
        noise_detected: noiseFlagToSend,
        tab_switched: tabSwitchFlagToSend
      })
    });

    const result = await response.json();

    frameCount++;
    document.getElementById("frame-counter").textContent =
      `Frames analyzed: ${frameCount}`;

    updateUI(result);

  } catch (error) {
    console.error("Failed to send frame:", error);
  }
}


function updateUI(result) {

  const badge = document.getElementById("status-badge");
  const statusText = document.getElementById("status-text");
  const icons = { Normal: "✓", Suspicious: "⚠", Violation: "✕" };

  statusText.textContent = result.status;
  badge.className = `badge ${result.status.toLowerCase()}`;
  badge.querySelector(".badge-icon").textContent = icons[result.status];

  document.getElementById("score").textContent = result.score;

  if (result.frame_score > 0) {
    document.getElementById("frame-counter").textContent =
      `Frames analyzed: ${frameCount}  (+${result.frame_score} this frame)`;
  }

  const pct = Math.min((result.score / 20) * 100, 100);
  const bar = document.getElementById("score-bar");
  bar.style.width = pct + "%";
  bar.style.background =
    result.score >= 10 ? "var(--red)" :
      result.score >= 5 ? "var(--yellow)" : "var(--green)";

  const reasonsList = document.getElementById("reasons-list");
  if (result.reasons.length > 0) {
    reasonsList.innerHTML = result.reasons
      .map(r => `<li>${r}</li>`)
      .join("");
  } else {
    reasonsList.innerHTML = `<li class="no-issue">No issues detected</li>`;
  }

  if (result.status !== "Normal") {
    violationCount++;
    document.getElementById("violation-count").textContent = violationCount;

    const time = new Date().toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata' }) + " IST";
    const li = document.createElement("li");
    li.textContent = `[${time}] ${result.status} — ${result.reasons.join(", ")}`;
    li.className = result.status.toLowerCase();
    document.getElementById("history-list").prepend(li);
  }

  // These checks are OUTSIDE the status block
  if (result.score >= 20) {
    terminateExam();
  } else if (result.score >= 15 && !warningShown) {
    warningShown = true;
    document.getElementById("warning-overlay").classList.remove("hidden");
  }
}


function dismissWarning() {
  document.getElementById("warning-overlay").classList.add("hidden");
}


function terminateExam() {
  isProctoringActive = false;
  tabSwitchedSinceLastFrame = false;
  clearInterval(intervalId);
  clearInterval(timerInterval);

  // Clean up audio resources on termination
  if (audioInterval) {
    clearInterval(audioInterval);
    audioInterval = null;
  }
  if (audioContext && audioContext.state !== "closed") {
    audioContext.close();
  }
  audioContext = null;
  audioAnalyser = null;
  audioSource = null;
  noiseDetectedSinceLastFrame = false;
  consecutiveNoiseTime = 0;
  updateMicBar(0);

  if (stream) stream.getTracks().forEach(t => t.stop());

  document.querySelector(".live-dot").classList.remove("active");
  document.getElementById("live-label").textContent = "Offline";
  document.getElementById("start-btn").removeAttribute("disabled");
  document.getElementById("stop-btn").setAttribute("disabled", "");

  document.getElementById("final-score").textContent = 20;
  document.getElementById("final-violations").textContent = violationCount;
  document.getElementById("final-duration").textContent =
    document.getElementById("session-timer").textContent;

  document.getElementById("terminated-overlay").classList.remove("hidden");

  if (currentSessionId) {
    fetch(`${API_URL}/session/${currentSessionId}/end`, { method: "POST" }).catch(err =>
      console.error("Failed to end session on termination:", err)
    );
  }
}

// --- Audio Monitoring Helpers (VAD) ---
function initAudioMonitoring(mediaStream) {
  try {
    window.AudioContext = window.AudioContext || window.webkitAudioContext;
    audioContext = new AudioContext();
    if (audioContext.state === "suspended") {
      audioContext.resume();
    }
    audioSource = audioContext.createMediaStreamSource(mediaStream);
    audioAnalyser = audioContext.createAnalyser();
    audioAnalyser.fftSize = 512;
    audioSource.connect(audioAnalyser);

    // Monitor volume every 100ms
    audioInterval = setInterval(monitorAudioVolume, 100);
  } catch (err) {
    console.error("Audio Context initialization failed:", err);
  }
}

function monitorAudioVolume() {
  if (!audioAnalyser) return;
  const bufferLength = audioAnalyser.fftSize;
  const dataArray = new Float32Array(bufferLength);
  audioAnalyser.getFloatTimeDomainData(dataArray);

  // Calculate Root Mean Square (RMS) volume level
  let sum = 0;
  for (let i = 0; i < bufferLength; i++) {
    sum += dataArray[i] * dataArray[i];
  }
  const rms = Math.sqrt(sum / bufferLength);

  // Update the DOM visualizer bar
  updateMicBar(rms);

  // Debug logger for live threshold feedback in Developer Tools console
  if (rms > 0.005) {
    console.log(`[Mic Debug] RMS Volume: ${rms.toFixed(4)} | Threshold: ${AUDIO_THRESHOLD} | Consecutive Talking: ${consecutiveNoiseTime}ms`);
  }

  // VAD tracking: check if volume is above threshold
  if (rms > AUDIO_THRESHOLD) {
    consecutiveNoiseTime += 100; // adding 100ms
    if (consecutiveNoiseTime >= 2000) { // 2 seconds sustained speech
      noiseDetectedSinceLastFrame = true;
      consecutiveNoiseTime = 0; // Reset window cleanly so continuous speech re-triggers every ~2s
    }
  } else {
    // Decays slowly (25ms per 100ms silence) so brief pauses between words don't reset the timer
    consecutiveNoiseTime = Math.max(0, consecutiveNoiseTime - 25);
  }
}

function updateMicBar(rms) {
  const bar = document.getElementById("mic-bar");
  if (!bar) return;
  // Scale RMS (normally 0 to 0.04 for typical voice input) to percentage
  const pct = Math.min((rms / 0.04) * 100, 100);
  bar.style.width = pct + "%";
}

// --- Tab Switching & Browser Anti-Cheating Listeners ---
document.addEventListener("visibilitychange", () => {
  if (isProctoringActive && document.hidden) {
    tabSwitchedSinceLastFrame = true;
  }
});

window.addEventListener("blur", () => {
  if (isProctoringActive && !isBlockingAlertOpen) {
    tabSwitchedSinceLastFrame = true;
  }
});

function blockExamAction(event) {
  const examScreen = document.getElementById("exam-screen");
  if (!examScreen || examScreen.classList.contains("hidden")) {
    return;
  }
  event.preventDefault();
  if (isBlockingAlertOpen) return;
  isBlockingAlertOpen = true;
  alert("Action disabled during exam.");
  setTimeout(() => {
    isBlockingAlertOpen = false;
  }, 200);
}

document.addEventListener("contextmenu", blockExamAction);
document.addEventListener("copy", blockExamAction);
document.addEventListener("paste", blockExamAction);