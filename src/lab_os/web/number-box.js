// A number box whose number the brain keeps (Max Speed, issue #665). It shows the brain's number, and sends a
// new one when the person is done with it: Enter, Tab, a click elsewhere, or the box's own arrows.

const SETTLE_MS = 600; // after a send, an older number from the brain can still be on its way

/** send(number) gets the new number. Returns { show(number) }: the brain's number now (not while a person types). */
export function numberBox(input, send, now = () => performance.now()) {
  let typing = false, sentAt = -Infinity;
  input.addEventListener("input", () => { typing = true; });
  input.addEventListener("blur", () => { typing = false; });
  input.addEventListener("change", () => {
    typing = false;
    if (input.value === "") return; // show() puts the brain's number back
    sentAt = now();
    send(Number(input.value));
  });
  input.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault(); // in a form (AI Control's Task panel), Enter would press Start
    input.blur(); // a changed number is sent (change)
  });
  return {
    show(number) {
      if (!typing && now() - sentAt > SETTLE_MS && input.value !== String(number)) input.value = number;
    },
  };
}
