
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
const MIN_SCENE_FRAMES = 30;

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
// THEME
// ==================================================

function getTheme(video = {}) {
  const value = [
    video.category,
    video.topic,
    video.visual_style,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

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
// VISUAL STYLE TREATMENT
// Note: CSS treatment enhances footage.
// It does not generate actual 2D/3D animation.
// ==================================================

function getVisualFilter(style, theme) {
  const value = String(style || "cinematic").toLowerCase();

  if (/anime/.test(value)) {
    return "saturate(1.38) contrast(1.13) brightness(1.03)";
  }

  if (/cartoon|2d/.test(value)) {
    return "saturate(1.42) contrast(1.24)";
  }

  if (/3d/.test(value)) {
    return "saturate(1.20) contrast(1.16) brightness(1.02)";
  }

  if (/realistic|photoreal/.test(value)) {
    return "saturate(1.04) contrast(1.08)";
  }

  if (/documentary/.test(value)) {
    return "saturate(0.94) contrast(1.10)";
  }

  return theme.filter;
}

// ==================================================
// SAFE MEDIA PATH
// ==================================================

function getSafeMediaPath(value) {
  if (typeof value !== "string" || !value.trim()) {
    return null;
  }

  const path = value.trim().replace(/\\/g, "/");

  if (
    path.startsWith("/") ||
    /^[a-zA-Z]:/.test(path) ||
    path.split("/").some((part) => part === "..") ||
    path.includes("\0")
  ) {
    return null;
  }

  return path;
}

function getMediaSource(scene) {
  const videoPath = getSafeMediaPath(scene?.video_clip);

  if (videoPath) {
    return {
      type: "video",
      src: staticFile(videoPath),
    };
  }

  const imagePath = getSafeMediaPath(scene?.image);

  if (imagePath) {
    return {
      type: "image",
      src: staticFile(imagePath),
    };
  }

  return null;
}

// ==================================================
// CAMERA MOVEMENT
// ==================================================

function cameraTransform(camera, frame, duration) {
  const progress = interpolate(
    frame,
    [0, Math.max(1, duration - 1)],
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
    y = interpolate(progress, [0, 1], [1.0, -1.0]);
  } else if (/pan down|tilt down/.test(type)) {
    y = interpolate(progress, [0, 1], [-1.0, 1.0]);
  }

  let startScale = 1.035;
  let endScale = 1.12;

  if (/zoom out|pull back/.test(type)) {
    startScale = 1.12;
    endScale = 1.035;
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
// MEDIA RENDERING
// ==================================================

function SceneMedia({ source, video, scene, duration }) {
  const frame = useCurrentFrame();
  const theme = getTheme(video);

  const transform = cameraTransform(
    scene?.camera,
    frame,
    duration
  );

  const filter = getVisualFilter(
    video?.visual_style,
    theme
  );

  const mediaStyle = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    objectPosition: "center center",
    transform,
    filter,
  };

  // Fallback when no media exists.
  if (!source) {
    return (
      <AbsoluteFill
        style={{
          overflow: "hidden",
          background: `
            radial-gradient(
              ellipse at 50% 40%,
              ${theme.secondary},
              ${theme.background}
            )
          `,
        }}
      >
        <AbsoluteFill
          style={{
            background:
              "radial-gradient(ellipse at center, transparent 15%, rgba(0,0,0,.48) 100%)",
          }}
        />
      </AbsoluteFill>
    );
  }

  // Video footage.
  if (source.type === "video") {
    return (
      <AbsoluteFill
        style={{
          overflow: "hidden",
          background: theme.background,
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

  // Image with blurred background fill.
  return (
    <AbsoluteFill
      style={{
        overflow: "hidden",
        background: theme.background,
      }}
    >
      <AbsoluteFill>
        <Img
          src={source.src}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            transform: "scale(1.20)",
            filter: "blur(28px) brightness(.38)",
          }}
        />
      </AbsoluteFill>

      <AbsoluteFill>
        <Img
          src={source.src}
          style={mediaStyle}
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
            "linear-gradient(180deg, rgba(0,0,0,.15), transparent 24%, transparent 75%, rgba(0,0,0,.30))",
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
// SCENE TRANSITIONS
// ==================================================

function getSceneOpacity(frame, duration, isFirst, isLast) {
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

  return Math.min(fadeIn, fadeOut);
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

  const opacity = getSceneOpacity(
    frame,
    duration,
    isFirst,
    isLast
  );

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "transparent",
        overflow: "hidden",
        opacity,
      }}
    >
      <SceneMedia
        source={source}
        video={video}
        scene={scene}
        duration={duration}
      />

      <CinematicLighting video={video} />
    </AbsoluteFill>
  );
}

// ==================================================
// SCENE HELPERS
// ==================================================

function getScenes(props) {
  return (
    Array.isArray(props.scenes) && props.scenes.length > 0
      ? props.scenes.filter(
          (scene) => scene && typeof scene === "object"
        )
      : DEMO_SCENES
  );
}

function getSceneDuration(props, scene, index) {
  const supplied = Number(
    props.sceneDurations?.[index]
  );

  const fallback =
    Number(scene?.duration_seconds || 3) * FPS;

  const duration =
    Number.isFinite(supplied) && supplied > 0
      ? supplied
      : fallback;

  return Math.max(
    MIN_SCENE_FRAMES,
    Math.round(duration)
  );
}

// ==================================================
// TOTAL VIDEO DURATION
// ==================================================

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
// MAIN VIDEO COMPOSITION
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
