"use client";

import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError, type Diagnosis, type Project, type Restyle } from "@/lib/api.ts";
import {
  causeLabel,
  colorValue,
  DELTA_TEXT,
  deltaStatus,
  groupChanges,
  GUARD_LABEL,
  pct,
  restyleKey,
  VARIANT_LABEL,
} from "@/lib/compare.ts";
import { fmt } from "@/lib/diagnosis.ts";
import { selectionKey } from "@/lib/direction.ts";
import { BeforeAfter } from "@/components/before-after";
import { StageTitle } from "@/components/landing/stage";
import { ErrorBox, LinkButton, Tag } from "@/components/ui";

type Viewport = "desktop" | "mobile";
const VIEWPORTS: { id: Viewport; label: string }[] = [
  { id: "desktop", label: "데스크톱" },
  { id: "mobile", label: "모바일" },
];
const VARIANTS = 3;

const toApiError = (e: unknown) => (e instanceof ApiError ? e : new ApiError("UNKNOWN", String(e)));

// 3안 비교 (#45, PRD 5절 6단계): 전후 비교, 신호 점수 전후, 변경 내역, 가드 결과
export default function ComparePage() {
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const query = params.get("selection");
  const short = params.has("short");
  // "none": 주소에도 localStorage에도 만든 3안이 없음
  const [data, setData] = useState<{ restyles: Restyle[]; diagnosis: Diagnosis | null; project: Project } | "none" | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [viewport, setViewport] = useState<Viewport>("desktop");

  useEffect(() => {
    // 주소에 선택 id가 없으면 방향 고르기에서 마지막으로 만든 것
    const selectionId = query ?? localStorage.getItem(selectionKey(id));
    const load = selectionId
      ? Promise.all([api.listRestyles(selectionId), api.getDiagnosis(id).catch(() => null), api.getProject(id)])
      : Promise.resolve(null);
    load.then(
      (r) => {
        if (!r) return setData("none");
        const [list, diagnosis, project] = r;
        setData({ restyles: list.restyles, diagnosis, project });
        setPicked(localStorage.getItem(restyleKey(id)));
      },
      (e) => setError(toApiError(e)),
    );
  }, [id, query]);

  const names = useMemo(
    () => Object.fromEntries((data && data !== "none" ? (data.diagnosis?.signals ?? []) : []).map((s) => [s.id, s.name])),
    [data],
  );

  if (data === "none")
    return (
      <>
        <StageTitle step={4} lead="아직 만든 3안이 없습니다. 방향을 고르고 3안을 먼저 만들어 주세요.">
          3안 비교
        </StageTitle>
        <LinkButton href={`/projects/${id}/direction`}>
          방향 고르기로 가기
        </LinkButton>
      </>
    );
  if (error) return <ErrorBox error={error} />;
  if (!data) return <p className="text-sm text-ink/70">3안을 불러오는 중…</p>;

  const { restyles, diagnosis, project } = data;
  const hidden = VARIANTS - restyles.length;
  const current = restyles.find((r) => r.id === picked) ?? restyles[0];
  const pick = (r: Restyle) => {
    setPicked(r.id);
    localStorage.setItem(restyleKey(id), r.id);
  };
  const back = (
    <LinkButton variant="secondary" href={`/projects/${id}/direction`}>
      방향 고르기로 돌아가기
    </LinkButton>
  );

  if (!current)
    return (
      <>
        <StageTitle step={4} lead="세 안 모두 보존 검증을 통과하지 못해 보여 드릴 안이 없습니다. 잠금을 늘리거나 다른 프리셋으로 다시 만들어 주세요.">
          3안 비교
        </StageTitle>
        {back}
      </>
    );

  const before = project.snapshots?.find((s) => s.viewport === viewport)?.files.screenshot;
  const regate = current.guards.find((g) => g.kind === "regate" && !g.passed);
  // 안별 제안(#143)이 있으면 그것을, 없으면 진단의 제안 신호를 보여 준다
  const suggest = (diagnosis?.signals ?? []).filter((s) => s.group === "suggest" && s.strength > 0);
  const tips = current.suggestions ?? [];

  return (
    <>
      <StageTitle step={4} lead="보수적·균형·과감 세 안입니다. 구조 보존 검증을 통과한 안만 보여 줍니다. 마음에 드는 안을 골라 내보내세요.">
        3안 비교
      </StageTitle>

      {/* 1. 안 고르기 */}
      <fieldset>
        <legend className="sr-only">비교할 안</legend>
        <div className="grid gap-y-8 sm:grid-cols-3">
          {restyles.map((r) => {
            const on = r.id === current.id;
            return (
              <label
                key={r.id}
                className="group flex cursor-pointer flex-col border-l border-line px-[var(--cell)] pt-[1vh] has-focus-visible:outline-2 has-focus-visible:outline-offset-4 has-focus-visible:outline-ink"
              >
                <input type="radio" name="variant" className="sr-only" checked={on} onChange={() => pick(r)} />
                <span className="flex items-center gap-2 text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-ink/55">
                  {on && <span aria-hidden className="size-1.5 rounded-full bg-coral" />}
                  {r.variant}안
                </span>
                <span
                  className={`mt-2 text-[clamp(1.6rem,2.64vw,4.4rem)] leading-none tracking-[-0.045em] transition-colors ${on ? "" : "text-ink/55 group-hover:text-ink/80"}`}
                >
                  {VARIANT_LABEL[r.label] ?? r.label}
                </span>
                <span className="mt-[3vh] text-[clamp(1.4rem,1.9vw,3.2rem)] tabular-nums leading-none tracking-[-0.04em]">
                  {r.score_after == null ? "—" : fmt(r.score_after)}
                  <span className="ml-2 text-[clamp(12px,0.7vw,17px)] tracking-normal text-ink/55">
                    {diagnosis ? `/ 100, 수정 전 ${fmt(diagnosis.total_score)}` : "/ 100"}
                  </span>
                </span>
                <span className="mt-[2vh] flex flex-wrap gap-1.5">
                  <Tag>변경 {r.changes.length}곳</Tag>
                  {(r.remaining_signals?.length ?? 0) > 0 ? <Tag tone="strong">남은 신호 {r.remaining_signals!.length}개</Tag> : <Tag>남은 P0 신호 없음</Tag>}
                  {r.reference && <Tag>참고 반영 {pct(r.reference.reflection)}</Tag>}
                </span>
                <span aria-hidden className={`mt-[2vh] h-px transition-colors ${on ? "bg-ink" : "bg-transparent"}`} />
              </label>
            );
          })}
        </div>
      </fieldset>
      {hidden > 0 && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-surface/60 p-4 text-sm">
          <p>
            {hidden}개 안은 구조 보존 검증{restyles.some((r) => r.reference) ? "이나 참고 디자인 검사" : ""}를 통과하지 못해 숨겼습니다.
            원본 배치가 깨지는 안은 보여 드리지 않습니다.
          </p>
          {back}
        </div>
      )}
      {short && (
        <p className="mt-4 max-w-3xl text-sm">
          <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />
          제한 시간이 모자라 일부 보정 단계를 줄였습니다. 남은 신호가 많으면 방향 고르기에서 다시 만들어 주세요.
        </p>
      )}
      <p className="mt-4 max-w-3xl text-sm text-ink/70">점수는 AI 도구의 기본값에 얼마나 가까운지를 잰 것이며 디자인 품질 점수가 아닙니다.</p>

      <div className="mt-[7vh] grid gap-8 border-t border-line pt-[4vh] lg:grid-cols-[minmax(0,1fr)_minmax(0,30rem)] lg:gap-[var(--cell)]">
        {/* 2. 전후 비교 */}
        <section aria-label="전후 비교" className="space-y-3 lg:sticky lg:top-6 lg:self-start">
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
          {project.originals_expired || !before ? (
            <p className="rounded-2xl border border-line bg-surface/60 p-6 text-sm text-ink/70">원본은 24시간 뒤 삭제됩니다. 다시 수집해 주세요.</p>
          ) : (
            <BeforeAfter
              phone={viewport === "mobile"}
              key={`${current.id}-${viewport}`}
              before={before}
              after={current.files[viewport]}
              alt={`${current.variant}안 ${VARIANT_LABEL[current.label] ?? current.label} 전체 페이지 (${viewport === "desktop" ? "데스크톱" : "모바일"})`}
            />
          )}
        </section>

        {/* 3. 안 자세히 */}
        <div className="space-y-8">
          <section aria-labelledby="signals-title">
            <h2 id="signals-title" className="mb-3 text-sm font-medium">
              신호 점수 전후
            </h2>
            {(current.signals?.length ?? 0) === 0 ? (
              <p className="rounded-2xl border border-line bg-surface/60 p-4 text-sm text-ink/70">신호 전후 기록이 없습니다.</p>
            ) : (
              <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface/60 text-sm">
                {current.signals!.map((d) => {
                  const st = deltaStatus(d);
                  return (
                    <li key={d.id} className="flex items-center justify-between gap-3 p-3.5">
                      <span className="min-w-0">
                        <span className="mr-1.5 text-ink/70">{d.id}</span>
                        {d.name}
                      </span>
                      <span className="flex shrink-0 items-center gap-2 tabular-nums">
                        <span className="text-ink/70">{fmt(d.score_before)}</span>
                        <span aria-hidden>→</span>
                        <span className="sr-only">에서</span>
                        <span className="font-semibold">{fmt(d.score_after)}</span>
                        <Tag tone={st === "gone" ? "plain" : "strong"}>{DELTA_TEXT[st]}</Tag>
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
            {(current.remaining_signals?.length ?? 0) > 0 && (
              <div className="mt-3 rounded-2xl border border-line bg-surface/60 p-4 text-sm">
                <p className="font-medium">
                  <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />
                  남은 신호: {current.remaining_signals!.map((s) => (names[s] ? `${s} ${names[s]}` : s)).join(", ")}
                </p>
                {regate?.reasons?.map((r) => (
                  <p key={r} className="mt-1 text-ink/80">
                    {r}
                  </p>
                ))}
              </div>
            )}
          </section>

          {current.reference && (
            <section aria-labelledby="ref-title">
              <h2 id="ref-title" className="mb-3 text-sm font-medium">
                참고 디자인 반영
              </h2>
              <dl className="grid grid-cols-3 text-sm">
                <Metric label="원본 유지율" value={pct(current.reference.retention)} />
                <Metric label="참고 반영률" value={pct(current.reference.reflection)} />
                <Metric
                  label="참고와 다른 축"
                  value={current.reference.different_axes == null ? "—" : `${current.reference.different_axes} / 6`}
                />
              </dl>
              <p className="mt-2 text-xs text-ink/70">
                {current.reference.stack}개 속성을 강도 {current.reference.strength ?? "—"}%로 반영했습니다. 참고 사이트와 너무 비슷하면 강도를 낮춰 다시
                만듭니다.
              </p>
            </section>
          )}

          <section aria-labelledby="guards-title">
            <h2 id="guards-title" className="mb-3 text-sm font-medium">
              검증 결과
            </h2>
            <ul className="space-y-1.5 text-sm">
              {current.guards.map((g) => (
                <li key={g.kind} className="rounded-xl border border-line bg-surface/60 px-3.5 py-2.5">
                  <span className="flex items-center justify-between gap-3">
                    <span>
                      <span className="font-medium">{GUARD_LABEL[g.kind]?.name ?? g.kind}</span>
                      <span className="block text-xs text-ink/70">{GUARD_LABEL[g.kind]?.help}</span>
                    </span>
                    <span className="shrink-0 text-xs">
                      {g.passed ? "통과" : <span className="font-medium text-danger">통과 못 함</span>}
                      {g.attempts > 1 && <span className="text-ink/70"> ({g.attempts}회 시도)</span>}
                    </span>
                  </span>
                  {!g.passed && g.kind !== "regate" && g.reasons?.map((r) => <span key={r} className="mt-1 block text-xs text-ink/80">{r}</span>)}
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="changes-title">
            <h2 id="changes-title" className="mb-3 text-sm font-medium">
              변경 내역 {current.changes.length}곳
              <span className="mt-0.5 block font-normal text-ink/70">무엇 때문에 어디를 바꿨는지 원인별로 묶었습니다</span>
            </h2>
            <div className="space-y-2">
              {groupChanges(current.changes).map((g) => (
                <details key={g.key} className="group rounded-2xl border border-line bg-surface/60 text-sm" open={g.cause.cause_type === "signal"}>
                  <summary className="flex cursor-pointer items-center justify-between gap-3 p-3.5">
                    <span className="font-medium">{causeLabel(g.cause, names)}</span>
                    <span className="flex shrink-0 items-center gap-1.5">
                      <Tag>{g.cause.cause_type === "signal" ? "신호 수정" : "내 선택"}</Tag>
                      <span className="text-xs text-ink/70">{g.items.length}곳</span>
                    </span>
                  </summary>
                  <ul className="space-y-2 border-t border-line p-3.5">
                    {g.items.map((c, i) => (
                      <li key={i} className="text-xs">
                        <span className="block break-all font-mono text-[11px] text-ink/60">{c.selector}</span>
                        <span className="mt-0.5 flex flex-wrap items-center gap-1.5">
                          <span className="font-medium">{c.property}</span>
                          <Value v={c.before} />
                          <span aria-hidden>→</span>
                          <span className="sr-only">에서</span>
                          <Value v={c.after} strong />
                        </span>
                      </li>
                    ))}
                  </ul>
                </details>
              ))}
            </div>
          </section>

          {tips.length > 0 ? (
            <section aria-labelledby="suggest-title">
              <h2 id="suggest-title" className="mb-3 text-sm font-medium">
                직접 고칠 것 {tips.length}곳
                <span className="mt-0.5 block font-normal text-ink/70">문구는 자동으로 바꾸지 않습니다. 제안만 드립니다</span>
              </h2>
              <ul className="space-y-2">
                {tips.map((t, i) => (
                  <li key={i} className="rounded-2xl border border-line bg-surface/60 p-3.5 text-sm">
                    <span className="font-medium">
                      <span className="mr-1.5 text-ink/70">{t.signal}</span>
                      {names[t.signal]}
                    </span>
                    {t.text && <span className="mt-1 block text-ink/80">&ldquo;{t.text}&rdquo;</span>}
                    <span className="mt-1 block">{t.message}</span>
                    {t.alternatives && t.alternatives.length > 0 && (
                      <ul className="mt-2 list-disc space-y-0.5 pl-5 text-ink/80">
                        {t.alternatives.map((a) => (
                          <li key={a}>{a}</li>
                        ))}
                      </ul>
                    )}
                    <span className="mt-1.5 block break-all font-mono text-[11px] text-ink/60">{t.selector}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            suggest.length > 0 && (
            <section aria-labelledby="suggest-title">
              <h2 id="suggest-title" className="mb-3 text-sm font-medium">
                직접 고칠 것
                <span className="mt-0.5 block font-normal text-ink/70">문구는 자동으로 바꾸지 않습니다. 제안만 드립니다</span>
              </h2>
              <ul className="space-y-2">
                {suggest.map((s) => (
                  <li key={s.id} className="rounded-2xl border border-line bg-surface/60 p-3.5 text-sm">
                    <span className="font-medium">
                      <span className="mr-1.5 text-ink/70">{s.id}</span>
                      {s.name}
                    </span>
                    {s.note && <span className="mt-1 block text-ink/80">{s.note}</span>}
                    <span className="mt-1 block">
                      <span className="font-medium">제안</span> {s.fix}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
            )
          )}

          <div className="flex flex-wrap gap-3 border-t border-line pt-6">
            {back}
            <LinkButton href={`/projects/${id}/export?restyle=${current.id}`} onClick={() => localStorage.setItem(restyleKey(id), current.id)}>
              다음: {current.variant}안 내보내기
            </LinkButton>
          </div>
        </div>
      </div>
    </>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-l border-line px-4 py-1">
      <dt className="text-xs text-ink/55">{label}</dt>
      <dd className="mt-1 text-[clamp(1.4rem,1.6vw,2.6rem)] tabular-nums leading-none tracking-[-0.04em]">{value}</dd>
    </div>
  );
}

function Value({ v, strong = false }: { v: string; strong?: boolean }) {
  const color = colorValue(v);
  return (
    <span className={`inline-flex max-w-full items-center gap-1 break-all rounded-md px-1.5 py-0.5 tabular-nums ${strong ? "bg-ink text-paper" : "bg-muted"}`}>
      {color && <span aria-hidden className="size-2.5 shrink-0 rounded-sm border border-ink/20" style={{ background: color }} />}
      {v}
    </span>
  );
}
