"use strict";
(() => {
  const scene = document.getElementById("vehicle-scene");
  const caption = document.getElementById("topology-caption");
  const captions = {
    distributed: "Existing distributed ECUs; optional adapters and evidence exchange.",
    zonal: "Zone controllers and optional host. ZARC adoption is conceptual; no live telemetry.",
    central: "Central heterogeneous compute and external cloud. AI remains advisory; no direct physical authority."
  };
  document.querySelectorAll("[data-topology-button]").forEach(button => {
    button.addEventListener("click", () => {
      scene.dataset.topology = button.dataset.topologyButton;
      document.querySelectorAll("[data-topology-button]").forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      caption.textContent = captions[button.dataset.topologyButton];
    });
  });
  const toggle = document.getElementById("zarc-toggle");
  toggle.addEventListener("click", () => {
    const on = scene.dataset.zarc !== "on";
    scene.dataset.zarc = on ? "on" : "off";
    toggle.setAttribute("aria-pressed", String(on));
    toggle.textContent = "ZARC option: " + (on ? "on" : "off");
  });
  const motion = document.getElementById("motion-toggle");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    motion.disabled = true;
    motion.textContent = "Reduced motion active";
  } else {
    motion.addEventListener("click", () => {
      const paused = scene.dataset.paused !== "true";
      scene.dataset.paused = String(paused);
      motion.setAttribute("aria-pressed", String(paused));
      motion.textContent = paused ? "Resume animation" : "Pause animation";
    });
  }
  const $ = id => document.getElementById(id);
  const number = id => Math.max(0, Math.min(1e12, Number($(id).value) || 0));
  const currency = new Intl.NumberFormat("en", {style: "currency", currency: "EUR", maximumFractionDigits: 0});
  function update() {
    const base = number("baseline-cost"), adoption = number("adoption-cost");
    const rate = Math.min(60, number("reduction"));
    const assisted = base * (1 - rate / 100) + adoption;
    const net = base - assisted;
    $("reduction-label").textContent = rate + "%";
    $("net-cost").textContent = currency.format(net);
    $("net-percent").textContent = base ? (net / base * 100).toFixed(1) + "% of baseline" : "No positive baseline";
    $("net-cost").closest(".result").dataset.negative = String(net < 0);
    $("baseline-label").textContent = currency.format(base);
    $("assisted-label").textContent = currency.format(assisted);
    const gross = base * rate / 100, subtotal = base - gross;
    $("gross-label").textContent = currency.format(gross);
    $("adopt-label").textContent = currency.format(adoption);
    const scale = 150 / Math.max(1, base, assisted);
    const y = value => 176 - value * scale;
    const rect = (id, low, high) => {
      $(id).setAttribute("y", y(high));
      $(id).setAttribute("height", Math.max(0, (high - low) * scale));
    };
    rect("wf-base", 0, base);
    rect("wf-gross", subtotal, base);
    rect("wf-adopt", subtotal, assisted);
    rect("wf-net", 0, assisted);
    [[1,78,116,base],[2,178,216,subtotal],[3,278,316,assisted]].forEach(([i,x1,x2,v]) =>
      $("wf-link-"+i).setAttribute("d", "M"+x1+" "+y(v)+"H"+x2));
    $("waterfall-title").textContent = "Illustrative waterfall: baseline " + currency.format(base) +
      ", gross benefit " + currency.format(gross) + ", adoption " + currency.format(adoption) +
      ", assisted " + currency.format(assisted);
  }
  ["baseline-cost", "adoption-cost", "reduction"].forEach(id => $(id).addEventListener("input", update));
  update();
})();
