
import React from "react";

import {
  AbsoluteFill,
  Composition,
  Sequence,
  Loop,
  Img,
  OffthreadVideo,
  interpolate,
  useCurrentFrame,
  staticFile,
  registerRoot,
} from "remotion";

import { StickScene } from "./Stickman.jsx";

// ==================================================
// CONFIGURATION
// ==================================================

const FPS = 30;
const TRANSITION_FRAMES = 18;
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
// THEME ENGINE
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
      secondary: "#321326",
      glow: "rgba(170,35,90,0.18)",
      filter: "contrast(1.12) saturate(.88)",
      atmosphere: "horror",
    };
  }

  if (/science|space|technology|future/.test(value)) {
    return {
      background: "#06101c",
      secondary: "#173b58",
      glow: "rgba(40,155,255,0.20)",
      filter: "contrast(1.08) saturate(1.18)",
      atmosphere: "space",
    };
  }

  if (/history|documentary|ancient/.test(value)) {
    return {
      background: "#15100b",
      secondary: "#49331e",
      glow: "rgba(230,160,75,0.15)",
      filter: "contrast(1.08) saturate(.90)",
      atmosphere: "documentary",
    };
  }

  if (/nature|travel|wildlife/.test(value)) {
    return {
      background: "#07140e",
      secondary: "#244b32",
      glow: "rgba(80,190,110,0.16)",
      filter: "saturate(1.12) contrast(1.06)",
      atmosphere: "nature",
    };
  }

  return {
    background: "#080d16",
    secondary: "#1b2a40",
    glow: "rgba(90,145,220,0.16)",
    filter: "saturate(1.08) contrast(1.08)",
    atmosphere: "general",
  };
}

// ==================================================
// VISUAL STYLE TREATMENT
// ==================================================

function getVisualFilter(style, theme) {
  const value = String(
    style || "cinematic"
  ).toLowerCase();

  if (/3d/.test(value)) {
    return "saturate(1.20) contrast(1.16) brightness(1.02)";
  }

  if (/anime/.test(value)) {
    return "saturate(1.38) contrast(1.13) brightness(1.03)";
  }

  if (/cartoon|2d/.test(value)) {
    return "saturate(1.42) contrast(1.24) brightness(1.04)";
  }

  if (/realistic|photoreal/.test(value)) {
    return "saturate(1.04) contrast(1.08)";
  }

  if (/documentary/.test(value)) {
    return "saturate(.94) contrast(1.10)";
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
  if (!scene || typeof scene !== "object") {
    return null;
  }

  const videoPath = getSafeMediaPath(scene.video_clip);
  const imagePath = getSafeMediaPath(scene.image);

  if (videoPath) {
    return {
      type: "video",
      src: staticFile(videoPath),
    };
  }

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
  const safeDuration =
    Number.isFinite(duration) && duration > 1
      ? duration
      : FPS * 3;

  const safeFrame = Math.max(
    0,
    Math.min(frame, safeDuration - 1)
  );

  const progress = interpolate(
    safeFrame,
    [0, safeDuration - 1],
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

  let startScale = 1.035;
  let endScale = 1.13;

  if (/zoom out|pull back/.test(type)) {
    startScale = 1.13;
    endScale = 1.035;
  } else if (/static|locked/.test(type)) {
    startScale = 1.045;
    endScale = 1.045;
  } else if (/zoom in|push in/.test(type)) {
    startScale = 1.02;
    endScale = 1.16;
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

  if (!source) {
    return (
      <AbsoluteFill
        style={{
          overflow: "hidden",
          background: `radial-gradient(ellipse at 50% 40%, ${theme.secondary}, ${theme.background})`,
        }}
      />
    );
  }

  if (source.type === "video") {
    return (
      <AbsoluteFill
        style={{
          overflow: "hidden",
          background: theme.background,
        }}
      >
        {/* Loop short clips instead of freezing on their last frame */}
        <Loop
          durationInFrames={
            Number(scene?.clip_seconds) > 0.5
              ? Math.floor(Number(scene.clip_seconds) * FPS) - 1
              : Math.max(1, duration)
          }
        >
          <OffthreadVideo
            src={source.src}
            muted
            playbackRate={1}
            style={mediaStyle}
          />
        </Loop>
      </AbsoluteFill>
    );
  }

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
            transform: "scale(1.2)",
            filter: "blur(28px) brightness(.38)",
          }}
        />
      </AbsoluteFill>

      <AbsoluteFill>
        <Img src={source.src} style={mediaStyle} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

// ==================================================
// ANIMATED ATMOSPHERE
// ==================================================

function MotionAtmosphere({ video, scene, duration }) {
  const frame = useCurrentFrame();
  const theme = getTheme(video);

  const progress = frame / Math.max(1, duration);

  const sceneText = [
    scene?.visual,
    scene?.action,
    scene?.camera,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

  const isSpace = theme.atmosphere === "space";
  const isNature = theme.atmosphere === "nature";
  const isHorror = theme.atmosphere === "horror";
  const isDocumentary = theme.atmosphere === "documentary";

  const particleCount = isSpace ? 28 : 18;

  const particles = Array.from(
    { length: particleCount },
    (_, index) => {
      const x = ((index * 47 + 13) % 97) + 1;
      const y = ((index * 31 + 19) % 95) + 2;

      const size = isSpace
        ? 2 + (index % 3)
        : 3 + (index % 4);

      const speed = 0.25 + (index % 5) * 0.12;
      const direction = index % 2 === 0 ? 1 : -1;

      const drift = frame * speed * direction;

      const left = (x + drift * 0.12 + 100) % 100;
      const top = (y - drift * 0.10 + 100) % 100;

      const opacity =
        0.15 +
        ((Math.sin(frame * 0.035 + index) + 1) * 0.16);

      return {
        left: `${left}%`,
        top: `${top}%`,
        width: size,
        height: size,
        opacity,
      };
    }
  );

  const glowX = 50 + Math.sin(frame * 0.009) * 15;
  const glowY = 45 + Math.cos(frame * 0.012) * 12;
  const glowScale = 1 + Math.sin(frame * 0.018) * 0.08;

  const lightColor = isHorror
    ? "rgba(155,25,80,0.13)"
    : isSpace
      ? "rgba(30,140,255,0.17)"
      : isNature
        ? "rgba(90,190,110,0.12)"
        : isDocumentary
          ? "rgba(220,155,75,0.12)"
          : "rgba(100,150,220,0.12)";

  return (
    <AbsoluteFill
      style={{
        overflow: "hidden",
        pointerEvents: "none",
      }}
    >
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse at ${glowX}% ${glowY}%, ${lightColor}, transparent 58%)`,
          transform: `scale(${glowScale})`,
          opacity: 0.9,
        }}
      />

      {particles.map((particle, index) => (
        <div
          key={`particle-${index}`}
          style={{
            position: "absolute",
            left: particle.left,
            top: particle.top,
            width: particle.width,
            height: particle.height,
            borderRadius: "50%",
            background: isHorror
              ? "#d17a9b"
              : isSpace
                ? "#a9d8ff"
                : isNature
                  ? "#c1e9a9"
                  : "#f4d6a2",
            opacity: particle.opacity,
            boxShadow: isSpace
              ? "0 0 8px rgba(130,200,255,.7)"
              : "0 0 7px rgba(255,220,170,.35)",
          }}
        />
      ))}

      <div
        style={{
          position: "absolute",
          top: "-30%",
          left: `${-35 + progress * 50}%`,
          width: "28%",
          height: "170%",
          transform: "rotate(18deg)",
          background:
            "linear-gradient(90deg, transparent, rgba(255,255,255,.035), transparent)",
          filter: "blur(18px)",
        }}
      />

      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse at center, transparent 48%, rgba(0,0,0,.28) 100%)",
        }}
      />

      {isSpace && (
        <AbsoluteFill
          style={{
            background:
              "linear-gradient(135deg, transparent 35%, rgba(50,130,220,.035) 50%, transparent 65%)",
            transform: `translateX(${Math.sin(frame * 0.012) * 4}%)`,
          }}
        />
      )}

      {isNature && (
        <AbsoluteFill
          style={{
            background:
              "linear-gradient(180deg, rgba(150,210,140,.035), transparent 35%, rgba(0,0,0,.05))",
            transform: `translateY(${Math.sin(frame * 0.01) * 1.5}%)`,
          }}
        />
      )}

      {isHorror && (
        <AbsoluteFill
          style={{
            background:
              "radial-gradient(ellipse at 50% 80%, rgba(100,15,55,.12), transparent 60%)",
            opacity: 0.7 + Math.sin(frame * 0.025) * 0.12,
          }}
        />
      )}

      {/action|battle|running|chase|explosion|fast/.test(sceneText) && (
        <AbsoluteFill
          style={{
            background:
              "linear-gradient(110deg, transparent 40%, rgba(255,255,255,.035) 50%, transparent 60%)",
            transform: `translateX(${Math.sin(frame * 0.06) * 3}%)`,
          }}
        />
      )}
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
          background: `linear-gradient(135deg, ${theme.glow}, transparent 55%)`,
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

function getSceneOpacity(frame, isFirst) {
  const fadeIn = isFirst
    ? 1
    : interpolate(
        frame,
        [0, TRANSITION_FRAMES],
        [0, 1],
        CLAMP
      );

  // No fade-out: the next scene fades in on top, so the picture never dips dark.
  return fadeIn;
}

// ==================================================
// SCENE HELPERS
// ==================================================

function getScenes(props) {
  const scenes = Array.isArray(props.scenes)
    ? props.scenes
    : [];

  if (scenes.length === 0) {
    return DEMO_SCENES;
  }

  return scenes.map((scene) =>
    scene && typeof scene === "object"
      ? scene
      : {}
  );
}

function getSceneDuration(props, scene, index) {
  const durations = Array.isArray(props.sceneDurations)
    ? props.sceneDurations
    : [];

  const supplied = Number(durations[index]);

  const fallbackSeconds = Number(
    scene?.duration_seconds
  );

  const safeFallback =
    Number.isFinite(fallbackSeconds) &&
    fallbackSeconds > 0
      ? fallbackSeconds
      : 3;

  const duration =
    Number.isFinite(supplied) && supplied > 0
      ? supplied
      : safeFallback * FPS;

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
// STICKMAN ANIMATION SCENE
// ==================================================

function StickmanScene({ scene, duration, index, isFirst }) {
  const frame = useCurrentFrame();

  return (
    <AbsoluteFill
      style={{ overflow: "hidden", opacity: getSceneOpacity(frame, isFirst) }}
    >
      <StickScene
        frame={frame}
        duration={duration}
        action={scene.action}
        place={scene.place}
        mood={scene.mood}
        index={index}
      />
    </AbsoluteFill>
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
}) {
  const frame = useCurrentFrame();
  const source = getMediaSource(scene);

  const opacity = getSceneOpacity(frame, isFirst);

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

      <MotionAtmosphere
        video={video}
        scene={scene}
        duration={duration}
      />

      <CinematicLighting video={video} />
    </AbsoluteFill>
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
            {video.animation === "stickman" ? (
              <StickmanScene
                scene={scene}
                duration={duration}
                index={index}
                isFirst={isFirst}
              />
            ) : (
              <CinematicScene
                video={video}
                scene={scene}
                duration={duration}
                isFirst={isFirst}
              />
            )}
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
        calculateMetadata={({ props }) => ({
          durationInFrames: calculateDuration(props),
        })}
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
