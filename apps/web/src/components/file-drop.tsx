"use client";

import { useId, useState, type Ref } from "react";

/**
 * 파일 업로드 영역. 끌어다 놓거나 눌러서 고른다 (zip 업로드 FR-02, 참고 스크린샷 FR-10).
 * 실제 파일 입력은 화면에서만 숨겨 키보드(Tab·Enter·Space)로도 고를 수 있다.
 * check가 오류 메시지를 돌려주면 onFiles를 부르지 않는다.
 */
export function FileDrop({
  title,
  help,
  accept,
  multiple,
  disabled,
  check,
  onFiles,
  inputRef,
}: {
  title: string;
  help: string;
  accept: string;
  multiple?: boolean;
  disabled?: boolean;
  check: (files: File[]) => string | null;
  onFiles: (files: File[]) => void;
  inputRef?: Ref<HTMLInputElement>;
}) {
  const id = useId();
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pick = (list: FileList | null | undefined) => {
    const files = [...(list ?? [])];
    if (!files.length || disabled) return;
    const err = check(multiple ? files : files.slice(0, 1));
    setError(err);
    if (!err) onFiles(multiple ? files : files.slice(0, 1));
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
          pick(e.dataTransfer.files);
        }}
        className={`flex flex-col items-center gap-1 rounded-lg border-2 border-dashed px-6 py-8 text-center text-sm transition-colors focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ink ${
          disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer hover:border-ink/50"
        } ${dragging ? "border-ink bg-muted" : "border-ink/25"}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          multiple={multiple}
          disabled={disabled}
          aria-describedby={`${id}-help ${id}-error`}
          className="sr-only"
          onChange={(e) => {
            pick(e.target.files);
            e.target.value = ""; // 같은 파일을 다시 골라도 onChange가 오게
          }}
        />
        <span className="font-medium">{title}</span>
        <span id={`${id}-help`} className="text-ink/70">
          {help}
        </span>
      </label>
      <p id={`${id}-error`} role="alert" className="mt-2 text-sm text-danger empty:hidden">
        {error}
      </p>
    </div>
  );
}
