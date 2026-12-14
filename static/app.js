document.addEventListener("submit", event => {
  const prompt = event.target.dataset.confirm;
  if (prompt && !window.confirm(prompt)) event.preventDefault();
});

const form = document.querySelector("#capture");
if (form) {
  const camera = form.querySelector("#camera");
  const capture = form.querySelector(".primary");
  const video = form.querySelector("video");
  const status = form.querySelector("[role=status]");
  function stop() {
    video.srcObject?.getTracks().forEach(track => track.stop());
    capture.disabled = true;
    video.hidden = true;
  }
  window.addEventListener("pagehide", stop);
  camera.onclick = async () => {
    stop();
    try {
      video.srcObject = await navigator.mediaDevices.getUserMedia({video:{facingMode:"user",width:{ideal:720}}});
      video.hidden = false;
      await video.play();
      status.textContent = "Position your face in the frame.";
      capture.disabled = false;
    } catch {
      status.textContent = "Camera unavailable. Allow access on HTTPS or localhost, or ask Admin for a manual review.";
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
