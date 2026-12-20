"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api.ts";
import { ANCHOR_STYLES, ANCHORS } from "@/lib/anchors.ts";
import { normalizeUrl } from "@/lib/input.ts";
import {
  allowedStrengths,
  ATTRS,
  checkShots,
  clampStrength,
  DENSITY,
  FONT_CLASS,
  RADIUS,
  SHADOW,
  type RefAttr,
  type Strength,
  type StyleDna,
  type StyleDnaOut,
} from "@/lib/reference.ts";
import { useJob } from "@/lib/use-job.ts";
import { FileDrop } from "./file-drop";
import { StageSection } from "./landing/stage";
import { Button, ErrorBox, inputClass, JobProgress, Tag } from "./ui";

/** 3안 생성(#33)에 넘길 참고 디자인 선택. dnaId는 사용자가 추출 결과를 확정했을 때만 채운다 */
export type ReferenceChoice = { dnaId: string | null; attrs: RefAttr[]; strength: Strength };
export const NO_REFERENCE: ReferenceChoice = { dnaId: null, attrs: [], strength: 60 };

type Draft = Pick<StyleDna, "palette" | "font_class" | "font_candidates" | "radius" | "shadow" | "density">;
const draftOf = ({ palette, font_class, font_candidates, radius, shadow, density }: StyleDna): Draft => ({
  palette,
  font_class,
  font_candidates,
  radius,
  shadow,
  density,
});

const field = inputClass;

// 참고 디자인 입력·추출 결과 확인·반영 속성/강도 (#34, FR-10·FR-26, PRD 10.2절)
export function ReferencePanel({
  projectId,
  value,
  onChange,
}: {
  projectId: string;
  value: ReferenceChoice;
  onChange: (next: ReferenceChoice) => void;
}) {
  const { job, error, running, run, wait } = useJob();
  const [mode, setMode] = useState<"url" | "shots">("url");
  const [urlError, setUrlError] = useState<string | null>(null);
  const [dna, setDna] = useState<StyleDnaOut | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState("");

  const confirmed = !!dna && value.dnaId === dna.id;

  const extract = (start: () => Promise<{ url: string }>) => {
    onChange(NO_REFERENCE);
    setDna(null);
    setDraft(null);
    run(async () => {
      const done = await wait((await start()).url);
      const dnaId = String(done.result?.style_dna_id ?? "");
      if (!dnaId) throw new ApiError("NO_RESULT", "스타일을 추출하지 못했습니다. 다른 페이지로 다시 시도해 주세요.");
      const out = await api.getStyleDna(dnaId);
      setDna(out);
      setDraft(draftOf(out.dna));
    });
  };

  const submitUrl = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const r = normalizeUrl(String(new FormData(e.currentTarget).get("ref-url") ?? ""));
    if ("error" in r) return setUrlError(r.error);
    setUrlError(null);
    extract(() => api.startReferenceUrl(projectId, r.url));
  };

  const confirm = async () => {
    if (!dna || !draft) return;
    setSaving(true);
    setSaveError(null);
    try {
      const out = await api.patchStyleDna(dna.id, { ...draft, confirmed: true });
      setDna(out);
      setDraft(draftOf(out.dna));
      onChange({ ...value, dnaId: out.id });
    } catch (e) {
      setSaveError(e instanceof ApiError ? e : new ApiError("UNKNOWN", String(e)));
    } finally {
      setSaving(false);
    }
  };

  const toggleAttr = (attr: RefAttr, on: boolean) => {
    const attrs = on ? [...value.attrs, attr] : value.attrs.filter((a) => a !== attr);
    const strength = clampStrength(attrs, value.strength);
    setNotice(strength !== value.strength ? `고른 속성에 맞춰 반영 강도를 ${strength}%로 바꿨습니다.` : "");
    onChange({ ...value, attrs, strength });
  };

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => (d ? { ...d, [k]: v } : d));
  const allowed = allowedStrengths(value.attrs);

  return (
    <StageSection
      id="ref-title"
      n="04"
      title="참고 디자인"
      optional
      lead={<>마음에 드는 사이트의 색·글꼴·모양만 내 사이트에 섞습니다. 결과는 항상 &lsquo;내 사이트 + 고른 스타일 속성&rsquo;입니다.</>}
    >

      {/* 1. 입력 */}
      <div className="space-y-3">
        <div role="group" aria-label="참고 디자인 입력 방식" className="inline-flex rounded-full border border-line bg-surface p-1 text-sm">
          {(
            [
              ["url", "URL"],
              ["shots", "스크린샷"],
            ] as const
          ).map(([m, label]) => (
            <button
              key={m}
              type="button"
              aria-pressed={mode === m}
              disabled={running}
              onClick={() => setMode(m)}
              className={`rounded-full px-4 py-1 ${mode === m ? "bg-ink text-paper" : "hover:bg-muted"}`}
            >
              {label}
            </button>
          ))}
        </div>

        {mode === "url" ? (
          <div className="space-y-4">
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">기준점 레퍼런스에서 고르기</legend>
            <p className="text-xs text-ink/70">미리 모아 둔 디자이너 사이트입니다. 누르면 바로 스타일을 추출합니다.</p>
            <div className="space-y-1.5">
              {Object.entries(ANCHOR_STYLES).map(([style, label]) => (
                <div key={style} className="flex flex-wrap items-center gap-1.5">
                  <span className="w-24 shrink-0 text-xs text-ink/70">{label}</span>
                  {ANCHORS.filter((a) => a.style === style).map((a) => (
                    <button
                      key={a.id}
                      type="button"
                      disabled={running}
                      title={a.hero}
                      onClick={() => extract(() => api.startReferenceUrl(projectId, a.url))}
                      className="rounded-full border border-line bg-surface/60 px-3 py-1 text-sm hover:border-ink disabled:opacity-50"
                    >
                      {a.name}
                    </button>
                  ))}
                </div>
              ))}
            </div>
          </fieldset>
          <form onSubmit={submitUrl} noValidate className="space-y-2">
            <label htmlFor="ref-url" className="block text-sm font-medium">
              참고 사이트 주소
            </label>
            <div className="flex gap-2">
              <input
                id="ref-url"
                name="ref-url"
                type="text"
                inputMode="url"
                placeholder="https://좋아하는-사이트.com"
                disabled={running}
                aria-invalid={!!urlError}
                aria-describedby="ref-url-error ref-url-help"
                onChange={() => urlError && setUrlError(null)}
                className={`${inputClass} flex-1`}
              />
              <Button type="submit" disabled={running}>
                {running ? "추출 중…" : "스타일 추출"}
              </Button>
            </div>
            <p id="ref-url-help" className="text-xs text-ink/70">
              공개 페이지만 됩니다. 로그인이 필요한 페이지는 받지 않습니다.
            </p>
            <p id="ref-url-error" role="alert" className="text-sm text-danger empty:hidden">
              {urlError}
            </p>
          </form>
          </div>
        ) : (
          <FileDrop
            title="스크린샷을 끌어다 놓거나 눌러서 고르세요"
            help="PNG·JPG 1~3장, 한 장 10MB까지. 직접 찍었거나 공개된 화면만 올려 주세요."
            accept=".png,.jpg,.jpeg,image/png,image/jpeg"
            multiple
            disabled={running}
            check={checkShots}
            onFiles={(files) => extract(() => api.startReferenceShots(projectId, files))}
          />
        )}

        {running && <JobProgress job={job} />}
        {error && <ErrorBox error={error} />}
      </div>

      {/* 2. 추출 결과 확인·수정·확정 */}
      {dna && draft && (
        <div className="space-y-5 border-t border-line pt-8">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="font-medium">추출 결과</h3>
              <p className="mt-0.5 text-xs text-ink/70">
                {dna.source_type === "url" ? dna.source_url : "올린 스크린샷"}에서 뽑았습니다. 틀린 곳은 고친 뒤 확정해 주세요.
              </p>
            </div>
            {confirmed && <Tag tone="strong">확정됨</Tag>}
          </div>

          <fieldset disabled={confirmed} className="space-y-5">
            <div>
              <legend className="mb-2 text-sm font-medium">팔레트</legend>
              <ul className="flex flex-wrap gap-3">
                {draft.palette.map((c, i) => (
                  <li key={i} className="w-28 rounded-xl border border-line bg-surface/60 p-2 text-xs">
                    <label className="block">
                      <span className="sr-only">{c.role} 색</span>
                      <input
                        type="color"
                        value={c.hex.toLowerCase()}
                        onChange={(e) => set("palette", draft.palette.map((p, j) => (j === i ? { ...p, hex: e.target.value } : p)))}
                        className="h-10 w-full cursor-pointer rounded border-0 bg-transparent p-0 disabled:cursor-not-allowed"
                      />
                    </label>
                    <span className="mt-1.5 block font-medium tabular-nums">{c.hex.toUpperCase()}</span>
                    <span className="block text-ink/70">
                      {c.role}, 면적 {Math.round(c.area * 100)}%
                    </span>
                    {draft.palette.length > 1 && !confirmed && (
                      <button
                        type="button"
                        onClick={() => set("palette", draft.palette.filter((_, j) => j !== i))}
                        className="mt-1 text-ink/70 underline hover:text-ink"
                      >
                        빼기<span className="sr-only"> {c.role} 색</span>
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="space-y-1 text-sm">
                <span className="block font-medium">글꼴 분류</span>
                <select
                  className={`${field} w-full`}
                  value={draft.font_class ?? ""}
                  onChange={(e) => set("font_class", (e.target.value || null) as Draft["font_class"])}
                >
                  <option value="">모름</option>
                  {Object.entries(FONT_CLASS).map(([k, label]) => (
                    <option key={k} value={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <div className="space-y-1 text-sm">
                <span className="block font-medium">비슷한 무료 글꼴</span>
                {draft.font_candidates?.length ? (
                  <ul className="flex flex-wrap gap-1.5">
                    {draft.font_candidates.map((f) => (
                      <li key={f} className="inline-flex items-center gap-1 rounded-full bg-muted px-3 py-1 text-xs">
                        {f}
                        {!confirmed && (
                          <button
                            type="button"
                            aria-label={`${f} 빼기`}
                            onClick={() => set("font_candidates", draft.font_candidates?.filter((x) => x !== f))}
                            className="text-ink/70 hover:text-ink"
                          >
                            ×
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-ink/70">후보 없음</p>
                )}
              </div>
              <label className="space-y-1 text-sm">
                <span className="block font-medium">모서리</span>
                <select
                  className={`${field} w-full`}
                  value={draft.radius ?? ""}
                  onChange={(e) => set("radius", e.target.value === "" ? null : (Number(e.target.value) as 0 | 1 | 2))}
                >
                  <option value="">모름</option>
                  {RADIUS.map((label, k) => (
                    <option key={k} value={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="block font-medium">그림자</span>
                <select
                  className={`${field} w-full`}
                  value={draft.shadow ?? ""}
                  onChange={(e) => set("shadow", e.target.value === "" ? null : (Number(e.target.value) as 0 | 1 | 2))}
                >
                  <option value="">모름</option>
                  {SHADOW.map((label, k) => (
                    <option key={k} value={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="block font-medium">
                  여백 밀도 <span className="font-normal text-ink/70">(표시만, 반영은 다음 버전)</span>
                </span>
                <select
                  className={`${field} w-full`}
                  value={draft.density ?? ""}
                  onChange={(e) => set("density", (e.target.value || null) as Draft["density"])}
                >
                  <option value="">모름</option>
                  {Object.entries(DENSITY).map(([k, label]) => (
                    <option key={k} value={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </fieldset>

          <div className="flex items-center gap-3">
            {confirmed ? (
              <Button variant="secondary" onClick={() => onChange({ ...value, dnaId: null })}>
                다시 고치기
              </Button>
            ) : (
              <Button onClick={confirm} disabled={saving}>
                {saving ? "저장 중…" : "이대로 확정"}
              </Button>
            )}
            <Button
              variant="secondary"
              onClick={() => {
                onChange(NO_REFERENCE);
                setDna(null);
                setDraft(null);
              }}
            >
              참고 디자인 빼기
            </Button>
          </div>
          {saveError && <ErrorBox error={saveError} />}
        </div>
      )}

      {/* 3. 반영 속성·강도: 확정한 뒤에만 */}
      {confirmed && (
        <div className="space-y-5 border-t border-line pt-8">
          <fieldset>
            <legend className="mb-2 text-sm font-medium">가져올 속성 (여러 개 고를 수 있음)</legend>
            <div className="grid gap-2 sm:grid-cols-3">
              {ATTRS.map((a) => (
                <label
                  key={a.id}
                  className="flex cursor-pointer gap-2.5 rounded-2xl border border-line bg-surface/60 p-3.5 text-sm has-checked:border-ink has-checked:ring-1 has-checked:ring-ink"
                >
                  <input
                    type="checkbox"
                    checked={value.attrs.includes(a.id)}
                    onChange={(e) => toggleAttr(a.id, e.target.checked)}
                    className="mt-0.5 accent-ink"
                  />
                  <span>
                    <span className="block font-medium">{a.label}</span>
                    <span className="block text-xs text-ink/70">{a.help}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset disabled={value.attrs.length === 0}>
            <legend className="mb-2 text-sm font-medium">반영 강도</legend>
            <div className="flex gap-2">
              {[30, 60, 90].map((s) => {
                const ok = allowed.includes(s as Strength);
                return (
                  <label
                    key={s}
                    className={`rounded-full border px-5 py-2 text-sm tabular-nums has-checked:border-ink has-checked:bg-ink has-checked:text-paper has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink ${
                      ok ? "cursor-pointer border-ink/25 hover:border-ink/60" : "cursor-not-allowed border-line text-ink/35 line-through"
                    }`}
                  >
                    <input
                      type="radio"
                      name="ref-strength"
                      className="sr-only"
                      value={s}
                      checked={value.strength === s}
                      disabled={!ok}
                      onChange={() => onChange({ ...value, strength: s as Strength })}
                    />
                    {s}%
                  </label>
                );
              })}
            </div>
            <p className="mt-2 text-xs text-ink/70">
              글꼴은 섞을 수 없어 60% 이상에서만 바꿉니다. 세 속성을 모두 고르면 참고 사이트에 너무 붙지 않게 60%까지만 반영합니다.
            </p>
            <p aria-live="polite" className="mt-1 text-xs text-ink empty:hidden">
              {notice}
            </p>
          </fieldset>
          {value.attrs.length === 0 && <p className="text-sm text-ink/70">속성을 고르지 않으면 참고 디자인은 쓰지 않습니다.</p>}
        </div>
      )}

      <aside className="space-y-1 border-t border-line pt-4 text-xs text-ink/70">
        <p>
          <span className="font-medium text-ink/80">가져오지 않는 것:</span> 배치, 섹션 구성, 로고, 이미지, 문구, 아이콘 원본, 유료 글꼴
          파일. 추출 결과에는 이런 항목이 아예 담기지 않습니다.
        </p>
        <p>결과가 참고 사이트와 너무 비슷하면 반영 강도를 낮춰 다시 만듭니다. 이 검사는 베끼기 위험을 줄이는 장치이며 법률 자문이 아닙니다.</p>
      </aside>
    </StageSection>
  );
}
