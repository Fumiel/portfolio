import {
  Component,
  useEffect,
  useLayoutEffect,
  type CSSProperties,
  type ReactNode,
} from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { ACESFilmicToneMapping } from "three";
import { Avatar } from "@portfolio/avatar/Avatar";
import { Lighting } from "@portfolio/avatar/Lighting";
import type { Model } from "@portfolio/avatar/model";
import type { ModelSession, ModelState } from "@portfolio/avatar/session";
import { defaults, type Settings } from "@portfolio/avatar/settings";

type Props = {
  state: ModelState;
  session: ModelSession;
  pointer: { x: number; y: number };
  getSettings: () => Settings;
  style?: CSSProperties;
  // Drawn in the same scene as the head.
  children?: ReactNode;
};

// Fits the whole head into the view. #9 decides the real camera.
function Camera({ model }: { model: Model }) {
  const camera = useThree((s) => s.camera);
  const size = useThree((s) => s.size);
  useLayoutEffect(() => {
    const { center, size: box } = model;
    const extent = Math.max(box.y, (box.x * size.height) / size.width);
    camera.position.set(center.x, center.y, center.z + extent * 2.8);
  }, [camera, size, model]);
  return null;
}

function Head({
  session,
  model,
  pointer,
  getSettings,
}: Props & { model: Model }) {
  // Inside the canvas, so it lets go only after the renderer has detached it.
  useEffect(() => session.hold(model), [session, model]);
  return (
    <>
      <Camera model={model} />
      <Avatar
        key={model.scene.uuid}
        model={model}
        pointer={pointer}
        getSettings={getSettings}
      />
      <Lighting model={model} p={defaults} />
    </>
  );
}

// A renderer that cannot start must not take the page down with it.
class Boundary extends Component<{
  onError: (error: Error) => void;
  children: ReactNode;
}> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error: Error) {
    this.props.onError(error);
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

// Shows the head once there is one, and nothing at all otherwise: while
// loading, after a failure or without WebGL visitors keep the text and links.
export function HeadStage(props: Props) {
  const { state, session, style, children } = props;
  if (!state.model) return null;
  return (
    <Boundary onError={session.fail}>
      <Canvas
        camera={{ fov: 30 }}
        dpr={[1, 1.75]}
        gl={{ antialias: true, toneMapping: ACESFilmicToneMapping }}
        style={style}
      >
        <Head {...props} model={state.model} />
        {children}
      </Canvas>
    </Boundary>
  );
}
