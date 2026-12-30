import React from "react";
import {
  AbsoluteFill,
  Composition,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
  registerRoot,
} from "remotion";

const FPS = 30;

const DEMO_SCENES = [
  {
    narration: "A story begins with a mystery.",
    visual: "A mysterious cinematic environment",
    action: "The light slowly appears",
    camera: "Slow cinematic zoom",
    on_screen_text: "THE UNKNOWN",
    sound_effect: "suspense",
    mood: "mysterious",
    duration_seconds: 3,
  },
  {
    narration: "Look closer at the details.",
    visual: "Glowing objects in a dark environment",
    action: "Objects move towards the camera",
    camera: "Dynamic push in",
    on_screen_text: "LOOK CLOSER",
    sound_effect: "whoosh",
    mood: "dramatic",
    duration_seconds: 3,
  },
  {
    narration: "Now everything becomes clear.",
    visual: "A bright cinematic reveal",
    action: "The light expands across the screen",
    camera: "Smooth camera reveal",
    on_screen_text: "THE BIG REVEAL",
    sound_effect: "impact",
    mood: "exciting",
    duration_seconds: 3,
  },
];

const DEFAULT_PROPS = {
  video: {
    title: "CINEMATIC STORY",
    category: "documentary",
    visual_style: "cinematic",
    type: "short",
  },
  scenes: DEMO_SCENES,
  sceneDurations: [90, 90, 90],
};

const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

function text(value, fallback = "") {
  return String(value || fallback)
    .replace(/\s+/g, " ")
    .trim();
}

function classify(video, scene) {
  const source = [
    video?.category,
    video?.topic,
    video?.visual_style,
    scene?.visual,
    scene?.action,
    scene?.mood,
  ].join(" ").toLowerCase();

  if (/horror|ghost|haunt|scary|fear|dark mystery/.test(source))
    return "horror";

  if (/funny|comedy|humou?r|joke|comic/.test(source))
    return "funny";

  if (/space|planet|science|universe|galaxy/.test(source))
    return "science";

  if (/history|documentary|ancient|historical/.test(source))
    return "documentary";

  if (/education|explain|technology|psychology|artificial intelligence|\bai\b/.test(source))
    return "education";

  return "general";
}

const THEMES = {
  horror: {
    a: "#08050e",
    b: "#301020",
    accent: "#ff456c",
    symbol: "◉",
    label: "MYSTERY",
  },
  funny: {
    a: "#171039",
    b: "#56318c",
    accent: "#ffe36e",
    symbol: "✦",
    label: "FUN",
  },
  science: {
    a: "#03152c",
    b: "#07577b",
    accent: "#63eaff",
    symbol: "◎",
    label: "SCIENCE",
  },
  documentary: {
    a: "#111b27",
    b: "#46515a",
    accent: "#e6bd78",
    symbol: "◈",
    label: "DOCUMENTARY",
  },
  education: {
    a: "#081a2b",
    b: "#164c70",
    accent: "#5df4c2",
    symbol: "✧",
    label: "EXPLAINED",
  },
  general: {
    a: "#090e28",
    b: "#29235d",
    accent: "#8d9cff",
    symbol: "✦",
    label: "DISCOVER",
  },
};

const PARTICLES = Array.from({ length: 28 }, (_, i) => ({
  x: (i * 47 + 13) % 100,
  y: (i * 71 + 19) % 100,
  size: 3 + (i % 4) * 2,
  speed: 0.3 + (i % 5) * 0.12,
  phase: i * 0.8,
}));

function Background({ theme, frame }) {
  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(145deg, ${theme.a}, ${theme.b}, #050711)`,
        overflow: "hidden",
      }}
    >
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at ${50 + Math.sin(frame / 35) * 16}% ${40 + Math.cos(frame / 28) * 15}%, ${theme.accent}55, transparent 55%)`,
          transform: `scale(${1 + Math.sin(frame / 40) * 0.12})`,
        }}
      />

      {PARTICLES.map((p, i) => {
        const y = (p.y - frame * p.speed * 0.5 + 120) % 110;
        const x = p.x + Math.sin(frame / 22 + p.phase) * 4;

        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: `${x}%`,
              top: `${y}%`,
              width: p.size,
              height: p.size,
              borderRadius: "50%",
              background: theme.accent,
              opacity: 0.25 + Math.abs(Math.sin(frame / 12 + p.phase)) * 0.6,
              boxShadow: `0 0 18px ${theme.accent}`,
            }}
          />
        );
      })}

      <div
        style={{
          position: "absolute",
          width: "140%",
          height: "140%",
          left: "-20%",
          top: "-20%",
          backgroundImage:
            "linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px)",
          backgroundSize: "70px 70px",
          transform: `translateY(${(frame * 0.5) % 70}px) rotate(-5deg)`,
        }}
      />
    </AbsoluteFill>
  );
}

function VisualObject({ kind, theme, frame }) {
  const rotation = frame * 0.8;
  const pulse = 1 + Math.sin(frame / 12) * 0.07;

  return (
    <div
      style={{
        position: "absolute",
        left: "50%",
        top: "46%",
        width: 390,
        height: 390,
        transform: `translate(-50%, -50%) scale(${pulse})`,
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 10,
          borderRadius: "50%",
          border: `2px solid ${theme.accent}55`,
          transform: `rotate(${rotation}deg) scaleX(.8)`,
          boxShadow: `0 0 60px ${theme.accent}25`,
        }}
      />

      <div
        style={{
          position: "absolute",
          inset: 55,
          borderRadius: "50%",
          border: `2px dashed ${theme.accent}80`,
          transform: `rotate(${-rotation * 1.8}deg)`,
        }}
      />

      {kind === "horror" && (
        <div
          style={{
            position: "absolute",
            left: "50%",
            top: "50%",
            width: 170,
            height: 225,
            transform: `translate(-50%, -50%) translateY(${Math.sin(frame / 9) * 12}px)`,
            borderRadius: "50% 50% 35% 35%",
            background: "linear-gradient(#c5d4e7, #52617d)",
            boxShadow: "0 0 65px #a4c9ff55",
          }}
        >
          <div style={{ position: "absolute", top: 85, left: 40, width: 20, height: 30, borderRadius: "50%", background: "#101020" }} />
          <div style={{ position: "absolute", top: 85, right: 40, width: 20, height: 30, borderRadius: "50%", background: "#101020" }} />
        </div>
      )}

      {kind === "funny" && (
        <div
          style={{
            position: "absolute",
            left: "50%",
            top: "50%",
            width: 210,
            height: 210,
            transform: `translate(-50%, -50%) rotate(${Math.sin(frame / 12) * 8}deg)`,
            borderRadius: "50%",
            background: "#ffd66e",
            border: "8px solid white",
            boxShadow: "0 0 65px #ffcf6a65",
          }}
        >
          <div style={{ position: "absolute", top: 65, left: 45, width: 20, height: 28, borderRadius: "50%", background: "#17152c" }} />
          <div style={{ position: "absolute", top: 65, right: 45, width: 20, height: 28, borderRadius: "50%", background: "#17152c" }} />
          <div style={{ position: "absolute", left: 70, top: 105, width: 65, height: 35, borderBottom: "8px solid #17152c", borderRadius: "50%" }} />
        </div>
      )}

      {kind === "science" && (
        <>
          <div
            style={{
              position: "absolute",
              left: "50%",
              top: "50%",
              width: 175,
              height: 175,
              transform: "translate(-50%, -50%)",
              borderRadius: "50%",
              background: "radial-gradient(circle at 30% 30%, #c5f5ff, #1685c9 55%, #071e55)",
              boxShadow: `0 0 75px ${theme.accent}80`,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: 60,
              top: 160,
              width: 270,
              height: 90,
              border: `7px solid ${theme.accent}`,
              borderRadius: "50%",
              transform: `rotate(${rotation}deg)`,
            }}
          />
        </>
      )}

      {(kind === "education" || kind === "documentary" || kind === "general") && (
        <div
          style={{
            position: "absolute",
            left: "50%",
            top: "50%",
            width: 190,
            height: 190,
            transform: `translate(-50%, -50%) rotate(${rotation * 0.3}deg)`,
            borderRadius: 38,
            background: `linear-gradient(145deg, ${theme.accent}dd, ${theme.b}dd)`,
            border: "3px solid #ffffffaa",
            boxShadow: `0 0 75px ${theme.accent}60`,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: "white",
            fontSize: 100,
            fontWeight: 900,
          }}
        >
          {theme.symbol}
        </div>
      )}
    </div>
  );
}

function CinematicScene({ video, scene, index, total }) {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const kind = classify(video, scene);
  const theme = THEMES[kind];

  const entrance = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 85 },
  });

  const opacity = interpolate(
    frame,
    [0, 9, durationInFrames - 9, durationInFrames],
    [0, 1, 1, 0],
    clamp
  );

  const zoom = interpolate(entrance, [0, 1], [0.82, 1]);
  const title = text(scene.on_screen_text, video.title);
  const visual = text(scene.visual, "A cinematic scene");
  const action = text(scene.action, "A visual reveal");
  const camera = text(scene.camera, "Cinematic camera movement");
  const mood = text(scene.mood, kind);

  return (
    <AbsoluteFill style={{ opacity, overflow: "hidden" }}>
      <Background theme={theme} frame={frame} />

      <AbsoluteFill
        style={{
          transform: `scale(${zoom}) translateY(${interpolate(entrance, [0, 1], [80, 0])}px)`,
        }}
      >
        <VisualObject kind={kind} theme={theme} frame={frame} />
      </AbsoluteFill>

      <div
        style={{
          position: "absolute",
          top: "7%",
          left: "7%",
          right: "7%",
          display: "flex",
          justifyContent: "space-between",
          color: theme.accent,
          fontSize: 22,
          fontWeight: 800,
          letterSpacing: 4,
        }}
      >
        <span>{theme.label}</span>
        <span>{String(index + 1).padStart(2, "0")} / {total}</span>
      </div>

      <div
        style={{
          position: "absolute",
          top: "17%",
          left: "6%",
          right: "6%",
          textAlign: "center",
          transform: `translateY(${interpolate(entrance, [0, 1], [55, 0])}px)`,
        }}
      >
        <div
          style={{
            fontSize: "clamp(36px, 7vw, 84px)",
            fontWeight: 950,
            lineHeight: 1.12,
            color: "white",
            textShadow: `0 4px 30px ${theme.accent}70`,
            overflowWrap: "anywhere",
          }}
        >
          {title}
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: "10%",
          left: "6%",
          right: "6%",
          padding: "28px 30px",
          borderRadius: 24,
          background: "rgba(4, 7, 20, .82)",
          border: `2px solid ${theme.accent}90`,
          boxShadow: `0 0 35px ${theme.accent}25`,
        }}
      >
        <div
          style={{
            color: theme.accent,
            fontSize: 19,
            fontWeight: 900,
            letterSpacing: 3,
            marginBottom: 12,
          }}
        >
          {mood.toUpperCase()}
        </div>

        <div
          style={{
            color: "white",
            fontSize: 27,
            lineHeight: 1.35,
            fontWeight: 650,
          }}
        >
          {visual}
        </div>

        <div
          style={{
            color: "#c9d4e8",
            fontSize: 20,
            marginTop: 14,
            lineHeight: 1.3,
          }}
        >
          {action}
        </div>

        <div
          style={{
            color: theme.accent,
            fontSize: 16,
            marginTop: 14,
            letterSpacing: 1,
          }}
        >
          CAMERA: {camera}
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: "5%",
          left: "7%",
          right: "7%",
          height: 5,
          background: "#ffffff35",
          borderRadius: 5,
        }}
      >
        <div
          style={{
            width: `${interpolate(frame, [0, durationInFrames], [0, 100], clamp)}%`,
            height: "100%",
            background: theme.accent,
            boxShadow: `0 0 16px ${theme.accent}`,
            borderRadius: 5,
          }}
        />
      </div>
    </AbsoluteFill>
  );
}

function DynamicVideo({ video = {}, scenes = DEMO_SCENES, sceneDurations = [] }) {
  const safeScenes = Array.isArray(scenes) && scenes.length
    ? scenes
    : DEMO_SCENES;

  let start = 0;

  return (
    <AbsoluteFill style={{ backgroundColor: "#050711" }}>
      {safeScenes.map((scene, index) => {
        const duration = Math.max(
          15,
          Number(sceneDurations[index]) ||
          Math.round((Number(scene.duration_seconds) || 3) * FPS)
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
  const scenes = props.scenes?.length ? props.scenes : DEMO_SCENES;

  const total = scenes.reduce((sum, scene, index) => {
    const frames =
      Number(props.sceneDurations?.[index]) ||
      Math.round((Number(scene.duration_seconds) || 3) * FPS);

    return sum + Math.max(15, frames);
  }, 0);

  return Math.max(FPS, total);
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
        defaultProps={{
          ...DEFAULT_PROPS,
          video: { ...DEFAULT_PROPS.video, type: "long" },
        }}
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
