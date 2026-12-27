/** The first letters of the insurer, on one of four calm colours. The same name always gets the same colour. */
export function Avatar({ name, big }: { name: string; big?: boolean }) {
  const letters = name.split(/[\s_.-]+/).slice(0, 2).map((word) => word[0]?.toUpperCase()).join("");
  const tone = [...name].reduce((sum, letter) => sum + letter.charCodeAt(0), 0) % 4;
  return <span className={`avatar tone${tone}${big ? " big" : ""}`} aria-hidden="true">{letters}</span>;
}
