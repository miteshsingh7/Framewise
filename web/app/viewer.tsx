import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  AudioLines,
  Film,
  Image as Photo,
  Plus,
  Scan,
  Maximize2,
  Minimize2,
} from "lucide-react";
import { Source, Citation, mediaUrl, stamp, bytes } from "./media";

export const icons = { image: Photo, video: Film, audio: AudioLines };

function Wave({
  values,
  progress = 0,
}: {
  values: number[];
  progress?: number;
}) {
  return (
    <svg
      aria-hidden="true"
      className="wave"
      viewBox="0 0 512 120"
      preserveAspectRatio="none"
    >
      {values.map((v, i) => {
        const height = Math.max(2, Math.sqrt(v) * 11);
        return (
          <rect
            key={i}
            x={(i * 512) / values.length}
            y={60 - height / 2}
            width={3}
            height={height}
            fill={i / values.length < progress ? "#fc7751" : "currentColor"}
          />
        );
      })}
    </svg>
  );
}
type ViewerProps = {
  file?: Source;
  cue: Citation | null;
  browse: () => void;
  samples: () => void;
  busy: string;
  expanded: boolean;
  toggle: () => void;
};
export function Viewer({
  file,
  cue,
  browse,
  samples,
  busy,
  expanded,
  toggle,
}: ViewerProps) {
  const expandButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (expanded) expandButton.current?.focus({ preventScroll: true });
  }, [expanded]);
  const [error, setError] = useState(false);
  const [at, time] = useState(cue?.t ?? 0);
  const src = file ? mediaUrl(file.id) : "";
  const failure = () => setError(true);
  const target = cue?.t ?? 0;
  const controls = {
    controls: true,
    preload: "auto",
    onLoadedMetadata: (e: React.SyntheticEvent<HTMLMediaElement>) => {
      if (target > 0) e.currentTarget.currentTime = target;
    },
    onTimeUpdate: (e: React.SyntheticEvent<HTMLMediaElement>) =>
      time(e.currentTarget.currentTime),
    onError: failure,
    src,
  };
  return (
    <div
      className={"monitor" + (expanded ? " wide" : "")}
      aria-label="Source viewer"
    >
      <div className="ruler">
        <span>{file ? file.name : "Viewer"}</span>
        {file && (
          <button
            ref={expandButton}
            title={expanded ? "Close expanded view" : "Expand viewer"}
            aria-label={expanded ? "Close expanded view" : "Expand viewer"}
            onClick={toggle}
          >
            {expanded ? <Minimize2 /> : <Maximize2 />}
          </button>
        )}
      </div>
      <div className={"screen" + (!file ? " unloaded" : "")}>
        {!file ? (
          <div className="load">
            <Scan size={42} strokeWidth={1.25} />
            <h2>Drop media here</h2>
            <p>Images, video or audio · up to 40 MiB each</p>
            <div className="actions">
              <button className="light" disabled={!!busy} onClick={browse}>
                <Plus />
                Choose files
              </button>
              <button className="link" disabled={!!busy} onClick={samples}>
                Try sample files
                <ArrowUpRight />
              </button>
            </div>
          </div>
        ) : error ? (
          <p className="warning">
            This browser can’t preview the file.{" "}
            <a href={src} target="_blank" rel="noreferrer">
              Open original
            </a>
          </p>
        ) : file.kind === "image" ? (
          <img src={src} alt={file.name} onError={failure} />
        ) : file.kind === "video" ? (
          <video {...controls} playsInline aria-label={file.name} />
        ) : (
          <div className="sound">
            <Wave
              values={file.waveform ?? []}
              progress={at / Math.min(60, file.duration || 60)}
            />
            <audio {...controls} aria-label={file.name} />
            {file.duration && file.duration > 60 ? (
              <small>Waveform covers the first minute.</small>
            ) : null}
          </div>
        )}
      </div>
      <div className="ruler lower">
        <span>{file ? file.kind : "No source"}</span>
        <span>
          {file && file.kind !== "image" ? (
            <>
              <b>{stamp(at)}</b> / {file.duration ? stamp(file.duration) : "—"}
            </>
          ) : file ? (
            bytes(file.size)
          ) : (
            "– – : – –"
          )}
        </span>
      </div>
    </div>
  );
}

type LibraryProps = {
  files: Source[];
  ids: string[];
  active?: Source;
  busy: string;
  select: (file: Source) => void;
  preview: (cue: Citation) => void;
  samples: () => void;
};
export function Library({
  files,
  ids,
  active,
  busy,
  select,
  preview,
  samples,
}: LibraryProps) {
  return (
    <section className="library" aria-label="Sources">
      <div className="heading">
        <h2>
          Sources <small>{files.length}</small>
        </h2>
        {files.length > 0 && (
          <button className="text" disabled={!!busy} onClick={samples}>
            Load samples
          </button>
        )}
      </div>
      {!files.length ? (
        <p className="muted">
          Imported files stay on this computer. Check a file to include it in a
          question.
        </p>
      ) : (
        <div className="rows">
          {files.map((f) => {
            const Icon = icons[f.kind];
            return (
              <div
                key={f.id}
                className={"source" + (active?.id === f.id ? " current" : "")}
              >
                <input
                  type="checkbox"
                  aria-label={"Include " + f.name}
                  disabled={!!busy}
                  checked={ids.includes(f.id)}
                  onChange={() => select(f)}
                />
                <button
                  title={"Preview " + f.name}
                  aria-label={"Preview " + f.name}
                  onClick={() =>
                    preview({ ...f, t: f.kind === "image" ? null : 0 })
                  }
                >
                  <span className="thumb">
                    {f.kind === "audio" ? (
                      <Wave values={f.waveform ?? []} />
                    ) : (
                      <img alt="" src={mediaUrl(f.id) + "?thumb=true"} />
                    )}
                  </span>
                  <b>{f.name}</b>
                  <span className="kind">
                    <Icon />
                    {f.kind}
                  </span>
                  <span className="metric">
                    {f.duration ? stamp(f.duration) : bytes(f.size)}
                  </span>
                </button>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
