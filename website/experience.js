/* Profile and adoption interactions. Vehicle rendering is separate. */
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  document.querySelectorAll("[data-profile-filter]").forEach(button => button.addEventListener("click", () => {
    const filter = button.dataset.profileFilter;
    document.querySelectorAll("[data-profile-filter]").forEach(b => b.setAttribute("aria-pressed", String(b === button)));
    document.querySelectorAll("[data-profile-group]").forEach(group => {
      group.hidden = filter !== "all" && group.dataset.profileGroup !== filter;
    });
  }));
  document.querySelectorAll(".profile").forEach(card => card.addEventListener("toggle", () => {
    if (card.open) document.querySelectorAll(".profile[open]").forEach(other => { if (other !== card) other.open = false; });
  }));
  const adoption = $("adoption-explorer");
  const modes = {
    reference:["Reference stack","Evaluate the applicable reference configuration; no automatic qualification."],
    selective:["ZARC components","Compose selected ZARC components alongside the existing stack; admission is configuration-specific."],
    exchange:["Offline exchange","Keep the product stack and exchange scoped engineering evidence; no vehicle runtime required."]
  };
  document.querySelectorAll("[data-adoption]").forEach(button => button.addEventListener("click", () => {
    const mode = button.dataset.adoption;
    adoption.dataset.mode = mode;
    $("adoption-label").textContent = modes[mode][0];
    $("adoption-caption").textContent = modes[mode][1];
    document.querySelectorAll("[data-adoption]").forEach(b=>b.setAttribute("aria-pressed",String(b===button)));
  }));
})();
