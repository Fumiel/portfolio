import { expect, test, vi } from "vitest";
import type { Model } from "./model";
import { createModelSession } from "./session";
import type { ModelSource } from "./source";

const source = (name: string): ModelSource => ({
  kind: "local",
  name,
  read: async () => new ArrayBuffer(0),
});
// Every load waits until the test finishes it.
function setup() {
  const calls: {
    source: ModelSource;
    signal?: AbortSignal;
    succeed: () => Model;
    fail: (e: unknown) => void;
  }[] = [];
  const session = createModelSession(
    (source, signal) =>
      new Promise((resolve, reject) => {
        calls.push({
          source,
          signal,
          succeed: () => {
            const model = { dispose: vi.fn() } as unknown as Model;
            resolve(model);
            return model;
          },
          fail: reject,
        });
      }),
  );
  return { session, calls };
}
const a = source("a");
const b = source("b");

test("loads the same source once", async () => {
  const { session, calls } = setup();
  const first = session.load(a);
  expect(session.load(a)).toBe(first);
  const model = calls[0].succeed();
  await first;
  await session.load(a);
  expect(calls).toHaveLength(1);
  expect(session.get()).toMatchObject({ phase: "ready", model, source: a });
  expect(model.dispose).not.toHaveBeenCalled();
});

test("the latest request wins, even when the first finishes last", async () => {
  const { session, calls } = setup();
  const first = session.load(a);
  const second = session.load(b);
  expect(calls[0].signal!.aborted).toBe(true);
  const shown = calls[1].succeed();
  await second;
  const late = calls[0].succeed();
  await first;
  expect(late.dispose).toHaveBeenCalledOnce();
  expect(shown.dispose).not.toHaveBeenCalled();
  expect(session.get().model).toBe(shown);
});

test("keeps the old model until the new one is ready and released", async () => {
  const { session, calls } = setup();
  const loading = session.load(a);
  const old = calls[0].succeed();
  await loading;
  const letGo = session.hold(old);
  const next = session.load(b);
  expect(session.get()).toMatchObject({ phase: "loading", model: old });
  calls[1].succeed();
  await next;
  expect(old.dispose).not.toHaveBeenCalled();
  letGo();
  letGo();
  expect(old.dispose).toHaveBeenCalledOnce();
});

test("a failure keeps the old model and allows another try", async () => {
  const { session, calls } = setup();
  let done = session.load(a);
  const old = calls[0].succeed();
  await done;
  done = session.load(b);
  calls[1].fail(Error("damaged"));
  await done;
  expect(session.get()).toMatchObject({ phase: "error", model: old });
  expect(session.get().error!.message).toBe("damaged");
  done = session.load(b);
  expect(session.get().error).toBeUndefined();
  calls[2].succeed();
  await done;
  expect(session.get()).toMatchObject({ phase: "ready", source: b });
  expect(old.dispose).toHaveBeenCalledOnce();
});

test("cancelling ignores the result and returns to what was shown", async () => {
  const { session, calls } = setup();
  let done = session.load(a);
  session.cancel();
  calls[0].fail(Error("too late"));
  await done;
  expect(session.get()).toEqual({ phase: "idle" });
  done = session.load(a);
  const shown = calls[1].succeed();
  await done;
  done = session.load(b);
  session.cancel();
  const late = calls[2].succeed();
  await done;
  expect(late.dispose).toHaveBeenCalledOnce();
  expect(session.get()).toMatchObject({ phase: "ready", model: shown });
});

test("closing cancels, releases and can start again", async () => {
  const { session, calls } = setup();
  let done = session.load(a);
  session.close();
  const late = calls[0].succeed();
  await done;
  expect(late.dispose).toHaveBeenCalledOnce();
  expect(session.get()).toEqual({ phase: "idle" });
  done = session.load(a);
  const model = calls[1].succeed();
  await done;
  const letGo = session.hold(model);
  session.close();
  expect(model.dispose).not.toHaveBeenCalled();
  letGo();
  expect(model.dispose).toHaveBeenCalledOnce();
});

test("a renderer failure drops the model", async () => {
  const { session, calls } = setup();
  const done = session.load(a);
  const model = calls[0].succeed();
  await done;
  session.fail(Error("no context"));
  expect(session.get().phase).toBe("error");
  expect(session.get().model).toBeUndefined();
  expect(model.dispose).toHaveBeenCalledOnce();
});
