// 변신 구간의 GPU 효과 (레퍼런스: apekon.com의 '삼각형이 떠나며 흰 화면이 열리는' 전환을 분석해 새로 작성).
// 1) AI 사이트가 어두워지며 한 변 30 CSS px의 흑연색 삼각형 면이 화면을 덮는다 (uWave)
// 2) 가운데서 경계가 퍼진다 (uBurst)
// 3) 경계 뒤 띠(폭 0.46) 안에서 삼각형이 제각각 하얘지며 자기 중심으로 오그라들고, 깜빡이고, 맥동한다.
//    띠 근처에서는 빨강·초록·파랑이 어긋나 무지개빛으로 갈라진다. 떠난 자리는 투명 → 아래 흰 화면이 보인다.
import { createQuad, NOISE } from "./gl-quad.ts";

const FRAG = `
precision highp float;
varying vec2 vUv;
uniform vec2 uRes;
uniform float uDpr;
uniform float uTime;
uniform float uWave;
uniform float uBurst;
${NOISE}

// ── 화면에 고정된 삼각형 면과 퍼지는 경계 ─────────────────
const float SIDE = 30.0;

// CSS px 점 q가 든 삼각형: 칸(id), 무게중심(c, CSS px), 무게중심 좌표(b, 꼭짓점 셋에 대한 몫)
void triAt(vec2 q, out vec3 id, out vec2 c, out vec3 b) {
  vec2 s = vec2(q.x - q.y * 0.57735, q.y * 1.1547) / SIDE;
  vec2 cell = floor(s);
  vec2 f = fract(s);
  float up = step(1.0, f.x + f.y);
  b = up < 0.5 ? vec3(1.0 - f.x - f.y, f.x, f.y) : vec3(f.x + f.y - 1.0, 1.0 - f.y, 1.0 - f.x);
  vec2 sc = cell + (up < 0.5 ? vec2(1.0 / 3.0) : vec2(2.0 / 3.0));
  c = vec2(sc.x + sc.y * 0.5, sc.y * 0.8660254) * SIDE;
  id = vec3(cell, up);
}

// 점 q의 삼각형이 그 자리에서 보이는 정도(x)와 밝기(y). 떠나는 중이면 오그라들고 하얘진다
vec2 shard(vec2 q, vec2 centre, vec2 halfSize, float front, float t) {
  vec3 id; vec2 c; vec3 b;
  triAt(q, id, c, b);
  vec2 k = id.xy + id.z * 17.0;
  float n = length((c - centre) / halfSize) / 1.4142 * 0.82 + (noise(id.xy * 0.3) * 0.7 + hash(k) * 0.3) * 0.18;
  float life = clamp((front - n) / 0.46, 0.0, 1.0);
  float whole = 1.0 - clamp((life - 0.3 * hash(k + 7.3)) / 0.7, 0.0, 1.0); // 1 그대로 ~ 0 떠남
  float gone = 1.0 - whole;
  float pulse = 0.5 + 0.5 * sin(t * (2.5 + 2.5 * hash(k + 1.9)) + 6.2832 * hash(k + 8.3));
  float size = (1.0 - gone * gone * gone) * (1.0 - gone * 0.8 * pulse);
  float twinkle = 1.0 - gone * (0.5 + 0.5 * sin(t * (5.0 + 4.0 * hash(k + 3.7)) + 6.2832 * hash(k + 5.9)));
  if (size <= 0.001) return vec2(0.0);
  vec3 bs = 1.0 / 3.0 + (b - 1.0 / 3.0) / size; // 무게중심을 기준으로 size만큼 줄인 삼각형 안의 위치
  float inner = min(bs.x, min(bs.y, bs.z));
  if (inner < (whole > 0.999 ? -0.03 : 0.0)) return vec2(0.0); // 그대로인 삼각형끼리는 틈 없이 붙인다
  float edge = 1.0 - smoothstep(0.0, 1.1, inner * SIDE * 0.866 * size * uDpr);
  // 흑연색 면: 거의 검고, 배경 주름의 빛줄기(대각선) 위에서만 삼각형마다 기운 만큼 밝아진다
  vec2 pc = (c / (uRes / uDpr) - 0.5) * vec2(uRes.x / uRes.y, 1.0) * 2.0;
  float fold = dot(pc, vec2(0.82, 0.57)) + 0.3 * sin(pc.y * 1.8 - pc.x * 0.5 + t * 0.06);
  float streak = pow(0.5 + 0.5 * sin(fold * 4.4 + t * 0.06), 6.0);
  vec3 nrm = normalize(vec3(hash(k + 2.1) - 0.5, hash(k + 4.4) - 0.5, 1.6));
  float lit = pow(max(dot(nrm, normalize(vec3(-0.45, 0.6, 1.0))), 0.0), 10.0) * streak;
  float face = 0.03 + 0.2 * lit;
  float body = mix(0.97, face, smoothstep(0.35, 0.65, whole)); // 떠나기 시작하면 흑연색에서 흰색으로 또렷하게 바뀐다
  float ink = mix(0.1, 0.035 + 0.3 * lit, whole); // 테두리: 떠나는 것은 짙게, 남은 것은 빛줄기 위에서만 밝게
  return vec2(twinkle, mix(body, ink, edge));
}

void main() {
  float t = uTime * 0.001;
  vec2 css = uRes / uDpr;
  vec2 q = vUv * css;
  vec2 centre = css * 0.5;
  vec2 halfSize = css * 0.5;

  // 뒤의 AI 사이트를 어둡게 덮고(premultiplied 검정), 그 위로 삼각형 면이 깔린다
  vec4 col = vec4(0.0, 0.0, 0.0, smoothstep(0.0, 0.6, uWave) * 0.92);
  float cover = smoothstep(0.45, 1.0, uWave);
  if (cover > 0.0) {
    float front = uBurst * 1.55 - 0.05;
    vec2 g = shard(q, centre, halfSize, front, t);
    // 떠나기 시작하는 바깥 가장자리에서만 빨강·파랑을 어긋나게 다시 계산한다 (밀려난 무지개빛)
    float d = length((q - centre) / halfSize) / 1.4142 * 0.82;
    float near = 1.0 - smoothstep(0.0, 0.1, abs(front - 0.12 - d)); // 삼각형마다 더해지는 흔들림(평균 +0.09)만큼 안쪽
    float off = 9.0 * near * step(0.001, uBurst);
    vec2 dir = normalize(q - centre + 0.001);
    vec2 gr = g;
    vec2 gb = g;
    if (off > 0.05) {
      gr = shard(q - dir * off, centre, halfSize, front, t);
      gb = shard(q + dir * off, centre, halfSize, front, t);
    }
    float a = max(g.x, max(gr.x, gb.x));
    vec3 rgb = vec3(gr.y * gr.x, g.y * g.x, gb.y * gb.x); // premultiplied
    col = mix(col, vec4(rgb, a), cover);
  }

  gl_FragColor = clamp(col, 0.0, 1.0);
}`;

export const createBurst = (canvas: HTMLCanvasElement) => createQuad(canvas, FRAG);
