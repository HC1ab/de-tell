"use client";

import { useState, type Ref } from "react";
import { checkZip } from "@/lib/input.ts";

/**
 * zip 업로드 영역. 끌어다 놓거나 눌러서 고른다 (FR-02).
 * 실제 파일 입력은 화면에서만 숨겨 키보드(Tab·Enter·Space)로도 고를 수 있다.
 */
export function ZipDrop({
  disabled,
  onFile,
  inputRef,
}: {
  disabled?: boolean;
  onFile: (file: File) => void;
  inputRef?: Ref<HTMLInputElement>;
}) {
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pick = (file: File | undefined) => {
    if (!file || disabled) return;
    const err = checkZip(file);
    setError(err);
    if (!err) onFile(file);
  };

  return (
    <div>
      <label
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files[0]);
        }}
        className={`flex flex-col items-center gap-1 rounded-lg border-2 border-dashed px-6 py-8 text-center text-sm transition-colors focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ink ${
          disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer hover:bg-muted"
        } ${dragging ? "border-ink bg-muted" : "border-line"}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".zip,application/zip"
          disabled={disabled}
          aria-describedby="zip-help zip-error"
          className="sr-only"
          onChange={(e) => {
            pick(e.target.files?.[0]);
            e.target.value = ""; // 같은 파일을 다시 골라도 onChange가 오게
          }}
        />
        <span className="font-medium">zip 파일을 끌어다 놓거나 눌러서 고르세요</span>
        <span id="zip-help" className="text-ink/60">
          HTML·CSS를 담은 zip, 20MB까지. index.html이 있으면 그 페이지를 씁니다.
        </span>
      </label>
      <p id="zip-error" role="alert" className="mt-2 text-sm text-danger empty:hidden">
        {error}
      </p>
    </div>
  );
}
