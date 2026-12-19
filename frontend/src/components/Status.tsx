interface Props {
  what: string;
  slow?: boolean;
  error?: string | null;
  onRetry?: () => void;
}

/** Loading / error state shared by pages. Explains the free-tier cold start. */
export default function Status({ what, slow, error, onRetry }: Props) {
  if (error) {
    return (
      <div className="notice error" role="alert">
        <p>Couldn't load {what}: {error}</p>
        {onRetry && (
          <p style={{ marginTop: "0.5rem" }}>
            <button className="btn" onClick={onRetry}>
              Try again
            </button>
          </p>
        )}
      </div>
    );
  }
  return (
    <div className="notice" role="status" aria-live="polite">
      <p>Loading {what}…</p>
      {slow && (
        <p className="muted small" style={{ marginTop: "0.3rem" }}>
          The API runs on a free server that sleeps when nobody is using it. Waking it up takes up to a minute.
        </p>
      )}
    </div>
  );
}
