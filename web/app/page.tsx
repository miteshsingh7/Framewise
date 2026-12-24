"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronDown,
  FilePlus2,
  HardDrive,
  HelpCircle,
  LoaderCircle,
  Play,
  Trash2,
  X,
} from "lucide-react";
import {
  api,
  stamp,
  Workspace,
  Source,
  Turn,
  Citation,
  Approval,
  RequestBody,
  Result,
} from "./media";
import { Viewer, Library, icons } from "./viewer";

type Pending = Approval & { request: RequestBody };
type Popup = Pending | "help" | null;

function message(e: unknown) {
  return e instanceof TypeError
    ? "Can't reach the local API. Check Docker and reload the page."
    : e instanceof Error
      ? e.message
      : "Something went wrong. Try again.";
}
function ideas(files: Source[]) {
  if (!files.length)
    return [
      "Which files mention Brighton?",
      "What changes in the video?",
      "When is the audio loudest?",
    ];
  const has = (kind: string) => files.some((f) => f.kind === kind);
  return [
    ...(has("image") || has("video") ? ["What text is visible?"] : []),
    ...(has("video") ? ["What changes in the video?"] : []),
    ...(has("image") ? ["What is the dominant color in the image?"] : []),
    ...(has("audio")
      ? ["When is the audio loudest?", "How long is the audio?"]
      : []),
  ].slice(0, 4);
}
function Entry({
  turn,
  index,
  files,
  preview,
  active,
}: {
  turn: Turn;
  index: number;
  files: Source[];
  preview: (r: Citation) => void;
  active: Citation | null;
}) {
  return (
    <section className="turn">
      <div className="qnum">
        Q{String(index + 1).padStart(2, "0")} &nbsp; / &nbsp;{" "}
        {turn.cloud ? "OpenAI" : "Local"}
      </div>
      <h3>{turn.question}</h3>
      <div className="answer">{turn.answer}</div>
      <div className="refs">
        {turn.refs.map((r, i) => {
          const source = files.find((f) => f.id === r.id);
          const Icon = source ? icons[source.kind] : Play;
          return (
            <button
              key={i}
              disabled={!source}
              className={active?.id === r.id && active.t === r.t ? "cited" : ""}
              onClick={() => preview(r)}
            >
              <Icon />
              <span>{r.name}</span>
              {r.t !== null && <time>{stamp(r.t)}</time>}
              <ArrowUpRight />
            </button>
          );
        })}
      </div>
    </section>
  );
}

export default function Home() {
  const [files, setFiles] = useState<Source[]>([]);
  const [ids, setIds] = useState<string[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, draft] = useState("");
  const [busy, working] = useState("Connecting");
  const [error, fail] = useState("");
  const [cloud, setCloud] = useState(false);
  const [enabled, enable] = useState(false);
  const [cue, setCue] = useState<Citation | null>(null);
  const [seek, increment] = useState(0);
  const [expanded, expand] = useState(false);
  const [popup, show] = useState<Popup>(null);
  const input = useRef<HTMLInputElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const selected = files.filter((f) => ids.includes(f.id));
  const active = files.find((f) => f.id === cue?.id) ?? selected[0] ?? files[0];

  function preview(r: Citation) {
    setCue(r);
    increment((n) => n + 1);
    if (matchMedia("(max-width: 800px)").matches) expand(true);
  }
  function select(next: string[]) {
    setIds(next);
    try {
      localStorage.setItem("sources", JSON.stringify(next));
    } catch {}
  }
  function toggle(f: Source) {
    fail("");
    if (ids.includes(f.id)) select(ids.filter((id) => id !== f.id));
    else if (ids.length < 8) select([...ids, f.id]);
    else
      fail(
        "Uncheck a source before selecting another. You can use eight at once.",
      );
  }
  async function refresh() {
    const data = await api<Workspace>("/state");
    setFiles(data.files);
    setTurns(data.history);
    enable(data.cloud);
    return data.files;
  }
  useEffect(() => {
    refresh()
      .then((all) => {
        const available = all.map((f) => f.id);
        let saved: unknown;
        try {
          saved = JSON.parse(localStorage.getItem("sources") || "null");
        } catch {}
        if (Array.isArray(saved)) {
          const valid = Array.from(
            new Set<string>(saved.filter((id) => available.includes(id))),
          );
          if (valid.length || !saved.length) {
            setIds(valid.slice(0, 8));
            return;
          }
        }
        setIds(available.slice(-8));
      })
      .catch((e) => fail(message(e)))
      .finally(() => working(""));
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") expand(false);
    };
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, []);
  useEffect(() => {
    const pane = log.current;
    if (!pane) return;
    const toEnd = () => {
      pane.scrollTop = pane.scrollHeight;
    };
    toEnd();
    let width = pane.clientWidth;
    const observer = new ResizeObserver(() => {
      if (width !== pane.clientWidth) {
        width = pane.clientWidth;
        toEnd();
      }
    });
    observer.observe(pane);
    return () => observer.disconnect();
  }, [turns, busy]);
  useEffect(() => {
    if (popup) dialog.current?.showModal();
    else dialog.current?.close();
  }, [popup]);

  async function add(items?: FileList) {
    if (busy || popup || items?.length === 0) return;
    if (
      items &&
      (items.length > 8 ||
        Array.from(items).some((f) => f.size > 40 * 1024 * 1024))
    ) {
      fail("Choose up to eight files, each 40 MiB or smaller.");
      if (input.current) input.current.value = "";
      return;
    }
    const form = new FormData();
    if (items) Array.from(items).forEach((f) => form.append("files", f));
    working("Indexing files");
    fail("");
    try {
      const incoming = await api<Source[]>(
        items ? "/upload" : "/examples",
        form,
      );
      await refresh();
      const added = Array.from(new Set(incoming.map((f) => f.id)));
      const next = [...new Set([...added, ...ids])];
      select(next.slice(0, 8));
      if (next.length > 8)
        fail(
          "The eight newest selections are checked. You can change them under Sources.",
        );
      if (incoming[0]) {
        setCue({ ...incoming[0], t: incoming[0].kind === "image" ? null : 0 });
        increment((n) => n + 1);
      }
      return added;
    } catch (e) {
      fail(message(e));
      const all = await refresh().catch(() => files);
      select(
        [
          ...all
            .filter((f) => !files.some((old) => old.id === f.id))
            .map((f) => f.id),
          ...ids,
        ].slice(0, 8),
      );
    } finally {
      working("");
      if (input.current) input.current.value = "";
    }
  }
  async function submit(request: RequestBody) {
    const clear = /^(clear (chat|history)|delete chat history)[.!]*$/i.test(
      request.question,
    );
    if (!request.question || (!request.ids.length && !clear) || busy) return;
    fail("");
    show(null);
    working(
      clear
        ? "Checking history"
        : request.cloud
          ? "Checking cloud request"
          : "Searching sources",
    );
    try {
      const result = await api<Result>("/ask", request);
      if ("token" in result) {
        show({ ...result, request });
        return;
      }
      if (result.status === "cleared") {
        setTurns([]);
        if (clear && request.question === question.trim()) draft("");
      } else {
        setTurns((t) => [...t, result].slice(-80));
        draft("");
      }
    } catch (e) {
      fail(message(e));
    } finally {
      working("");
    }
  }
  const ask = (q: string) => submit({ question: q.trim(), ids, cloud });
  async function tryQuestion(q: string) {
    if (files.length) {
      await ask(q);
      return;
    }
    const samples = await add();
    if (samples?.length)
      await submit({ question: q, ids: samples, cloud: false });
  }
  const browse = () => input.current?.click();
  const count = ids.length + " " + (ids.length === 1 ? "source" : "sources");
  return (
    <main
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        if (!expanded) add(e.dataTransfer.files);
      }}
    >
      <header inert={expanded}>
        <div className="brand">
          <img src="/icon.svg" width="25" height="25" alt="" />
          Framewise
        </div>
        <div className="tools">
          <button
            className="text"
            aria-label="Workspace help"
            onClick={() => show("help")}
          >
            <HelpCircle />
            <span>Help</span>
          </button>
          <input
            type="file"
            hidden
            multiple
            ref={input}
            accept=".jpg,.jpeg,.png,.webp,.wav,.mp3,.flac,.ogg,.m4a,.mp4,.webm"
            onChange={(e) => e.target.files && add(e.target.files)}
          />
          <button className="primary" disabled={!!busy} onClick={browse}>
            <FilePlus2 />
            Add files
          </button>
        </div>
      </header>
      <div className="desk">
        <div className="left">
          <Viewer
            key={(active?.id || "empty") + seek}
            file={active}
            cue={cue}
            busy={busy}
            browse={browse}
            samples={() => add()}
            expanded={expanded}
            toggle={() => expand(!expanded)}
          />
          {!expanded && (
            <Library
              files={files}
              ids={ids}
              active={active}
              busy={busy}
              select={toggle}
              preview={preview}
              samples={() => add()}
            />
          )}
        </div>
        <section inert={expanded} className="right" aria-label="Questions">
          <div className="heading">
            <h2>Questions</h2>
            {turns.length > 0 && (
              <button
                className="text"
                disabled={!!busy}
                onClick={() =>
                  submit({ question: "Clear chat", ids: [], cloud: false })
                }
              >
                <Trash2 />
                Clear chat
              </button>
            )}
          </div>
          <div className="history" ref={log} aria-live="polite">
            {!turns.length ? (
              <div className="ideas">
                <h3>
                  {files.length
                    ? "Ask about your selection"
                    : "Try the sample files"}
                </h3>
                <p>
                  {files.length
                    ? "Choose a question or write your own below. Click any citation to open the source."
                    : "Pick a question to load a train ticket, a departure board and a station recording."}
                </p>
                {files.length && !ids.length ? (
                  <p>Check at least one source to get started.</p>
                ) : (
                  ideas(selected).map((q) => (
                    <button
                      key={q}
                      disabled={!!busy}
                      onClick={() => tryQuestion(q)}
                    >
                      {q}
                      <ArrowUpRight />
                    </button>
                  ))
                )}
              </div>
            ) : (
              turns.map((t, i) => (
                <Entry
                  key={i}
                  turn={t}
                  index={i}
                  files={files}
                  active={cue}
                  preview={preview}
                />
              ))
            )}
          </div>
          <div className="composer">
            {busy && (
              <div className="progress" role="status">
                <LoaderCircle />
                {busy}…
              </div>
            )}
            {error && (
              <div className="error" role="alert">
                {error}
                <button aria-label="Dismiss" onClick={() => fail("")}>
                  <X />
                </button>
              </div>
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
                aria-label="Question"
                value={question}
                onChange={(e) => draft(e.target.value)}
                disabled={!!busy}
                placeholder={
                  !ids.length
                    ? "Select files to ask a question"
                    : turns.length
                      ? "Ask a follow-up…"
                      : "Ask about the selected files…"
                }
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
              <div className="footer">
                <div className="mode">
                  <HardDrive />
                  <select
                    aria-label="Analysis mode"
                    disabled={!!busy}
                    value={cloud ? "cloud" : "local"}
                    onChange={(e) => setCloud(e.target.value === "cloud")}
                  >
                    <option value="local">Local</option>
                    <option value="cloud" disabled={!enabled}>
                      {enabled ? "OpenAI" : "OpenAI · key required"}
                    </option>
                  </select>
                  <ChevronDown />
                </div>
                <small>{count}</small>
                <button
                  className="send"
                  disabled={!ids.length || !question.trim() || !!busy}
                >
                  Ask
                  <ArrowRight />
                </button>
              </div>
            </form>
            <small>
              {cloud
                ? "Review what will be sent before each request."
                : "Local analysis covers text, color and audio levels. First 60s per clip."}
            </small>
          </div>
        </section>
      </div>
      <dialog ref={dialog} aria-labelledby="title" onCancel={() => show(null)}>
        <div className="heading">
          <h2 id="title">
            {popup === "help"
              ? "Using Framewise"
              : popup?.action === "clear"
                ? "Clear chat history?"
                : "Allow OpenAI analysis?"}
          </h2>
          <button aria-label="Close" onClick={() => show(null)}>
            <X />
          </button>
        </div>
        {popup === "help" ? (
          <>
            <p>
              <b>Choose your sources</b>
              <br />
              Drop up to eight images, videos or audio files into the workspace.
              Click a name to preview it. Check the files you want to ask about.
            </p>
            <p>
              <b>Local analysis</b>
              <br />
              Search visible text, compare dominant colors or find peak audio
              levels. Video is sampled every two seconds. Only the first minute
              of each clip is indexed.
            </p>
            <p>
              <b>Speech and visual questions</b>
              <br />
              Set OPENAI_API_KEY in the project’s .env file and run docker
              compose up --build again. Select OpenAI in the question box. Each
              request needs approval.
            </p>
            <p>
              Files and chat history are stored in the local Docker workspace.
              Clearing chat keeps source files.
            </p>
          </>
        ) : (
          popup && (
            <>
              <p>{popup.answer}</p>
              {popup.action === "cloud" && (
                <p>{selected.map((f) => f.name).join(", ")}</p>
              )}
              <div className="actions">
                <button className="text" onClick={() => show(null)}>
                  Cancel
                </button>
                <button
                  className="confirm"
                  onClick={() =>
                    submit({ ...popup.request, token: popup.token })
                  }
                >
                  <Check />
                  {popup.action === "clear" ? "Clear history" : "Approve once"}
                </button>
              </div>
            </>
          )
        )}
      </dialog>
    </main>
  );
}
