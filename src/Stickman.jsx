// Original stickman animation library: every drawing here is made in code.
// A scene is described only by data: {action, place, mood}. The script writer
// (agent.py) picks these names, so keep ACTIONS and PLACES in sync with it.
import React from "react";

const S = 1.38; // character size
const GROUND = 1430;
const INK = "#fff4e0";
const SHADE = "#e4d3b6";
const DARK = "#2a2540";
const SCARF = "#ff6b4a";

const clamp = (v) => Math.max(0, Math.min(1, v));
const ease = (v) => {
  const t = clamp(v);
  return t * t * (3 - 2 * t);
};
const prog = (t, a, b) => ease((t - a) / (b - a));
const mix = (a, b, t) => a + (b - a) * t;
const mixPose = (p, q, t) => {
  const out = {};
  for (const k in p) out[k] = [mix(p[k][0], q[k][0], t), mix(p[k][1], q[k][1], t)];
  return out;
};

// ---------------- poses: joint positions relative to the feet, facing right

const STAND = { head: [0, -395], neck: [0, -315], hip: [0, -170], lh: [-75, -175], rh: [75, -175], le: [-55, -250], re: [55, -250], lk: [-28, -85], rk: [28, -85], lf: [-42, 0], rf: [42, 0] };
const SIT = { head: [35, -250], neck: [15, -185], hip: [-30, -55], lh: [85, -125], rh: [120, -135], le: [25, -110], re: [60, -105], lk: [75, -140], rk: [105, -125], lf: [120, 0], rf: [160, 0] };
const SAD = { ...SIT, head: [62, -195], neck: [20, -168], lh: [100, -40], rh: [130, -50], le: [50, -90], re: [85, -95] };
const CHAIR = { head: [10, -345], neck: [-8, -268], hip: [-35, -140], lh: [80, -190], rh: [105, -198], le: [20, -180], re: [45, -180], lk: [50, -138], rk: [70, -142], lf: [55, 0], rf: [85, 0] };
const THINK = { ...STAND, head: [8, -390], rh: [38, -330], re: [80, -250] };
const IDEA = { ...STAND, head: [0, -400], rh: [95, -455], re: [88, -345] };
const CHEER = { ...STAND, lh: [-105, -430], rh: [105, -430], le: [-90, -330], re: [90, -330] };
const PUSH = { head: [110, -335], neck: [70, -270], hip: [-20, -150], lh: [165, -255], rh: [180, -225], le: [110, -245], re: [120, -215], lk: [-45, -70], rk: [50, -85], lf: [-110, 0], rf: [35, 0] };
const DOWN = { head: [175, -70], neck: [100, -62], hip: [-20, -50], lh: [165, -12], rh: [215, -18], le: [120, -20], re: [160, -30], lk: [-75, -30], rk: [-70, -55], lf: [-150, 0], rf: [-135, -25] };
const PLANT = { head: [125, -245], neck: [75, -205], hip: [-35, -110], lh: [185, -45], rh: [220, -55], le: [105, -120], re: [150, -130], lk: [40, -75], rk: [55, -55], lf: [-40, 0], rf: [35, 0] };
const POUR = { ...STAND, head: [20, -385], rh: [150, -255], re: [80, -245] };
const REST = { head: [-70, -245], neck: [-55, -170], hip: [-40, -45], lh: [35, -60], rh: [55, -70], le: [-20, -95], re: [0, -105], lk: [60, -110], rk: [90, -75], lf: [140, 0], rf: [185, 0] };
const LIE = { head: [-175, -175], neck: [-100, -160], hip: [40, -140], lh: [-20, -140], rh: [0, -150], le: [-70, -135], re: [-55, -145], lk: [110, -145], rk: [115, -155], lf: [185, -130], rf: [195, -140] };

function walkPose(f, { stride = 58, lift = 34, lean = 0, rate = 5.2 } = {}) {
  const s = Math.sin(f / rate), c = Math.cos(f / rate);
  const hip = [0, -168 - Math.abs(c) * 9];
  const neck = [lean, -313 - Math.abs(c) * 9];
  const lf = [s * stride, -Math.max(0, c) * lift];
  const rf = [-s * stride, -Math.max(0, -c) * lift];
  const knee = (foot) => [(hip[0] + foot[0]) / 2 + 20, (hip[1] + foot[1]) / 2];
  const lh = [lean - s * stride, -190 - lean], rh = [lean + s * stride, -190 - lean];
  const elbow = (hand) => [(neck[0] + hand[0]) / 2 - 18, (neck[1] + hand[1]) / 2 + 6];
  return { head: [lean * 1.6, -393 - Math.abs(c) * 9], neck, hip, lh, rh, le: elbow(lh), re: elbow(rh), lk: knee(lf), rk: knee(rf), lf, rf };
}

// ---------------- character

const MOUTH = { sad: -14, neutral: 5, happy: 24, determined: 9 };

const Limb = ({ a, b, c, color, w }) => (
  <path d={`M${a[0]} ${a[1]} Q${b[0]} ${b[1]} ${c[0]} ${c[1]}`} stroke={color} strokeWidth={w} fill="none" strokeLinecap="round" />
);

function Person({ x, y = GROUND, pose, f, mood = "neutral", look = [9, 0], scale = S, flip = false, ink = INK, shade = SHADE, scarf = SCARF, shadow = true, closed = false }) {
  const b = Math.sin(f / 11) * 2.5;
  const head = [pose.head[0], pose.head[1] + b];
  const neck = [pose.neck[0], pose.neck[1] + b * 0.6];
  const blink = closed || f % 82 < 4 ? 0.14 : 1;
  const wave = Math.sin(f / 9) * 14;
  const [ex, ey] = look;
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -scale : scale} ${scale})`}>
      {shadow && <ellipse cx={20} cy={6} rx={130} ry={15} fill="#000" opacity={0.2} />}
      <Limb a={pose.hip} b={pose.lk} c={pose.lf} color={shade} w={34} />
      <Limb a={neck} b={pose.le} c={pose.lh} color={shade} w={28} />
      <path d={`M${neck[0]} ${neck[1]} L${pose.hip[0]} ${pose.hip[1]}`} stroke={ink} strokeWidth={64} strokeLinecap="round" />
      <Limb a={pose.hip} b={pose.rk} c={pose.rf} color={ink} w={34} />
      <Limb a={neck} b={pose.re} c={pose.rh} color={ink} w={28} />
      <circle cx={head[0]} cy={head[1]} r={72} fill={ink} />
      {[-22, 24].map((dx) => (
        <ellipse key={dx} cx={head[0] + dx + ex} cy={head[1] - 6 + ey} rx={9} ry={13 * blink} fill={DARK} />
      ))}
      {mood === "determined" && (
        <path d={`M${head[0] - 36 + ex} ${head[1] - 34 + ey}l30 11M${head[0] + 40 + ex} ${head[1] - 34 + ey}l-30 11`} stroke={DARK} strokeWidth={7} strokeLinecap="round" />
      )}
      {mood === "sad" && (
        <path d={`M${head[0] - 36 + ex} ${head[1] - 22 + ey}l28 -12M${head[0] + 40 + ex} ${head[1] - 22 + ey}l-28 -12`} stroke={DARK} strokeWidth={6} strokeLinecap="round" />
      )}
      <path d={`M${head[0] - 20 + ex} ${head[1] + 30 + ey} q22 ${MOUTH[mood] ?? 5} 44 0`} stroke={DARK} strokeWidth={7} fill="none" strokeLinecap="round" />
      <path d={`M${neck[0] - 38} ${neck[1] - 4} q40 24 78 0`} stroke={scarf} strokeWidth={26} fill="none" strokeLinecap="round" />
      <path d={`M${neck[0] - 30} ${neck[1] + 2} q-45 ${28 + wave} -95 ${18 - wave}`} stroke={scarf} strokeWidth={20} fill="none" strokeLinecap="round" />
    </g>
  );
}

// hand position on screen, for props held by the character
const at = (x, y, pose, joint) => [x + pose[joint][0] * S, y + pose[joint][1] * S];

// ---------------- places

const Gradient = ({ id, top, bottom }) => (
  <g>
    <defs>
      <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor={top} />
        <stop offset="1" stopColor={bottom} />
      </linearGradient>
    </defs>
    <rect x={-200} y={-200} width={1480} height={2320} fill={`url(#${id})`} />
  </g>
);

const Cloud = ({ x, y, s = 1, color = "#fff", o = 0.85 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} fill={color} opacity={o}>
    <circle r={55} />
    <circle cx={60} cy={10} r={42} />
    <circle cx={-60} cy={14} r={38} />
    <rect x={-70} y={14} width={140} height={40} rx={20} />
  </g>
);

function Background({ place, mood, f, uid }) {
  const sad = mood === "sad";
  const id = `bg-${uid}`;
  const drift = (i) => ((i * 430 + f * (1.2 + i * 0.4)) % 1500) - 200;

  if (place === "room" || place === "study") {
    const warm = place === "study";
    return (
      <g>
        <Gradient id={id} top={warm ? "#3a2a3f" : "#15122b"} bottom={warm ? "#7a5560" : "#2b2450"} />
        <rect x={640} y={330} width={320} height={420} rx={24} fill={sad ? "#0c0a1c" : warm ? "#f7c98b" : "#131031"} />
        {!warm && <circle cx={880} cy={420} r={46} fill="#dfe6ff" />}
        <path d="M800 330V750M640 540H960" stroke="#453b73" strokeWidth={16} />
        <rect x={640} y={330} width={320} height={420} rx={24} fill="none" stroke="#453b73" strokeWidth={24} />
        {warm && (
          <g>
            <rect x={90} y={560} width={420} height={22} rx={8} fill="#4a2f2a" />
            {[0, 1, 2, 3, 4, 5, 6].map((i) => (
              <rect key={i} x={120 + i * 52} y={560 - 110 - (i % 3) * 22} width={40} height={110 + (i % 3) * 22} rx={5} fill={["#ff6b4a", "#5ab8ff", "#ffd75e", "#6fd47a"][i % 4]} />
            ))}
          </g>
        )}
        <rect x={-200} y={GROUND} width={1480} height={700} fill={warm ? "#4a2f3a" : "#1c1738"} />
      </g>
    );
  }

  if (place === "city") {
    return (
      <g>
        <Gradient id={id} top={sad ? "#1d2238" : "#3b2a66"} bottom={sad ? "#4a5570" : "#f08a6a"} />
        <circle cx={820} cy={520} r={80} fill="#ffe08a" opacity={sad ? 0.3 : 0.9} />
        {[0, 1, 2, 3, 4, 5, 6].map((i) => {
          const h = 330 + ((i * 197) % 420);
          return (
            <g key={i}>
              <rect x={i * 165 - 40} y={GROUND - h} width={145} height={h} fill="#241d45" />
              {[0, 1, 2, 3].map((r) => (
                <path key={r} d={`M${i * 165 - 8} ${GROUND - h + 45 + r * 80}h30m28 0h30`} stroke="#ffd75e" strokeWidth={26} opacity={(i + r) % 3 ? 0.8 : 0.2} />
              ))}
            </g>
          );
        })}
        <rect x={-200} y={GROUND} width={1480} height={700} fill="#17132f" />
      </g>
    );
  }

  if (place === "mountain") {
    return (
      <g>
        <Gradient id={id} top={sad ? "#2c3654" : "#5a3d7a"} bottom={sad ? "#7c879c" : "#f9b36f"} />
        <circle cx={540} cy={800 - Math.min(140, f * 0.9)} r={130} fill="#ffe08a" opacity={sad ? 0.35 : 1} />
        <path d="M-200 1200L180 700L420 1060L700 620L1280 1260V2100H-200Z" fill="#6b5890" />
        <path d="M-200 1360L300 950L620 1300L900 1000L1280 1380V2100H-200Z" fill="#453a6b" />
        <rect x={-200} y={GROUND} width={1480} height={700} fill="#2c2750" />
      </g>
    );
  }

  return (
    <g>
      <Gradient id={id} top={sad ? "#46566e" : "#5aa9e6"} bottom={sad ? "#93a1b3" : "#bfe6ff"} />
      {!sad && <circle cx={230} cy={420} r={90} fill="#ffd75e" />}
      {[0, 1, 2].map((i) => (
        <Cloud key={i} x={drift(i)} y={330 + i * 170} color={sad ? "#5d6b80" : "#fff"} />
      ))}
      <path d="M-200 1260Q270 1100 560 1230T1280 1190V2100H-200Z" fill={sad ? "#4f7a62" : "#6cbf6a"} />
      <path d={`M-200 ${GROUND - 10}Q380 ${GROUND - 70} 1280 ${GROUND}V2100H-200Z`} fill={sad ? "#355944" : "#3f8f55"} />
    </g>
  );
}

// ---------------- small props

const Heart = ({ x, y, r, color, kind }) => (
  <g transform={`translate(${x} ${y}) scale(${r / 34})`}>
    <circle r={34} fill={color} />
    <path d={kind ? "M0 14C-30 -6 -8 -24 0 -8C8 -24 30 -6 0 14Z" : "M-14 -10h28v16h-14l-8 9v-9h-6z"} fill="#fff" />
  </g>
);

const Bubble = ({ x, y, s = 1, children }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <circle cx={-105} cy={130} r={18} fill="#fff" />
    <circle cx={-75} cy={90} r={28} fill="#fff" />
    <ellipse rx={130} ry={95} fill="#fff" />
    {children}
  </g>
);

const Bulb = ({ x, y, on, f }) => (
  <g transform={`translate(${x} ${y})`}>
    {on > 0 && (
      <g stroke="#ffd75e" strokeWidth={14} strokeLinecap="round" opacity={on}>
        {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
          <path key={i} d={`M0 -${100 + Math.sin(f / 4) * 8}V-140`} transform={`rotate(${i * 45})`} />
        ))}
      </g>
    )}
    <circle r={68} fill={on > 0.5 ? "#ffd75e" : "#8b87a8"} />
    <rect x={-30} y={55} width={60} height={42} rx={10} fill="#c9c5dd" />
    <path d="M-22 10L-8 -22L8 10L22 -22" stroke="#fff" strokeWidth={9} fill="none" />
  </g>
);

const Flag = ({ x, y, f }) => (
  <g transform={`translate(${x} ${y})`}>
    <path d="M0 0V-230" stroke={INK} strokeWidth={16} strokeLinecap="round" />
    <path d={`M6 -225Q70 ${-245 + Math.sin(f / 6) * 20} 150 -200Q90 ${-170 - Math.sin(f / 6) * 20} 6 -140Z`} fill={SCARF} />
  </g>
);

const Confetti = ({ f, amount }) => (
  <g opacity={amount}>
    {Array.from({ length: 34 }, (_, i) => {
      const y = ((f * (7 + (i % 5)) + i * 131) % 1400) + 100;
      const x = ((i * 97) % 1040) + 20 + Math.sin(f / 9 + i) * 30;
      return <rect key={i} x={x} y={y} width={22} height={12} fill={["#ff6b4a", "#5ab8ff", "#ffd75e", "#6fd47a"][i % 4]} transform={`rotate(${f * 6 + i * 40} ${x} ${y})`} />;
    })}
  </g>
);

const Rain = ({ f }) => (
  <g stroke="#bcd8ff" strokeWidth={6} strokeLinecap="round" opacity={0.75}>
    {Array.from({ length: 22 }, (_, i) => {
      const y = 720 + ((f * 22 + i * 83) % 420);
      const x = 300 + ((i * 53) % 440);
      return <path key={i} d={`M${x} ${y}l-6 34`} />;
    })}
  </g>
);

// ---------------- actions: (t = 0..1 through the scene, f = frame)

const ACTION_DRAW = {
  phone({ t, f, mood }) {
    const x = 430;
    const hand = at(x, GROUND, SIT, "rh");
    return (
      <g>
        <circle cx={hand[0]} cy={hand[1] - 30} r={270} fill="#7fd4ff" opacity={0.13 + Math.sin(f / 4) * 0.03} />
        <rect x={150} y={GROUND - 250} width={175} height={250} rx={55} fill="#5b4a8a" />
        <g transform={`translate(${hand[0]} ${hand[1] - 40}) rotate(-18)`}>
          <rect x={-46} y={-78} width={92} height={156} rx={18} fill="#11101c" />
          <rect x={-35} y={-64} width={70} height={124} rx={9} fill="#7fd4ff" />
        </g>
        <Person x={x} pose={SIT} f={f} mood={mood} look={[13, 8]} />
        {[0, 1, 2, 3, 4, 5].map((i) => {
          const life = ((f + i * 19) % 60) / 60;
          return <Heart key={i} x={640 + Math.sin(i * 2.3) * 180} y={1060 - life * 430} r={34 * Math.min(1, life * 5) * (1 - life * 0.4)} color={i % 2 ? "#ff5d7a" : "#5ab8ff"} kind={i % 2} />;
        })}
      </g>
    );
  },

  sleep({ f }) {
    return (
      <g>
        <rect x={170} y={GROUND - 270} width={70} height={270} rx={24} fill="#7a4a35" />
        <rect x={190} y={GROUND - 165} width={720} height={70} rx={24} fill="#8f86c9" />
        <rect x={210} y={GROUND - 100} width={680} height={100} fill="#7a4a35" />
        <ellipse cx={310} cy={GROUND - 190} rx={110} ry={46} fill="#fff" />
        <Person x={540} y={GROUND - 40} pose={LIE} f={f} closed shadow={false} />
        <path d={`M440 ${GROUND - 250}Q640 ${GROUND - 300} 870 ${GROUND - 230}V${GROUND - 120}H440Z`} fill="#5ab8ff" />
        {[0, 1, 2].map((i) => {
          const life = ((f + i * 30) % 90) / 90;
          const s = 24 + life * 36;
          return <path key={i} d={`M${330 + life * 170} ${1000 - life * 360}h${s}l-${s} ${s}h${s}`} stroke="#fff" strokeWidth={13} fill="none" strokeLinecap="round" opacity={1 - life} />;
        })}
      </g>
    );
  },

  wake({ t, f }) {
    const up = prog(t, 0.2, 0.55);
    const stretch = prog(t, 0.6, 0.85);
    const pose = mixPose(mixPose(SIT, STAND, up), CHEER, stretch);
    return (
      <g>
        <clipPath id="wake-window"><rect x={652} y={342} width={296} height={396} rx={14} /></clipPath>
        <g clipPath="url(#wake-window)">
          <rect x={652} y={342} width={296} height={396} fill="#f7a76c" opacity={prog(t, 0, 0.5)} />
          <circle cx={800} cy={mix(830, 520, prog(t, 0, 0.7))} r={80} fill="#ffe08a" />
          <path d="M800 330V750M640 540H960" stroke="#453b73" strokeWidth={16} />
        </g>
        <Person x={480} pose={pose} f={f} mood={t > 0.55 ? "happy" : "neutral"} closed={t < 0.18} />
        <g transform={`translate(830 ${GROUND - 110})`}>
          <g transform={`rotate(${t < 0.3 ? Math.sin(f * 1.8) * 11 : 0})`}>
            <circle r={85} fill={SCARF} />
            <circle r={63} fill="#fff" />
            <path d="M0 0V-42M0 0h30" stroke={DARK} strokeWidth={11} strokeLinecap="round" />
            <circle cx={-62} cy={-72} r={28} fill={SCARF} />
            <circle cx={62} cy={-72} r={28} fill={SCARF} />
          </g>
        </g>
      </g>
    );
  },

  walk({ t, f, mood }) {
    return (
      <g>
        <Person x={mix(230, 760, t)} pose={walkPose(f)} f={f} mood={mood} />
      </g>
    );
  },

  run({ f, mood }) {
    return (
      <g>
        {[0, 1, 2, 3, 4, 5].map((i) => {
          const x = 1200 - ((f * 34 + i * 260) % 1500);
          return <path key={i} d={`M${x} ${760 + i * 105}h150`} stroke="#fff" strokeWidth={12} strokeLinecap="round" opacity={0.55} />;
        })}
        <Person x={520} pose={walkPose(f, { stride: 105, lift: 95, lean: 34, rate: 3 })} f={f} mood={mood === "neutral" ? "determined" : mood} />
      </g>
    );
  },

  sad({ f, t }) {
    return (
      <g>
        <Rain f={f} />
        <Cloud x={520} y={660} s={2.1} color="#596174" o={1} />
        <Person x={440} pose={SAD} f={f} mood="sad" look={[12, 14]} closed={t > 0.75} />
      </g>
    );
  },

  think({ t, f }) {
    const solved = prog(t, 0.72, 0.85);
    return (
      <g>
        <Person x={390} pose={THINK} f={f} mood="neutral" look={[10, -9]} />
        <Bubble x={720} y={650} s={1.15 * prog(t, 0, 0.18)}>
          {solved < 0.5 ? (
            <g stroke={DARK} strokeWidth={15} fill="none" strokeLinecap="round">
              <path d={`M-38 -28q8 -38 42 -30q34 12 14 40q-18 16 -18 34`} transform={`rotate(${Math.sin(f / 10) * 9})`} />
              <path d="M0 48v3" strokeWidth={19} />
            </g>
          ) : (
            <g transform="scale(0.62)"><Bulb x={0} y={-10} on={solved} f={f} /></g>
          )}
        </Bubble>
      </g>
    );
  },

  idea({ t, f }) {
    const on = prog(t, 0.2, 0.35);
    return (
      <g>
        <Bulb x={540} y={660} on={on} f={f} />
        <Person x={440} pose={mixPose(THINK, IDEA, on)} f={f} mood={on > 0.5 ? "happy" : "neutral"} look={[9, -7]} />
      </g>
    );
  },

  read({ f, t }) {
    const x = 450;
    const hand = at(x, GROUND, SIT, "rh");
    const flip = (f % 45) / 45;
    return (
      <g>
        <rect x={180} y={GROUND - 250} width={175} height={250} rx={55} fill="#5b4a8a" />
        <Person x={x} pose={SIT} f={f} mood={t > 0.6 ? "happy" : "neutral"} look={[13, 9]} />
        <g transform={`translate(${hand[0] + 10} ${hand[1] - 20}) rotate(-12)`}>
          <path d="M0 0Q-60 -34 -125 -10V-130Q-60 -154 0 -120Z" fill="#fff" />
          <path d="M0 0Q60 -34 125 -10V-130Q60 -154 0 -120Z" fill="#f1ead8" />
          <path d={`M0 0Q${mix(60, -60, flip)} ${-34 - 30 * Math.sin(flip * Math.PI)} ${mix(125, -125, flip)} -10V-130`} stroke={SCARF} strokeWidth={6} fill="none" />
          <path d="M0 4V-122M-133 -6V6Q-66 -22 0 12Q66 -22 133 6V-6" stroke={SCARF} strokeWidth={14} fill="none" />
        </g>
      </g>
    );
  },

  work({ f, t, mood }) {
    const x = 330;
    const tap = Math.sin(f * 1.2) * 9;
    const pose = { ...CHAIR, lh: [CHAIR.lh[0], CHAIR.lh[1] + tap], rh: [CHAIR.rh[0], CHAIR.rh[1] - tap] };
    return (
      <g>
        <path d={`M230 ${GROUND}V${GROUND - 330}M230 ${GROUND - 170}h150M370 ${GROUND - 170}V${GROUND}`} stroke="#5b4a8a" strokeWidth={34} strokeLinecap="round" fill="none" />
        <Person x={x} pose={pose} f={f} mood={mood} look={[13, 6]} />
        <rect x={450} y={GROUND - 240} width={480} height={36} rx={14} fill="#a8694b" />
        <path d={`M500 ${GROUND - 210}V${GROUND}M880 ${GROUND - 210}V${GROUND}`} stroke="#7a4a35" strokeWidth={34} />
        <path d={`M560 ${GROUND - 250}h170l55 -150`} stroke="#c9c5dd" strokeWidth={24} fill="none" strokeLinejoin="round" strokeLinecap="round" />
        <circle cx={700} cy={GROUND - 340} r={190} fill="#7fd4ff" opacity={0.1} />
        {[0, 1, 2, 3].map((i) => (
          <rect key={i} x={800} y={GROUND - 240 - (i + 1) * 58 * prog(t, i * 0.2, i * 0.2 + 0.2)} width={90} height={50 * prog(t, i * 0.2, i * 0.2 + 0.2)} rx={8} fill={["#5ab8ff", "#ffd75e", "#6fd47a", "#ff6b4a"][i]} />
        ))}
      </g>
    );
  },

  exercise({ f, mood }) {
    const k = (Math.sin(f / 5) + 1) / 2;
    const down = { ...STAND, lh: [-85, -230], rh: [85, -230], le: [-95, -190], re: [95, -190] };
    const up = { ...STAND, lh: [-145, -465], rh: [145, -465], le: [-125, -350], re: [125, -350] };
    const pose = mixPose(down, up, ease(k));
    return (
      <g>
        <Person x={540} pose={pose} f={f} mood={mood === "neutral" ? "determined" : mood} look={[0, 0]} />
        {["lh", "rh"].map((hand) => {
          const [hx, hy] = at(540, GROUND, pose, hand);
          return (
            <g key={hand}>
              <path d={`M${hx - 60} ${hy}h120`} stroke="#c9c5dd" strokeWidth={20} />
              <rect x={hx - 78} y={hy - 45} width={36} height={90} rx={10} fill="#333a5c" />
              <rect x={hx + 42} y={hy - 45} width={36} height={90} rx={10} fill="#333a5c" />
            </g>
          );
        })}
      </g>
    );
  },

  climb({ t, f }) {
    const steps = 5;
    const top = prog(t, 0.82, 0.92);
    const p = clamp(t / 0.82) * (steps - 1);
    const i = Math.floor(p), k = ease(p - i);
    const x = 190 + (i + k) * 170;
    const y = GROUND - (i + k) * 120 - Math.sin(k * Math.PI) * 45;
    const pose = top > 0 ? mixPose(STAND, CHEER, top) : walkPose(f, { stride: 45, lift: 60, lean: 16, rate: 3.6 });
    return (
      <g>
        {Array.from({ length: steps }, (_, n) => (
          <rect key={n} x={100 + n * 170} y={GROUND - n * 120} width={n === steps - 1 ? 300 : 172} height={n * 120 + 700} fill={n % 2 ? "#b57a5a" : "#a8694b"} />
        ))}
        <Flag x={1010} y={GROUND - 480} f={f} />
        <Person x={x} y={y} pose={pose} f={f} mood={top > 0.5 ? "happy" : "determined"} scale={1.05} shadow={false} />
        {top > 0.5 && <Confetti f={f} amount={top} />}
      </g>
    );
  },

  push({ t, f }) {
    const p = mix(0.08, 0.72, t);
    const slope = (u) => [-60 + u * 1200, GROUND + 40 - u * 520];
    const [x, y] = slope(p * 0.75);
    const tilt = -(Math.atan2(520, 1200) * 180) / Math.PI;
    const strain = Math.sin(f / 3) * 5;
    const [bx, by] = slope(p * 0.75 + 0.3);
    return (
      <g>
        <path d={`M-200 ${GROUND + 101}L1280 ${GROUND - 540}V2100H-200Z`} fill="#8a5a48" />
        <g transform={`translate(${bx} ${by - 165})`}>
          <g transform={`rotate(${t * 240})`}>
            <circle r={175} fill="#8b87a8" />
            <path d="M-90 -60l60 30l-20 60M60 40l50 -30" stroke="#6d6990" strokeWidth={18} fill="none" />
            <circle cx={55} cy={-80} r={24} fill="#6d6990" />
          </g>
        </g>
        <g transform={`rotate(${tilt * 0.45} ${x} ${y})`}>
          <Person x={x + strain} y={y} pose={PUSH} f={f} mood="determined" scale={1.2} shadow={false} />
        </g>
        {[0, 1, 2].map((i) => (
          <circle key={i} cx={x + 140 + i * 46} cy={y - 500 - ((f * 5 + i * 40) % 90)} r={12} fill="#9fd8ff" />
        ))}
      </g>
    );
  },

  fall({ t, f }) {
    const down = prog(t, 0.28, 0.4);
    const rise = prog(t, 0.6, 0.76);
    const go = prog(t, 0.8, 1);
    let pose = walkPose(f);
    let x = mix(200, 430, clamp(t / 0.28));
    if (down > 0) pose = mixPose(walkPose(f), DOWN, down);
    if (rise > 0) pose = mixPose(DOWN, STAND, rise);
    if (go > 0) {
      pose = walkPose(f);
      x = mix(430, 720, go);
    }
    const mood = rise > 0.5 ? "determined" : down > 0.3 ? "sad" : "neutral";
    return (
      <g>
        <ellipse cx={500} cy={GROUND + 4} rx={62} ry={30} fill="#6d6990" />
        <Person x={x} pose={pose} f={f} mood={mood} />
        {t > 0.38 && t < 0.58 && [0, 1, 2].map((i) => (
          <path key={i} d={`M0 -26L7 -8L26 -6L11 6L16 25L0 14L-16 25L-11 6L-26 -6L-7 -8Z`} fill="#ffd75e" transform={`translate(${730 + Math.cos(f / 5 + i * 2.1) * 90} ${GROUND - 230 + Math.sin(f / 5 + i * 2.1) * 34})`} />
        ))}
      </g>
    );
  },

  plant({ t, f }) {
    const bend = prog(t, 0.05, 0.18);
    const pour = prog(t, 0.34, 0.44);
    const back = prog(t, 0.76, 0.86);
    let pose = mixPose(STAND, PLANT, bend);
    if (t > 0.22) pose = mixPose(PLANT, STAND, prog(t, 0.22, 0.32));
    if (pour > 0) pose = mixPose(STAND, POUR, pour);
    if (back > 0) pose = mixPose(POUR, STAND, back);
    const x = 320;
    const grow = prog(t, 0.45, 0.95);
    const hand = at(x, GROUND, pose, "rh");
    return (
      <g>
        <ellipse cx={650} cy={GROUND - 4} rx={85} ry={22} fill="#7a4a35" />
        <path d={`M650 ${GROUND - 6}V${GROUND - 6 - 330 * grow}`} stroke="#5fbf6a" strokeWidth={14 + grow * 12} strokeLinecap="round" />
        {[0.25, 0.55, 1].map((h, i) =>
          [-1, 1].map((s) => {
            const size = prog(grow, h * 0.6, h * 0.6 + 0.35);
            const cy = GROUND - 6 - 330 * grow * h;
            return <ellipse key={`${i}${s}`} cx={650 + s * 58 * size} cy={cy} rx={62 * size} ry={28 * size} fill="#6fd47a" transform={`rotate(${s * -24} ${650 + s * 58 * size} ${cy})`} />;
          })
        )}
        {grow > 0.85 && <circle cx={650} cy={GROUND - 6 - 330 * grow - 20} r={44 * prog(grow, 0.85, 1)} fill="#ffd75e" />}
        <Person x={x} pose={pose} f={f} mood={grow > 0.5 ? "happy" : "neutral"} />
        {pour > 0.4 && back < 0.3 && (
          <g>
            <path d={`M${hand[0] - 10} ${hand[1] - 55}h100l-12 105h-76z M${hand[0] + 82} ${hand[1]}l78 -30`} fill="#ff9f43" stroke="#ff9f43" strokeWidth={16} strokeLinejoin="round" />
            {[0, 1, 2, 3, 4, 5].map((i) => {
              const k = ((f * 2 + i * 10) % 60) / 60;
              return <circle key={i} cx={mix(hand[0] + 162, 650, k)} cy={mix(hand[1] - 30, GROUND - 30, k * k)} r={10} fill="#bfe8ff" />;
            })}
          </g>
        )}
      </g>
    );
  },

  compare({ t, f }) {
    const own = prog(t, 0.6, 0.75);
    return (
      <g>
        <rect x={690} y={GROUND - 420} width={250} height={420} rx={14} fill="#c9a24a" />
        <Person x={815} y={GROUND - 420} pose={CHEER} f={f} mood="happy" scarf="#5ab8ff" scale={0.95} />
        <Person x={330} pose={mixPose(STAND, { ...STAND, rh: [60, -290], re: [85, -220] }, own)} f={f} mood={own > 0.5 ? "determined" : "sad"} look={own > 0.5 ? [2, 0] : [13, -12]} />
      </g>
    );
  },

  crowd({ f }) {
    return (
      <g>
        {[0, 1, 2, 3].map((i) => {
          const x = 1300 - ((f * 6 + i * 390) % 1560);
          return <Person key={i} x={x} y={GROUND - 140} pose={walkPose(f + i * 7)} f={f} flip scale={0.86} ink="#9a97b5" shade="#85829f" scarf="#6d6990" look={[6, 8]} />;
        })}
        <Person x={500} y={GROUND + 60} pose={walkPose(f)} f={f} mood="determined" scale={1.45} />
      </g>
    );
  },

  talk({ t, f, mood }) {
    const me = Math.floor(f / 45) % 2 === 0;
    const gesture = (on) => (on ? { ...STAND, rh: [125, -275 + Math.sin(f / 5) * 24], re: [75, -230] } : STAND);
    return (
      <g>
        <Person x={290} pose={gesture(me)} f={f} mood={mood} />
        <Person x={790} pose={gesture(!me)} f={f + 31} mood={t > 0.6 ? "happy" : "neutral"} flip scarf="#5ab8ff" />
        <Bubble x={me ? 420 : 660} y={640} s={0.95}>
          {[-50, 0, 50].map((dx, i) => (
            <circle key={i} cx={dx} cy={Math.sin(f / 4 - i) * 10} r={17} fill={DARK} />
          ))}
        </Bubble>
      </g>
    );
  },

  celebrate({ t, f }) {
    const jump = Math.abs(Math.sin(f / 8)) * 150 * prog(t, 0, 0.2);
    return (
      <g>
        <Flag x={860} y={GROUND} f={f} />
        <ellipse cx={530} cy={GROUND + 8} rx={150 - jump * 0.4} ry={18} fill="#000" opacity={0.2} />
        <Person x={500} y={GROUND - jump} pose={mixPose(STAND, CHEER, prog(t, 0, 0.18))} f={f} mood="happy" look={[0, -3]} shadow={false} />
        <Confetti f={f} amount={prog(t, 0.05, 0.25)} />
      </g>
    );
  },

  relax({ t, f }) {
    const sway = Math.sin(f / 20) * 1.5;
    return (
      <g>
        <g transform={`translate(520 ${GROUND - 10}) rotate(${sway})`}>
          <path d="M0 0Q-12 -260 0 -520" stroke="#7a4a35" strokeWidth={62} fill="none" strokeLinecap="round" />
          {[[0, -760, 210], [-180, -620, 160], [185, -640, 165], [-70, -810, 150], [105, -790, 150], [0, -620, 180]].map(([cx, cy, r], i) => (
            <circle key={i} cx={cx} cy={cy} r={r} fill={["#3fa86b", "#4fbf78", "#369a62"][i % 3]} />
          ))}
        </g>
        <Person x={660} pose={REST} f={f} mood="happy" look={[4, -2]} closed={t > 0.7} />
        {[0, 1, 2, 3, 4, 5].map((i) => {
          const life = ((f + i * 27) % 100) / 100;
          const x = 240 + i * 120 + Math.sin(life * 9 + i) * 40, y = 760 + life * 640;
          return <ellipse key={i} cx={x} cy={y} rx={18} ry={10} fill="#a6e08a" transform={`rotate(${life * 500} ${x} ${y})`} />;
        })}
      </g>
    );
  },
};

export const ACTIONS = Object.keys(ACTION_DRAW);
export const PLACES = ["room", "study", "park", "city", "mountain"];

// frame: frame inside this scene; duration: scene length in frames.
export function StickScene({ frame, duration, action, place, mood, index = 0, uid = "s" }) {
  const Draw = ACTION_DRAW[action] || ACTION_DRAW.walk;
  const t = clamp(frame / Math.max(1, duration - 1));
  const where = PLACES.includes(place) ? place : "park";
  const feel = MOUTH[mood] !== undefined ? mood : "neutral";
  // slow camera push, alternating direction so consecutive scenes differ
  const zoom = index % 2 ? mix(1.07, 1, t) : mix(1, 1.07, t);
  return (
    <svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 1080 1920" preserveAspectRatio="xMidYMid slice">
      <g transform={`translate(540 1180) scale(${zoom}) translate(-540 -1180)`}>
        <Background place={where} mood={feel} f={frame} uid={`${uid}-${index}`} />
        {Draw({ t, f: frame, mood: feel })}
      </g>
    </svg>
  );
}
