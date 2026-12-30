import React from "react";
import {
  AbsoluteFill,
  Composition,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
  registerRoot
} from "remotion";

const scenes = [
  {
    title: "THE UNKNOWN",
    subtitle: "Every story begins with a question.",
    color: "#10172b",
    accent: "#ffb347",
    number: "01"
  },
  {
    title: "DISCOVER MORE",
    subtitle: "Look beyond what you can see.",
    color: "#18243a",
    accent: "#50e3c2",
    number: "02"
  },
  {
    title: "THE BIG REVEAL",
    subtitle: "The truth changes everything.",
    color: "#24152f",
    accent: "#ff6685",
    number: "03"
  }
];

const Scene = ({ data }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 90 }
  });

  const titleY = interpolate(enter, [0, 1], [100, 0]);
  const zoom = interpolate(frame, [0, 90], [1, 1.16], {
    extrapolateRight: "clamp"
  });

  const rotation = interpolate(frame, [0, 90], [-8, 8], {
    extrapolateRight: "clamp"
  });

  return (
    <AbsoluteFill
      style={{
        background: data.color,
        overflow: "hidden",
        justifyContent: "center",
        alignItems: "center"
      }}
    >
      {Array.from({ length: 18 }).map((_, i) => {
        const x = (i * 137) % width;
        const y = (i * 211) % height;
        const movement = (frame * (i % 3 + 1)) % height;

        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: x,
              top: (y + movement) % height,
              width: 5 + (i % 4) * 3,
              height: 5 + (i % 4) * 3,
              borderRadius: "50%",
              background: data.accent,
              opacity: 0.18
            }}
          />
        );
      })}

      <div
        style={{
          position: "absolute",
          width: width * 0.72,
          height: width * 0.72,
          borderRadius: "50%",
          border: `2px solid ${data.accent}55`,
          transform: `scale(${zoom}) rotate(${rotation}deg)`
        }}
      />

      <div
        style={{
          position: "absolute",
          width: width * 0.52,
          height: width * 0.52,
          borderRadius: "50%",
          border: `2px solid ${data.accent}88`,
          transform: `scale(${zoom}) rotate(${-rotation}deg)`
        }}
      />

      <div
        style={{
          width: "82%",
          transform: `translateY(${titleY}px)`,
          textAlign: "center",
          opacity: enter
        }}
      >
        <div
          style={{
            color: data.accent,
            fontSize: 25,
            fontWeight: 800,
            letterSpacing: 8,
            marginBottom: 35
          }}
        >
          {data.number} / 03
        </div>

        <div
          style={{
            color: "white",
            fontSize: width > height ? 76 : 88,
            fontWeight: 900,
            lineHeight: 1.05,
            textShadow: "0 8px 30px #0008"
          }}
        >
          {data.title}
        </div>

        <div
          style={{
            color: "#d8e0ed",
            fontSize: 30,
            marginTop: 35,
            lineHeight: 1.4
          }}
        >
          {data.subtitle}
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: 55,
          width: "75%",
          height: 5,
          background: "#ffffff25",
          borderRadius: 20
        }}
      >
        <div
          style={{
            width: `${Math.min(100, frame / 90 * 100)}%`,
            height: "100%",
            background: data.accent,
            borderRadius: 20
          }}
        />
      </div>
    </AbsoluteFill>
  );
};

const Main = () => (
  <AbsoluteFill style={{ backgroundColor: "#10172b" }}>
    {scenes.map((scene, index) => (
      <Sequence
        key={scene.number}
        from={index * 90}
        durationInFrames={90}
      >
        <Scene data={scene} />
      </Sequence>
    ))}
  </AbsoluteFill>
);

const RemotionRoot = () => (
  <>
    <Composition
      id="Main"
      component={Main}
      durationInFrames={270}
      fps={30}
      width={1080}
      height={1920}
    />
  </>
);

registerRoot(RemotionRoot);
