document.addEventListener("submit", event => {
  const prompt = event.target.dataset.confirm;
  if (prompt && !window.confirm(prompt)) event.preventDefault();
});

const bulk = document.querySelector("#bulk-review");
if (bulk) {
  function updateSelection() {
    const count = document.querySelectorAll("[data-person]:checked").length;
    bulk.querySelector("[role=status]").textContent = count + " selected";
    bulk.querySelector("button").disabled = !count;
  }
  document.addEventListener("change", updateSelection);
  window.addEventListener("pageshow", updateSelection);
  updateSelection();
  bulk.onsubmit = () => {
    const names = [...document.querySelectorAll("[data-person]:checked")].map(input => input.dataset.person);
    if (!names.length) {
      window.alert("Select completed submissions first.");
      return false;
    }
    return window.confirm("Approve attendance for " + bulk.elements.date.value + " · " + names.join(", ") + "?");
  };
}

const timer = document.querySelector("[data-until]");
if (timer) {
  const deadline = Date.parse(timer.dataset.until);
  function updateTime() {
    const seconds = Math.ceil((deadline - Date.now()) / 1000);
    if (seconds <= 0) {
      timer.textContent = "Deadline reached. Refresh to check the current status.";
      return;
    }
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds / 60) % 60;
    timer.textContent = hours + "h " + minutes + "m " + seconds % 60 + "s left";
    window.setTimeout(updateTime,1000);
  }
  updateTime();
}

const form = document.querySelector("#capture");
if (form) {
  const camera = form.querySelector("#camera");
  const capture = form.querySelector(".primary");
  const video = form.querySelector("video");
  const status = form.querySelector("[role=status]");
  function stop() {
    video.srcObject?.getTracks().forEach(track => track.stop());
    capture.disabled = true;
    video.srcObject = null;
    video.hidden = true;
    camera.querySelector("span").textContent = "Open camera";
  }
  window.addEventListener("pagehide", stop);
  camera.onclick = async () => {
    if (video.srcObject) {
      stop();
      status.textContent = "";
      return;
    }
    camera.disabled = true;
    try {
      video.srcObject = await navigator.mediaDevices.getUserMedia({video:{facingMode:"user",width:{ideal:720}}});
      video.hidden = false;
      await video.play();
      camera.querySelector("span").textContent = "Close camera";
      status.textContent = "Position your face in the frame.";
      capture.disabled = false;
    } catch {
      stop();
      status.textContent = "Camera unavailable. Allow access on HTTPS or localhost, or ask Admin for a manual review.";
    } finally {
      camera.disabled = false;
    }
  };
  form.onsubmit = async event => {
    event.preventDefault();
    capture.disabled = true;
    camera.disabled = true;
    status.textContent = "Getting your location…";
    try {
      const {coords} = await new Promise((resolve,reject) =>
        navigator.geolocation.getCurrentPosition(resolve,reject,{enableHighAccuracy:true,timeout:18000,maximumAge:0}));
      if (!video.videoWidth || video.srcObject.getVideoTracks()[0].readyState !== "live") throw Error();
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext("2d").drawImage(video,0,0);
      const data = new FormData(form);
      const blob = await new Promise(resolve => canvas.toBlob(resolve,"image/jpeg",0.85));
      data.append("photo",blob,"selfie.jpg");
      for (const key of ["latitude","longitude","accuracy"]) data.append(key,coords[key].toFixed(7));
      const response = await fetch(form.action,{method:"POST",body:data});
      if (!response.ok || !response.redirected) throw Error();
      location.replace(response.url);
    } catch {
      status.textContent = "Could not confirm attendance. Check location permission and your connection, refresh to verify, or contact Admin.";
    } finally {
      camera.disabled = false;
      stop();
    }
  };
}

document.addEventListener("submit", event => {
  if (event.target.matches("[data-export]") && crypto.randomUUID) {
    event.target.elements.token.value = crypto.randomUUID();
  }
});

document.querySelectorAll("details.account, details.exports").forEach(menu => {
  document.addEventListener("click", event => {
    if (!menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && menu.open) {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
});

const drawer = document.getElementById("menu");
if (drawer) {
  const compact = matchMedia("(max-width: 60rem)");
  const sidebar = document.getElementById("sidebar");
  const header = document.querySelector("header");
  const opener = document.getElementById("open-menu");
  function arrangeNavigation() {
    if (compact.matches) {
      drawer.append(sidebar);
    } else {
      drawer.close();
      header.before(sidebar);
    }
    arrangeFilters();
  }
  function arrangeFilters() {
    document.querySelectorAll("details.filters, details.review-filters").forEach(filters => {
      filters.open = !compact.matches;
    });
  }
  arrangeNavigation();
  compact.addEventListener("change", arrangeNavigation);
  document.addEventListener("htmx:afterSwap", arrangeFilters);
  opener.onclick = () => {
    drawer.showModal();
    sidebar.querySelector("[aria-current]")?.scrollIntoView({block: "nearest"});
  };
  document.getElementById("close-menu").onclick = () => drawer.close();
  drawer.addEventListener("click", event => {
    if (event.target.closest("a") || event.clientX > drawer.getBoundingClientRect().right) {
      drawer.close();
    }
  });
}

document.addEventListener("click", event => {
  const toggle = event.target.closest(".tools button[aria-controls]");
  if (!toggle) return;
  const panel = document.getElementById(toggle.getAttribute("aria-controls"));
  panel.hidden = !panel.hidden;
  toggle.setAttribute("aria-expanded", String(!panel.hidden));
  if (!panel.hidden) panel.querySelector("input:not([type=hidden]),select")?.focus();
});

document.querySelectorAll(".credential .reveal").forEach(button => {
  const input = document.getElementById(button.getAttribute("aria-controls"));
  function reveal(visible) {
    input.type = visible ? "text" : "password";
    button.setAttribute("aria-pressed", String(visible));
    button.title = visible ? "Hide password" : "Show password";
  }
  button.hidden = false;
  reveal(false);
  button.addEventListener("click", () => reveal(input.type === "password"));
  window.addEventListener("pagehide", () => reveal(false));
});
