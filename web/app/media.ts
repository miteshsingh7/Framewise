export type Source = {
  id: string;
  name: string;
  kind: "audio" | "image" | "video";
  duration: number | null;
  waveform: number[] | null;
  size: number | null;
};
export type Citation = Pick<Source, "id" | "name"> & { t: number | null };
export type Turn = {
  question: string;
  answer: string;
  refs: Citation[];
  cloud: boolean;
  status: string;
};
export type Workspace = { files: Source[]; history: Turn[]; cloud: boolean };
export type RequestBody = {
  question: string;
  ids: string[];
  cloud: boolean;
  token?: string;
};
export type Approval = {
  action: "clear" | "cloud";
  token: string;
  answer: string;
};
export type Result = Turn | Approval;
const base = "http://127.0.0.1:" + (process.env.NEXT_PUBLIC_API_PORT || "8123");
export const mediaUrl = (id: string) => base + "/media/" + id;
export function stamp(seconds: number) {
  const tenths = Math.round(seconds * 10);
  const minutes = String(Math.floor(tenths / 600)).padStart(2, "0");
  const sec = String(Math.floor(tenths / 10) % 60).padStart(2, "0");
  return minutes + ":" + sec + (tenths % 10 ? "." + (tenths % 10) : "");
}
export function bytes(n: number | null) {
  if (n === null) return "—";
  if (n < 1024) return n + " B";
  if (n < 1048576) return Math.ceil(n / 1024) + " KB";
  return (n / 1048576).toFixed(1) + " MB";
}
export async function api<T>(
  path: string,
  body?: FormData | RequestBody,
): Promise<T> {
  const data = body instanceof FormData;
  const response = await fetch(
    base + path,
    body === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          body: data ? body : JSON.stringify(body),
          headers: {
            "X-Framewise": "local",
            ...(data ? {} : { "Content-Type": "application/json" }),
          },
        },
  );
  if (!response.ok) {
    const message = await response.json().catch(() => null);
    throw Error(
      typeof message?.detail === "string"
        ? message.detail
        : "Could not finish that request. Check the file and try again.",
    );
  }
  return response.json();
}
