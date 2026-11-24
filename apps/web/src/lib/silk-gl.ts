// 비단 주름 배경 (레퍼런스: apekon.com 배경 셰이더의 원리를 따라 새로 작성).
// 대각선으로 접힌 주름 높이장 → 기울기로 법선 → 마우스 쪽으로 기우는 넓은 반사광 + 날카로운 가장자리 빛 + 위쪽 광택.
// uInvert 0: 거의 검은 바탕에 회색 빛, 1: 그 음화 (흰 바탕에 옅은 회색 주름).
// 화면 가장자리로 갈수록 빨강·파랑을 조금 어긋나게 계산해 렌즈처럼 무지개빛이 돈다.
import { createQuad, NOISE } from "./gl-quad.ts";

const FRAG = `
precision highp float;
varying vec2 vUv;
uniform vec2 uRes;
uniform float uTime;
uniform float uBright;  // 0~1 나타나는 정도
uniform float uInvert;  // 0 검정, 1 흰 음화
uniform float uPx;      // 마우스 (0~1)
uniform float uPy;
${NOISE}

float heightAt(vec2 p, float t) {
  float drift = t * 0.06;
  p += 0.12 * vec2(sin(p.y * 2.0 + drift), cos(p.x * 1.6 - drift));
  vec2 hand = (vec2(uPx, uPy) - 0.5) * vec2(uRes.x / uRes.y, 1.0) * 2.0;
  float bump = exp(-dot(p - hand, p - hand) * 1.7) * 0.16;
  float fold = dot(p, vec2(0.82, 0.57)) + 0.3 * sin(p.y * 1.8 - p.x * 0.5 + drift);
  return sin(fold * 4.4 + drift) * 0.22 + sin(fold * 8.9 - drift * 0.6) * 0.045 + bump;
}

float lightAt(vec2 uv, float t) {
  vec2 p = (uv - 0.5) * vec2(uRes.x / uRes.y, 1.0) * 2.0;
  float h = heightAt(p, t);
  float e = 0.006;
  vec3 n = normalize(vec3((h - heightAt(p + vec2(e, 0.0), t)) / e, (h - heightAt(p + vec2(0.0, e), t)) / e, 1.0));
  vec3 r = reflect(vec3(0.0, 0.0, -1.0), n);
  vec3 key = normalize(vec3((uPx - 0.5) * 1.4 - 0.5, (uPy - 0.5) * 0.6 + 0.8, 1.0));
  float broad = pow(max(dot(r, key), 0.0), 12.0);
  float rim = pow(max(dot(r, normalize(vec3(-0.8, 0.3, 0.7))), 0.0), 60.0);
  float sheen = smoothstep(0.6, 0.92, r.y) * 0.12;
  float vig = 1.0 - smoothstep(0.2, 1.15, length((uv - 0.5) * vec2(1.0, 0.8)));
  float band = 1.0 - 0.5 * exp(-pow((uv.y - 0.5) * 5.0, 2.0));
  return (broad * 0.65 + rim * 0.25 + sheen) * vig * band;
}

void main() {
  float t = uTime * 0.001;
  vec2 c = vUv - 0.5;
  vec2 ca = c * 0.006 * length(c); // 가장자리일수록 커지는 색 어긋남
  vec3 L = vec3(lightAt(vUv + ca, t), lightAt(vUv, t), lightAt(vUv - ca, t));
  vec3 dark = vec3(0.035, 0.036, 0.038) + vec3(0.18, 0.18, 0.175) * L * 1.6;
  vec3 light = vec3(1.0) - vec3(0.16, 0.16, 0.155) * L * 1.6;
  vec3 col = mix(dark, light, uInvert);
  vec3 base = mix(vec3(0.0), vec3(1.0), uInvert);
  gl_FragColor = vec4(mix(base, col, uBright), 1.0);
}`;

export const createSilk = (canvas: HTMLCanvasElement) => createQuad(canvas, FRAG, 1);
