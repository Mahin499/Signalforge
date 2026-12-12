import { useEffect, useRef } from "react";
import type { Snapshot } from "./model";

// Front elevation. The three indexed carriers translate together beneath a fixed head.
export default function Diagram({ s }: { s: Snapshot }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const c = cv.getContext("2d");
    if (!c) return;
    function render() {
      if (!cv || !c) return;
      const w = cv.clientWidth,
        h = cv.clientHeight,
        dpr = window.devicePixelRatio || 1;
      if (
        cv.width !== Math.round(w * dpr) ||
        cv.height !== Math.round(h * dpr)
      ) {
        cv.width = Math.round(w * dpr);
        cv.height = Math.round(h * dpr);
      }
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(0, 0, cv.width, cv.height);
      c.scale(dpr, dpr);
      const scale = Math.min(w / 660, h / 293);
      c.translate((w - 660 * scale) / 2, (h - 293 * scale) / 2);
      c.scale(scale, scale);
      const line = (
        pts: number[][],
        color: string,
        width = 1,
        dash: number[] = [],
      ) => {
        c.beginPath();
        c.strokeStyle = color;
        c.lineWidth = width;
        c.setLineDash(dash);
        pts.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
        c.stroke();
        c.setLineDash([]);
      };
      const poly = (pts: number[][], fill: string, stroke: string) => {
        c.beginPath();
        pts.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
        c.closePath();
        c.fillStyle = fill;
        c.fill();
        c.strokeStyle = stroke;
        c.lineWidth = 1.4;
        c.stroke();
      };
      const rect = (
        x: number,
        y: number,
        ww: number,
        hh: number,
        fill: string,
        stroke: string,
        r = 0,
      ) => {
        c.beginPath();
        c.roundRect(x, y, ww, hh, r);
        c.fillStyle = fill;
        c.fill();
        c.strokeStyle = stroke;
        c.lineWidth = 1.4;
        c.stroke();
      };
      const oval = (
        x: number,
        y: number,
        rx: number,
        ry: number,
        fill: string,
        stroke: string,
      ) => {
        c.beginPath();
        c.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
        c.fillStyle = fill;
        c.fill();
        c.strokeStyle = stroke;
        c.lineWidth = 1.4;
        c.stroke();
      };
      const label = (
        txt: string,
        x: number,
        y: number,
        color = "#99b4cd",
        size = 10,
      ) => {
        c.font = size + 'px "IBM Plex Mono", monospace';
        c.fillStyle = color;
        c.fillText(txt, x, y);
      };
      // Braced conveyor chassis with rollers and a toothed transport belt.
      for (const x of [123, 490]) {
        poly(
          [
            [x, 218],
            [x + 12, 218],
            [x + 7, 253],
            [x - 4, 253],
          ],
          "#2a465e",
          "#60819b",
        );
        rect(x - 9, 252, 21, 4, "#38556e", "#69889e", 2);
      }
      line(
        [
          [134, 244],
          [491, 228],
        ],
        "#35566d",
        3,
      );
      poly(
        [
          [75, 204],
          [99, 187],
          [565, 187],
          [547, 204],
        ],
        "#324e62",
        "#8297a8",
      );
      for (let x = 96; x < 544; x += 18)
        line(
          [
            [x, 202],
            [x + 18, 189],
          ],
          "#577387",
        );
      rect(73, 202, 480, 22, "#293e53", "#87a2b6", 11);
      rect(79, 206, 468, 14, "#142b3f", "#526e86", 7);
      for (let x = 88; x < 544; x += 20) {
        oval(x, 213, 4.5, 4.5, "#546f85", "#819aac");
        oval(x, 213, 1.2, 1.2, "#23374b", "#23374b");
      }
      // Fixed inlet, union fittings, valve solenoid and acoustic head.
      const head = 208;
      line(
        [
          [48, 63],
          [head - 12, 63],
          [head, 75],
          [head, 99],
        ],
        "#7e9cae",
        14,
      );
      line(
        [
          [48, 63],
          [head - 12, 63],
          [head, 75],
          [head, 99],
        ],
        "#35596d",
        10,
      );
      line(
        [
          [48, 60],
          [head - 13, 60],
          [head - 3, 71],
        ],
        "#bad5df",
        1.5,
      );
      for (const x of [52, 73, 133, 161])
        rect(x, 54, 6, 18, "#58798b", "#adc8cf", 1);
      rect(133, 55, 32, 16, "#276e80", "#89c2c9", 3);
      rect(141, 41, 15, 14, "#207f8d", "#77d2d6", 2);
      rect(138, 37, 21, 5, "#42a2ad", "#8dd8df", 1);
      rect(head - 9, 93, 18, 9, "#5c7789", "#b1c7d3", 2);
      line(
        [
          [224, 66],
          [251, 66],
          [251, 77],
        ],
        "#7994aa",
        3,
      );
      rect(238, 75, 27, 12, "#42576d", "#9bb3c3", 3);
      oval(245, 87, 4, 2, "#5cc6d4", "#93dae3");
      oval(257, 87, 4, 2, "#5cc6d4", "#93dae3");
      poly(
        [
          [261, 60],
          [275, 45],
          [290, 49],
          [277, 66],
        ],
        "#506e84",
        "#a5bac8",
      );
      line(
        [
          [283, 47],
          [290, 35],
          [311, 35],
        ],
        "#8199ad",
        3,
      );
      oval(266, 60, 4, 3, "#042a38", "#64e1e6");
      line(
        [
          [245, 93],
          [230, 133],
        ],
        "#55a9b4",
        1,
        [3, 5],
      );
      line(
        [
          [256, 93],
          [273, 134],
        ],
        "#55a9b4",
        1,
        [3, 5],
      );
      if (s.valve && s.metrics.flow) {
        c.lineDashOffset = -(performance.now() / 55) % 9;
        for (let n = -2; n <= 2; n++)
          line(
            [
              [head + n * 1.3, 104],
              [head + n * 1.8, 146],
            ],
            "#51d6ee",
            1.2,
            [5, 4],
          );
        c.lineDashOffset = 0;
      }
      const position = s.position ?? 0;
      for (let i = 0; i < 3; i++) {
        let offset = (i - position + 3) % 3;
        if (offset > 2.35) offset -= 3;
        const x = head + offset * 120,
          y = 147;
        if (s.position === null || x < 65 || x > 552) continue;
        const active = i === s.slot,
          present = s.present[i];
        if (present === true) {
          const edge = active ? "#79e1e4" : "#9bb3c6";
          const grad = c.createLinearGradient(x - 35, 0, x + 35, 0);
          grad.addColorStop(0, active ? "#267f8c" : "#405c71");
          grad.addColorStop(0.48, active ? "#3993a2" : "#5c768a");
          grad.addColorStop(1, active ? "#155368" : "#314b60");
          c.fillStyle = grad;
          c.strokeStyle = edge;
          c.lineWidth = 1.7;
          c.beginPath();
          c.moveTo(x - 35, y);
          c.lineTo(x - 27, y + 48);
          c.bezierCurveTo(x - 19, y + 57, x + 19, y + 57, x + 27, y + 48);
          c.lineTo(x + 35, y);
          c.fill();
          c.stroke();
          const level = s.levels[i];
          if (level != null && level > 0) {
            const top = y + 49 - (45 * level) / 100,
              rx = 26 + (7 * level) / 100;
            c.beginPath();
            c.moveTo(x - rx, top);
            c.quadraticCurveTo(x, top + 8, x + rx, top);
            c.lineTo(x + 26, y + 48);
            c.quadraticCurveTo(x, y + 58, x - 26, y + 48);
            c.closePath();
            c.fillStyle = "rgba(36,208,222,.48)";
            c.fill();
            oval(x, top, rx, 4, "rgba(111,232,235,.46)", "#68c6d1");
          }
          oval(x, y, 35, 8, active ? "#103e50" : "#223b50", edge);
          c.beginPath();
          c.ellipse(x, y + 4, 38, 25, 0, Math.PI, Math.PI * 2);
          c.strokeStyle = edge;
          c.lineWidth = 1.6;
          c.stroke();
          line(
            [
              [x - 25, y + 9],
              [x - 20, y + 41],
            ],
            active ? "#71c4ce" : "#91a7b7",
            1.5,
          );
          label("0" + (i + 1), x - 7, y + 33, "#e8f6fb", 11);
        }
        label("B–0" + (i + 1), x - 14, 240, active ? "#79e1e4" : "#93a9ba", 10);
      }
      if (s.mode === "simulation" && !s.simulation_active) {
        label("SIMULATION OFF · STANDBY", 230, 170, "#93a9ba", 12);
      } else if (s.position === null)
        label("POSITION FEEDBACK UNAVAILABLE", 190, 170, "#b0c4d3", 12);
      line(
        [
          [151, 36],
          [151, 23],
          [93, 23],
        ],
        "#65899f",
      );
      label("INLET VALVE", 21, 26);
      line(
        [
          [309, 35],
          [339, 35],
        ],
        "#66869e",
      );
      label("FILLING HEAD", 349, 39);
      line(
        [
          [547, 211],
          [573, 211],
          [584, 201],
        ],
        "#66869e",
      );
      label("DRIVE", 584, 197);
      for (const [x, y] of [
        [14, 14],
        [632, 14],
        [14, 267],
        [632, 267],
      ]) {
        line(
          [
            [x, y + 5],
            [x + 10, y + 5],
          ],
          "#34516c",
        );
        line(
          [
            [x + 5, y],
            [x + 5, y + 10],
          ],
          "#34516c",
        );
      }
    }
    render();
    const obs = new ResizeObserver(render);
    obs.observe(cv);
    const animate =
      s.valve &&
      s.metrics.flow &&
      !matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = animate ? window.setInterval(render, 100) : undefined;
    return () => {
      obs.disconnect();
      window.clearInterval(timer);
    };
  }, [s]);
  return (
    <canvas
      ref={ref}
      className="diagram"
      role="img"
      aria-label={
        "Station elevation. Valve " +
        (s.valve ? "open" : "closed") +
        ", bucket position " +
        (s.slot === null ? "unknown" : s.slot + 1)
      }
    />
  );
}
