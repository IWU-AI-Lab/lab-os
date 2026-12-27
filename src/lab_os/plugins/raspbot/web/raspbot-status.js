const MOTION = {
  forward: "Forward", back: "Back", left: "Turning left", right: "Turning right", stick: "Driving",
  "forward-left": "Forward left", "forward-right": "Forward right",
  "strafe-left": "Sideways left", "strafe-right": "Sideways right",
  "back-left": "Back left", "back-right": "Back right",
};

export function raspbotMotion(status) {
  return status?.connected ? MOTION[status.moving] || "Stopped" : "Unavailable";
}

/** The Monitor's socket (role=monitor): onStatus(status | null); onMessage(m) gets the other messages
 * (labels), onOpen() each time it connects. url(path): the address for the page's robot (/web/robot-list.js).
 * onGone(m): there is no robot of that name, and it does not connect again. */
export function watchRaspbot(onStatus, { onMessage, onOpen, onGone, url = (path) => path } = {}) {
  let socket;
  function send(msg) {
    if (socket?.readyState !== WebSocket.OPEN) return false;
    socket.send(JSON.stringify(msg));
    return true;
  }
  function connect() {
    const scheme = location.protocol === "https:" ? "wss:" : "ws:";
    let gone = null;
    socket = new WebSocket(`${scheme}//${location.host}${url("/ws/raspbot?role=monitor")}`);
    socket.onopen = () => onOpen?.();
    socket.onmessage = (event) => {
      const m = JSON.parse(event.data);
      if (m.type === "raspbot_status") onStatus(m);
      else if (m.type === "no_robot") gone = m;
      else onMessage?.(m);
    };
    socket.onclose = () => {
      onStatus(null);
      if (gone) { onGone?.(gone); return; }
      setTimeout(connect, 2000);
    };
  }
  connect();
  return { send };
}

/** The Monitor page's card (issue #477): show(n), how many Raspbots are connected. */
export function watchCount(show) {
  watchRaspbot((status) => show((status?.robots || []).filter((r) => r.connected).length));
}
