"use client";

import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api, ApiError, exportUrl, type Project, type Restyle } from "@/lib/api.ts";
import { restyleKey, VARIANT_LABEL } from "@/lib/compare.ts";
import { fmt } from "@/lib/diagnosis.ts";
import { bundleFiles, PATCH_LINK, usedFonts } from "@/lib/export.ts";
import { isPro, PRO_PRICE, subscribePlan } from "@/lib/plan.ts";
import { StageTitle } from "@/components/landing/stage";
import { Button, ErrorBox, LinkButton, Tag } from "@/components/ui";

const toApiError = (e: unknown) => (e instanceof ApiError ? e : new ApiError("UNKNOWN", String(e)));

// 내보내기 (#46, FR-20, PRD 13절 법적 안전): 패치·토큰·수정 HTML 묶음, 적용 방법, 글꼴 라이선스. 내려받기는 프로 요금제에서만 열린다
export default function ExportPage() {
  const { id } = useParams<{ id: string }>();
  const query = useSearchParams().get("restyle");
  // "none": 3안 비교에서 고른 안이 없음
  const [data, setData] = useState<{ restyle: Restyle; project: Project } | "none" | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [copied, setCopied] = useState(false);
  const pro = useSyncExternalStore(subscribePlan, isPro, () => false);

  useEffect(() => {
    const restyleId = query ?? localStorage.getItem(restyleKey(id));
    const load = restyleId ? Promise.all([api.getRestyle(restyleId), api.getProject(id)]) : Promise.resolve(null);
    load.then(
      (r) => setData(r ? { restyle: r[0], project: r[1] } : "none"),
      (e) => setError(toApiError(e)),
    );
  }, [id, query]);

  if (data === "none")
    return (
      <>
        <StageTitle step={5} lead="아직 고른 안이 없습니다. 3안 비교에서 마음에 드는 안을 먼저 골라 주세요.">
          내보내기
        </StageTitle>
        <LinkButton href={`/projects/${id}/compare`}>
          3안 비교로 가기
        </LinkButton>
      </>
    );
  if (error) return <ErrorBox error={error} />;
  if (!data) return <p className="text-sm text-ink/70">고른 안을 불러오는 중…</p>;

  const { restyle: r, project } = data;
  const expired = project.originals_expired ?? false;
  const name = `${r.variant}안 ${VARIANT_LABEL[r.label] ?? r.label}`;
  const fonts = usedFonts(r);
  const entry = project.source_type === "zip" ? "진입 HTML(index.html 등)" : "사이트의 모든 페이지";

  const copy = async () => {
    await navigator.clipboard.writeText(PATCH_LINK);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <>
      <StageTitle step={5} lead="고른 안을 내 사이트에 붙이는 패치로 내려받습니다. 원본 파일은 고치지 않고 스타일시트 한 줄만 더합니다.">
        내보내기
      </StageTitle>

      <div className="grid gap-8 border-t border-line pt-[4vh] lg:grid-cols-[minmax(0,1fr)_minmax(0,30rem)] lg:gap-[var(--cell)]">
        <div className="space-y-10">
          {/* 1. 내려받기 */}
          <section aria-labelledby="download-title" className="space-y-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 id="download-title" className="text-[clamp(1.6rem,2.64vw,4.4rem)] leading-none tracking-[-0.045em]">
                  {name} 패치
                </h2>
                <p className="mt-3 text-sm text-ink/55">
                  수정 후 신호 점수 {r.score_after == null ? "—" : fmt(r.score_after)} / 100, 변경 {r.changes.length}곳
                </p>
              </div>
              <Tag tone="strong">{project.source_type === "zip" ? "zip 프로젝트" : "URL 프로젝트"}</Tag>
            </div>

            <ul className="divide-y divide-line border-y border-line text-sm">
              {bundleFiles(project.source_type, expired).map((f) => (
                <li key={f.name} className="flex gap-4 py-3.5">
                  <span className="w-32 shrink-0 font-mono text-xs leading-5">{f.name}</span>
                  <span className="text-ink/80">{f.help}</span>
                </li>
              ))}
            </ul>

            {expired && (
              <p className="text-sm text-ink/70">
                원본은 24시간 뒤 삭제되어 미리보기·수정한 파일은 묶음에 들어 있지 않습니다. 결과 파일도 함께 지워졌다면 다시 수집해 주세요.
              </p>
            )}
            {pro ? (
              <div className="flex flex-wrap items-center gap-3">
                <a
                  href={exportUrl(r.id)}
                  download={`detell-${r.variant}-${r.label}.zip`}
                  className="inline-flex items-center justify-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-paper transition-colors hover:bg-ink/85"
                >
                  zip 내려받기
                </a>
                {r.files.patch && (
                  <a href={r.files.patch} target="_blank" rel="noreferrer" className="text-sm text-ink/70 underline hover:text-ink">
                    패치 CSS만 열어 보기
                  </a>
                )}
              </div>
            ) : (
              <div className="space-y-3 rounded-2xl border border-line bg-surface/60 p-4">
                <p className="text-sm">
                  <span className="font-medium">내보내기는 Pro 요금제에서 쓸 수 있습니다.</span> 진단과 3안 비교는 무료입니다.
                </p>
                <LinkButton href={`/pricing?next=${encodeURIComponent(`/projects/${id}/export?restyle=${r.id}`)}`}>
                  Pro 결제하고 내려받기 · {PRO_PRICE}/월
                </LinkButton>
              </div>
            )}
            <p className="text-xs text-ink/70">결과 파일은 원본과 함께 24시간 뒤 삭제됩니다. 지금 내려받아 두세요.</p>
          </section>

          {/* 2. 적용 방법 */}
          <section aria-labelledby="apply-title" className="space-y-4">
            <h2 id="apply-title" className="text-[clamp(1.6rem,2.64vw,4.4rem)] leading-none tracking-[-0.045em]">
              적용 방법
            </h2>
            <ol className="space-y-4 text-sm">
              <Step n={1}>
                <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs">detell-patch.css</code>를 HTML 파일과 같은 폴더에 올립니다.
              </Step>
              <Step n={2}>
                {entry}에서 기존 스타일시트보다 <strong className="font-medium">뒤</strong>, 가장 안전하게는{" "}
                <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs">&lt;/body&gt;</code> 바로 앞에 아래 한 줄을 넣습니다.
                <div className="mt-3 flex items-center gap-2 rounded-2xl border border-line bg-surface/60 p-3 pl-4">
                  <code className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap font-mono text-xs">{PATCH_LINK}</code>
                  <Button variant="secondary" onClick={copy} className="shrink-0 px-3 py-1.5 text-xs">
                    {copied ? "복사함" : "복사"}
                  </Button>
                </div>
                <span aria-live="polite" className="sr-only">
                  {copied ? "패치 한 줄을 복사했습니다" : ""}
                </span>
              </Step>
              <Step n={3}>
                새로고침해서 3안 비교의 미리보기와 같은지 확인합니다.
                {project.source_type === "zip" && " zip 프로젝트는 묶음의 site/ 폴더에 이 한 줄을 이미 넣어 두었습니다."}
              </Step>
            </ol>
            <p className="rounded-2xl border border-line bg-surface/60 p-4 text-sm">
              <span className="font-medium">되돌리기</span> 이 한 줄을 지우면 원래 모습으로 돌아갑니다. 패치는 원본 파일을 한 글자도 바꾸지 않습니다.
            </p>
          </section>
        </div>

        <aside className="space-y-8">
          {/* 3. 글꼴 라이선스 */}
          <section aria-labelledby="font-title">
            <h2 id="font-title" className="mb-3 text-sm font-medium">
              글꼴 라이선스
              <span className="mt-0.5 block font-normal text-ink/70">무료 글꼴만 추천합니다. 글꼴 파일은 묶음에 넣지 않습니다</span>
            </h2>
            {fonts.length === 0 ? (
              <p className="rounded-2xl border border-line bg-surface/60 p-4 text-sm text-ink/70">이 안은 글꼴을 바꾸지 않았습니다.</p>
            ) : (
              <ul className="space-y-1.5">
                {fonts.map((f) => (
                  <li key={f.family} className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface/60 px-3.5 py-2.5 text-sm">
                    <span className="min-w-0">
                      <span className="block font-medium">{f.family}</span>
                      {f.source ? (
                        <a href={f.source} target="_blank" rel="noreferrer" className="text-xs text-ink/70 underline hover:text-ink">
                          Google Fonts에서 받기
                        </a>
                      ) : (
                        <span className="text-xs text-danger">추천 목록에 없는 글꼴입니다. 쓰기 전에 라이선스를 확인해 주세요.</span>
                      )}
                    </span>
                    {f.license && <Tag>{f.license === "OFL-1.1" ? "SIL OFL 1.1 · 상업 사용 무료" : f.license}</Tag>}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="note-title" className="space-y-1 border-t border-line pt-4 text-xs text-ink/70">
            <h2 id="note-title" className="sr-only">
              알아 둘 점
            </h2>
            <p>패치는 색·글꼴·모서리·그림자만 바꿉니다. 배치·문구·이미지는 그대로입니다.</p>
            <p>tokens.json과 SKILL.md를 AI 빌더에 함께 넘기면 새로 만드는 페이지도 같은 스타일을 따릅니다.</p>
          </section>

          <div className="flex flex-wrap gap-3">
            <LinkButton variant="secondary" href={`/projects/${id}/compare`}>
              이전: 3안 비교
            </LinkButton>
          </div>
        </aside>
      </div>
    </>
  );
}

function Step({ n, children }: { n: number; children: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <span aria-hidden className="flex size-6 shrink-0 items-center justify-center rounded-full bg-ink text-xs font-medium text-paper">
        {n}
      </span>
      <div className="min-w-0 flex-1 pt-0.5">{children}</div>
    </li>
  );
}
