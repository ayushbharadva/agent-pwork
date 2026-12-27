/** Two letters: last year's behind, the new one in front with the line that changed. */
export function Sheets() {
  return (
    <svg className="sheets" viewBox="0 0 170 128" aria-hidden="true">
      <g className="back">
        <rect x="26" y="14" width="76" height="100" rx="7" />
        <path d="M37 32h54M37 43h34M37 60h54M37 71h54M37 88h40" />
      </g>
      <g className="front">
        <rect x="66" y="12" width="76" height="100" rx="7" />
        <path d="M77 30h54M77 41h30M77 75h54M77 86h54M77 97h32" />
        <rect className="mark" x="72" y="49" width="64" height="15" rx="4" />
        <path className="found" pathLength="1" d="M78 56.5h52" />
      </g>
    </svg>
  );
}
