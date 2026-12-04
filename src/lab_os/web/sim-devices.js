// A fake screen's microphone and speaker (the Simulation page, issue #564). The hub runs here inside a fake
// screen's tab (/simulation/screen), which says in `parent.LAB_OS_SIM` whether the fake device's microphone and
// speaker are plugged in. An unplugged microphone: the browser lists no microphone and gives none, so the hub
// acts as on a device without one (voice.js counts the microphones). An unplugged speaker: every sound of the
// hub plays at volume 0. Anywhere else (no fake screen around the page) this does nothing.
(() => {
  let sim = null;
  try {
    sim = window.parent !== window ? window.parent.LAB_OS_SIM || null : null;
  } catch {
    return; // another origin around the page: not a fake screen
  }
  if (!sim) return;
  const md = navigator.mediaDevices;
  if (md) {
    const list = md.enumerateDevices?.bind(md), take = md.getUserMedia?.bind(md);
    md.enumerateDevices = async () => {
      const all = list ? await list() : [];
      return sim.mic ? all : all.filter((d) => d.kind !== "audioinput");
    };
    md.getUserMedia = async (want) => {
      if (want?.audio && !sim.mic) throw new DOMException("No microphone is plugged in.", "NotFoundError");
      const stream = await take(want);
      sim.streams.add(stream);
      return stream;
    };
    sim.mediaDevices.add(md);  // the fake screen tells it "devicechange" when the switch changes
  }
  const AC = window.AudioContext;
  if (AC) {
    // every sound goes through one more gain: 1 with the speaker, 0 without
    window.AudioContext = class extends AC {
      constructor(...args) {
        super(...args);
        this.simOut = super.createGain();
        this.simOut.gain.value = sim.speaker ? 1 : 0;
        this.simOut.connect(super.destination);
        sim.gains.add(this.simOut);
      }
      get destination() {
        return this.simOut;
      }
    };
    window.webkitAudioContext = window.AudioContext;
  }
})();
