// The README banner: a little lander brings an offer down. A pixelfx effect (MIT, https://github.com/patch-gg/pixelfx).
// Render: copy to <pixelfx>/src/fx/joblander/banner.js, then  node tools/render.mjs joblander/banner --gif --scale 3
import { TAU, cycle, ease, hex, rand, seg } from "../../core/index.js";

export const meta = {
  name: "Joblander banner", desc: "A lander sets down with a matching offer.", tags: ["ui"],
  size: [320, 112], origin: [0, 0], duration: 6, loop: true, fps: 20, bg: "black", options: { seed: 1 },
};

const C = Object.fromEntries(Object.entries({
  sky0: "#12060f", sky1: "#1c0a18", sky2: "#2a0f22", ground: "#3a1430", rim: "#87003c", crater: "#250c20",
  pink: "#ff91ac", blush: "#ffc4d2", white: "#fff6f8", shade: "#c9a3b2", steel: "#6d4560", ink: "#2a0f22",
  flame: "#ffb24d", hot: "#fff1b8", dust: "#8a5a76",
}).map(([k, v]) => [k, hex(v)]));

const PAD = { x: 262, y: 94 };

function stars(p, t) {
  for (let i = 0; i < 70; i++) {
    const x = Math.floor(rand(i, 1) * 320), y = Math.floor(rand(i, 2) * 80);
    const k = 0.5 + 0.5 * Math.sin(TAU * ((t / 6) * (1 + (i % 3)) + rand(i, 3)));
    p.px(x, y, k > 0.75 ? C.white : C.steel);
    if (i % 17 === 0 && k > 0.85) {
      p.px(x - 1, y, C.shade); p.px(x + 1, y, C.shade); p.px(x, y - 1, C.shade); p.px(x, y + 1, C.shade);
      p.glow(x, y, 5, C.blush, 0.25);
    }
  }
}

/** Where the lander's feet are: down, wait, up and out of sight. */
function height(t) {
  if (t < 2) return PAD.y - (1 - ease.outCubic(seg(t, 0, 2))) * 110;
  if (t < 4.4) return PAD.y;
  return PAD.y - ease.inCubic(seg(t, 4.4, 5.6)) * 130;
}

function lander(p, x, y, t) {
  if (t < 1.95 || t > 4.3) {
    const flick = rand(Math.floor(t * 20), 5);
    const len = 9 + flick * 7;
    p.tri(x - 4, y - 7, x + 4, y - 7, x + (flick - 0.5) * 3, y - 7 + len, C.flame);
    p.tri(x - 2, y - 7, x + 2, y - 7, x, y - 7 + len * 0.6, C.hot);
    p.glow(x, y - 3, 22, C.flame, 0.5);
  }
  p.line(x - 7, y - 10, x - 11, y - 1, C.shade); p.line(x + 7, y - 10, x + 11, y - 1, C.steel);
  p.rect(x - 13, y - 1, 5, 1, C.shade); p.rect(x + 9, y - 1, 5, 1, C.shade);
  p.rect(x - 4, y - 9, 9, 3, C.steel); // nozzle
  p.ellipse(x, y - 20, 10, 12, C.white);
  p.rect(x - 10, y - 17, 21, 7, C.white);
  p.rect(x + 5, y - 27, 4, 18, C.shade); // right side in shadow
  p.rect(x - 10, y - 13, 21, 3, C.pink);
  p.ellipse(x - 1, y - 21, 5, 5, C.rim);
  p.ellipse(x - 1, y - 21, 3.5, 3.5, C.ink);
  p.px(x - 3, y - 23, C.blush); p.px(x - 2, y - 23, C.blush);
  p.line(x, y - 32, x, y - 36, C.shade);
  const blink = Math.floor(t * 4) % 2 === 0;
  p.px(x, y - 37, blink ? C.pink : C.rim);
  if (blink) p.glow(x, y - 37, 6, C.pink, 0.6);
}

function dust(p, t) {
  for (const [t0, strength] of [[1.75, 1], [4.4, 0.7]]) {
    const u = seg(t, t0, t0 + 1.2);
    if (u <= 0 || u >= 1) continue;
    for (let i = 0; i < 18; i++) {
      const side = i % 2 ? 1 : -1;
      const x = PAD.x + side * (8 + ease.outQuart(u) * (16 + rand(i, 8) * 34) * strength);
      const y = PAD.y - 1 - rand(i, 9) * 9 * Math.sin(Math.PI * Math.min(1, u * 1.2));
      p.disc(x, y, (1.5 + rand(i, 10) * 3) * (1 - u * 0.5), C.dust, 0.75 * (1 - u));
    }
  }
}

/** The good news: a card that pops out of the lander while it rests. */
function card(p, t) {
  const u = seg(t, 2.25, 2.6), gone = seg(t, 4.0, 4.3);
  if (u <= 0 || gone >= 1) return;
  const w = Math.round(46 * ease.outBack(u)), h = 24, x = PAD.x - 50, y = Math.round(PAD.y - 58 + gone * 6);
  p.rect(x - w / 2 - 1, y - 1, w + 2, h + 2, C.rim, 1 - gone);
  p.rect(x - w / 2, y, w, h, C.white, 1 - gone);
  p.tri(x + 14, y + h, x + 22, y + h, x + 28, y + h + 7, C.white);
  if (u < 1) return;
  p.text("MATCH", x, y + 4, C.rim, { align: "center", a: 1 - gone });
  p.text("92", x, y + 11, C.ink, { align: "center", font: "big", a: 1 - gone });
  p.glow(x, y + 12, 34, C.pink, 0.3 * (1 - gone));
}

export function draw(p, t) {
  p.rect(0, 0, 320, 40, C.sky0);
  p.rect(0, 40, 320, 30, C.sky1);
  p.rect(0, 70, 320, 42, C.sky2);
  for (let i = 0; i < 10; i++) { // dithered steps between the bands of sky
    p.rect(0, 35 + i, 320, 1, C.sky1, i / 10);
    p.rect(0, 65 + i, 320, 1, C.sky2, i / 10);
  }
  stars(p, t);
  p.glow(PAD.x, 40, 70, C.rim, 0.35);

  p.ellipse(160, 172, 300, 80, C.rim); // the horizon
  p.ellipse(160, 174, 300, 80, C.ground);
  for (let i = 0; i < 12; i++) {
    p.ellipse(rand(i, 21) * 320, 100 + rand(i, 22) * 10, 3 + rand(i, 23) * 6, 1.5, C.crater);
  }
  p.rect(PAD.x - 24, PAD.y, 48, 3, C.steel);
  p.rect(PAD.x - 24, PAD.y, 48, 1, C.shade);
  for (const side of [-20, 0, 20]) {
    p.px(PAD.x + side, PAD.y + 1, C.pink);
    p.glow(PAD.x + side, PAD.y + 1, 5, C.pink, 0.35 + 0.25 * Math.sin(TAU * t + side));
  }

  // offers drifting by, waiting to be checked
  cycle(t, 6, 5, 4, 6, (age, life, r) => {
    const x = -10 + (age / life) * 340, y = 68 + r.next() * 10 + Math.sin(TAU * (age / 3)) * 2;
    if (x > 150 && x < 310) return;
    p.rect(x, y, 9, 11, C.steel);
    p.rect(x + 2, y + 2, 5, 1, C.blush); p.rect(x + 2, y + 5, 4, 1, C.shade); p.rect(x + 2, y + 7, 5, 1, C.shade);
  });

  p.text("JOBLANDER", 16, 18, C.pink, { font: "big", scale: 3, shadow: C.rim });
  p.text("YOUR JOB HUNT AGENT. ALWAYS ON.", 17, 46, C.white, {});

  dust(p, t);
  if (t < 5.6) lander(p, PAD.x, Math.round(height(t)), t);
  card(p, t);
}
