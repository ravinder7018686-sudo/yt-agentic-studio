
import React from "react";
import {
  AbsoluteFill,
  Composition,
  Sequence,
  Img,
  OffthreadVideo,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
  staticFile,
  registerRoot,
} from "remotion";

const FPS = 30;

const DEMO_SCENES = [
  {
    narration: "Every story begins with a mystery.",
    visual: "A mysterious cinematic environment",
    action: "The camera slowly moves forward",
    camera: "Slow zoom",
    on_screen_text: "THE MYSTERY BEGINS",
    mood: "dramatic",
    image: "",
    video_clip: "",
  },
  {
    narration: "Look carefully at what happens next.",
    visual: "A mysterious discovery",
    action: "The scene gradually reveals its secret",
    camera: "Pan right",
    on_screen_text: "LOOK CLOSER",
    mood: "suspense",
    image: "",
    video_clip: "",
  },
];

const DEFAULT_PROPS = {
  video: {
    title: "CINEMATIC STORY",
    category: "documentary",
    topic: "Story",
    visual_style: "cinematic",
    type: "short",
    channel_label: "ORIGINAL VIDEO",
  },
  scenes: DEMO_SCENES,
  sceneDurations: [90, 90],
};

const CLAMP = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

function clean(value, fallback = "") {
  return String(value || fallback)
    .replace(/\s+/g, " ")
    .trim();
}

function getTheme(video, scene) {
  const source = [
    video?.category,
    video?.topic,
    video?.visual_style,
    scene?.mood,
  ].join(" ").toLowerCase();

  if (/horror|ghost|scary|mystery|thriller/.test(source)) {
    return {
      accent: "#ff536f",
      secondary: "#70172e",
      background: "#100710",
      overlay: "rgba(12,0,8,.42)",
      glow: "rgba(255,50,90,.22)",
    };
  }

  if (/funny|comedy|humour|joke|cartoon/.test(source)) {
    return {
      accent: "#ffdc70",
      secondary: "#ff8c42",
      background: "#24142b",
      overlay: "rgba(25,12,2,.12)",
      glow: "rgba(255,190,70,.24)",
    };
  }

  if (/science|space|planet|universe|technology|tech/.test(source)) {
    return {
      accent: "#68d9ff",
      secondary: "#426bff",
      background: "#06182a",
      overlay: "rgba(0,12,30,.30)",
      glow: "rgba(60,180,255,.22)",
    };
  }

  if (/history|documentary|ancient/.test(source)) {
    return {
      accent: "#e5bd80",
      secondary: "#a66d3e",
      background: "#20170e",
      overlay: "rgba(22,12,3,.34)",
      glow: "rgba(220,160,90,.20)",
    };
  }

  if (/education|psychology|ai|business/.test(source)) {
    return {
      accent: "#65e6c0",
      secondary: "#3188a5",
      background: "#071a25",
      overlay: "rgba(2,18,24,.28)",
      glow: "rgba(50,220,190,.20)",
    };
  }

  return {
    accent: "#9daeff",
    secondary: "#5864bd",
    background: "#0b1026",
    overlay: "rgba(4,8,25,.30)",
    glow: "rgba(100,120,255,.20)",
  };
}

function getStyleMode(video) {
  const value = [
    video?.visual_style,
    video?.category,
    video?.topic,
  ].join(" ").toLowerCase();

  if (/anime/.test(value)) return "anime";
  if (/3d|three dimensional/.test(value)) return "3d";
  if (/2d|cartoon|animation/.test(value)) return "cartoon";
  if (/documentary|history|cinematic/.test(value)) return "cinematic";
  return "cinematic";
}

function getCameraMotion(camera, frame, duration) {
  const progress = interpolate(
    frame,
    [0, Math.max(1, duration)],
    [0, 1],
    CLAMP
  );

  const type = clean(camera).toLowerCase();

  if (/pan left|move left/.test(type)) {
    return {
      x: interpolate(progress, [0, 1], [35, -35]),
      y: 0,
      zoom: interpolate(progress, [0, 1], [1.10, 1.22]),
    };
  }

  if (/pan right|move right/.test(type)) {
    return {
      x: interpolate(progress, [0, 1], [-35, 35]),
      y: 0,
      zoom: interpolate(progress, [0, 1], [1.10, 1.22]),
    };
  }

  if (/pan up|tilt up/.test(type)) {
    return {
      x: 0,
      y: interpolate(progress, [0, 1], [25, -25]),
      zoom: 1.16,
    };
  }

  if (/pan down|tilt down/.test(type)) {
    return {
      x: 0,
      y: interpolate(progress, [0, 1], [-25, 25]),
      zoom: 1.16,
    };
  }

  if (/pull back|zoom out/.test(type)) {
    return {
      x: 0,
      y: 0,
      zoom: interpolate(progress, [0, 1], [1.24, 1.05]),
    };
  }

  if (/handheld|shaky/.test(type)) {
    return {
      x: Math.sin(frame * 0.19) * 3,
      y: Math.cos(frame * 0.23) * 3,
      zoom: 1.14,
    };
  }

  return {
    x: 0,
    y: 0,
    zoom: interpolate(progress, [0, 1], [1.06, 1.20]),
  };
}

function AnimatedParticles({ theme, frame, mode }) {
  const count = mode === "anime" ? 15 : 10;

  return (
    <AbsoluteFill style={{ overflow: "hidden", pointerEvents: "none" }}>
      {Array.from({ length: count }).map((_, index) => {
        const x = (index * 37 + 13) % 100;
        const y = (index * 53 + 17) % 100;
        const movement = (frame * (0.12 + (index % 4) * 0.035)) % 110;
        const size = 3 + (index % 4) * 2;

        return (
          <div
            key={index}
            style={{
              position: "absolute",
              left: `${x}%`,
              top: `${(y + movement) % 110}%`,
              width: size,
              height: size,
              borderRadius: "50%",
              background: theme.accent,
              opacity: 0.12 + (index % 3) * 0.08,
              boxShadow: `0 0 14px ${theme.accent}`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
}

function LightSweep({ frame, duration, accent }) {
  const position = interpolate(
    frame,
    [0, Math.max(1, duration)],
    [-55, 155],
    CLAMP
  );

  return (
    <AbsoluteFill
      style={{
        overflow: "hidden",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "absolute",
          top: 0,
          bottom: 0,
          left: `${position}%`,
          width: "18%",
          transform: "skewX(-18deg)",
          background: `linear-gradient(90deg, transparent, ${accent}20, transparent)`,
        }}
      />
    </AbsoluteFill>
  );
}

function SceneBackground({ scene, theme, frame, duration, mode }) {
  const motion = getCameraMotion(
    scene.camera,
    frame,
    duration
  );

  const mediaStyle = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    transform: `translate(${motion.x}px, ${motion.y}px) scale(${motion.zoom})`,
    filter:
      mode === "anime"
        ? "saturate(1.28) contrast(1.12)"
        : mode === "cartoon"
        ? "saturate(1.35) contrast(1.08)"
        : "saturate(1.12) contrast(1.08)",
  };

  return (
    <AbsoluteFill
      style={{
        backgroundColor: theme.background,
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
            background: `
              radial-gradient(circle at 50% 40%, ${theme.accent}55, transparent 55%),
              linear-gradient(145deg, ${theme.background}, #03050c)
            `,
            transform: `scale(${motion.zoom})`,
          }}
        >
          <div
            style={{
              position: "absolute",
              width: "65%",
              height: "65%",
              left: "17%",
              top: "17%",
              border: `2px solid ${theme.accent}55`,
              borderRadius: mode === "cartoon" ? "24%" : "50%",
              transform: `rotate(${frame * 0.2}deg)`,
            }}
          />
        </AbsoluteFill>
      )}

      <AbsoluteFill
        style={{
          background: `
            linear-gradient(
              180deg,
              ${theme.overlay},
              transparent 30%,
              transparent 55%,
              rgba(0,0,0,.80)
            )
          `,
        }}
      />

      <AbsoluteFill
        style={{
          boxShadow: "inset 0 0 140px rgba(0,0,0,.55)",
          pointerEvents: "none",
        }}
      />
    </AbsoluteFill>
  );
}

function CinematicScene({ video, scene, index, total }) {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const theme = getTheme(video, scene);
  const mode = getStyleMode(video);
  const duration = Math.max(1, durationInFrames);

  const entrance = spring({
    frame,
    fps,
    config: {
      damping: 20,
      stiffness: 75,
      mass: 0.8,
    },
  });

  const fadeFrames = Math.min(
    14,
    Math.max(4, Math.floor(duration / 5))
  );

  const opacity = interpolate(
    frame,
    [0, fadeFrames, duration - fadeFrames, duration],
    [0, 1, 1, 0],
    CLAMP
  );

  const caption = clean(scene.on_screen_text);
  const channel = clean(
    video.channel_label,
    "ORIGINAL VIDEO"
  );

  const captionScale = spring({
    frame: frame - 4,
    fps,
    config: {
      damping: 13,
      stiffness: 95,
      mass: 0.7,
    },
  });

  const captionY = interpolate(
    entrance,
    [0, 1],
    [45, 0]
  );

  const barProgress = interpolate(
    frame,
    [0, duration],
    [0, 100],
    CLAMP
  );

  const isShort = video.type === "short";
  const isCartoon = mode === "cartoon";
  const isAnime = mode === "anime";

  return (
    <AbsoluteFill
      style={{
        opacity,
        overflow: "hidden",
        backgroundColor: theme.background,
      }}
    >
      <SceneBackground
        scene={scene}
        theme={theme}
        frame={frame}
        duration={duration}
        mode={mode}
      />

      <AnimatedParticles
        theme={theme}
        frame={frame}
        mode={mode}
      />

      <LightSweep
        frame={frame}
        duration={duration}
        accent={theme.accent}
      />

      <AbsoluteFill
        style={{
          padding: isShort ? "7%" : "5.5%",
          justifyContent: "space-between",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            color: "white",
            fontSize: isShort ? 19 : 17,
            fontWeight: 800,
            letterSpacing: 2,
            opacity: 0.95,
            textShadow: "0 2px 10px rgba(0,0,0,.9)",
          }}
        >
          <span>{channel}</span>
          <span>
            {String(index + 1).padStart(2, "0")} / {total}
          </span>
        </div>

        <div
          style={{
            alignSelf: "center",
            width: "100%",
            textAlign: "center",
            transform: `
              translateY(${captionY}px)
              scale(${interpolate(
                captionScale,
                [0, 1],
                [0.78, 1]
              )})
            `,
          }}
        >
          {caption && (
            <div
              style={{
                display: "inline-block",
                maxWidth: "94%",
                padding: isShort ? "20px 24px" : "16px 25px",
                borderRadius: isCartoon ? 30 : 14,
                background: isAnime
                  ? "rgba(10,8,30,.78)"
                  : "rgba(0,0,0,.68)",
                borderLeft: `6px solid ${theme.accent}`,
                borderBottom: isCartoon
                  ? `5px solid ${theme.secondary}`
                  : "none",
                color: "white",
                fontSize: isShort ? 49 : 48,
                fontWeight: 900,
                lineHeight: 1.2,
                textShadow: isAnime
                  ? `0 0 18px ${theme.accent}, 0 3px 12px #000`
                  : "0 3px 12px rgba(0,0,0,.9)",
                overflowWrap: "anywhere",
                boxShadow: `0 12px 35px ${theme.glow}`,
              }}
            >
              {caption}
            </div>
          )}
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
          }}
        >
          <div
            style={{
              width: "100%",
              height: isShort ? 6 : 4,
              background: "rgba(255,255,255,.28)",
              borderRadius: 8,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                height: "100%",
                width: `${barProgress}%`,
                background: `linear-gradient(90deg, ${theme.secondary}, ${theme.accent})`,
                boxShadow: `0 0 12px ${theme.accent}`,
              }}
            />
          </div>
        </div>
      </AbsoluteFill>

      <AbsoluteFill
        style={{
          pointerEvents: "none",
          border: "1px solid rgba(255,255,255,.08)",
        }}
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
    <AbsoluteFill style={{ backgroundColor: "#050711" }}>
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
              index={index}
              total={safeScenes.length}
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
        width={720}
        height={1280}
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
        width={1280}
        height={720}
        calculateMetadata={({ props }) => ({
          durationInFrames: calculateDuration(props),
        })}
      />
    </>
  );
}

registerRoot(RemotionRoot);
