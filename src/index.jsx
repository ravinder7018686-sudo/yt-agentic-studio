
import React from "react";
import {
  AbsoluteFill,
  Composition,
  Sequence,
  Img,
  OffthreadVideo,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
  staticFile,
  registerRoot,
} from "remotion";

const FPS = 30;

const DEMO_SCENES = [
  {
    narration: "",
    visual: "Cinematic environment",
    camera: "slow zoom",
    image: "",
    video_clip: "",
  },
];

const DEFAULT_PROPS = {
  video: {
    title: "",
    category: "documentary",
    topic: "",
    visual_style: "cinematic",
    type: "short",
  },
  scenes: DEMO_SCENES,
  sceneDurations: [150],
};

const CLAMP = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

function getTheme(video = {}) {
  const value = [
    video.category,
    video.topic,
    video.visual_style,
  ].join(" ").toLowerCase();

  if (/horror|ghost|mystery|thriller/.test(value)) {
    return ["#09070d", "#24101b"];
  }

  if (/science|space|technology/.test(value)) {
    return ["#061321", "#102c42"];
  }

  if (/history|documentary/.test(value)) {
    return ["#17120c", "#332419"];
  }

  if (/cartoon|funny|comedy/.test(value)) {
    return ["#17101e", "#35213e"];
  }

  return ["#080d17", "#172437"];
}

function cameraTransform(camera, frame, duration) {
  const progress = interpolate(
    frame,
    [0, Math.max(1, duration)],
    [0, 1],
    CLAMP
  );

  const type = String(camera || "").toLowerCase();

  let x = 0;
  let y = 0;

  if (/pan left|move left/.test(type)) {
    x = interpolate(progress, [0, 1], [1.2, -1.2]);
  } else if (/pan right|move right/.test(type)) {
    x = interpolate(progress, [0, 1], [-1.2, 1.2]);
  } else if (/pan up|tilt up/.test(type)) {
    y = interpolate(progress, [0, 1], [1, -1]);
  } else if (/pan down|tilt down/.test(type)) {
    y = interpolate(progress, [0, 1], [-1, 1]);
  }

  const zoomOut = /zoom out|pull back/.test(type);

  const scale = zoomOut
    ? interpolate(progress, [0, 1], [1.025, 1])
    : interpolate(progress, [0, 1], [1, 1.035]);

  return `translate(${x}%, ${y}%) scale(${scale})`;
}

function SceneBackground({ scene, video, frame, duration }) {
  const [dark, light] = getTheme(video);

  const transform = cameraTransform(
    scene.camera,
    frame,
    duration
  );

  const visualStyle = String(
    video.visual_style || ""
  ).toLowerCase();

  const filter = /anime|cartoon|2d|3d/.test(visualStyle)
    ? "saturate(1.12) contrast(1.06)"
    : "saturate(1.06) contrast(1.08)";

  const mediaStyle = {
    width: "100%",
    height: "100%",
    objectFit: "contain",
    objectPosition: "center center",
    transform,
    filter,
  };

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(145deg, ${dark}, ${light})`,
        overflow: "hidden",
      }}
    >
      {scene.video_clip ? (
        <OffthreadVideo
          src={staticFile(scene.video_clip)}
          muted
          playbackRate={1}
          style={mediaStyle}
        />
      ) : scene.image ? (
        <Img
          src={staticFile(scene.image)}
          style={mediaStyle}
        />
      ) : (
        <AbsoluteFill
          style={{
            background: `radial-gradient(
              ellipse at center,
              ${light},
              ${dark}
            )`,
          }}
        />
      )}

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "linear-gradient(180deg, rgba(0,0,0,.08), transparent 25%, transparent 75%, rgba(0,0,0,.16))",
        }}
      />

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          boxShadow: "inset 0 0 90px rgba(0,0,0,.16)",
        }}
      />
    </AbsoluteFill>
  );
}

function CinematicScene({ video, scene }) {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const fadeIn = interpolate(
    frame,
    [0, 9],
    [0, 1],
    CLAMP
  );

  return (
    <AbsoluteFill
      style={{
        opacity: fadeIn,
        overflow: "hidden",
        backgroundColor: "#080b12",
      }}
    >
      <SceneBackground
        scene={scene}
        video={video}
        frame={frame}
        duration={durationInFrames}
      />
    </AbsoluteFill>
  );
}

function DynamicVideo({
  video = {},
  scenes = DEMO_SCENES,
  sceneDurations = [],
}) {
  const safeScenes =
    Array.isArray(scenes) && scenes.length
      ? scenes
      : DEMO_SCENES;

  let start = 0;

  return (
    <AbsoluteFill style={{ backgroundColor: "#080b12" }}>
      {safeScenes.map((scene, index) => {
        const duration = Math.max(
          15,
          Number(sceneDurations[index]) ||
            Math.round(
              (Number(scene.duration_seconds) || 3) * FPS
            )
        );

        const from = start;
        start += duration;

        return (
          <Sequence
            key={index}
            from={from}
            durationInFrames={duration}
          >
            <CinematicScene
              video={video}
              scene={scene}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
}

function calculateDuration(props) {
  const scenes = props.scenes?.length
    ? props.scenes
    : DEMO_SCENES;

  return Math.max(
    FPS,
    scenes.reduce((sum, scene, index) => {
      const frames =
        Number(props.sceneDurations?.[index]) ||
        Math.round(
          (Number(scene.duration_seconds) || 3) * FPS
        );

      return sum + Math.max(15, frames);
    }, 0)
  );
}

function RemotionRoot() {
  return (
    <>
      <Composition
        id="Main"
        component={DynamicVideo}
        defaultProps={DEFAULT_PROPS}
        durationInFrames={270}
        fps={FPS}
        width={1080}
        height={1920}
      />

      <Composition
        id="ShortVideo"
        component={DynamicVideo}
        defaultProps={DEFAULT_PROPS}
        durationInFrames={270}
        fps={FPS}
        width={1080}
        height={1920}
        calculateMetadata={({ props }) => ({
          durationInFrames: calculateDuration(props),
        })}
      />

      <Composition
        id="LongVideo"
        component={DynamicVideo}
        defaultProps={DEFAULT_PROPS}
        durationInFrames={270}
        fps={FPS}
        width={1920}
        height={1080}
        calculateMetadata={({ props }) => ({
          durationInFrames: calculateDuration(props),
        })}
      />
    </>
  );
}

registerRoot(Rem​otionRoot);
