"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api.ts";
import {
  brandCandidates,
  buildSelection,
  MOODS,
  presetHueConflicts,
  isS01Color,
  selectionKey,
  STRENGTHS,
  type ColorChoice,
  type FullTree,
  type PresetId,
  type PresetsOut,
  type Strength,
} from "@/lib/direction.ts";
import { clampStrength } from "@/lib/reference.ts";
import { useJob } from "@/lib/use-job.ts";
import { LockPanel, type LockChoice } from "@/components/lock-panel";
import { ColorPanel, PresetPanel } from "@/components/look-panel";
import { NO_REFERENCE, ReferencePanel, type ReferenceChoice } from "@/components/reference-panel";
import { StageSection, StageTitle } from "@/components/landing/stage";
import { Button, ErrorBox, JobProgress, LinkButton } from "@/components/ui";

const toApiError = (e: unknown) => (e instanceof ApiError ? e : new ApiError("UNKNOWN", String(e)));

// 방향 고르기 (PRD 5절 3단계, 10.1절): 잠금(#32) → 색감·프리셋(#33) → 참고 디자인(#34) → 3안 생성
export default function DirectionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [tree, setTree] = useState<FullTree | null>(null);
  const [screenshot, setScreenshot] = useState<string | null>(null);
  const [presets, setPresets] = useState<PresetsOut | null>(null);
  const [loadError, setLoadError] = useState<ApiError | null>(null);

  const [locks, setLocks] = useState<LockChoice>({ colors: [], selectors: [] });
  const [color, setColor] = useState<ColorChoice>(null);
  const [preset, setPreset] = useState<PresetId | null>(null);
  const [reference, setReference] = useState<ReferenceChoice>(NO_REFERENCE);
  const [strength, setStrength] = useState<Strength>("medium");
  const [notice, setNotice] = useState("");
  const { job, error, running, run, wait } = useJob();

  useEffect(() => {
    api.getProject(id).then(async (p) => {
      const snap = p.snapshots?.find((s) => s.viewport === "desktop");
      if (!snap || p.originals_expired) return;
      setScreenshot(snap.files.screenshot);
      const t = (await api.getStyles(snap.files.styles)) as FullTree;
      setTree(t);
      // 기본값 '기존 브랜드색 유지' (#32): 1순위 후보를 잠가 둔다.
      // 보라·인디고(S01)면 잠그지 않는다. 잠그면 S01이 고쳐지지 않고 면적만 줄어든다 (#145, PRD 10.1절)
      const top = brandCandidates(t, 1)[0];
      if (top && !isS01Color(top.hex)) setLocks((l) => ({ ...l, colors: [top.hex] }));
    }, (e) => setLoadError(toApiError(e)));
    api.getPresets(id).then(setPresets, () => setPresets({ presets: [] }));
  }, [id]);

  // 10.1절 충돌 표 2번: 색감 칩과 참고 디자인 색은 마지막에 고른 것을 우선
  const chooseColor = (next: ColorChoice) => {
    setColor(next);
    if (next && reference.attrs.includes("color")) {
      const attrs = reference.attrs.filter((a) => a !== "color");
      setReference({ ...reference, attrs, strength: attrs.length ? clampStrength(attrs, reference.strength) : reference.strength });
      setNotice("색감을 마지막에 골라 참고 디자인의 '색' 반영을 껐습니다.");
    } else setNotice("");
  };
  const chooseReference = (next: ReferenceChoice) => {
    setReference(next);
    if (color && next.attrs.includes("color") && !reference.attrs.includes("color")) {
      setColor(null);
      setNotice("참고 디자인 색을 마지막에 골라 색감 선택을 풀었습니다.");
    }
  };

  // 프리셋을 안 골랐으면 추천 1순위가 쓰이므로 그걸로 충돌을 본다
  const effective = presets?.presets.find((p) => p.id === (preset ?? presets.recommended));
  const fixed = useMemo(() => [...locks.colors, ...(color?.kind === "main" ? [color.hex] : [])], [locks.colors, color]);
  const outside = effective ? presetHueConflicts(effective, fixed) : [];

  const generate = () =>
    run(async () => {
      const started = await api.startRestyle(id, buildSelection({ lockColors: locks.colors, lockSelectors: locks.selectors, color, preset, reference, strength }));
      const done = await wait(started.job.url);
      localStorage.setItem(selectionKey(id), started.selection_id);
      // 시간이 모자라 보정을 줄였으면 3안 비교에서 알린다 (작업 결과 timed_out)
      router.push(`/projects/${id}/compare?selection=${started.selection_id}${done.result?.timed_out ? "&short=1" : ""}`);
    });

  const refPending = reference.dnaId === null && reference.attrs.length > 0;

  return (
    <>
      <StageTitle
        step={3}
        lead="잠글 것과 바꿀 방향을 고르면 보수적·균형·과감 3안을 만듭니다. 모두 고르지 않아도 진단 결과로 추천한 방향으로 만듭니다."
      >
        방향 고르기
      </StageTitle>
      {loadError && (
        <div className="mb-8">
          <ErrorBox error={loadError} />
        </div>
      )}

      <div className="space-y-[8vh]">
        <LockPanel tree={tree} screenshot={screenshot} value={locks} onChange={setLocks} />
        <ColorPanel value={color} onChange={chooseColor} />
        <PresetPanel
          presets={presets}
          value={preset}
          onChange={setPreset}
          conflict={
            effective &&
            outside.length > 0 && (
              <>
                <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />
                고정한 색 {outside.map((h) => h.toUpperCase()).join(", ")}은 &lsquo;{effective.name}&rsquo;의 색 범위 밖입니다. 고정한 색은
                그대로 두고, 프리셋은 적용 범위를 줄여 씁니다.
              </>
            )
          }
        />
        <ReferencePanel projectId={id} value={reference} onChange={chooseReference} />
      </div>

      <div className="mt-[8vh]">
      <StageSection id="go-title" n="05" title="3안 만들기" lead="고른 내용을 확인하고 3안을 만듭니다.">
        <fieldset>
          <legend className="mb-2 text-sm font-medium">수정 강도</legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {STRENGTHS.map((s) => (
              <label
                key={s.id}
                className="cursor-pointer rounded-2xl border border-line bg-surface/60 p-3.5 text-sm has-checked:border-ink has-checked:ring-1 has-checked:ring-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink"
              >
                <input type="radio" name="strength" className="sr-only" checked={strength === s.id} onChange={() => setStrength(s.id)} />
                <span className="block font-medium">{s.label}</span>
                <span className="block text-xs text-ink/70">{s.help}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
          <dt className="text-ink/70">잠금</dt>
          <dd>
            색 {locks.colors.length}개, 요소 {locks.selectors.length}개
          </dd>
          <dt className="text-ink/70">색감</dt>
          <dd>{color?.kind === "mood" ? MOODS.find((m) => m.id === color.mood)?.label : color?.kind === "main" ? `메인 색 ${color.hex.toUpperCase()}` : "고르지 않음 (원본 브랜드색 기준)"}</dd>
          <dt className="text-ink/70">프리셋</dt>
          <dd>{preset ? effective?.name : effective ? `추천 1순위 ${effective.name}` : "추천 1순위"}</dd>
          <dt className="text-ink/70">참고 디자인</dt>
          <dd>{reference.dnaId && reference.attrs.length ? `${reference.attrs.length}개 속성, 강도 ${reference.strength}%` : "쓰지 않음"}</dd>
          <dt className="text-ink/70">수정 강도</dt>
          <dd>{STRENGTHS.find((s) => s.id === strength)?.label}</dd>
        </dl>
        <p aria-live="polite" className="text-sm text-ink empty:hidden">
          {notice}
        </p>
        {refPending && <p className="text-sm text-ink/70">참고 디자인은 추출 결과를 확정해야 반영됩니다.</p>}
        <div className="flex flex-wrap items-center gap-3">
          <LinkButton variant="secondary" href={`/projects/${id}/diagnosis`}>
            이전: AI 티 진단
          </LinkButton>
          <Button onClick={generate} disabled={running}>
            {running ? "3안 만드는 중…" : "3안 만들기"}
          </Button>
          <span className="text-xs text-ink/70">최대 4분까지 걸릴 수 있습니다.</span>
        </div>
        {running && <JobProgress job={job} />}
        {error && (
          <ErrorBox error={error}>
            {error.code !== "NOT_READY" && (
              <Button variant="secondary" onClick={generate}>
                다시 시도
              </Button>
            )}
          </ErrorBox>
        )}
      </StageSection>
      </div>
    </>
  );
}

