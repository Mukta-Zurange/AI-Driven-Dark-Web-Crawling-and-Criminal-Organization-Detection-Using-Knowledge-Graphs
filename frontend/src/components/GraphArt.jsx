// Decorative knowledge graph: domains (circles) joined by shared identifiers (squares).
const domains = [[70,80],[160,50],[330,90],[360,200],[300,300],[130,290],[50,200],[210,335]];
const ids = [[150,165],[280,195]];
const edges = [
  [0,"i0"],[1,"i0"],[6,"i0"],[5,"i0"],
  [2,"i1"],[3,"i1"],[4,"i1"],[7,"i1"],
  ["i0","i1"],
];
const pos = (k) => (typeof k === "string" ? ids[+k.slice(1)] : domains[k]);

export default function GraphArt() {
  return (
    <svg className="graph" viewBox="0 0 420 370" role="img"
         aria-label="Illustration of domains linked through shared identifiers">
      {edges.map(([a, b], i) => {
        const [x1, y1] = pos(a), [x2, y2] = pos(b);
        const link = a === "i0" && b === "i1";
        return (
          <line key={i} x1={x1} y1={y1} x2={x2} y2={y2}
                className={link ? "edge edge-link" : "edge"} style={{ "--i": i }} />
        );
      })}
      {domains.map(([x, y], i) => <circle key={i} cx={x} cy={y} r="7" className="node" />)}
      {ids.map(([x, y], i) => (
        <rect key={i} x={x - 9} y={y - 9} width="18" height="18" rx="3" className="hub" />
      ))}
    </svg>
  );
}
