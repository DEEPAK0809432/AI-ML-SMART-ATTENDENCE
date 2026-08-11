// ========================================================
// AttendAI — Advanced Fast Photo Capture
// ========================================================

const video        = document.getElementById("video");
const overlayCanvas = document.getElementById("overlay-canvas");
const hiddenCanvas  = document.getElementById("canvas");
const btnCapture   = document.getElementById("btn-capture");
const btnStop      = document.getElementById("btn-stop");
const statusMsg    = document.getElementById("status-msg");
const progressCount = document.getElementById("progress-count");
const progressBar  = document.getElementById("progress-bar");
const thumbStrip   = document.getElementById("thumb-strip");
const poseGuide    = document.getElementById("pose-guide");

let count = 0;
let intervalId = null;
let cameraReady = false;
let pendingRequests = 0;
const MAX_PENDING = 3;  // allow up to 3 concurrent uploads

// Pose instructions that cycle automatically for variety
const POSES = [
    { icon: "🔲", text: "Look straight at the camera" },
    { icon: "👈", text: "Turn head slightly LEFT" },
    { icon: "👉", text: "Turn head slightly RIGHT" },
    { icon: "👆", text: "Tilt head slightly UP" },
    { icon: "👇", text: "Tilt head slightly DOWN" },
    { icon: "🔲", text: "Look straight again" },
    { icon: "😊", text: "Smile naturally" },
    { icon: "😐", text: "Neutral expression" },
    { icon: "👈", text: "Turn LEFT a bit more" },
    { icon: "👉", text: "Turn RIGHT a bit more" },
];

// ---- Camera Setup ----
async function startCamera() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: {
                width:  { ideal: 640 },
                height: { ideal: 480 },
                facingMode: "user",
                frameRate: { ideal: 30 }
            }
        });
        video.srcObject = stream;
        video.addEventListener("playing", () => {
            cameraReady = true;
            // Match overlay canvas size to video
            overlayCanvas.width  = video.videoWidth;
            overlayCanvas.height = video.videoHeight;
            drawFaceGuide();
            statusMsg.innerHTML = `<span class="status-ready">✅ Camera ready — click <b>Start Auto-Capture</b></span>`;
        });
    } catch (err) {
        statusMsg.innerHTML = `<span class="status-error">❌ Camera access denied: ${err.message}</span>`;
    }
}

// ---- Face guide overlay (oval) ----
function drawFaceGuide() {
    const ctx = overlayCanvas.getContext("2d");
    const w = overlayCanvas.width;
    const h = overlayCanvas.height;

    ctx.clearRect(0, 0, w, h);

    // Semi-transparent dark border outside the oval
    ctx.fillStyle = "rgba(0, 0, 0, 0.3)";
    ctx.fillRect(0, 0, w, h);

    // Cut out an oval in the center
    const cx = w / 2, cy = h / 2;
    const rx = w * 0.22, ry = h * 0.38;

    ctx.save();
    ctx.globalCompositeOperation = "destination-out";
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // Draw oval border
    ctx.strokeStyle = "rgba(76, 217, 100, 0.8)";
    ctx.lineWidth = 3;
    ctx.setLineDash([8, 4]);
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
}

// ---- Capture a frame ----
function captureFrame() {
    if (!cameraReady || video.videoWidth === 0 || video.videoHeight === 0) {
        return null;
    }
    hiddenCanvas.width  = video.videoWidth;
    hiddenCanvas.height = video.videoHeight;
    const ctx = hiddenCanvas.getContext("2d");
    ctx.drawImage(video, 0, 0, hiddenCanvas.width, hiddenCanvas.height);
    return hiddenCanvas.toDataURL("image/jpeg", 0.85);
}

// ---- Flash effect on capture ----
function flashEffect() {
    const flash = document.getElementById("flash-overlay");
    if (!flash) return;
    flash.classList.add("flash-active");
    setTimeout(() => flash.classList.remove("flash-active"), 150);
}

// ---- Add thumbnail preview ----
function addThumbnail(imageData, index) {
    if (!thumbStrip) return;
    const img = document.createElement("img");
    img.src = imageData;
    img.className = "capture-thumb";
    img.title = `Photo ${index}`;
    // Animate in
    img.style.opacity = "0";
    img.style.transform = "scale(0.5)";
    thumbStrip.insertBefore(img, thumbStrip.firstChild);
    requestAnimationFrame(() => {
        img.style.transition = "all 0.3s ease";
        img.style.opacity = "1";
        img.style.transform = "scale(1)";
    });
    // Keep only last 10 thumbnails visible
    while (thumbStrip.children.length > 10) {
        thumbStrip.removeChild(thumbStrip.lastChild);
    }
}

// ---- Update pose guide ----
function updatePoseGuide() {
    if (!poseGuide) return;
    const pose = POSES[count % POSES.length];
    poseGuide.innerHTML = `<span class="pose-icon">${pose.icon}</span> ${pose.text}`;
    poseGuide.classList.add("pose-pulse");
    setTimeout(() => poseGuide.classList.remove("pose-pulse"), 400);
}

// ---- Send frame (non-blocking / parallel) ----
async function sendFrame() {
    if (count >= IMAGES_NEEDED) {
        stopCapture();
        return;
    }
    if (pendingRequests >= MAX_PENDING) {
        // Skip this tick — server is still processing previous frames
        return;
    }
    const imageData = captureFrame();
    if (!imageData) {
        statusMsg.innerHTML = `<span class="status-warning">⏳ Waiting for camera…</span>`;
        return;
    }

    flashEffect();
    pendingRequests++;

    // Fire and forget — don't await; this allows parallel uploads
    fetch(`/api/capture/${ROLL_NO}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image: imageData })
    })
    .then(res => res.json())
    .then(data => {
        pendingRequests--;
        if (data.ok) {
            count = data.count;
            const pct = (count / IMAGES_NEEDED) * 100;
            progressCount.innerText = `${count} / ${IMAGES_NEEDED}`;
            progressBar.style.width = `${pct}%`;
            progressBar.setAttribute("aria-valuenow", pct);
            statusMsg.innerHTML = `<span class="status-success">📸 Captured ${count} / ${IMAGES_NEEDED}</span>`;
            addThumbnail(imageData, count);
            updatePoseGuide();

            if (count >= IMAGES_NEEDED) {
                stopCapture();
                statusMsg.innerHTML = `<span class="status-done">🎉 Done! All ${count} images captured successfully!</span>`;
                if (poseGuide) poseGuide.innerHTML = `<span class="pose-icon">✅</span> All photos captured!`;
            }
        } else {
            statusMsg.innerHTML = `<span class="status-warning">⚠️ ${data.error || "No face detected — adjust position"}</span>`;
        }
    })
    .catch(err => {
        pendingRequests--;
        statusMsg.innerHTML = `<span class="status-error">❌ ${err.message}</span>`;
    });
}

// ---- Start / Stop controls ----
function stopCapture() {
    if (intervalId) clearInterval(intervalId);
    intervalId = null;
    btnCapture.disabled = false;
    btnStop.disabled = true;
    btnCapture.textContent = count >= IMAGES_NEEDED ? "✅ Complete" : "▶ Resume Capture";
    if (count >= IMAGES_NEEDED) {
        btnCapture.disabled = true;
    }
}

btnCapture.addEventListener("click", () => {
    btnCapture.disabled = true;
    btnStop.disabled = false;
    updatePoseGuide();
    // Fast capture: every 400ms with parallel uploads
    intervalId = setInterval(sendFrame, 400);
});

btnStop.addEventListener("click", stopCapture);

// ---- Boot ----
startCamera();
