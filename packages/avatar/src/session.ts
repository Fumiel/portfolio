import { openModel, type Model } from "./model";
import type { ModelSource } from "./source";

export type ModelState = {
  phase: "idle" | "loading" | "ready" | "error";
  // The model on screen and its origin. While another one is loading, or after
  // that one failed, the previous model stays here.
  model?: Model;
  source?: ModelSource;
  error?: Error;
};

// Holds at most one model and one running load. The latest request wins, and
// a load that finishes after it was replaced is released, never shown.
export function createModelSession(open: typeof openModel = openModel) {
  let state: ModelState = { phase: "idle" };
  let job:
    | { source: ModelSource; abort: AbortController; done: Promise<void> }
    | undefined;
  const listeners = new Set<() => void>();
  const held = new Map<Model, number>();

  function release(model?: Model) {
    if (model && model !== state.model && !held.get(model)) model.dispose();
  }
  function change(next: ModelState) {
    const previous = state.model;
    state = next;
    for (const listener of listeners) listener();
    if (previous !== next.model) release(previous);
  }
  function stop() {
    job?.abort.abort();
    job = undefined;
  }
  function settled(): ModelState {
    const { model, source } = state;
    return model ? { phase: "ready", model, source } : { phase: "idle" };
  }

  return {
    get: () => state,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    // Never rejects: failures are reported in the state.
    load(source: ModelSource): Promise<void> {
      if (job?.source === source) return job.done;
      stop();
      if (state.model && state.source === source) {
        change(settled());
        return Promise.resolve();
      }
      const abort = new AbortController();
      const { signal } = abort;
      const current = { source, abort, done: Promise.resolve() };
      job = current;
      change({ ...settled(), phase: "loading" });
      current.done = open(source, signal).then(
        (model) => {
          if (signal.aborted) return model.dispose();
          job = undefined;
          change({ phase: "ready", model, source });
        },
        (cause) => {
          if (signal.aborted) return;
          job = undefined;
          const error = cause instanceof Error ? cause : Error(String(cause));
          change({ ...settled(), phase: "error", error });
        },
      );
      return current.done;
    },
    // Stops the running load and keeps what was on screen.
    cancel() {
      if (!job) return;
      stop();
      change(settled());
    },
    // The renderer could not show the model.
    fail(error: Error) {
      stop();
      change({ phase: "error", error });
    },
    // Leaves the screen. The session can load again afterwards.
    close() {
      stop();
      change({ phase: "idle" });
    },
    // A renderer calls this while it uses the model, and the returned function
    // once it has let go. Releasing earlier would free data still being drawn.
    hold(model: Model) {
      held.set(model, (held.get(model) ?? 0) + 1);
      let holding = true;
      return () => {
        if (!holding) return;
        holding = false;
        const left = held.get(model)! - 1;
        if (left) held.set(model, left);
        else held.delete(model);
        release(model);
      };
    },
  };
}
export type ModelSession = ReturnType<typeof createModelSession>;
