// AI Control's two Moves facts (issue #695). Before, one chip said "Allowed here" when Robots May
// Move was on, and on a phone without May drive it looked as if the phone could drive. Now two chips:
// Robots (Robots May Move, ⚙ → Robots) and this screen (May drive, from the Command Center).
// Each gives [words, pill kind] for setPill.

export function movesStatus(motionAllowed, mayDrive) {
  return {
    robots: motionAllowed ? ["Permits moves", "on"] : ["No moves", "warn"],
    screen: mayDrive ? ["May drive", "on"] : ["View only", "warn"],
  };
}
