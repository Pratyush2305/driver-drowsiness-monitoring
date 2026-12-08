// Face drawing shared by the live camera overlay and the replay schematic.

const W = 640, H = 480;

/** Same geometry as the backend's SyntheticProvider, so replays look like the data they came from. */
export function schematicPoints(ear, mar, dHead) {
  const cx = W / 2, cy = H / 2 - 20, eyeY = cy - 10, eyeW = 34, v = (ear ?? 0.3) * eyeW;
  const n = (x, y) => [x / W, y / H];
  const eye = (xo, xi) => {
    const s = xi - xo;
    return [n(xo, eyeY), n(xo + s * 0.35, eyeY - v / 2), n(xo + s * 0.65, eyeY - v / 2), n(xi, eyeY), n(xo + s * 0.65, eyeY + v / 2), n(xo + s * 0.35, eyeY + v / 2)];
  };
  const my = cy + 85, mw = 56, mh = (mar ?? 0.1) * mw / 2;
  return {
    left_eye: eye(cx - 70, cx - 36),
    right_eye: eye(cx + 70, cx + 36),
    mouth: [n(cx - mw / 2, my), n(cx, my - mh), n(cx + mw / 2, my), n(cx, my + mh)],
    nose: n(cx, eyeY + (dHead ?? 60)),
    box: [(cx - 95) / W, (cy - 105) / H, (cx + 95) / W, (cy + 145) / H],
  };
}

const COLORS = { NORMAL: "#62d6a0", WARNING: "#ffb347", CRITICAL: "#ff5d5d" };
export const levelColor = (level) => COLORS[level] || COLORS.NORMAL;

export function drawOverlay(ctx, p, level, { mirror = false, mesh = null, schematic = false } = {}) {
  const color = levelColor(level);
  const X = (x) => (mirror ? 1 - x : x) * W;
  const Y = (y) => y * H;

  if (schematic) {
    const [x0, y0, x1, y1] = p.box;
    ctx.strokeStyle = "#314449"; ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.ellipse(((X(x0) + X(x1)) / 2), (Y(y0) + Y(y1)) / 2, Math.abs(X(x1) - X(x0)) / 2, (Y(y1) - Y(y0)) / 2, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  if (mesh) {
    ctx.fillStyle = "rgba(220,232,228,0.35)";
    for (const [x, y] of mesh) ctx.fillRect(X(x) - 1, Y(y) - 1, 2, 2);
  }
  ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 2;
  for (const eye of [p.left_eye, p.right_eye]) {
    ctx.beginPath();
    // outline order: p1 -> p2 -> p3 -> p4 -> p5 -> p6 -> close
    eye.forEach(([x, y], i) => (i ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))));
    ctx.closePath(); ctx.stroke();
    for (const [x, y] of eye) { ctx.beginPath(); ctx.arc(X(x), Y(y), 2.5, 0, Math.PI * 2); ctx.fill(); }
  }
  ctx.beginPath();
  p.mouth.forEach(([x, y], i) => (i ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))));
  ctx.closePath(); ctx.stroke();
  ctx.fillStyle = "#dce8e4";
  ctx.beginPath(); ctx.arc(X(p.nose[0]), Y(p.nose[1]), 4, 0, Math.PI * 2); ctx.fill();
}

export const FRAME = { W, H };
