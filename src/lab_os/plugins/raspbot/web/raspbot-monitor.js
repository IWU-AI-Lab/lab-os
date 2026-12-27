import { labelsSwitch } from "/web/object-labels.js";
import { raspbotMotion, watchRaspbot } from "/plugins/raspbot/raspbot-status.js";
import { robotList } from "/web/robot-list.js";
import { stopButton } from "/web/stops.js";

const $ = (id) => document.getElementById(id);
const unavailable = "Unavailable";
const image = $("camera");
const placeholder = $("camera-status");
let latest, model, retryAt = 0, robot = "";
const list = robotList($("robot-list")); // more than one Raspbot (issue #781)
const stopUi = stopButton($("stop"), () => (robot ? [robot] : []));

import("/plugins/raspbot/raspbot-view.js")
  .then(({ createRaspbotView }) => createRaspbotView($("raspbot-model")))
  .then((view) => { model = view; view.update(latest); })
  .catch(() => { $("raspbot-model").hidden = true; $("model-error").hidden = false; });

image.onload = () => { image.hidden = false; placeholder.hidden = true; };
image.onerror = () => {
  image.removeAttribute("src");
  image.hidden = true;
  placeholder.hidden = false;
  placeholder.textContent = "The camera does not answer.";
  retryAt = Date.now() + 2000;
};

function showCamera(status) {
  document.querySelector(".monitor-body").classList.toggle("no-camera", !(status?.connected && status.camera));
  if (status?.connected && status.camera) {
    if (!image.hasAttribute("src") && Date.now() >= retryAt) {
      image.src = list.url(`/api/raspbot/camera.mjpg?t=${Date.now()}`);
    }
    return;
  }
  image.removeAttribute("src");
  image.hidden = true;
  placeholder.hidden = false;
  placeholder.textContent = status?.fake ? "The fake Raspbot has no camera." : "No camera picture.";
}

function show(status) {
  latest = status;
  if (status) list.show(status.robots, status.name);
  if (status?.name && status.name !== robot) { robot = status.name; stopUi.show(); }
  model?.update(status);
  showCamera(status);
  const live = status?.connected;
  const state = $("state");
  state.textContent = !status ? "Brain not reachable" : !live ? "Not connected" : status.fake ? "Fake Raspbot" : "Connected";
  state.className = `pill ${!live ? "bad" : status.fake ? "off" : "on"}`;
  $("name").textContent = status?.name && !status.fake ? status.name : "Raspbot";
  $("control").textContent = live ? { free: "Free", other: "Another controller" }[status.control] || unavailable : unavailable;
  $("motion").textContent = raspbotMotion(status);
  $("speed").textContent = live ? `${Math.round(status.speed * 100)}%` : unavailable;
  $("pan").textContent = live && status.pan_deg != null ? `${status.pan_deg}°` : unavailable;
  $("tilt").textContent = live && status.tilt_deg != null ? `${status.tilt_deg}°` : unavailable;
  $("distance").textContent = live && status.distance_mm != null ? `${status.distance_mm / 10} cm` : unavailable;
  $("labels-btn").disabled = !(live && status.camera);
}

// Labels (quick job 128): the brain finds the objects in the camera's picture; this page draws the boxes.
let labels;
const link = watchRaspbot(show, { url: list.url, onMessage: (m) => m.type === "labels" && labels?.message(m), onOpen: () => labels?.reconnect(), onGone: (m) => {
  list.show(m.robots, "");
  $("state").textContent = "No robot";
  placeholder.textContent = m.message;
} });
labels = labelsSwitch({
  button: $("labels-btn"), canvas: $("labels"), img: image, send: link.send, status: () => latest,
  say: (text) => { $("labels-msg").textContent = text; },
});
