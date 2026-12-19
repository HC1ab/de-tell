"use client";

import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError, type Diagnosis, type Project, type Signal } from "@/lib/api.ts";
import { boxesFor, missingKey, fmt, GRADE, GROUP, LEVEL, splitSignals, type StyleTree } from "@/lib/diagnosis.ts";
import { ScreenshotView } from "@/components/screenshot-view";
import { StageTitle } from "@/components/landing/stage";
import { ErrorBox, LinkButton, Tag } from "@/components/ui";

type Viewport = "desktop" | "mobile";
const VIEWPORTS: { id: Viewport; label: string }[] = [
  { id: "desktop", label: "데스크톱" },
  { id: "mobile", label: "모바일" },
];

/** 판정 기준점 이름 (config/builder_profiles.yaml) */
const BUILDER: Record<string, string> = { gamma: "Gamma", replit: "Replit", lovable: "Lovable" };

const toApiError = (e: unknown) => (e instanceof ApiError ? e : new ApiError("UNKNOWN", String(e)));

// 진단 리포트 (#20, FR-04·FR-05, PRD 6.1·6.4절)
export default function DiagnosisPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<{ diagnosis: Diagnosis; project: Project } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [viewport, setViewport] = useState<Viewport>("desktop");
  const [trees, setTrees] = useState<Partial<Record<Viewport, StyleTree | "error">>>({});
  const [picked, setPicked] = useState<string | null>(null);
  const [missing, setMissing] = useState<string[]>([]);

  useEffect(() => {
    Promise.all([api.getDiagnosis(id), api.getProject(id)]).then(
      ([diagnosis, project]) => {
        setData({ diagnosis, project });
        setMissing(JSON.parse(sessionStorage.getItem(missingKey(id)) ?? "[]"));
      },
      (e) => setError(toApiError(e)),
    );
  }, [id]);

  const snapshot = data?.project.snapshots?.find((s) => s.viewport === viewport);
  const expired = data?.project.originals_expired ?? false;

  useEffect(() => {
    if (!snapshot || expired || trees[viewport]) return;
    api.getStyles(snapshot.files.styles).then(
      (t) => setTrees((p) => ({ ...p, [viewport]: t })),
      () => setTrees((p) => ({ ...p, [viewport]: "error" })),
    );
  }, [snapshot, expired, trees, viewport]);

  const { hits, rest } = useMemo(() => splitSignals(data?.diagnosis.signals ?? []), [data]);
  const current = hits.find((s) => s.id === picked) ?? hits[0];
  const tree = trees[viewport];
  const located = useMemo(
    () => (current && tree && tree !== "error" ? boxesFor(tree, current.selectors ?? []) : null),
    [current, tree],
  );
  const boxes = useMemo(() => located?.boxes.map((b) => b.box) ?? [], [located]);

  if (error) return <ErrorBox error={error} />;
  if (!data) return <p className="text-sm text-ink/70">진단 결과를 불러오는 중…</p>;
  const d = data.diagnosis;

  return (
    <>
      <StageTitle step={2} lead="수집한 페이지에서 AI 도구의 기본값처럼 보이는 흔적을 찾았습니다.">
        AI 티 진단
      </StageTitle>

      <section aria-label="진단 요약" className="grid gap-y-8 sm:grid-cols-3">
        <Stat label="신호 점수" value={`${fmt(d.total_score)}`} unit="/ 100" />
        <Stat label="패턴 개수" value={`${d.pattern_count}개`} unit={`${LEVEL[d.pattern_level]}`} />
        <Stat label="없앨 수 있는 점수" value={fmt(d.removable_score)} unit="스타일 수정으로" />
      </section>
      {missing.length > 0 && (
        <details className="mt-[4vh] rounded-2xl border border-line bg-surface/60 p-4 text-sm">
          <summary className="cursor-pointer">
            <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />
            zip에 없어 불러오지 못한 파일 {missing.length}개. 화면이 원본과 다르면 이 파일을 넣어 다시 올려 주세요.
          </summary>
          <ul className="mt-2 space-y-0.5 break-all font-mono text-xs text-ink/70">
            {missing.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </details>
      )}
      {d.verdict && <VerdictLine v={d.verdict} />}
      <p className="mt-[3vh] max-w-3xl text-sm text-ink/55">
        점수는 AI 도구의 기본값에 얼마나 가까운지를 잰 것이며 디자인 품질 점수가 아닙니다. 신호는 고르지 않은 기본값의 흔적일 뿐
        AI가 만들었다는 증명이 아닙니다.
      </p>

      <div className="mt-[7vh] grid gap-8 border-t border-line pt-[4vh] lg:grid-cols-[minmax(0,1fr)_minmax(0,30rem)] lg:gap-[var(--cell)]">
        <section aria-label="스크린샷과 근거 요소" className="space-y-3 lg:sticky lg:top-6 lg:self-start">
          <div className="flex items-center justify-between gap-4">
            <div role="group" aria-label="화면 크기" className="inline-flex rounded-full border border-line bg-surface p-1 text-sm">
              {VIEWPORTS.map((v) => (
                <button
                  key={v.id}
                  type="button"
                  aria-pressed={viewport === v.id}
                  onClick={() => setViewport(v.id)}
                  className={`rounded-full px-4 py-1 ${viewport === v.id ? "bg-ink text-paper" : "hover:bg-muted"}`}
                >
                  {v.label}
                </button>
              ))}
            </div>
            <p className="text-right text-xs text-ink/70" aria-live="polite">
              {current && located && (
                <>
                  {current.id} 근거 요소 {located.boxes.length}개
                  {located.hidden > 0 && `, ${located.hidden}개는 이 화면에서 보이지 않음`}
                </>
              )}
            </p>
          </div>
          {expired ? (
            <p className="rounded-2xl border border-line bg-surface/60 p-6 text-sm text-ink/70">원본은 24시간 뒤 삭제됩니다. 다시 수집해 주세요.</p>
          ) : snapshot ? (
            <ScreenshotView
              phone={viewport === "mobile"}
              key={snapshot.files.screenshot}
              src={snapshot.files.screenshot}
              alt={`수집한 페이지 전체 스크린샷 (${viewport === "desktop" ? "데스크톱" : "모바일"})`}
              boxes={boxes}
              label={current ? `${current.id} ${current.name}` : ""}
            />
          ) : (
            <p className="rounded-2xl border border-line bg-surface/60 p-6 text-sm text-ink/70">이 화면 크기의 스크린샷이 없습니다.</p>
          )}
          {tree === "error" && <p className="text-xs text-danger">근거 요소 위치를 불러오지 못했습니다.</p>}
        </section>

        <section aria-labelledby="signals-title">
          <h2 id="signals-title" className="mb-3 text-sm font-medium">
            검출된 신호 {hits.length}개
            <span className="mt-0.5 block font-normal text-ink/70">신호를 누르면 근거 요소를 스크린샷에 표시합니다</span>
          </h2>
          {hits.length === 0 ? (
            <p className="rounded-2xl border border-line bg-surface/60 p-4 text-sm text-ink/70">검출된 AI 티 신호가 없습니다.</p>
          ) : (
            <ul className="space-y-2">
              {hits.map((s) => (
                <li key={s.id}>
                  <SignalCard signal={s} active={s.id === current?.id} onSelect={() => setPicked(s.id)} />
                </li>
              ))}
            </ul>
          )}

          {rest.length > 0 && (
            <details className="mt-4 text-sm">
              <summary className="cursor-pointer text-ink/70">검출되지 않은 신호 {rest.length}개</summary>
              <ul className="mt-2 space-y-1 text-ink/70">
                {rest.map((s) => (
                  <li key={s.id}>
                    {s.id} {s.name}
                    {!s.implemented && <span className="ml-1 text-xs">(검사기 준비 중)</span>}
                  </li>
                ))}
              </ul>
            </details>
          )}

          <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-line pt-4 text-xs text-ink/70">
            {Object.entries(GRADE).map(([g, text]) => (
              <div key={g} className="contents">
                <dt className="font-medium">{g}</dt>
                <dd>{text}</dd>
              </div>
            ))}
          </dl>

          <LinkButton href={`/projects/${id}/direction`} className="mt-8">
            다음: 방향 고르기
          </LinkButton>
        </section>
      </div>
    </>
  );
}

// 'AI 같다' 판정 (#110). 신호 점수와 따로 보여 준다
function VerdictLine({ v }: { v: NonNullable<Diagnosis["verdict"]> }) {
  const names = v.evidence_names?.length ? v.evidence_names : (v.evidence ?? []);
  const builder = v.detected_builder ? (BUILDER[v.detected_builder] ?? v.detected_builder) : null;
  return (
    <section aria-label="AI 같다 판정" className="mt-[5vh] border-t border-line pt-[3vh] text-sm">
      <p className="text-lg font-medium">
        {v.looks_ai && <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />}
        {v.looks_ai ? "AI 도구로 만든 화면처럼 보입니다" : "디자이너가 만든 화면에 더 가깝습니다"}
      </p>
      <p className="mt-1 max-w-3xl text-ink/70">
        {builder
          ? `주소나 배지에서 ${builder}로 만든 것을 확인했습니다.`
          : v.looks_ai
            ? `${BUILDER[v.nearest] ?? v.nearest}로 만든 사이트들과 가장 비슷합니다.`
            : "AI 도구 사이트들보다 디자이너 사이트들과 더 비슷합니다."}
        {v.looks_ai && names.length > 0 && ` 닮은 점: ${names.join(", ")}.`}
      </p>
    </section>
  );
}

function Stat({ label, value, unit }: { label: string; value: string; unit: string }) {
  return (
    <div className="border-l border-line px-[var(--cell)] pt-[1vh]">
      <p className="text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-ink/55">{label}</p>
      <p className="mt-[2vh] text-[clamp(2rem,3.9vw,6.5rem)] tabular-nums leading-none tracking-[-0.06em]">
        {value}
        <span className="ml-2 text-[clamp(12px,0.7vw,17px)] tracking-normal text-ink/55">{unit}</span>
      </p>
    </div>
  );
}

function SignalCard({ signal: s, active, onSelect }: { signal: Signal; active: boolean; onSelect: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onSelect}
      className={`w-full rounded-2xl border p-4 text-left text-sm transition-colors ${active ? "border-ink bg-surface/60 ring-1 ring-ink" : "border-line bg-surface/60 hover:border-ink/40"}`}
    >
      <span className="flex items-start justify-between gap-3">
        <span className="font-medium">
          {active && <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />}
          <span className="mr-1.5 text-ink/70">{s.id}</span>
          {s.name}
        </span>
        <span className="shrink-0 tabular-nums">
          <span className="font-semibold">{fmt(s.score)}</span>
          <span className="text-ink/70"> / {s.weight}점</span>
        </span>
      </span>
      <span className="mt-2 flex flex-wrap gap-1.5">
        <Tag tone={s.grade === "P0" ? "strong" : "plain"}>{s.grade}</Tag>
        <Tag>강도 {Math.round(s.strength * 100)}%</Tag>
        <Tag>{GROUP[s.group]}</Tag>
      </span>
      {s.note && <span className="mt-2 block text-ink/80">{s.note}</span>}
      <span className="mt-2 block">
        <span className="font-medium">수정 계획</span> {s.fix}{" "}
        <span className="text-ink/70">(대상 요소 {s.target_count}개)</span>
      </span>
      {s.source && <span className="mt-1 block text-xs text-ink/70">근거: {s.source}</span>}
    </button>
  );
}
