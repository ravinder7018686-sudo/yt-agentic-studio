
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

// ==================================================
// CONFIGURATION
// ==================================================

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

// ==================================================
// VISUAL THEMES
// ==================================================

function getTheme(video = {}) {
  const value = [
    video.category,
    video.topic,
    video.visual_style,
  ]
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

  let startScale = 1.025;
  let endScale = 1.085;

  if (/zoom out|pull back/.test(type)) {
    startScale = 1.085;
    endScale = 1.025;
  }

  if (/static|locked/.test(type)) {
    startScale = 1.035;
    endScale = 1.035;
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
// MEDIA SOURCE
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
}) {
  const frame = useCurrentFrame();

  const theme = getTheme(video);

  const transform = cameraTransform(
    scene?.camera,
    frame,
    duration
  );

  const visualStyle = String(
    video?.visual_style || ""
  ).toLowerCase();

  const styleFilter = theme.filter;

  const fadeIn = interpolate(
    frame,
    [0, 10],
    [0, 1],
    CLAMP
  );

  const fadeOut = interpolate(
    frame,
    [
      Math.max(0, duration - 10),
      Math.max(1, duration - 1),
    ],
    [1, 0],
    CLAMP
  );

  const opacity = Math.min(fadeIn, fadeOut);

  const isVideo = source?.type === "video";

  const isStylized = /anime|cartoon|2d|3d/.test(
    visualStyle
  );

  const filter = isStylized
    ? `${styleFilter} brightness(1.04)`
    : styleFilter;

  const mediaStyle = {
    width: "100%",
    height: "100%",
    objectFit: "contain",
    objectPosition: "center center",
    transform,
    filter,
    opacity,
  };

  if (!source) {
    return (
      <AbsoluteFill
        style={{
          background: `
            radial-gradient(
              ellipse at center,
              ${theme.secondary},
              ${theme.background}
            )
          `,
        }}
      />
    );
  }

  if (isVideo) {
    return (
      <AbsoluteFill
        style={{
          background: theme.background,
          justifyContent: "center",
          alignItems: "center",
          overflow: "hidden",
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
      }}
    >
      {/* Blurred background for image scenes */}
      <AbsoluteFill>
        <Img
          src={source.src}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            transform: "scale(1.16)",
            filter: "blur(32px) brightness(0.40)",
            opacity: 0.9,
          }}
        />
      </AbsoluteFill>

      {/* Clear foreground image */}
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
        }}
      >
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

function CinematicLighting() {
  return (
    <>
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "linear-gradient(180deg, rgba(0,0,0,.12), transparent 25%, transparent 76%, rgba(0,0,0,.24))",
        }}
      />

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "radial-gradient(ellipse at center, transparent 52%, rgba(0,0,0,.22) 100%)",
        }}
      />

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          boxShadow:
            "inset 0 0 90px rgba(0,0,0,.15)",
        }}
      />
    </>
  );
}

// ==================================================
// SCENE COMPONENT
// ==================================================

function CinematicScene({
  video,
  scene,
  duration,
}) {
  const frame = useCurrentFrame();

  const theme = getTheme(video);

  const source = getMediaSource(scene);

  const entryScale = interpolate(
    frame,
    [0, 18],
    [1.018, 1],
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
      />

      <CinematicLighting />
    </AbsoluteFill>
  );
}

// ==================================================
// MAIN VIDEO COMPONENT
// ==================================================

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
        overflow: "hidden",
      }}
    >
      {safeScenes.map((scene, index) => {
        const duration = Math.max(
          15,
          Math.round(
            Number(sceneDurations[index]) ||
            (Number(scene?.duration_seconds) || 3) * FPS
          )
        );

        const from = start;

        start += duration;

        return (
          <Sequence
            key={`${index}-${from}`}
            from={from}
            durationInFrames={duration}
          >
            <CinematicScene
              video={video}
              scene={scene}
              duration={duration}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
}

// ==================================================
// DYNAMIC VIDEO DURATION
// ==================================================

function calculateDuration(props) {
  const scenes =
    Array.isArray(props.scenes) && props.scenes.length
      ? props.scenes
      : DEMO_SCENES;

  return Math.max(
    FPS,
    scenes.reduce((sum, scene, index) => {
      const frames =
        Number(props.sceneDurations?.[index]) ||
        Math.round(
          (Number(scene?.duration_seconds) || 3) * FPS
        );

      return sum + Math.max(15, frames);
    }, 0)
  );
}

// ==================================================
// REMOTION ROOT
// ==================================================

function RemotionRoot() {
  return (
    <>
      {/* Default composition */}
      <Composition
        id="Main"
        component={DynamicVideo}
        defaultProps={DEFAULT_PROPS}
        durationInFrames={270}
        fps={FPS}
        width={1080}
        height={1920}
      />

      {/* Vertical Shorts */}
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

      {/* Horizontal Long Video */}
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
