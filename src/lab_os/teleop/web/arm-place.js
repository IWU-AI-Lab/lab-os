// Where Y puts the 3D arms in the headset (xr.js, issue #609): in front of where you stand and look now,
// a little below your eyes, turned to face the same way as you. With two arms, both side by side,
// LEFT_GAP_M apart. Only the 3D arms move; the real arms do not. No imports, so tests run it with node.
export const AHEAD_M = 0.5; // the 3D arm's base this far in front of your eyes (level, not down your gaze)
export const BELOW_M = 0.45; // and this far below them: you look down at it, as at an arm on a table
export const LEFT_GAP_M = 0.4; // two arms: the left 3D arm is this far to the left of the right one

/** Your heading around the vertical (radians; 0 = looking along -z) from the head's quaternion [x, y, z, w]. */
export function headingOf([x, y, z, w]) {
  return Math.atan2(2 * (x * z + w * y), 1 - 2 * (x * x + y * y));
}

/** Two arms: the left 3D arm's place, LEFT_GAP_M to the right arm's left (turned with it). */
export function leftOf(right) {
  return {
    x: right.x - LEFT_GAP_M * Math.cos(right.yaw),
    y: right.y,
    z: right.z + LEFT_GAP_M * Math.sin(right.yaw),
    yaw: right.yaw,
  };
}

/**
 * The 3D arms' places ({x, y, z, yaw}: from the spot where place 0 puts the arm's base, `base`)
 * in front of the head (`head`: {pos: [x, y, z], quat: [x, y, z, w]}, in the same space as `base`).
 * `both`: two arms, so the pair is centred in front of you; else the one 3D arm is.
 */
export function inFront(head, base, both) {
  const yaw = headingOf(head.quat);
  const fx = -Math.sin(yaw), fz = -Math.cos(yaw); // forward, level
  const rx = Math.cos(yaw), rz = -Math.sin(yaw); // to your right
  const side = both ? LEFT_GAP_M / 2 : 0;
  const right = {
    x: head.pos[0] + AHEAD_M * fx + side * rx - base[0],
    y: head.pos[1] - BELOW_M - base[1],
    z: head.pos[2] + AHEAD_M * fz + side * rz - base[2],
    yaw,
  };
  return { right, left: leftOf(right) };
}
