"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { api, type ProjectCreated } from "@/lib/api.ts";
import { checkZip, normalizeUrl } from "@/lib/input.ts";
import { useJob } from "@/lib/use-job.ts";
import { Button, ErrorBox, JobProgress, PageTitle } from "@/components/ui";
import { FileDrop } from "@/components/file-drop";

const PHASES = { collect: "1/2 페이지 수집", diagnose: "2/2 AI 티 진단" } as const;

// 입력 화면 (#19, FR-01·FR-02): URL 또는 zip → 수집 → 진단 → 진단 화면
export default function InputPage() {
  const router = useRouter();
  const { job, error, running, run, wait } = useJob();
  const [phase, setPhase] = useState<keyof typeof PHASES>("collect");
  const [source, setSource] = useState<"url" | "zip">("url");
  const [urlError, setUrlError] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const zipInput = useRef<HTMLInputElement>(null);

  const start = (from: "url" | "zip", create: () => Promise<ProjectCreated>) => {
    setSource(from);
    setPhase("collect");
    run(async () => {
      const { project, job } = await create();
      await wait(job.url);
      setPhase("diagnose");
      const diagnose = await api.startDiagnosis(project.id);
      await wait(diagnose.url);
      router.push(`/projects/${project.id}/diagnosis`);
    });
  };

  const submitUrl = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const r = normalizeUrl(String(new FormData(e.currentTarget).get("url") ?? ""));
    if ("error" in r) {
      setUrlError(r.error);
      return;
    }
    setUrlError(null);
    setFileName(null);
    start("url", () => api.createProject(r.url));
  };

  const submitZip = (file: File) => {
    setFileName(file.name);
    start("zip", () => api.uploadProject(file));
  };

  return (
    <div className="max-w-xl">
      <PageTitle lead="공개 URL이나 HTML·CSS zip을 넣으면 페이지를 수집해 AI 티 신호를 진단합니다.">사이트 진단</PageTitle>

      <form onSubmit={submitUrl} noValidate className="space-y-2">
        <label htmlFor="url" className="block text-sm font-medium">
          사이트 주소
        </label>
        <div className="flex gap-2">
          <input
            id="url"
            name="url"
            type="text"
            inputMode="url"
            autoComplete="url"
            placeholder="https://example.com"
            disabled={running}
            aria-invalid={!!urlError}
            aria-describedby="url-error"
            onChange={() => urlError && setUrlError(null)}
            className="flex-1 rounded-md border border-line bg-white px-3 py-2 text-sm aria-invalid:border-danger"
          />
          <Button type="submit" disabled={running}>
            {running && source === "url" ? "진행 중…" : "진단 시작"}
          </Button>
        </div>
        <p id="url-error" role="alert" className="text-sm text-danger empty:hidden">
          {urlError}
        </p>
      </form>

      <div className="my-6 flex items-center gap-3 text-xs text-ink/50" aria-hidden>
        <span className="h-px flex-1 bg-line" />
        또는
        <span className="h-px flex-1 bg-line" />
      </div>

      <section aria-labelledby="zip-title">
        <h2 id="zip-title" className="mb-2 text-sm font-medium">
          HTML 파일 올리기
        </h2>
        <FileDrop
          title="zip 파일을 끌어다 놓거나 눌러서 고르세요"
          help="HTML·CSS를 담은 zip, 20MB까지. index.html이 있으면 그 페이지를 씁니다."
          accept=".zip,application/zip"
          disabled={running}
          check={([f]) => checkZip(f)}
          onFiles={([f]) => submitZip(f)}
          inputRef={zipInput}
        />
        {fileName && <p className="mt-2 text-sm text-ink/70">올린 파일: {fileName}</p>}
      </section>

      <div className="mt-6 space-y-4">
        {running && (
          <div className="space-y-2">
            <p className="text-sm font-medium">{PHASES[phase]}</p>
            <JobProgress job={job} />
          </div>
        )}
        {error && (
          <ErrorBox error={error}>
            {/* URL 수집이 막히면 서버가 hint로 zip 업로드를 권한다 (FR-01 수용 기준) */}
            {source === "url" && phase === "collect" && error.hint && (
              <Button variant="secondary" onClick={() => zipInput.current?.click()}>
                zip 파일 올리기
              </Button>
            )}
          </ErrorBox>
        )}
      </div>

      <ul className="mt-10 space-y-1 border-t border-line pt-4 text-xs text-ink/60">
        <li>로그인이 필요한 페이지는 수집하지 않습니다. 이럴 땐 HTML 파일을 zip으로 올려 주세요.</li>
        <li>수집한 원본(스크린샷·HTML)은 24시간 뒤 자동으로 삭제됩니다.</li>
      </ul>
    </div>
  );
}
