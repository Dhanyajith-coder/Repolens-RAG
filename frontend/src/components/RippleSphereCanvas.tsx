import React, { useEffect, useRef } from 'react';

interface RippleSphereCanvasProps {
  className?: string;
  mode?: 'full' | 'waves-only' | 'sphere-only';
  subtle?: boolean;
}

const VERTEX_SHADER_SOURCE = `
  attribute vec2 aPosition;
  varying vec2 vUv;
  void main() {
    vUv = aPosition * 0.5 + 0.5;
    gl_Position = vec4(aPosition, 0.0, 1.0);
  }
`;

const FRAGMENT_SHADER_SOURCE = `
  precision highp float;

  uniform vec2 uResolution;
  uniform float uTime;
  uniform vec2 uPointer;
  uniform float uShowLiquid;
  uniform float uShowSphere;
  uniform float uSubtle;

  varying vec2 vUv;

  // Continuous multi-band liquid heightfield radiating densely across the viewport
  float waveHeight(vec2 p, float t) {
    float r = length(p);
    float angle = atan(p.y, p.x);

    // Dense velvety primary swells radiating outward
    float w1 = sin(r * 5.2 - t * 1.45);
    // Tight secondary harmonic + subtle angular organic undulation
    float w2 = 0.34 * sin(r * 9.4 - t * 2.1 + 0.55 * sin(angle * 3.0 + t * 0.45));
    // Continuous cross-ripples across the outer liquid plane so edges stay textured
    float w3 = 0.32 * sin(p.x * 2.15 + p.y * 1.35 - t * 0.85) * cos(p.y * 1.95 - p.x * 0.9 + t * 0.65);

    float centerMask = smoothstep(0.08, 0.95, r);
    float radialDecay = exp(-r * 0.024);
    float outerSwell = 0.55 * (1.0 - exp(-r * 0.35));

    return (w1 * centerMask * radialDecay + w2 * centerMask * radialDecay + w3 * outerSwell) * 0.175;
  }

  vec3 waveNormal(vec2 p, float t) {
    float eps = 0.024;
    float hL = waveHeight(p - vec2(eps, 0.0), t);
    float hR = waveHeight(p + vec2(eps, 0.0), t);
    float hD = waveHeight(p - vec2(0.0, eps), t);
    float hU = waveHeight(p + vec2(0.0, eps), t);
    return normalize(vec3(hL - hR, 2.0 * eps, hD - hU));
  }

  // Shaded liquid surface color at world XZ point
  vec3 shadeLiquid(vec2 p, vec3 rd, float t, float sphereBob) {
    vec3 n = waveNormal(p, t);
    vec3 v = normalize(-rd);

    vec3 lightDir1 = normalize(vec3(-0.36, 0.84, 0.42));
    vec3 lightDir2 = normalize(vec3(0.48, 0.58, -0.54));

    float diff1 = max(dot(n, lightDir1), 0.0);
    float diff2 = max(dot(n, lightDir2), 0.0);

    // Distinct cool slate-silver troughs and luminous white crests
    vec3 troughColor = mix(vec3(0.515, 0.605, 0.730), vec3(0.595, 0.685, 0.805), uSubtle);
    vec3 midSilver   = mix(vec3(0.790, 0.850, 0.920), vec3(0.835, 0.885, 0.945), uSubtle);
    vec3 crestColor  = vec3(0.985, 0.992, 1.000);

    float slopeShade = clamp(diff1 * 0.80 + diff2 * 0.28, 0.0, 1.0);
    vec3 col = mix(troughColor, midSilver, smoothstep(0.22, 0.68, slopeShade));
    col = mix(col, crestColor, smoothstep(0.66, 0.96, slopeShade) * mix(0.94, 0.84, uSubtle));

    // Crisp liquid specular ridges along wave crests
    vec3 h1 = normalize(lightDir1 + v);
    float spec1 = pow(max(dot(n, h1), 0.0), 30.0);
    vec3 h2 = normalize(lightDir2 + v);
    float spec2 = pow(max(dot(n, h2), 0.0), 18.0);
    col += vec3(1.0, 1.0, 1.0) * (spec1 * mix(0.54, 0.38, uSubtle) + spec2 * mix(0.22, 0.14, uSubtle));

    // Fresnel sky grazing sheen
    float fresnel = pow(1.0 - max(dot(n, v), 0.0), 3.2);
    col = mix(col, vec3(0.925, 0.955, 0.992), fresnel * mix(0.62, 0.48, uSubtle));

    // Soft ambient occlusion shadow under the floating chrome sphere
    if (uShowSphere > 0.5) {
      float r2 = dot(p, p);
      float shadowSpread = 0.24 + sphereBob * 0.85;
      float underShadow = exp(-r2 / shadowSpread);
      col = mix(col, vec3(0.28, 0.37, 0.50), underShadow * 0.36);
    }

    // Gentle far-distance mist keeping foreground and mid-plane waves crisp
    float dist = length(p);
    float fog = smoothstep(9.0, 28.0, dist);
    vec3 horizonColor = vec3(0.845, 0.888, 0.940);
    col = mix(col, horizonColor, fog * 0.45);

    return col;
  }

  // Studio HDRI environment map reflected inside the glossy chrome sphere
  vec3 sampleChromeEnv(vec3 R, float t, float sphereBob) {
    // Lower hemisphere reflects the animated liquid waves below
    if (R.y < 0.03) {
      float tHit = clamp(0.46 / max(-R.y, 0.08), 0.15, 10.0);
      vec2 wavePos = R.xz * tHit;
      vec3 nW = waveNormal(wavePos, t);
      float rippleLuma = clamp(0.55 + nW.x * 0.55 + nW.z * 0.45, 0.25, 1.0);
      vec3 lowerWater = mix(vec3(0.54, 0.64, 0.77), vec3(0.96, 0.98, 1.0), rippleLuma);
      return mix(lowerWater, vec3(0.92, 0.96, 1.0), smoothstep(-0.08, 0.03, R.y));
    }

    // Horizon bright band -> deep obsidian-navy studio cap -> luminous upper rim
    float horizonGlow = exp(-pow((R.y - 0.07) / 0.14, 2.0));
    float darkCap = smoothstep(0.14, 0.34, R.y) * (1.0 - smoothstep(0.62, 0.86, R.y));
    // Weight dark cap slightly toward the camera-facing hemisphere for the curved mirror band
    float frontBias = smoothstep(-0.25, 0.55, R.z);
    float capMask = darkCap * mix(0.45, 1.0, frontBias);

    vec3 skyBase = mix(vec3(0.88, 0.92, 0.97), vec3(0.98, 0.99, 1.0), horizonGlow);
    vec3 darkMirror = mix(vec3(0.025, 0.042, 0.082), vec3(0.115, 0.175, 0.275), smoothstep(0.22, 0.65, R.y));

    vec3 env = mix(skyBase, darkMirror, capMask * 0.96);

    // Crisp bright studio rim arc at upper grazing angles
    float topRim = smoothstep(0.62, 0.92, R.y);
    env = mix(env, vec3(0.93, 0.96, 0.995), topRim * 0.85);

    // Subtle soft studio light strip
    float studioBar = exp(-pow((R.y - 0.52) / 0.09, 2.0)) * smoothstep(0.2, 0.8, -R.x * 0.6 + R.z * 0.5);
    env += vec3(0.75, 0.84, 0.95) * studioBar * (0.28 + sphereBob * 0.4);

    return env;
  }

  void main() {
    vec2 fragCoord = gl_FragCoord.xy;
    vec2 uv = (fragCoord - 0.5 * uResolution) / uResolution.y;

    float t = uTime;
    vec2 ptr = (uPointer - 0.5) * 2.0;

    // Camera pitched across the basin so the ripple origin & sphere center cleanly below the top nav
    vec3 ro = vec3(ptr.x * 0.34, 2.75 + ptr.y * 0.16, 4.05);
    vec3 target = vec3(0.0, 0.38, 0.0);

    vec3 forward = normalize(target - ro);
    vec3 right = normalize(cross(forward, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, forward);

    float fov = 1.62;
    vec3 rd = normalize(forward * fov + right * uv.x + up * uv.y);

    // Subtle upper-horizon wave wash if ray skims near top edge
    vec3 horizonTop = vec3(0.845, 0.890, 0.945);
    vec3 horizonMid = vec3(0.790, 0.845, 0.915);
    float topBand = 0.5 + 0.5 * sin(uv.y * 28.0 - t * 1.15 + sin(uv.x * 8.0) * 0.6);
    vec3 bgCol = mix(horizonMid, horizonTop, clamp(vUv.y, 0.0, 1.0)) + vec3(0.055) * topBand;

    // Synchronized subtle vertical bobbing of the central liquid-chrome sphere
    float bob = 0.032 * sin(t * 1.15);
    float sphereRadius = mix(0.28, 0.355, smoothstep(440.0, 960.0, uResolution.x));
    vec3 sphereCenter = vec3(0.0, 0.41 + bob, 0.0);

    vec3 col = uShowLiquid > 0.5 ? bgCol : vec3(0.0);
    float outAlpha = uShowLiquid > 0.5 ? 1.0 : 0.0;

    // Intersect wavy liquid plane (y = 0) with 2-step height parallax refinement
    if (rd.y < -0.015) {
      float tPlane = -ro.y / rd.y;
      if (tPlane > 0.0 && tPlane < 48.0) {
        vec3 hit = ro + rd * tPlane;
        float h1 = waveHeight(hit.xz, t);
        float tRefined = -(ro.y - h1) / rd.y;
        hit = ro + rd * tRefined;
        float h2 = waveHeight(hit.xz, t);
        hit = ro + rd * (-(ro.y - h2) / rd.y);
        if (uShowLiquid > 0.5) {
          col = shadeLiquid(hit.xz, rd, t, bob);
        } else if (uShowSphere > 0.5) {
          float r2 = dot(hit.xz, hit.xz);
          float shadowSpread = 0.24 + bob * 0.85;
          float underShadow = exp(-r2 / shadowSpread) * 0.30;
          col = vec3(0.18, 0.26, 0.38);
          outAlpha = underShadow;
        }
      }
    }

    // Analytic ray-sphere intersection for the central glossy chrome sphere
    if (uShowSphere > 0.5) {
      vec3 oc = ro - sphereCenter;
      float b = dot(oc, rd);
      float c = dot(oc, oc) - sphereRadius * sphereRadius;
      float disc = b * b - c;

      if (disc > -0.025) {
        float sqrtDisc = sqrt(max(disc, 0.0));
        float tHit = -b - sqrtDisc;
        if (tHit > 0.0) {
          vec3 hitPos = ro + rd * tHit;
          vec3 nSphere = normalize(hitPos - sphereCenter);
          vec3 refl = reflect(rd, nSphere);

          vec3 chromeCol = sampleChromeEnv(refl, t, bob);

          // Dual glossy specular highlights
          vec3 keyLight = normalize(vec3(-0.36, 0.84, 0.42));
          vec3 rimLight = normalize(vec3(0.42, 0.55, 0.68));
          float keySpec = pow(max(dot(refl, keyLight), 0.0), 54.0);
          float softSpec = pow(max(dot(refl, rimLight), 0.0), 14.0);
          chromeCol += vec3(1.0) * keySpec * 0.92;
          chromeCol += vec3(0.88, 0.94, 1.0) * softSpec * 0.24;

          // Crisp liquid-silver Fresnel rim
          float rim = pow(1.0 - max(dot(-rd, nSphere), 0.0), 3.6);
          chromeCol = mix(chromeCol, vec3(0.95, 0.975, 1.0), rim * 0.62);

          // Smooth anti-aliased edge silhouette
          float edgeAlpha = smoothstep(0.0, 0.032, disc);
          col = mix(col, chromeCol, edgeAlpha);
          outAlpha = max(outAlpha, edgeAlpha);
        }
      }
    }

    gl_FragColor = vec4(col, outAlpha);
  }
`;

function compileShader(
  gl: WebGLRenderingContext,
  type: number,
  source: string
): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

/**
 * 60fps continuous specular-shaded liquid heightfield & raytraced glossy chrome sphere.
 * Uses WebGL fragment shaders with an automatic Canvas2D fallback and pauses off-screen.
 */
export const RippleSphereCanvas: React.FC<RippleSphereCanvasProps> = ({
  className = '',
  mode = 'full',
  subtle = false,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const pointerRef = useRef<{ x: number; y: number }>({ x: 0.5, y: 0.5 });
  const targetPointerRef = useRef<{ x: number; y: number }>({ x: 0.5, y: 0.5 });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const showLiquid = mode !== 'sphere-only';
    const showSphere = mode !== 'waves-only';

    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    let isVisible = true;
    let animationFrameId = 0;

    const handlePointerMove = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      targetPointerRef.current = {
        x: Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)),
        y: Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height)),
      };
    };

    window.addEventListener('mousemove', handlePointerMove, { passive: true });

    const gl = canvas.getContext('webgl', {
      antialias: true,
      alpha: !showLiquid,
      premultipliedAlpha: false,
      powerPreference: 'high-performance',
    });

    if (gl) {
      const vert = compileShader(gl, gl.VERTEX_SHADER, VERTEX_SHADER_SOURCE);
      const frag = compileShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER_SOURCE);
      const program = vert && frag ? gl.createProgram() : null;

      if (program && vert && frag) {
        gl.attachShader(program, vert);
        gl.attachShader(program, frag);
        gl.linkProgram(program);

        if (gl.getProgramParameter(program, gl.LINK_STATUS)) {
          gl.useProgram(program);

          const buffer = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
          gl.bufferData(
            gl.ARRAY_BUFFER,
            new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
            gl.STATIC_DRAW
          );

          const posLoc = gl.getAttribLocation(program, 'aPosition');
          gl.enableVertexAttribArray(posLoc);
          gl.vertexAttribPointer(posLoc, 2, gl.FLOAT, false, 0, 0);

          const resLoc = gl.getUniformLocation(program, 'uResolution');
          const timeLoc = gl.getUniformLocation(program, 'uTime');
          const ptrLoc = gl.getUniformLocation(program, 'uPointer');
          const showLiquidLoc = gl.getUniformLocation(program, 'uShowLiquid');
          const showSphereLoc = gl.getUniformLocation(program, 'uShowSphere');
          const subtleLoc = gl.getUniformLocation(program, 'uSubtle');

          const resizeGl = () => {
            const rect = canvas.getBoundingClientRect();
            const dpr = Math.min(window.devicePixelRatio || 1, 2);
            const w = Math.max(320, Math.floor(rect.width * dpr));
            const h = Math.max(320, Math.floor(rect.height * dpr));
            if (canvas.width !== w || canvas.height !== h) {
              canvas.width = w;
              canvas.height = h;
            }
            gl.viewport(0, 0, canvas.width, canvas.height);
          };

          resizeGl();
          window.addEventListener('resize', resizeGl);

          const startTime = performance.now();

          const renderGl = (now: number) => {
            if (!isVisible && !prefersReducedMotion) {
              animationFrameId = 0;
              return;
            }

            // Smoothly damp pointer parallax
            pointerRef.current.x +=
              (targetPointerRef.current.x - pointerRef.current.x) * 0.05;
            pointerRef.current.y +=
              (targetPointerRef.current.y - pointerRef.current.y) * 0.05;

            if (!showLiquid) {
              gl.clearColor(0, 0, 0, 0);
              gl.clear(gl.COLOR_BUFFER_BIT);
            }

            const elapsed = prefersReducedMotion ? 0 : (now - startTime) * 0.001;
            gl.uniform2f(resLoc, canvas.width, canvas.height);
            gl.uniform1f(timeLoc, elapsed);
            gl.uniform2f(ptrLoc, pointerRef.current.x, pointerRef.current.y);
            gl.uniform1f(showLiquidLoc, showLiquid ? 1.0 : 0.0);
            gl.uniform1f(showSphereLoc, showSphere ? 1.0 : 0.0);
            gl.uniform1f(subtleLoc, subtle ? 1.0 : 0.0);
            gl.drawArrays(gl.TRIANGLES, 0, 6);

            if (!prefersReducedMotion) {
              animationFrameId = window.requestAnimationFrame(renderGl);
            }
          };

          const observer =
            typeof IntersectionObserver !== 'undefined'
              ? new IntersectionObserver(
                  ([entry]) => {
                    isVisible = entry.isIntersecting;
                    if (isVisible && !prefersReducedMotion && animationFrameId === 0) {
                      animationFrameId = window.requestAnimationFrame(renderGl);
                    }
                  },
                  { threshold: 0.02 }
                )
              : null;

          observer?.observe(canvas);
          renderGl(startTime);

          return () => {
            observer?.disconnect();
            window.removeEventListener('resize', resizeGl);
            window.removeEventListener('mousemove', handlePointerMove);
            if (animationFrameId) window.cancelAnimationFrame(animationFrameId);
            gl.deleteBuffer(buffer);
            gl.deleteProgram(program);
            gl.deleteShader(vert);
            gl.deleteShader(frag);
          };
        }

        if (vert) gl.deleteShader(vert);
        if (frag) gl.deleteShader(frag);
        gl.deleteProgram(program);
      }
    }

    // Graceful Canvas2D continuous heightfield fallback if WebGL is unavailable
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      return () => {
        window.removeEventListener('mousemove', handlePointerMove);
      };
    }

    let width = 0;
    let height = 0;
    let sampleImg: ImageData | null = null;
    const offscreen = document.createElement('canvas');
    const offCtx = offscreen.getContext('2d');

    const resize2d = () => {
      const rect = canvas.getBoundingClientRect();
      width = Math.max(320, Math.floor(rect.width));
      height = Math.max(320, Math.floor(rect.height));
      canvas.width = width;
      canvas.height = height;
      const sampleW = Math.max(180, Math.floor(width / 3));
      const sampleH = Math.max(120, Math.floor(height / 3));
      offscreen.width = sampleW;
      offscreen.height = sampleH;
      sampleImg = offCtx ? offCtx.createImageData(sampleW, sampleH) : null;
    };

    resize2d();
    window.addEventListener('resize', resize2d);

    const draw2d = (now: number) => {
      if (!isVisible && !prefersReducedMotion) {
        animationFrameId = 0;
        return;
      }

      const t = prefersReducedMotion ? 0 : now * 0.001;
      const bob = Math.sin(t * 1.15) * 6;

      if (!showLiquid) {
        ctx.clearRect(0, 0, width, height);
      } else if (offCtx && sampleImg) {
        const sw = offscreen.width;
        const sh = offscreen.height;
        const data = sampleImg.data;
        const cx = sw * 0.5;
        const cy = sh * 0.58;

        for (let y = 0; y < sh; y++) {
          const dy = (y - cy) / (sh * 0.30);
          for (let x = 0; x < sw; x++) {
            const dx = (x - cx) / (sw * 0.22);
            const r = Math.hypot(dx, dy);
            const radial = Math.cos(r * 10.5 - t * 1.45) * Math.exp(-r * 0.16) * (dy / (r + 0.18));
            const crossWave = 0.35 * Math.sin(dx * 5.2 + dy * 3.4 - t * 0.85);
            const slope = radial + crossWave;
            const shade = Math.max(0, Math.min(1, 0.54 + slope * (subtle ? 0.34 : 0.44)));
            const idx = (y * sw + x) * 4;
            data[idx] = Math.round((subtle ? 162 : 142) + shade * (subtle ? 88 : 108));
            data[idx + 1] = Math.round((subtle ? 178 : 162) + shade * (subtle ? 74 : 90));
            data[idx + 2] = Math.round((subtle ? 204 : 192) + shade * (subtle ? 50 : 62));
            data[idx + 3] = 255;
          }
        }
        offCtx.putImageData(sampleImg, 0, 0);
        ctx.imageSmoothingEnabled = true;
        ctx.drawImage(offscreen, 0, 0, width, height);
      }

      if (showSphere) {
        // Soft central shadow + chrome sphere fallback
        const scx = width * 0.5;
        const scy = height * 0.49 + bob;
        const sr = Math.min(width, height) * 0.125;

        const shadow = ctx.createRadialGradient(
          scx,
          scy + sr * 1.18,
          4,
          scx,
          scy + sr * 1.18,
          sr * 1.25
        );
        shadow.addColorStop(0, 'rgba(30, 41, 59, 0.28)');
        shadow.addColorStop(1, 'rgba(30, 41, 59, 0)');
        ctx.fillStyle = shadow;
        ctx.beginPath();
        ctx.ellipse(scx, scy + sr * 1.18, sr * 1.25, sr * 0.55, 0, 0, Math.PI * 2);
        ctx.fill();

        const sphereGrad = ctx.createRadialGradient(
          scx - sr * 0.28,
          scy - sr * 0.32,
          sr * 0.08,
          scx,
          scy,
          sr
        );
        sphereGrad.addColorStop(0, '#FFFFFF');
        sphereGrad.addColorStop(0.28, '#DCE6F2');
        sphereGrad.addColorStop(0.58, '#0B1324');
        sphereGrad.addColorStop(0.84, '#6E839E');
        sphereGrad.addColorStop(1, '#E6EEF7');

        ctx.fillStyle = sphereGrad;
        ctx.beginPath();
        ctx.arc(scx, scy, sr, 0, Math.PI * 2);
        ctx.fill();
      }

      if (!prefersReducedMotion) {
        animationFrameId = window.requestAnimationFrame(draw2d);
      }
    };

    animationFrameId = window.requestAnimationFrame(draw2d);

    return () => {
      window.removeEventListener('resize', resize2d);
      window.removeEventListener('mousemove', handlePointerMove);
      if (animationFrameId) window.cancelAnimationFrame(animationFrameId);
    };
  }, [mode, subtle]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className={`pointer-events-none block w-full h-full ${className}`}
    />
  );
};
