"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api.ts";
import { useJob } from "@/lib/use-job.ts";
import { Button, ErrorBox, JobProgress, PageTitle } from "@/components/ui";

// 입력 → 수집 → 진단까지 이어 붙인 최소 화면. zip 업로드·안내 문구는 #19에서.
export default function InputPage() {
  const router = useRouter();
  const { job, error, running, run, wait } = useJob();

  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const url = String(new FormData(e.currentTarget).get("url") ?? "").trim();
    run(async () => {
      const { project, job } = await api.createProject(url);
      await wait(job.url);
      const diagnose = await api.startDiagnosis(project.id);
      await wait(diagnose.url);
      router.push(`/projects/${project.id}/diagnosis`);
    });
  };

  return (
    <div className="max-w-xl">
      <PageTitle lead="공개 URL을 넣으면 페이지를 수집해 AI 티 신호를 진단합니다.">사이트 진단</PageTitle>
      <form onSubmit={submit} className="space-y-3">
        <label htmlFor="url" className="block text-sm font-medium">
          사이트 주소
        </label>
        <div className="flex gap-2">
          <input
            id="url"
            name="url"
            type="url"
            required
            placeholder="https://example.com"
            disabled={running}
            className="flex-1 rounded-md border border-line bg-white px-3 py-2 text-sm"
          />
          <Button type="submit" disabled={running}>
            {running ? "진행 중…" : "진단 시작"}
          </Button>
        </div>
      </form>
      <div className="mt-6 space-y-4">
        {running && <JobProgress job={job} />}
        {error && <ErrorBox error={error} />}
      </div>
    </div>
  );
}
