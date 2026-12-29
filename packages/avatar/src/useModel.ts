import { useEffect, useState, useSyncExternalStore } from "react";
import { createModelSession } from "./session";
import type { ModelSource } from "./source";

function hasWebGL() {
  const gl = document.createElement("canvas").getContext("webgl2");
  gl?.getExtension("WEBGL_lose_context")?.loseContext();
  return !!gl;
}

// Loads the source while the component is mounted. Changing the source replaces
// the model; unmounting cancels the load and releases it. Without WebGL 2 the
// source is not read at all.
export function useModel(source?: ModelSource) {
  const [session] = useState(() => createModelSession());
  const [supported, setSupported] = useState(true);
  const state = useSyncExternalStore(
    session.subscribe,
    session.get,
    session.get,
  );
  useEffect(() => {
    if (!source) return session.close();
    if (hasWebGL()) session.load(source);
    else setSupported(false);
  }, [session, source]);
  useEffect(() => () => session.close(), [session]);
  return { state, session, supported };
}
