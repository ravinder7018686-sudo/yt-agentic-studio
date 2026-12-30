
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
const CLAMP = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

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

function getTheme(video = {}) {
  const value = [
    video.category,
    video.topic,
    video.visual_style,
  ].join(" ").toLowerCase();

  if (/horror|ghost|mystery|thriller/.test(value)) {
    return ["#08060c", "#21101d"];
  }

  if (/science|space|technology/.test(value)) {
    return ["#06101c", "#17334b"];
  }

  if (/history|documentary|ancient/.test(value)) {
    return ["#15100b", "#38291b"];
  }

  if (/cartoon|funny|comedy|anime/.test(value)) {
    return ["#160f20", "#38244b"];
  }

  return ["#080d16", "#1b2a40"];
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
    x = interpolate(progress, [0, 1], [1.5, -1.5]);
  } else if (/pan right|move right/.test(type)) {
    x = interpolate(progress, [0, 1], [-1.5, 1.5]);
  } else if (/pan up|tilt up/.test(type)) {
    y = interpolate(progress, [0, 1], [1.2, -1.2]);
  } else if (/pan down|tilt down/.test(type)) {
    y = interpolate(progress, [0, 1], [-1.2, 1.2]);
  }

  const zoomOut = /zoom out|pull back/.test(type);

  const scale = zoomOut
    ? interpolate(progress, [0, 1], [1.07, 1.015])
    : interpolate(progress, [0, 1], [1.015, 1.075]);

  return `translate(${x}%, ${y}%) scale(${scale})`;
}

function getMediaSource(scene) {
  if (scene.video_clip) {
    return {
      type: "video",
      src: staticFile(scene.video_clip),
    };
  }

  if (scene.image) {
    return {
      type: "image",
      src: staticFile(scene.image),
    };
  }

  return null;
}

function MediaLayer({ source, style, isVideo }) {
  if (!source) {
    return null;
  }

  if (isVideo) {
    return (
      <OffthreadVideo
        src={source}
        muted
        playbackRate={1}
        style={style}
      />
    );
  }

  return (
    <Img
      src={source}
      style={style}
    />
  );
}

function SceneBackground({ scene, video }) {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const [dark, light] = getTheme(video);
  const source = getMediaSource(scene);
  const isVideo = Boolean(scene.video_clip);

  const transform = cameraTransform(
    scene.camera,
    frame,
    durationInFrames
  );

  const visualStyle = String(
    video.visual_style || ""
  ).toLowerCase();

  const isAnimation = /anime|cartoon|2d|3d/.test(
    visualStyle
  );

  const foregroundFilter = isAnimation
    ? "saturate(1.12) contrast(1.07)"
    : "saturate(1.08) contrast(1.08)";

  const backgroundStyle = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    objectPosition: "center",
    transform: "scale(1.14)",
    filter: "blur(30px) brightness(0.48) saturate(1.15)",
  };

  const foregroundStyle = {
    width: "100%",
    height: "100%",
    objectFit: "contain",
    objectPosition: "center center",
    transform,
    filter: foregroundFilter,
  };

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(145deg, ${dark}, ${light})`,
        overflow: "hidden",
      }}
    >
      {/* Soft blurred background fills empty areas */}
      <AbsoluteFill>
        <MediaLayer
          source={source?.src}
          isVideo={isVideo}
          style={backgroundStyle}
        />
      </AbsoluteFill>

      {/* Main footage stays fully visible */}
      <AbsoluteFill>
        <MediaLayer
          source={source?.src}
          isVideo={isVideo}
          style={foregroundStyle}
        />
      </AbsoluteFill>

      {/* Cinematic lighting and depth */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "linear-gradient(180deg, rgba(0,0,0,.12), transparent 22%, transparent 76%, rgba(0,0,0,.24))",
        }}
      />

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "radial-gradient(ellipse at center, transparent 48%, rgba(0,0,0,.24) 100%)",
        }}
      />

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          boxShadow:
            "inset 0 0 100px rgba(0,0,0,.18)",
        }}
      />
    </AbsoluteFill>
  );
}

function CinematicScene({ video, scene }) {
  const frame = useCurrentFrame();

  const entryOpacity = interpolate(
    frame,
    [0, 8, 18],
    [0.88, 0.98, 1],
    CLAMP
  );

  const entryScale = interpolate(
    frame,
    [0, 15],
    [1.018, 1],
    CLAMP
  );

  return (
    <AbsoluteFill
      style={{
        opacity: entryOpacity,
        transform: `scale(${entryScale})`,
        overflow: "hidden",
        backgroundColor: "#080b12",
      }}
    >
      <SceneBackground
        scene={scene}
        video={video}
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
    <AbsoluteFill
      style={{
        backgroundColor: "#080b12",
      }}
    >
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
