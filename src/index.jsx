
import React from "react";

import {
  AbsoluteFill,
  Composition,
  Sequence,
  Img,
  OffthreadVideo,
  interpolate,
  useCurrentFrame,
  staticFile,
  registerRoot,
} from "remotion";

// ==================================================
// CONFIGURATION
// ==================================================

const FPS = 30;
const TRANSITION_FRAMES = 12;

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
    duration_seconds: 5,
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

// ==================================================
// THEMES
// ==================================================

function getTheme(video = {}) {
  const value = [
    video.category,
    video.topic,
    video.visual_style,
  ].join(" ").toLowerCase();

  if (/horror|ghost|mystery|thriller/.test(value)) {
    return {
      background: "#09070d",
      secondary: "#24101f",
      filter: "contrast(1.12) saturate(0.88)",
    };
  }

  if (/science|space|technology|future/.test(value)) {
    return {
      background: "#06101c",
      secondary: "#17334b",
      filter: "contrast(1.08) saturate(1.18)",
    };
  }

  if (/history|documentary|ancient/.test(value)) {
    return {
      background: "#15100b",
      secondary: "#38291b",
      filter: "contrast(1.08) saturate(0.90)",
    };
  }

  if (/anime|cartoon|2d|3d/.test(value)) {
    return {
      background: "#160f20",
      secondary: "#38244b",
      filter: "saturate(1.20) contrast(1.08)",
    };
  }

  if (/nature|travel|wildlife/.test(value)) {
    return {
      background: "#07140e",
      secondary: "#1e3828",
      filter: "saturate(1.12) contrast(1.06)",
    };
  }

  return {
    background: "#080d16",
    secondary: "#1b2a40",
    filter: "saturate(1.08) contrast(1.08)",
  };
}

// ==================================================
// CAMERA MOVEMENT
// ==================================================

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

  let startScale = 1.04;
  let endScale = 1.12;

  if (/zoom out|pull back/.test(type)) {
    startScale = 1.12;
    endScale = 1.04;
  }

  if (/static|locked/.test(type)) {
    startScale = 1.045;
    endScale = 1.045;
  }

  const scale = interpolate(
    progress,
    [0, 1],
    [startScale, endScale],
    CLAMP
  );

  return `translate(${x}%, ${y}%) scale(${scale})`;
}

// ==================================================
// SCENE MEDIA
// ==================================================

function getMediaSource(scene) {
  if (scene?.video_clip) {
    return {
      type: "video",
      src: staticFile(scene.video_clip),
    };
  }

  if (scene?.image) {
    return {
      type: "image",
      src: staticFile(scene.image),
    };
  }

  return null;
}

// ==================================================
// MEDIA RENDERING
// ==================================================

function SceneMedia({
  source,
  video,
  scene,
  duration,
  isFirst,
  isLast,
}) {
  const frame = useCurrentFrame();

  const theme = getTheme(video);

  const transform = cameraTransform(
    scene?.camera,
    frame,
    duration
  );

  const fadeIn = isFirst
    ? 1
    : interpolate(
        frame,
        [0, TRANSITION_FRAMES],
        [0, 1],
        CLAMP
      );

  const fadeOut = isLast
    ? 1
    : interpolate(
        frame,
        [
          Math.max(0, duration - TRANSITION_FRAMES),
          duration,
        ],
        [1, 0],
        CLAMP
      );

  const opacity = Math.min(fadeIn, fadeOut);

  const visualStyle = String(
    video?.visual_style || ""
  ).toLowerCase();

  const filter = theme.filter;

  const mediaStyle = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    objectPosition: "center center",
    transform,
    filter,
  };

  if (!source) {
    return (
      <AbsoluteFill
        style={{
          opacity,
          background: `
            radial-gradient(
              ellipse at center,
              ${theme.secondary},
              ${theme.background}
            )
          `,
        }}
      >
        <AbsoluteFill
          style={{
            background:
              "radial-gradient(ellipse at center, transparent 25%, rgba(0,0,0,.45) 100%)",
          }}
        />
      </AbsoluteFill>
    );
  }

  if (source.type === "video") {
    return (
      <AbsoluteFill
        style={{
          background: theme.background,
          overflow: "hidden",
          opacity,
        }}
      >
        <OffthreadVideo
          src={source.src}
          muted
          playbackRate={1}
          style={mediaStyle}
        />
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill
      style={{
        background: theme.background,
        overflow: "hidden",
        opacity,
      }}
    >
      {/* Background fill */}
      <AbsoluteFill>
        <Img
          src={source.src}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            transform: "scale(1.18)",
            filter: "blur(28px) brightness(.38)",
          }}
        />
      </AbsoluteFill>

      {/* Main image */}
      <AbsoluteFill>
        <Img
          src={source.src}
          style={{
            ...mediaStyle,
            filter: `${filter} brightness(1.02)`,
          }}
        />
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

// ==================================================
// CINEMATIC LIGHTING
// ==================================================

function CinematicLighting({ video }) {
  const theme = getTheme(video);

  return (
    <>
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "linear-gradient(180deg, rgba(0,0,0,.16), transparent 24%, transparent 75%, rgba(0,0,0,.30))",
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
          background: `
            linear-gradient(
              135deg,
              ${theme.secondary}12,
              transparent 55%
            )
          `,
        }}
      />

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          boxShadow: "inset 0 0 100px rgba(0,0,0,.18)",
        }}
      />
    </>
  );
}

// ==================================================
// CINEMATIC SCENE
// ==================================================

function CinematicScene({
  video,
  scene,
  duration,
  isFirst,
  isLast,
}) {
  const frame = useCurrentFrame();

  const theme = getTheme(video);

  const source = getMediaSource(scene);

  const entryScale = interpolate(
    frame,
    [0, 20],
    [1.025, 1],
    CLAMP
  );

  return (
    <AbsoluteFill
      style={{
        backgroundColor: theme.background,
        overflow: "hidden",
        transform: `scale(${entryScale})`,
      }}
    >
      <SceneMedia
        source={source}
        video={video}
        scene={scene}
        duration={duration}
        isFirst={isFirst}
        isLast={isLast}
      />

      <CinematicLighting video={video} />
    </AbsoluteFill>
  );
}

// ==================================================
// SCENE DURATION HELPERS
// ==================================================

function getScenes(props) {
  return (
    Array.isArray(props.scenes) && props.scenes.length
      ? props.scenes
      : DEMO_SCENES
  );
}

function getSceneDuration(props, scene, index) {
  const supplied = Number(
    props.sceneDurations?.[index]
  );

  const fallback =
    Number(scene?.duration_seconds || 3) * FPS;

  return Math.max(
    15,
    Math.round(
      Number.isFinite(supplied) && supplied > 0
        ? supplied
        : fallback
    )
  );
}

function calculateDuration(props) {
  const scenes = getScenes(props);

  const total = scenes.reduce(
    (sum, scene, index) =>
      sum + getSceneDuration(props, scene, index),
    0
  );

  const overlap =
    Math.max(0, scenes.length - 1) *
    TRANSITION_FRAMES;

  return Math.max(
    FPS,
    total - overlap
  );
}

// ==================================================
// MAIN VIDEO
// ==================================================

function DynamicVideo({
  video = {},
  scenes = DEMO_SCENES,
  sceneDurations = [],
}) {
  const safeScenes = getScenes({
    scenes,
    sceneDurations,
  });

  let start = 0;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#080b12",
        overflow: "hidden",
      }}
    >
      {safeScenes.map((scene, index) => {
        const duration = getSceneDuration(
          { sceneDurations },
          scene,
          index
        );

        const from = start;

        const isFirst = index === 0;
        const isLast = index === safeScenes.length - 1;

        start += duration - (
          isLast ? 0 : TRANSITION_FRAMES
        );

        return (
          <Sequence
            key={`scene-${index}`}
            from={from}
            durationInFrames={duration}
          >
            <CinematicScene
              video={video}
              scene={scene}
              duration={duration}
              isFirst={isFirst}
              isLast={isLast}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
}

// ==================================================
// REMOTION ROOT
// ==================================================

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

// ==================================================
// REGISTER ROOT
// ==================================================

registerRoot(RemotionRoot);
