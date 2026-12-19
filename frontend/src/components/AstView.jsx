import { useEffect, useRef, useState } from "react";

const ROW_HEIGHT = 58;
const BOX_HEIGHT = 28;
const GAP = 14;
const MAX_NODES = 400;

const boxWidth = (label) => label.length * 7.3 + 22;

/** Place a parent above the middle of its children; returns flat lists to draw. */
function layout(root) {
  const nodes = [];
  const edges = [];
  let depthMax = 0;

  function place(node, left, depth) {
    depthMax = Math.max(depthMax, depth);
    const width = boxWidth(node.label);
    let cursor = left;
    const children = node.children.map((child) => {
      const placed = place(child, cursor, depth + 1);
      cursor = placed.right + GAP;
      return placed;
    });
    const span = children.length ? cursor - GAP - left : 0;
    if (span < width) {                          // a wide parent needs its children centred
      const shift = (width - span) / 2;
      children.forEach((child) => child.move(shift));
    }
    const own = { label: node.label, width, y: depth * ROW_HEIGHT, x: left + Math.max(width, span) / 2 };
    nodes.push(own);
    children.forEach((child) => edges.push([own, child.own]));
    return {
      own,
      right: left + Math.max(width, span),
      move(shift) { own.x += shift; children.forEach((child) => child.move(shift)); },
    };
  }

  const { right } = place(root, 0, 0);
  return { nodes, edges, width: right, height: depthMax * ROW_HEIGHT + BOX_HEIGHT };
}

const countNodes = (node) => 1 + node.children.reduce((sum, child) => sum + countNodes(child), 0);

function Tree({ root }) {
  const { nodes, edges, width, height } = layout(root);
  const svg = useRef(null);
  useEffect(() => {                              // start a wide tree with its root in view
    const view = svg.current.parentElement;
    view.scrollLeft = nodes.at(-1).x - view.clientWidth / 2;
  }, [root]);
  return (
    <svg ref={svg} width={width + 4} height={height + 4} viewBox={`-2 -2 ${width + 4} ${height + 4}`} role="img" aria-label={`Syntax tree of ${root.label}`}>
      {edges.map(([from, to], index) => <line key={index} x1={from.x} y1={from.y + BOX_HEIGHT} x2={to.x} y2={to.y} />)}
      {nodes.map((node, index) => (
        <g key={index}>
          <rect x={node.x - node.width / 2} y={node.y} width={node.width} height={BOX_HEIGHT} rx="6" />
          <text x={node.x} y={node.y + BOX_HEIGHT / 2}>{node.label}</text>
        </g>
      ))}
    </svg>
  );
}

/** A list of statements beside the syntax tree of the selected one. */
export default function AstView({ statements, onLine }) {
  const [selected, setSelected] = useState(0);
  if (statements.length === 0) return <p className="empty">The program has no statements.</p>;
  const root = statements[Math.min(selected, statements.length - 1)];
  return (
    <div className="ast">
      <ul>{statements.map((node, index) => (
        <li key={index}>
          <button aria-pressed={node === root} onClick={() => setSelected(index)} onPointerEnter={() => onLine(node.line)}>
            <span>{node.line}</span> {node.label}{node.children[0]?.label.startsWith("object") && node.children[0].label.slice(7)}
          </button>
        </li>
      ))}</ul>
      <div className="tree">{countNodes(root) > MAX_NODES ? <p className="empty">This tree is too large to draw.</p> : <Tree root={root} />}</div>
    </div>
  );
}
