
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

const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

const scenes = [
  {
    title: "THE UNKNOWN",
    subtitle: "Some stories are hidden in plain sight",
    tag: "DISCOVER THE TRUTH",
    colors: ["#080d24", "#15104a", "#050611"],
    accent: "#55d9ff",
    number: "01",
  },
  {
    title: "LOOK CLOSER",
    subtitle: "The smallest details reveal everything",
    tag: "BEYOND WHAT YOU SEE",
    colors: ["#200b28", "#4a123b", "#090714"],
    accent: "#ff65b8",
    number: "02",
  },
  {
    title: "THE BIG REVEAL",
    subtitle: "Now the whole picture makes sense",
    tag: "THE FINAL ANSWER",
    colors: ["#071d22", "#063c46", "#050b14"],
    accent: "#5dffd1",
    number: "03",
  },
];

const particles = Array.from({ length: 34 }, (_, i) => ({
  x: (i * 47 + 13) % 100,
  y: (i * 71 + 19) % 100,
  size: 2 + (i % 4),
  speed: 0.3 + (i % 5) * 0.13,
  phase: i * 0.8,
}));

function Background({ scene, frame }) {
  const drift = frame * 0.7;
  const pulse = 50 + Math.sin(frame / 17) * 12;

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(145deg, ${scene.colors[0]}, ${scene.colors[1]} 52%, ${scene.colors[2]})`,
        overflow: "hidden",
      }}
    >
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at ${pulse}% ${35 + Math.sin(frame / 23) * 12}%, ${scene.accent}35, transparent 42%)`,
          transform: `scale(${1 + Math.sin(frame / 35) * 0.08})`,
        }}
      />

      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
          backgroundSize: "65px 65px",
          transform: `translate(${Math.sin(frame / 40) * 12}px, ${drift % 65}px)`,
          opacity: 0.35,
        }}
      />

      {particles.map((p, i) => {
        const y = (p.y - frame * p.speed * 0.35 + 130) % 110;
        const x = p.x + Math.sin(frame / 24 + p.phase) * 3;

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
              background: scene.accent,
              opacity: 0.2 + Math.abs(Math.sin(frame / 13 + p.phase)) * 0.65,
              boxShadow: `0 0 15px ${scene.accent}`,
            }}
          />
        );
      })}

      {Array.from({ length: 5 }, (_, i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            width: 3,
            height: "160%",
            top: "-30%",
            left: `${12 + i * 20}%`,
            background: `linear-gradient(transparent, ${scene.accent}35, transparent)`,
            transform: `rotate(25deg) translateX(${(frame * (i + 1) * 0.5) % 120}px)`,
            opacity: 0.35,
          }}
        />
      ))}
    </AbsoluteFill>
  );
}

function OrbitalRings({ scene, frame }) {
  const rotation = frame * 1.4;

  return (
    <div
      style={{
        position: "absolute",
        width: 700,
        height: 700,
        left: "50%",
        top: "43%",
        transform: `translate(-50%, -50%) rotate(${rotation}deg)`,
        border: `1px solid ${scene.accent}45`,
        borderRadius: "50%",
        boxShadow: `0 0 45px ${scene.accent}20, inset 0 0 45px ${scene.accent}15`,
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 65,
          border: `2px dashed ${scene.accent}55`,
          borderRadius: "50%",
          transform: `rotate(${-rotation * 1.8}deg)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 18,
          height: 18,
          left: "50%",
          top: -9,
          borderRadius: "50%",
          background: scene.accent,
          boxShadow: `0 0 30px ${scene.accent}`,
        }}
      />
    </div>
  );
}

function AnimatedTitle({ scene, frame }) {
  const { fps } = useVideoConfig();

  const entrance = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 90, mass: 0.8 },
  });

  const scale = interpolate(entrance, [0, 1], [0.65, 1]);
  const opacity = interpolate(frame, [0, 10, 75, 90], [0, 1, 1, 0], clamp);
  const slide = interpolate(entrance, [0, 1], [100, 0]);

  return (
    <div
      style={{
        position: "absolute",
        top: "37%",
        width: "100%",
        padding: "0 55px",
        textAlign: "center",
        opacity,
        transform: `translateY(${slide}px) scale(${scale})`,
      }}
    >
      <div
        style={{
          display: "inline-block",
          padding: "12px 24px",
          border: `1px solid ${scene.accent}90`,
          borderRadius: 50,
          color: scene.accent,
          fontSize: 19,
          fontWeight: 800,
          letterSpacing: 5,
          marginBottom: 36,
          background: "#00000040",
        }}
      >
        {scene.tag}
      </div>

      <div
        style={{
          color: "white",
          fontSize: 91,
          fontWeight: 950,
          lineHeight: 0.98,
          letterSpacing: -4,
          textShadow: `0 0 30px ${scene.accent}75, 0 8px 35px #000`,
        }}
      >
        {scene.title}
      </div>

      <div
        style={{
          color: "#e5e9f5",
          fontSize: 27,
          fontWeight: 500,
          letterSpacing: 1,
          marginTop: 34,
          opacity: interpolate(frame, [12, 28], [0, 1], clamp),
        }}
      >
        {scene.subtitle}
      </div>
    </div>
  );
}

function Scene({ scene, index }) {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const opacity = interpolate(
    frame,
    [0, 10, durationInFrames - 10, durationInFrames],
    [0, 1, 1, 0],
    clamp
  );

  const bar = interpolate(frame, [0, durationInFrames], [0, 100], clamp);

  return (
    <AbsoluteFill style={{ opacity, overflow: "hidden" }}>
      <Background scene={scene} frame={frame} />
      <OrbitalRings scene={scene} frame={frame} />
      <AnimatedTitle scene={scene} frame={frame} />

      <div
        style={{
          position: "absolute",
          top: 75,
          left: 55,
          color: scene.accent,
          fontSize: 20,
          fontWeight: 800,
          letterSpacing: 5,
        }}
      >
        CINEMATIC / {scene.number}
      </div>

      <div
        style={{
          position: "absolute",
          bottom: 105,
          left: 55,
          right: 55,
          height: 5,
          background: "#ffffff25",
          borderRadius: 10,
          overflow: "hidden",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${bar}%`,
            background: scene.accent,
            boxShadow: `0 0 20px ${scene.accent}`,
          }}
        />
      </div>

      <div
        style={{
          position: "absolute",
          bottom: 55,
          left: 55,
          right: 55,
          display: "flex",
          justifyContent: "space-between",
          color: "#ffffffa0",
          fontSize: 17,
          letterSpacing: 3,
          fontWeight: 700,
        }}
      >
        <span>STORY / {String(index + 1).padStart(2, "0")}</span>
        <span>YT STUDIO</span>
      </div>
    </AbsoluteFill>
  );
}

function MainVideo() {
  return (
    <AbsoluteFill style={{ backgroundColor: "#050611" }}>
      {scenes.map((scene, index) => (
        <Sequence
          key={scene.number}
          from={index * 90}
          durationInFrames={90}
        >
          <Scene scene={scene} index={index} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
}

function RemotionRoot() {
  return (
    <Composition
      id="Main"
      component={MainVideo}
      durationInFrames={270}
      fps={30}
      width={1080}
      height={1920}
    />
  );
}

registerRoot(RemotionRoot);
