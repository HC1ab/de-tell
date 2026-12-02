"use client";

import { MOODS, type ColorChoice, type PresetId, type PresetsOut } from "@/lib/direction.ts";
import { FONT_CLASS, RADIUS } from "@/lib/reference.ts";
import { Tag } from "./ui";

const card =
  "flex cursor-pointer gap-3 rounded-2xl border border-line bg-paper p-3.5 text-sm has-checked:border-ink has-checked:ring-1 has-checked:ring-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink";

const Heading = ({ id, title, lead }: { id: string; title: string; lead: string }) => (
  <header>
    <h2 id={id} className="text-2xl font-light tracking-tight">
      {title} <span className="text-sm font-normal text-ink/70">(선택)</span>
    </h2>
    <p className="mt-1 text-sm text-ink/70">{lead}</p>
  </header>
);

// 색감: 무드 칩 6종 또는 메인 색 직접 입력 (#33, FR-08)
export function ColorPanel({ value, onChange }: { value: ColorChoice; onChange: (next: ColorChoice) => void }) {
  const mainHex = value?.kind === "main" ? value.hex : "#2f5d50";
  return (
    <section aria-labelledby="color-title" className="space-y-6">
      <Heading id="color-title" title="색감" lead="새 팔레트의 분위기를 고릅니다. 본문 글자 대비는 어떤 색감이든 4.5:1 이상으로 맞춥니다." />
      <div className="space-y-4 rounded-3xl border border-line bg-surface p-6">
        <fieldset>
          <legend className="sr-only">색감</legend>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {MOODS.map((m) => (
              <label key={m.id} className={card}>
                <input
                  type="radio"
                  name="color"
                  className="sr-only"
                  checked={value?.kind === "mood" && value.mood === m.id}
                  onChange={() => onChange({ kind: "mood", mood: m.id })}
                />
                <span aria-hidden className="flex shrink-0 -space-x-1.5 pt-0.5">
                  {m.swatch.map((hex) => (
                    <span key={hex} className="size-6 rounded-full border-2 border-paper" style={{ background: hex }} />
                  ))}
                </span>
                <span>
                  <span className="block font-medium">{m.label}</span>
                  <span className="block text-xs text-ink/70">{m.help}</span>
                </span>
              </label>
            ))}
            <label className={card}>
              <input
                type="radio"
                name="color"
                className="sr-only"
                checked={value?.kind === "main"}
                onChange={() => onChange({ kind: "main", hex: mainHex })}
              />
              <span aria-hidden className="size-6 shrink-0 rounded-full border-2 border-paper" style={{ background: mainHex }} />
              <span className="min-w-0">
                <span className="block font-medium">메인 색 직접 입력</span>
                <span className="block text-xs text-ink/70">이 색을 주색으로 고정합니다</span>
              </span>
            </label>
          </div>
        </fieldset>

        {value?.kind === "main" && (
          <label className="flex items-center gap-3 text-sm">
            <span className="font-medium">메인 색</span>
            <input
              type="color"
              value={value.hex}
              onChange={(e) => onChange({ kind: "main", hex: e.target.value })}
              className="h-9 w-14 cursor-pointer rounded border-0 bg-transparent p-0"
            />
            <span className="tabular-nums text-ink/70">{value.hex.toUpperCase()}</span>
          </label>
        )}

        <p className="flex items-center justify-between gap-4 text-xs text-ink/70">
          <span>고르지 않으면 원본 브랜드색을 씨앗으로 팔레트를 만듭니다.</span>
          {value && (
            <button type="button" onClick={() => onChange(null)} className="shrink-0 underline hover:text-ink">
              색감 고르지 않기
            </button>
          )}
        </p>
      </div>
    </section>
  );
}

const asList = (v: unknown) => (Array.isArray(v) ? v : []);

// 프리셋 6종과 추천 순위 (#33, FR-09)
export function PresetPanel({
  presets,
  value,
  onChange,
  conflict,
}: {
  presets: PresetsOut | null;
  value: PresetId | null;
  onChange: (next: PresetId | null) => void;
  /** 고정한 색이 고른 프리셋 범위 밖일 때 알림 (10.1절 충돌 표) */
  conflict: React.ReactNode;
}) {
  const recommended = presets?.presets.find((p) => p.id === presets.recommended);
  return (
    <section aria-labelledby="preset-title" className="space-y-6">
      <Heading id="preset-title" title="프리셋" lead="정해진 값이 아니라 범위입니다. 3안은 이 범위 안에서 서로 다르게 뽑습니다." />
      <div className="space-y-4 rounded-3xl border border-line bg-surface p-6">
        {!presets ? (
          <p className="text-sm text-ink/70">프리셋을 불러오는 중…</p>
        ) : (
          <fieldset>
            <legend className="sr-only">프리셋</legend>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {presets.presets.map((p) => {
                const fonts = asList(p.ranges.font_class).map((f) => FONT_CLASS[f as keyof typeof FONT_CLASS] ?? String(f));
                const radius = asList(p.ranges.radius).map((r) => RADIUS[r as 0 | 1 | 2]?.split(" ")[0] ?? String(r));
                return (
                  <label key={p.id} className={`${card} flex-col gap-2`}>
                    <input
                      type="radio"
                      name="preset"
                      className="sr-only"
                      checked={value === p.id}
                      onChange={() => onChange(p.id as PresetId)}
                    />
                    <span className="flex items-start justify-between gap-2">
                      <span className="font-medium">{p.name}</span>
                      {p.rank != null && <Tag tone={p.rank === 1 ? "strong" : "plain"}>추천 {p.rank}순위</Tag>}
                    </span>
                    <span className="text-xs text-ink/70">{p.description}</span>
                    <span className="flex flex-wrap gap-1">
                      {fonts.map((f) => (
                        <Tag key={f}>{f}</Tag>
                      ))}
                      {radius.length > 0 && <Tag>모서리 {radius.join("·")}</Tag>}
                    </span>
                    {p.rank === 1 && p.reasons && p.reasons.length > 0 && (
                      <span className="text-xs text-ink/80">추천 이유: {p.reasons.join(", ")}</span>
                    )}
                  </label>
                );
              })}
            </div>
          </fieldset>
        )}
        <p className="flex items-center justify-between gap-4 text-xs text-ink/70">
          <span>
            {value
              ? "고른 프리셋의 범위로 3안을 만듭니다."
              : recommended
                ? `고르지 않으면 추천 1순위인 '${recommended.name}' 범위로 만듭니다.`
                : "고르지 않으면 진단 결과로 추천한 1순위 프리셋을 씁니다."}
          </span>
          {value && (
            <button type="button" onClick={() => onChange(null)} className="shrink-0 underline hover:text-ink">
              추천에 맡기기
            </button>
          )}
        </p>
        <div aria-live="polite" className="text-sm empty:hidden">
          {conflict}
        </div>
      </div>
    </section>
  );
}
