const liveFeed = document.getElementById("live_feed");
const canvas = document.getElementById("bbox_canvas");
const ctx = canvas.getContext("2d");

let drawing = false;
let startX, startY, currentX, currentY;
let bbox = null;
canvas.style.pointerEvents = "none";

liveFeed.onload = function () {
  canvas.width = liveFeed.clientWidth;
  canvas.height = liveFeed.clientHeight;
};

document.getElementById("configForm").addEventListener("submit", async function (event) {
  event.preventDefault();

  const password = document.getElementById("admin_password").value.trim();
  if (!password) {
    alert("Please enter the admin password to save configuration.");
    return;
  }

  const formData = new FormData(this);
  formData.set("admin_password", password);

  try {
    const response = await fetch('/update_config', {
      method: 'POST',
      body: formData
    });

    const data = await response.json();
    if (response.ok) {
      alert(data.message);
    } else {
      alert("Failed to update configuration: " + data.message);
    }
  } catch (error) {
    alert("Error occurred: " + error.message);
  }
});

document.getElementById("configForm").addEventListener("submit", async function (e) {
  e.preventDefault();
  const password = document.getElementById("admin_password").value.trim();
  if (!password) return alert("Please enter the admin password.");

  const formData = new FormData(this);
  formData.set("admin_password", password);

  const errorField = document.getElementById("error_topic");
  if (errorField) formData.set("error_topic", errorField.value);

  fetch("/update_config", { method: "POST", body: formData })
    .then(res => res.json())
    .then(data => alert(data.message || "Configuration saved."))
    .catch(() => alert("Failed to save configuration."));
});

window.onload = () => {
  fetch("/get_config")
    .then(res => res.json())
    .then(data => {
      document.getElementById("mqtt_broker").value = data.mqtt_broker || "";
      document.getElementById("mqtt_port").value = data.mqtt_port || "";
      document.getElementById("mqtt_topic").value = data.mqtt_topic || "";
      const errorField = document.getElementById("error_topic");
      if (errorField) errorField.value = data.mqtt_error_topic || "";
    })
    .catch(err => console.error("Could not load config:", err));

  checkAppStatus();
  fetchDetectionResult();

  // 🔄 Auto-refresh detection result every 5 seconds
  setInterval(fetchDetectionResult, 5000);
};


document.getElementById("start_cam_btn").onclick = function () {
  liveFeed.src = "/video_feed";
  liveFeed.style.display = "block"; 
  canvas.style.display = "block";   
  this.disabled = true;
  document.getElementById("stop_cam_btn").disabled = false;
  document.getElementById("draw_bbox_btn").disabled = false;
};

document.getElementById("stop_cam_btn").onclick = function () {
  liveFeed.src = "";
  liveFeed.style.display = "none"; 
  canvas.style.display = "none";   
  this.disabled = true;
  document.getElementById("start_cam_btn").disabled = false;
  document.getElementById("draw_bbox_btn").disabled = true;
  document.getElementById("save_bbox_btn").disabled = true;
  clearCanvas();
};

function clearCanvas() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
}

function drawRect(x, y, w, h) {
  clearCanvas();
  ctx.strokeStyle = "lime";
  ctx.lineWidth = 2;
  ctx.strokeRect(x, y, w, h);
}

document.getElementById("draw_bbox_btn").onclick = function () {
  bbox = null;
  clearCanvas();
  canvas.style.pointerEvents = "auto";
  drawing = false;
  this.disabled = true;
  document.getElementById("save_bbox_btn").disabled = true;
};

canvas.onmousedown = function (e) {
  drawing = true;
  const rect = canvas.getBoundingClientRect();
  startX = e.clientX - rect.left;
  startY = e.clientY - rect.top;
};

canvas.onmousemove = function (e) {
  if (!drawing) return;
  const rect = canvas.getBoundingClientRect();
  currentX = e.clientX - rect.left;
  currentY = e.clientY - rect.top;
  drawRect(startX, startY, currentX - startX, currentY - startY);
};

canvas.onmouseup = function (e) {
  drawing = false;
  const rect = canvas.getBoundingClientRect();
  currentX = e.clientX - rect.left;
  currentY = e.clientY - rect.top;
  bbox = {
    x: Math.min(startX, currentX),
    y: Math.min(startY, currentY),
    w: Math.abs(currentX - startX),
    h: Math.abs(currentY - startY),
  };
  drawRect(bbox.x, bbox.y, bbox.w, bbox.h);
  document.getElementById("save_bbox_btn").disabled = false;
};

document.getElementById("save_bbox_btn").onclick = function () {
  if (!bbox) return alert("No bounding box drawn!");
  const norm_bbox = {
    x: bbox.x / canvas.width,
    y: bbox.y / canvas.height,
    w: bbox.w / canvas.width,
    h: bbox.h / canvas.height,
  };

  fetch("/save_bbox", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(norm_bbox),
  })
    .then((response) => response.json())
    .then((data) => {
      alert(data.message);
      canvas.style.pointerEvents = "none";
      document.getElementById("draw_bbox_btn").disabled = false;
      this.disabled = true;
      clearCanvas();
    })
    .catch((err) => alert("Error saving bounding box: " + err));
};

document.getElementById("collection_section").querySelector("button").onclick =
  (e) => {
    e.preventDefault();
    const collectionStatus = document.getElementById("collection_status");
    collectionStatus.innerText = "⏳ Collecting frames, please wait...";

    fetch("/collect_frames", { method: "POST" })
      .then((res) => res.text())
      .then((msg) => {
        collectionStatus.innerHTML = `<span style="color: green;">${msg}</span>`;
      })
      .catch((err) => {
        collectionStatus.innerHTML = `<span style="color: red;">${err}</span>`;
      });
  };

function startFrameCollection() {
  const collectionStatus = document.getElementById("collection_status");
  collectionStatus.innerText = "⏳ Collecting frames, please wait...";

  fetch("/collect_frames", { method: "POST" })
    .then((res) => res.text())
    .then((msg) => {
      collectionStatus.innerHTML = `<span style="color: green;">${msg}</span>`;
    })
    .catch((err) => {
      collectionStatus.innerHTML = `<span style="color: red;">${err}</span>`;
    });
}

function stopFrameCollection() {
  const collectionStatus = document.getElementById("collection_status");
  collectionStatus.innerText = "⏳ Stopping frame collection...";

  fetch("/stop_collect_frames", { method: "POST" })
    .then((res) => res.text())
    .then((msg) => {
      collectionStatus.innerHTML = `<span style="color: green;">${msg}</span>`;
    })
    .catch((err) => {
      collectionStatus.innerHTML = `<span style="color: red;">${err}</span>`;
    });
}

const refImg = document.getElementById("ref_img");
const refStatus = document.getElementById("ref_status");
const startRefBtn = document.getElementById("start_ref_cam_btn");
const stopRefBtn = document.getElementById("stop_ref_cam_btn");
const captureRefBtn = document.getElementById("capture_ref_btn");

let refStreamActive = false;

startRefBtn.onclick = () => {
  refImg.src = "/ref_video_feed?t=" + new Date().getTime();
  refImg.style.display = "block";
  refStatus.innerText = "Camera started.";
  startRefBtn.disabled = true;
  stopRefBtn.disabled = false;
  captureRefBtn.disabled = false;
  refStreamActive = true;
};

stopRefBtn.onclick = () => {
  refImg.src = "";
  refImg.style.display = "none";
  refStatus.innerText = "Camera stopped.";
  startRefBtn.disabled = false;
  stopRefBtn.disabled = true;
  captureRefBtn.disabled = true;
  refStreamActive = false;
};

captureRefBtn.onclick = () => {
  if (!refStreamActive) {
    refStatus.innerText = "Camera not started.";
    return;
  }

  const canvas = document.createElement("canvas");
  canvas.width = refImg.width;
  canvas.height = refImg.height;
  const ctx = canvas.getContext("2d");

  ctx.drawImage(refImg, 0, 0, canvas.width, canvas.height);

  canvas.toBlob((blob) => {
    const formData = new FormData();
    formData.append("image", blob, "ref.png");

    fetch("/set_reference", {
      method: "POST",
      body: formData,
    })
      .then((response) => {
        if (!response.ok) throw new Error("Server failed to save reference");
        return response.text();
      })
      .then((msg) => {
        refStatus.innerHTML = `<span style="color: green;">${msg}</span>`;
      })
      .catch((err) => {
        refStatus.innerHTML = `<span style="color: red;">${err.message}</span>`;
      });
  }, "image/png");
};

async function submitStartApplication() {
  const password = document.getElementById("startPassword").value.trim();
  const formData = new FormData();
  formData.append("password", password);
  const loader = document.getElementById("loader");
  loader.style.display = "block";

  try {
    const response = await fetch("/start_application", {
      method: "POST",
      body: formData,
    });

    loader.style.display = "none";

    if (response.status === 200) {
      window.location.href = "/status_page";
    } else if (response.status === 401) {
      alert("Incorrect password. Please try again.");
    } else {
      const msg = await response.text();
      alert("Failed to start application: " + msg);
    }
  } catch (err) {
    loader.style.display = "none";
    alert("Error starting application: " + err.message);
  }
}

async function submitStopApplication() {
  const password = document.getElementById("stopPassword").value;
  const loader = document.getElementById("loader");
  loader.style.display = "block";

  const response = await fetch("/stop_application", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password: password }),
  });

  loader.style.display = "none";

  if (response.ok) {
    window.location.href = "/status_page";
  } else {
    alert("Incorrect password for stopping application.");
  }
}

function togglePassword(event, inputId, icon) {
  event.preventDefault();
  const input = document.getElementById(inputId);
  if (input.type === "password") {
    input.type = "text";
    icon.textContent = "🙈";
  } else {
    input.type = "password";
    icon.textContent = "👁️";
  }
}

function checkAppStatus() {
  fetch("/app_status")
    .then((response) => response.json())
    .then((data) => {
      const isRunning = data.status === "running";
      const startBtn = document.getElementById("startAppBtn");
      if (startBtn) {
        startBtn.disabled = isRunning;
        startBtn.style.opacity = isRunning ? "0.5" : "1";
      }
    })
    .catch((error) => console.error("Error checking app status:", error));
}

function fetchDetectionResult() {
  fetch("/get_detection_status")
    .then((res) => res.json())
    .then((data) => {
      document.getElementById("detected_count").innerText = `Detected Count: ${data.detected_count} / ${data.total_frames}`;
      document.getElementById("detection_status").innerText = `Status: ${data.status}`;
    })
    .catch((err) => {
      document.getElementById("detected_count").innerText = "Detected Count: --";
      document.getElementById("detection_status").innerText = "Status: No detection data available";
    });
}
