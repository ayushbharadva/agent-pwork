"use client";

import { useEffect } from "react";

/** The header takes the colour of the part that is under it. */
export function Fields() {
  useEffect(() => {
    const root = document.documentElement;
    const parts = document.querySelectorAll<HTMLElement>(".landing [data-field]");
    function look() {
      const here = [...parts].findLast((each) => each.getBoundingClientRect().top + ("late" in each.dataset ? innerWidth * 0.09 : 0) <= 66);
      root.dataset.field = here?.dataset.field ?? "sky";
      root.toggleAttribute("data-clear", !here || here.matches(".journey"));
    }
    look();
    const journey = new MutationObserver(look); // it changes its colour while you scroll inside it
    journey.observe(document.querySelector(".journey")!, { attributeFilter: ["data-field"] });
    addEventListener("scroll", look, { passive: true });
    return () => (removeEventListener("scroll", look), journey.disconnect(), void delete root.dataset.field, root.removeAttribute("data-clear"));
  }, []);
  return null;
}
