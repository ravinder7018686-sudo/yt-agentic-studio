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
    visual: "A cinematic environment",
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
    type: "short",
    channel_label: "AI EXPLAINED",
  },
  scenes: DEMO_SCENES,
  sceneDurations: [90, 90],
};

const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

function clean(value, fallback = "") {
  return String(value || fallback).replace(/\s+/g, " ").trim();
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
      accent: "#e85b70",
      overlay: "rgba(18,2,12,.45)",
      background: "#100710",
    };
  }

  if (/funny|comedy|humour|joke/.test(source)) {
    return {
      accent: "#ffdc70",
      overlay: "rgba(25,12,2,.18)",
      background: "#26162b",
    };
  }

  if (/science|space|planet|universe/.test(source)) {
    return {
      accent: "#68d9ff",
      overlay: "rgba(0,12,30,.32)",
      background: "#06182a",
    };
  }

  if (/history|documentary|ancient/.test(source)) {
    return {
      accent: "#e5bd80",
      overlay: "rgba(22,12,3,.34)",
      background: "#20170e",
    };
  }

  if (/education|technology|psychology|ai/.test(source)) {
    return {
      accent: "#65e6c0",
      overlay: "rgba(2,18,24,.30)",
      background: "#071a25",
    };
  }

  return {
    accent: "#9daeff",
    overlay: "rgba(4,8,25,.32)",
    background: "#0b1026",
  };
}

function SceneBackground({ scene, theme, frame, duration }) {
  const safeDuration = Math.max(1, duration);

  const zoom = interpolate(
    frame,
    [0, safeDuration],
    [1.02, 1.15],
    clamp
  );

  const camera = clean(scene.camera).toLowerCase();

  let translateX = 0;
  let translateY = 0;

  if (/pan right|move right/.test(camera)) {
    translateX = interpolate(
      frame,
      [0, safeDuration],
      [0, -45],
      clamp
    );
  } else if (/pan left|move left/.test(camera)) {
    translateX = interpolate(
      frame,
      [0, safeDuration],
      [0, 45],
      clamp
    );
  } else if (/pan up|tilt up/.test(camera)) {
    translateY = interpolate(
      frame,
      [0, safeDuration],
      [0, 35],
      clamp
    );
  } else if (/pan down|tilt down/.test(camera)) {
    translateY = interpolate(
      frame,
      [0, safeDuration],
      [0, -35],
      clamp
    );
  }

  const mediaStyle = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    transform: `scale(${zoom}) translate(${translateX}px, ${translateY}px)`,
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
          loop
          durationInFrames={safeDuration}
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
            background: `radial-gradient(circle at 50% 40%, ${theme.accent}55, transparent 55%), linear-gradient(145deg, ${theme.background}, #03050c)`,
            transform: `scale(${zoom})`,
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
              borderRadius: "50%",
              transform: `rotate(${frame * 0.2}deg)`,
            }}
          />
        </AbsoluteFill>
      )}

      <AbsoluteFill
        style={{
          background: `linear-gradient(180deg, ${theme.overlay}, transparent 35%, transparent 55%, rgba(0,0,0,.75))`,
        }}
      />
    </AbsoluteFill>
  );
}

function CinematicScene({ video, scene, index, total }) {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const theme = getTheme(video, scene);

  const entrance = spring({
    frame,
    fps,
    config: {
      damping: 20,
      stiffness: 75,
    },
  });

  const safeDuration = Math.max(1, durationInFrames);

  const fadeFrames = Math.min(8, Math.floor(safeDuration / 3));

  const opacity = interpolate(
    frame,
    [0, fadeFrames, safeDuration - fadeFrames, safeDuration],
    [0, 1, 1, 0],
    clamp
  );

  const caption = clean(scene.on_screen_text);
  const channel = clean(video.channel_label, "ORIGINAL VIDEO");

  const captionScale = spring({
    frame: frame - 3,
    fps,
    config: {
      damping: 14,
      stiffness: 100,
      mass: 0.7,
    },
  });

  return (
    <AbsoluteFill
      style={{
        opacity,
        overflow: "hidden",
      }}
    >
      <SceneBackground
        scene={scene}
        theme={theme}
        frame={frame}
        duration={safeDuration}
      />

      <AbsoluteFill
        style={{
          padding: "5.5%",
          justifyContent: "space-between",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            color: "white",
            fontSize: 19,
            fontWeight: 800,
            letterSpacing: 2,
            opacity: 0.9,
            textShadow: "0 2px 8px rgba(0,0,0,.8)",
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
            transform: `translateY(${interpolate(
              entrance,
              [0, 1],
              [35, 0]
            )}px) scale(${interpolate(
              captionScale,
              [0, 1],
              [0.88, 1]
            )})`,
          }}
        >
          {caption && (
            <div
              style={{
                display: "inline-block",
                maxWidth: "95%",
                padding: "18px 28px",
                borderRadius: 12,
                background: "rgba(0,0,0,.72)",
                borderLeft: `6px solid ${theme.accent}`,
                color: "white",
                fontSize: "clamp(34px, 6vw, 66px)",
                fontWeight: 900,
                lineHeight: 1.2,
                textShadow: "0 3px 12px rgba(0,0,0,.8)",
                overflowWrap: "anywhere",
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
              height: 4,
              background: "rgba(255,255,255,.3)",
              borderRadius: 5,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                height: "100%",
                width: `${interpolate(
                  frame,
                  [0, safeDuration],
                  [0, 100],
                  clamp
                )}%`,
                background: theme.accent,
              }}
            />
          </div>
        </div>
      </AbsoluteFill>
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
        backgroundColor: "#050711",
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

