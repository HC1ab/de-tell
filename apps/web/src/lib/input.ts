// 입력 화면(#19)의 URL·zip 검사. 서버도 같은 검사를 하지만, 요청 전에 바로 알려 준다.

/** services/worker/worker/collector/upload.py MAX_UPLOAD_BYTES와 같게 */
export const MAX_ZIP_BYTES = 20 * 1024 * 1024;

/** 'example.com'처럼 스킴 없이 쓰면 https://를 붙인다. 쓸 수 없는 주소면 오류 메시지 */
export function normalizeUrl(raw: string): { url: string } | { error: string } {
  const s = raw.trim();
  if (!s) return { error: "사이트 주소를 입력해 주세요." };
  const withScheme = /^[a-z][a-z\d+.-]*:\/\//i.test(s) ? s : `https://${s}`;
  let u: URL;
  try {
    u = new URL(withScheme);
  } catch {
    return { error: "주소 형식이 올바르지 않습니다. 예: https://example.com" };
  }
  if (u.protocol !== "http:" && u.protocol !== "https:") return { error: "http 또는 https 주소를 입력해 주세요." };
  if (!u.hostname.includes(".") && u.hostname !== "localhost") return { error: "주소 형식이 올바르지 않습니다. 예: https://example.com" };
  return { url: u.href };
}

/** 올릴 수 없는 파일이면 오류 메시지 */
export function checkZip(file: Pick<File, "name" | "size">): string | null {
  if (!file.name.toLowerCase().endsWith(".zip")) return "zip 파일만 올릴 수 있습니다. HTML·CSS 파일을 zip으로 묶어 주세요.";
  if (file.size > MAX_ZIP_BYTES) return `파일이 너무 큽니다 (${(file.size / 1024 / 1024).toFixed(1)}MB). 20MB까지 올릴 수 있습니다.`;
  if (file.size === 0) return "빈 파일입니다.";
  return null;
}
