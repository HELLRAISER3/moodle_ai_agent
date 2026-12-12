// Thin outline icons (1.5px stroke) in the same spirit as the SHARD wireframe artwork.
// Built with createElementNS, never from strings of markup.
const NS = "http://www.w3.org/2000/svg";

const PATHS = {
  menu: "M4 7h16M4 12h16M4 17h10",
  plus: "M12 5v14M5 12h14",
  sliders: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6",
  close: "M6 6l12 12M18 6L6 18",
  edit: "M12 20h9M16.5 3.5a2.1 2.1 0 013 3L7 19l-4 1 1-4 12.5-12.5z",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  send: "M12 19V5M5 12l7-7 7 7",
  arrow: "M7 17L17 7M8 7h9v9",
  check: "M5 12.5l4.5 4.5L19 7",
  back: "M15 5l-7 7 7 7",
  next: "M9 5l7 7-7 7",
  file: "M6 3h8l4 4v14H6zM14 3v4h4M9 13h6M9 17h6",
  clock: "M12 7v5l3 2M12 21a9 9 0 100-18 9 9 0 000 18z",
  external: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  restore: "M3 12a9 9 0 109-9 9 9 0 00-6.4 2.6L3 8M3 3v5h5",
};

export function icon(name, size = 18) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.5");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(NS, "path");
  path.setAttribute("d", PATHS[name]);
  svg.append(path);
  return svg;
}

// The SHARD gem drawing itself line by line (see .gem-loader in the stylesheet).
const GEM_LINES = [
  [9.2, 474.5, 259.5, 9.8], [535.9, 498.3, 466.3, 91.1], [533.2, 501.9, 254.9, 154.8],
  [11.6, 473.2, 251.2, 155.4], [9.7, 475.2, 191.2, 761.3], [422, 762, 192, 762],
  [253.4, 154.6, 261.6, 13.6], [423.3, 761.8, 535.8, 498.7], [465.9, 90.9, 259.9, 9.1],
];

export function gemLoader() {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "-20 -20 585 811");
  svg.setAttribute("class", "gem-loader");
  svg.setAttribute("aria-hidden", "true");
  GEM_LINES.forEach(([x1, y1, x2, y2], index) => {
    const line = document.createElementNS(NS, "line");
    for (const [name, value] of Object.entries({ x1, y1, x2, y2, pathLength: 1 })) line.setAttribute(name, value);
    line.style.animationDelay = `${index * 0.09}s`;
    svg.append(line);
  });
  return svg;
}
