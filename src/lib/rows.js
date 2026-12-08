// Timeline rows share one layout between the backend export and the live stream:
// [t, ear, mar, d_head, score, level, flags, ear_th, d_th, face]
export const COL = { T: 0, EAR: 1, MAR: 2, D: 3, SCORE: 4, LEVEL: 5, FLAGS: 6, EAR_TH: 7, D_TH: 8, FACE: 9 };
export const LEVELS = ["NORMAL", "WARNING", "CRITICAL"];
export const FLAG = { eye: 1, head: 2, yawn: 4 };

export const fmt = (v, d = 2) => (v === null || v === undefined ? "–" : Number(v).toFixed(d));
export const clock = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** Live backend result -> timeline row. */
export function resultToRow(r) {
  const flags = (r.flags.eye ? FLAG.eye : 0) | (r.flags.head ? FLAG.head : 0) | (r.flags.yawn ? FLAG.yawn : 0);
  return [r.t, r.ear, r.mar, r.d_head, r.score, LEVELS.indexOf(r.level), flags, r.ear_th, r.d_th, r.face_detected ? 1 : 0];
}

/** Timeline row -> the same shape the live endpoint returns (without landmarks). */
export function rowToResult(row, calibrationS, marTh) {
  const f = row[COL.FLAGS];
  return {
    t: row[COL.T], face_detected: !!row[COL.FACE], ear: row[COL.EAR], mar: row[COL.MAR], d_head: row[COL.D],
    score: row[COL.SCORE], level: LEVELS[row[COL.LEVEL]], ear_th: row[COL.EAR_TH], d_th: row[COL.D_TH], mar_th: marTh,
    flags: { eye: !!(f & FLAG.eye), head: !!(f & FLAG.head), yawn: !!(f & FLAG.yawn) },
    calibrating: row[COL.T] < calibrationS, calibration_progress: Math.min(1, row[COL.T] / calibrationS),
    points: null,
  };
}
