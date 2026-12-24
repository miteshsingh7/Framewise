"use client";
import { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  Film,
  Image as Photo,
  Layers,
  Plus,
  ArrowUp,
  Check,
  X,
  ShieldCheck,
  Cloud,
  Play,
  LoaderCircle,
  ArrowUpRight,
  Sparkles,
  FolderOpen,
} from "lucide-react";

type Source = { id: string; name: string; kind: string };
type Citation = { id: string; name: string; t: number | null };
type Turn = {
  question: string;
  answer: string;
  refs: Citation[];
  status: string;
  cloud: boolean;
  ms?: number;
  token?: string;
};
const base = "http://127.0.0.1:8123";
const url = (id: string) => base + "/media/" + id;
const stamp = (t: number) =>
  String(Math.floor(t / 60)).padStart(2, "0") +
  ":" +
  String(Math.floor(t % 60)).padStart(2, "0") +
  (t % 1 ? (t % 1).toFixed(1).slice(1) : "");
async function api(path: string, body?: FormData | string) {
  const res = await fetch(
    base + path,
    body === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          body,
          headers: {
            "X-Framewise": "local",
            ...(typeof body === "string"
              ? { "Content-Type": "application/json" }
              : {}),
          },
        },
  );
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Please check your selection and try again.",
    );
  return data;
}
export default function Home() {
  const [files, setFiles] = useState<Source[]>([]),
    [ids, select] = useState<string[]>([]);
  const [turns, history] = useState<Turn[]>([]),
    [question, draft] = useState(""),
    [busy, working] = useState("Connecting");
  const [error, fail] = useState(""),
    [cloud, setCloud] = useState(false),
    [enabled, enable] = useState(false);
  const [preview, view] = useState<Citation | null>(null),
    [approval, confirm] = useState<Turn | null>(null);
  const input = useRef<HTMLInputElement>(null),
    bottom = useRef<HTMLDivElement>(null);
  const active = files.find((f) => f.id === preview?.id);
  async function refresh() {
    const s = await api("/state");
    setFiles(s.files);
    history(s.history);
    enable(s.cloud);
    return s.files as Source[];
  }
  useEffect(() => {
    refresh()
      .then((all) => select(all.slice(-8).map((f) => f.id)))
      .catch(() => fail("Cannot reach the local API. Reload to reconnect."))
      .finally(() => working(""));
  }, []);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [turns, busy]);
  async function add(items?: FileList) {
    if (busy || items?.length === 0) return;
    const form = new FormData();
    if (items) Array.from(items).forEach((f) => form.append("files", f));
    working("Indexing media");
    fail("");
    try {
      const added: Source[] = await api(items ? "/upload" : "/examples", form);
      await refresh();
      select([...new Set([...ids, ...added.map((f) => f.id)])].slice(-8));
    } catch (e) {
      fail((e as Error).message);
      await refresh().catch(() => {});
    } finally {
      working("");
      if (input.current) input.current.value = "";
    }
  }
  async function ask(q: string, token?: string) {
    if (!q.trim() || !ids.length || busy) return;
    confirm(null);
    working("Checking sources");
    fail("");
    draft(q);
    try {
      const t = await api(
        "/ask",
        JSON.stringify({ question: q.trim(), ids, cloud, token }),
      );
      if (t.status === "approval") {
        confirm(t);
        return;
      }
      history(t.status === "cleared" ? [] : [...turns, t]);
      draft("");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      working("");
    }
  }
  const selected = files.filter((f) => ids.includes(f.id));
  const prompts = [
    ...(selected.some((f) => f.kind !== "audio")
      ? ["What text is visible?", "Compare the dominant colors."]
      : []),
    ...(selected.some((f) => f.kind !== "image")
      ? ["When is the audio loudest?"]
      : []),
  ];
  return (
    <main
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        if (!approval) add(e.dataTransfer.files);
      }}
    >
      <aside>
        <header>
          <span className="logo">
            <Layers size={23} />
          </span>
          Framewise
        </header>
        <div className="row">
          <strong>Sources</strong>
          <small>{ids.length} selected</small>
        </div>
        <input
          hidden
          multiple
          type="file"
          ref={input}
          accept=".jpg,.jpeg,.png,.webp,.wav,.mp3,.flac,.ogg,.m4a,.mp4,.webm"
          onChange={(e) => e.target.files && add(e.target.files)}
        />
        <button
          className="add"
          disabled={!!busy}
          onClick={() => input.current?.click()}
        >
          <Plus size={18} /> Add media
        </button>
        <div className="list">
          {!files.length && (
            <div className="drop">
              <FolderOpen />
              <b>Drop files here</b>Images, video or audio
              <br />
              Up to 40 MiB per file
            </div>
          )}
          {files.map((f) => (
            <div
              key={f.id}
              className={"file " + (ids.includes(f.id) ? "on" : "")}
            >
              <button
                aria-label={"Preview " + f.name}
                onClick={() => view({ ...f, t: f.kind === "image" ? null : 0 })}
                className="thumb"
              >
                {f.kind === "audio" ? (
                  <AudioLines />
                ) : (
                  <img src={url(f.id) + "?thumb=true"} alt="" />
                )}
              </button>
              <button
                className="pick"
                aria-pressed={ids.includes(f.id)}
                disabled={!!busy}
                onClick={() =>
                  ids.includes(f.id)
                    ? select(ids.filter((i) => i !== f.id))
                    : ids.length < 8
                      ? select([...ids, f.id])
                      : fail("Select up to eight sources.")
                }
              >
                <span>
                  {f.name}
                  <small>{f.kind}</small>
                </span>
                <i>{ids.includes(f.id) && <Check size={13} />}</i>
              </button>
            </div>
          ))}
        </div>
        <button className="demo" disabled={!!busy} onClick={() => add()}>
          <Play size={15} /> Load sample files
        </button>
        <footer>
          <ShieldCheck size={18} /> Saved on this device
        </footer>
      </aside>
      <section>
        <div className="bar">
          <b>Media chat</b>
          {turns.length > 0 && (
            <button
              className="mode"
              disabled={!!busy || !ids.length}
              onClick={() => ask("Clear chat")}
            >
              Clear chat
            </button>
          )}
          <span>
            <span className="dot" />
            {cloud ? "Cloud with approval" : "Local analysis"}
          </span>
        </div>
        <article aria-live="polite">
          {!turns.length && (
            <div className="hero">
              <div className="art">
                <Photo />
                <Film />
                <AudioLines />
              </div>
              <h1>
                {ids.length
                  ? "What would you like to find?"
                  : "Explore your media"}
              </h1>
              <p>
                {ids.length
                  ? "Ask about the selected files. Open a citation to check the source."
                  : "Add files or try the sample set to compare images, find moments in video and inspect audio."}
              </p>
              {ids.length > 0 && (
                <div className="suggest">
                  {prompts.map((p) => (
                    <button key={p} disabled={!!busy} onClick={() => ask(p)}>
                      {p}
                      <ArrowUpRight size={15} />
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          {turns.map((t, i) => (
            <div className="turn" key={i}>
              <div className="bubble">{t.question}</div>
              <div className="by">
                <Layers size={18} />
                Framewise{" "}
                <small>
                  {t.cloud ? "Cloud" : "Local"}
                  {t.ms !== undefined ? " · " + t.ms + " ms" : ""}
                </small>
              </div>
              <div className="answer">{t.answer}</div>
              <div className="refs">
                {t.refs.map((r, j) => (
                  <button key={j} onClick={() => view(r)}>
                    {r.t === null ? <Photo size={14} /> : <Play size={13} />}
                    {r.name} {r.t !== null && <b>{stamp(r.t)}</b>}
                  </button>
                ))}
              </div>
            </div>
          ))}
          {busy && (
            <div className="busy">
              <LoaderCircle size={16} />
              {busy}…
            </div>
          )}
          <div ref={bottom} />
        </article>
        <div className="compose">
          {error && (
            <button className="error" onClick={() => fail("")}>
              {error}
              <X size={14} />
            </button>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(question);
            }}
          >
            <textarea
              rows={2}
              maxLength={1200}
              value={question}
              disabled={!!busy}
              placeholder="Ask about your media…"
              onChange={(e) => draft(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  ask(question);
                }
              }}
            />
            <div className="row">
              <button
                type="button"
                className="mode"
                disabled={!!busy}
                onClick={() =>
                  enabled
                    ? setCloud(!cloud)
                    : fail(
                        "Set OPENAI_API_KEY and recreate the API container to enable cloud analysis.",
                      )
                }
              >
                {cloud ? <Cloud size={16} /> : <Sparkles size={16} />}
                {cloud ? "Ask in cloud" : "Local"} · {ids.length} sources
              </button>
              <button
                className="send"
                aria-label="Send question"
                disabled={!ids.length || !question.trim() || !!busy}
              >
                <ArrowUp size={21} />
              </button>
            </div>
          </form>
          <small>
            Local mode checks text, color and audio levels. Clips are analyzed
            up to 60 seconds.
          </small>
        </div>
      </section>
      {(preview || approval) && (
        <div
          className="overlay"
          onClick={() => {
            view(null);
            confirm(null);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            className="dialog"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                view(null);
                confirm(null);
              }
            }}
          >
            <div className="row">
              <b>{approval ? "Confirm action" : active?.name}</b>
              <button
                autoFocus
                aria-label="Close"
                onClick={() => {
                  view(null);
                  confirm(null);
                }}
              >
                <X />
              </button>
            </div>
            {approval ? (
              <>
                <p>{approval.answer}</p>
                {cloud && <p>{selected.map((f) => f.name).join(", ")}</p>}
                <button
                  className="add"
                  onClick={() => ask(question, approval.token)}
                >
                  Approve once
                </button>
              </>
            ) : (
              preview &&
              active &&
              (active.kind === "image" ? (
                <img src={url(active.id)} alt={active.name} />
              ) : active.kind === "video" ? (
                <video
                  controls
                  preload="auto"
                  src={url(active.id) + "#t=" + preview.t}
                />
              ) : (
                <audio
                  controls
                  preload="auto"
                  src={url(active.id) + "#t=" + preview.t}
                />
              ))
            )}
          </div>
        </div>
      )}
    </main>
  );
}
