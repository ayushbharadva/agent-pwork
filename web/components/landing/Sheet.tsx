import type { ReactNode } from "react";

/** A paper that is folded in three, like a letter in an envelope. */
export function Folded({ className, parts }: { className: string; parts: ReactNode[] }) {
  return (
    <div className={`sheet ${className}`}>
      {parts.map((part, at) => (
        <div className={`fold f${at + 1}`} key={at}>{part}</div>
      ))}
    </div>
  );
}

function Line({ name, value, hit, was }: { name: string; value: string; hit?: boolean; was?: string }) {
  return <p className={hit ? "line hit" : "line"}><span>{name}</span>{was && <s className="was">{was}</s>}<b>{value}</b></p>;
}

/** One of the two made-up motor papers. The same line is at the same place on both. */
export function Policy({ old, className = "", children }: { old?: boolean; className?: string; children?: ReactNode }) {
  return (
    <Folded
      className={`policy ${old ? "old" : "now"} ${className}`}
      parts={[
        <>
          <p className="firm">Suraksha Motor Insurance</p>
          <p className="kind">{old ? "Last year's policy" : "Renewal notice"}</p>
          <Line name="Policy number" value="MH-4471" />
        </>,
        <>
          <Line name="Vehicle value" value="₹4,50,000" />
          <Line name="Premium" value={old ? "₹7,800" : "₹9,200"} was={old ? undefined : "₹7,800"} hit />
          <Line name="No-claim discount" value={old ? "20%" : "Not applied"} was={old ? undefined : "20%"} hit />
        </>,
        <>
          <Line name="Policy holder" value="R. Mehta" />
          <p className="small">Questions? help@suraksha-motor.example<br />Sample paper. All details are made up.</p>
          {children}
        </>,
      ]}
    />
  );
}

/** The envelope from behind: the open flap with its printed inside, and the pocket in front of the letter. */
export function Envelope({ children }: { children?: ReactNode }) {
  return (
    <div className="envelope">
      <i className="flap" />
      <i className="inside" />
      {children}
      <i className="pocket" />
      <i className="seam" />
    </div>
  );
}
