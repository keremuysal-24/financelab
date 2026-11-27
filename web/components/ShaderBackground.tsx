"use client";

import { ShaderGradient, ShaderGradientCanvas } from "@shadergradient/react";

// three is pinned to 0.186.x: 0.187 removed the cube_uv_reflection shader chunk this package uses.
// Settings exported from shadergradient.co. Editor-only ones (GIF export, helpers, bgColor) are dropped;
// the page behind is already black, and fov / pixelDensity are set on the canvas.
// The gradient is frozen: with animate off, the library draws the single frame at uTime.
// uTime is seconds of the original motion; change FRAME to pick a different still.
const FRAME = 60.5; // matched by eye to the chosen still (band from top-left through the wordmark)

export default function ShaderBackground() {
  return (
    <ShaderGradientCanvas style={{ position: "absolute", inset: 0 }} pixelDensity={1} fov={45} pointerEvents="none">
      <ShaderGradient
        animate="off"
        brightness={1.2}
        cAzimuthAngle={180}
        cDistance={3.61}
        cPolarAngle={90}
        cameraZoom={1}
        color1="#2b0000"
        color2="#3b0000"
        color3="#d0bce1"
        envPreset="city"
        grain="on"
        lightType="3d"
        positionX={-1.4}
        positionY={0}
        positionZ={0}
        range="disabled"
        rangeEnd={40}
        rangeStart={0}
        reflection={0.1}
        rotationX={0}
        rotationY={10}
        rotationZ={50}
        shader="defaults"
        type="plane"
        uAmplitude={1}
        uDensity={1.3}
        uFrequency={5.5}
        uSpeed={0.1}
        uStrength={2.6}
        uTime={FRAME}
        wireframe={false}
      />
    </ShaderGradientCanvas>
  );
}
