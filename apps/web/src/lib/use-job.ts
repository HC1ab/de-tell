"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, isAbort, pollJob, type Job } from "./api.ts";

/**
 * 작업 상태 폴링 훅. run 안에서 wait(job.url)로 작업을 기다리면 job에 진행률이, error에 실패 메시지가 담긴다.
 * 화면을 떠나면 폴링을 멈춘다.
 *
 *   const { job, error, running, run, wait } = useJob();
 *   run(async () => { const c = await api.createProject(url); await wait(c.job.url); router.push(...) });
 */
export function useJob() {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [running, setRunning] = useState(false);
  const ctrl = useRef<AbortController | null>(null);

  useEffect(() => {
    const c = new AbortController();
    ctrl.current = c;
    return () => c.abort();
  }, []);

  const wait = useCallback((url: string) => pollJob(url, { onUpdate: setJob, signal: ctrl.current?.signal }), []);

  const run = useCallback(async (fn: () => Promise<void>) => {
    setRunning(true);
    setError(null);
    setJob(null);
    try {
      await fn();
    } catch (e) {
      if (isAbort(e)) return;
      setError(e instanceof ApiError ? e : new ApiError("UNKNOWN", "알 수 없는 오류가 발생했습니다."));
    } finally {
      if (!ctrl.current?.signal.aborted) setRunning(false);
    }
  }, []);

  return { job, error, running, run, wait };
}
