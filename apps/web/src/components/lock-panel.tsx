"use client";

import { useMemo, useState } from "react";
import {
  brandCandidates,
  isS01Color,
  nodeLabel,
  parentNode,
  pickNode,
  sectionNodes,
  type FullNode,
  type FullTree,
} from "@/lib/direction.ts";
import { StageSection } from "./landing/stage";
import { ScreenshotView } from "./screenshot-view";
import { Button, Tag } from "./ui";

export type LockChoice = { colors: string[]; selectors: string[] };

// 잠금: 브랜드색 후보와 색 잠금, 미리보기 클릭으로 요소·섹션 잠금 (#32, FR-06·07, PRD 10.1절)
export function LockPanel({
  tree,
  screenshot,
  value,
  onChange,
}: {
  /** 데스크톱 스타일 트리. 원본이 지워졌거나 못 읽었으면 null */
  tree: FullTree | null;
  screenshot: string | null;
  value: LockChoice;
  onChange: (next: LockChoice) => void;
}) {
  const candidates = useMemo(() => (tree ? brandCandidates(tree) : []), [tree]);
  const sections = useMemo(() => (tree ? sectionNodes(tree) : []), [tree]);
  const [picked, setPicked] = useState<FullNode | null>(null);

  const bySelector = useMemo(() => new Map(tree?.nodes.map((n) => [n.selector, n])), [tree]);
  const lockedNodes = value.selectors.flatMap((s) => bySelector.get(s) ?? []);
  const s01 = value.colors.filter(isS01Color);
  const topS01 = candidates[0] && isS01Color(candidates[0].hex) && !value.colors.includes(candidates[0].hex);

  const toggleColor = (hex: string, on: boolean) =>
    onChange({ ...value, colors: on ? [...value.colors, hex] : value.colors.filter((c) => c !== hex) });
  const toggleSelector = (selector: string, on: boolean) =>
    onChange({ ...value, selectors: on ? [...value.selectors, selector] : value.selectors.filter((s) => s !== selector) });
  const pickedLocked = !!picked && value.selectors.includes(picked.selector);
  const up = picked && tree ? parentNode(tree, picked) : null;

  return (
    <StageSection id="lock-title" n="01" title="잠금" lead="바꾸지 않을 색과 요소를 고릅니다. 잠근 것은 3안 모두 그대로 둡니다.">

      {/* 1. 브랜드색 */}
      <div className="space-y-4">
        <div>
          <h3 className="font-medium">브랜드색</h3>
          <p className="mt-0.5 text-xs text-ink/70">
            원본에서 가장 넓게 쓰인 색입니다. 기본값은 &lsquo;기존 브랜드색 유지&rsquo;이며, 잠그지 않은 색은 3안이 새 색으로 바꿉니다.
          </p>
        </div>
        {!tree ? (
          <p className="text-sm text-ink/70">원본 스타일을 읽지 못해 브랜드색 후보를 낼 수 없습니다.</p>
        ) : candidates.length === 0 ? (
          <p className="text-sm text-ink/70">원본에서 브랜드색 후보를 찾지 못했습니다. 흰색·회색·검정 위주로 된 화면입니다.</p>
        ) : (
          <fieldset>
            <legend className="sr-only">잠글 브랜드색</legend>
            <div className="flex flex-wrap gap-2">
              {candidates.map((c, i) => (
                <label
                  key={c.hex}
                  className="flex cursor-pointer items-center gap-3 rounded-2xl border border-line bg-surface/60 p-3 pr-4 text-sm has-checked:border-ink has-checked:ring-1 has-checked:ring-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink"
                >
                  <input
                    type="checkbox"
                    className="sr-only"
                    checked={value.colors.includes(c.hex)}
                    onChange={(e) => toggleColor(c.hex, e.target.checked)}
                  />
                  <span aria-hidden className="size-9 shrink-0 rounded-lg border border-ink/10" style={{ background: c.hex }} />
                  <span>
                    <span className="block font-medium tabular-nums">
                      {c.hex.toUpperCase()}
                      <span className="ml-1.5 text-xs font-normal text-ink/70">{value.colors.includes(c.hex) ? "잠금" : "바꿈"}</span>
                    </span>
                    <span className="block text-xs text-ink/70">
                      {i === 0 ? "주 브랜드색 후보" : `후보 ${i + 1}`}, 색 있는 면적의 {Math.round(c.share * 100)}%
                    </span>
                  </span>
                  {isS01Color(c.hex) && <Tag>S01 보라·인디고</Tag>}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <p aria-live="polite" className="text-sm empty:hidden">
          {topS01 && (
            <>
              <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />
              주 브랜드색 후보 {candidates[0].hex.toUpperCase()}은 AI 티 신호(S01 보라·인디고 주색)라 기본으로 잠그지 않았습니다.
              브랜드색이 맞다면 눌러서 잠가 주세요.{" "}
            </>
          )}
          {s01.length > 0 && (
            <>
              <span aria-hidden className="mr-2 inline-block size-2 rounded-full bg-coral align-middle" />
              잠근 {s01.map((h) => h.toUpperCase()).join(", ")}은 AI 티 신호(S01 보라·인디고 주색)에 해당합니다. 색은 그대로 두고 쓰는
              면적과 조합색을 바꿔 완화합니다.
            </>
          )}
        </p>
      </div>

      {/* 2. 요소·섹션 */}
      <div className="space-y-4 border-t border-line pt-8">
        <div>
          <h3 className="font-medium">요소·섹션</h3>
          <p className="mt-0.5 text-xs text-ink/70">
            로고 영역이나 손대지 않을 섹션을 잠급니다. 잠근 요소는 수정 대상과 AI 티 신호 판정에서 빠집니다.
          </p>
        </div>
        {!tree || !screenshot ? (
          <p className="text-sm text-ink/70">원본 미리보기가 없어 요소를 고를 수 없습니다. 원본은 24시간 뒤 삭제됩니다.</p>
        ) : (
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,20rem)]">
            <div className="space-y-2">
              <p className="text-xs text-ink/70">
                미리보기를 누르면 그 자리의 요소를 고릅니다. 데스크톱 화면에서 고르며, 같은 요소는 모바일에서도 잠깁니다.
              </p>
              <ScreenshotView
                src={screenshot}
                alt="원본 페이지 데스크톱 스크린샷. 눌러서 잠글 요소를 고릅니다"
                boxes={picked ? [picked.bbox] : []}
                marks={lockedNodes.map((n) => n.bbox)}
                label={picked && tree ? nodeLabel(tree, picked) : ""}
                onPick={({ x, y }) => setPicked(pickNode(tree, x, y))}
                follow={false}
              />
              <p className="flex items-center gap-4 text-xs text-ink/70">
                <span className="inline-flex items-center gap-1.5">
                  <span aria-hidden className="size-3 rounded-sm bg-coral/40 outline-2 outline-coral" /> 고른 요소
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span aria-hidden className="size-3 rounded-sm border-2 border-dashed border-ink" /> 잠근 요소
                </span>
              </p>
            </div>

            <div className="space-y-6">
              <div aria-live="polite" className="rounded-2xl border border-line bg-surface/60 p-4 text-sm">
                {picked ? (
                  <>
                    <p className="font-medium">{nodeLabel(tree, picked)}</p>
                    <p className="mt-0.5 break-all font-mono text-[11px] text-ink/60">{picked.selector}</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button onClick={() => toggleSelector(picked.selector, !pickedLocked)} variant={pickedLocked ? "secondary" : "primary"}>
                        {pickedLocked ? "잠금 풀기" : "이 요소 잠그기"}
                      </Button>
                      {up && (
                        <Button variant="secondary" onClick={() => setPicked(up)}>
                          감싼 영역으로
                        </Button>
                      )}
                    </div>
                  </>
                ) : (
                  <p className="text-ink/70">아직 고른 요소가 없습니다.</p>
                )}
              </div>

              {sections.length > 0 && (
                <fieldset>
                  <legend className="mb-2 text-sm font-medium">섹션 바로 고르기</legend>
                  <div className="space-y-1.5">
                    {sections.map((n) => (
                      <label
                        key={n.selector}
                        className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-line bg-surface/60 px-3 py-2 text-sm has-checked:border-ink"
                      >
                        <input
                          type="checkbox"
                          className="accent-ink"
                          checked={value.selectors.includes(n.selector)}
                          onChange={(e) => toggleSelector(n.selector, e.target.checked)}
                        />
                        <span className="min-w-0 truncate">{nodeLabel(tree, n)}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}

              <div>
                <h4 className="mb-2 text-sm font-medium">잠근 요소 {value.selectors.length}개</h4>
                {value.selectors.length === 0 ? (
                  <p className="text-xs text-ink/70">잠근 요소가 없으면 페이지 전체를 고칩니다.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {value.selectors.map((s) => {
                      const n = bySelector.get(s);
                      return (
                        <li key={s} className="flex items-center justify-between gap-3 rounded-xl bg-muted px-3 py-2 text-sm">
                          <span className="min-w-0 truncate">{n ? nodeLabel(tree, n) : s}</span>
                          <button
                            type="button"
                            onClick={() => toggleSelector(s, false)}
                            className="shrink-0 text-xs text-ink/70 underline hover:text-ink"
                          >
                            해제<span className="sr-only"> {n ? nodeLabel(tree, n) : s}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </StageSection>
  );
}
