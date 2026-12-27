/** Two letters: last year's behind, the new one in front with the line that changed. */
export function Sheets() {
  const lines = [30, 40, 62, 72, 82];
  return (
    <svg className="sheets" viewBox="0 0 150 124" aria-hidden="true">
      <g transform="rotate(-8 60 62)">
        <rect x="22" y="14" width="74" height="98" rx="5" />
        {lines.map((y) => <path key={y} d={`M32 ${y}h${y === 40 || y === 82 ? 34 : 54}`} />)}
      </g>
      <g transform="rotate(5 92 62)" className="front">
        <rect x="56" y="12" width="74" height="98" rx="5" />
        <rect className="mark" x="62" y="46" width="62" height="13" rx="3" />
        {[28, 38, 52, 72, 82, 92].map((y) => <path key={y} d={`M67 ${y}h${y === 38 || y === 92 ? 30 : 52}`} />)}
      </g>
    </svg>
  );
}
