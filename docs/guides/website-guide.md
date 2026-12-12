# Website operations

The public portal at <https://zarc-labs.github.io/ZARC/> is a deterministic static site generated from the controlled registers. It has no server-side runtime, external fonts, analytics, trackers or remote scripts. The locally vendored Three.js renderer is distributed under its MIT notice.

## Authority

The active requirements revision under `docs/requirements/5.0.0/` governs every requirement, clause, need and verification identity published by the portal. The draft architecture under `docs/architecture/5.0.0/` supplies capability, component, interface, view, ADR and risk content. Generated pages must not be edited by hand.

The build refuses to run unless:

- `docs/verify_requirements_5.py` passes;
- an approved revision matches its published tag; a pending revision is displayed as pending;
- the register contains the expected 380 requirements and 46 clauses;
- architecture allocation covers the register exactly, and the expected views, ADRs and risks are present.

## Build

Use a full checkout with the published tags and Python 3.10+.

```sh
python -m engineering.tooling.publication.build_requirements_site --output build/requirements-site
python -m engineering.tooling.publication.verify_site build/requirements-site
python -m http.server 8760 --bind 127.0.0.1 --directory build/requirements-site
```

The output directory must be empty. The build contains no clock value; the same commit and registers produce the same pages.

## Generator layout

| Path | Purpose |
| --- | --- |
| `src/engineering/tooling/publication/build_requirements_site.py` | CLI; verifies the baseline, then delegates to the generator |
| `src/website/data.py` | Reads registers and architecture files; asserts catalog invariants |
| `src/website/layout.py` | Page shell, navigation, metadata, footer, shared components |
| `src/website/overview_pages.py` | Home, audience start, industry, ecosystem, evolution, roadmap, requirements, needs, clauses, glossary |
| `src/website/architecture_pages.py` | Architecture, decisions, conceptual demonstration, transparency |
| `src/website/project_pages.py` | Commercial, partners, participate, documentation, design, QA, release, German, 404 |
| `src/website/build.py` | Orchestrates pages, record pages, downloads, views, sitemap and assets |
| `src/website/engineering_evidence.py` | Projects exact-checkout candidate engineering evidence and its limitations |
| `src/website/studio_page.py` | Generates the engineering studio page |
| `src/engineering/tooling/publication/verify_site.py` | Link, anchor, identifier, metadata, sitemap and claim checks |
| `website/style.css` | Design tokens, themes, components, responsive and print styles |
| `website/app.js` | Theme, navigation, filters, demonstration stepper and diagram zoom |

One HTML page is generated per requirement at `requirements/<ID>.html`. The explorer at `requirements.html` remains a single searchable page.

## Adding or changing content

1. Requirement and clause text is never edited in the generator. An approved amendment is a new immutable baseline and a corresponding change to the generated views.
2. Architecture content is read from the draft package. Regenerate rendered views with Mermaid before building; the Mermaid source remains normative.
3. Narrative pages may be edited in the page modules under `src/website/`. Keep statements consistent with the project status: requirements approval is pending; architecture is draft; candidate implementation exists; product acceptance has not run; no sponsor is confirmed.
4. Cite external context with a publisher, title, date and URL from `data.py`. Never imply that a cited organisation endorses ZARC.
5. Do not load remote scripts, fonts, images or analytics. Use locally vendored reviewed dependencies and system fonts.

## Publishing

The smoke test builds and verifies the portal but does not deploy it. A separate maintainer-triggered workflow, `publish-engineering-portal.yml`, builds the exact main revision with published tags, runs the existing site verifier and uploads only the generated static site. The deployment job is gated on successful build and verification, the main branch and the `github-pages` environment. It does not publish on pull requests or automatically after a merge.

Configure Settings → Pages → Source to GitHub Actions before dispatching the workflow. Review the exact revision and publication rights before dispatch, and verify the resulting public URL and sitemap after deployment. Manual build and verified artifact upload remain alternatives. A successful build or deployment does not establish product acceptance.

## Search discovery

The site generates canonical URLs, descriptive metadata, social preview metadata, language alternates and a sitemap. Submit `https://zarc-labs.github.io/ZARC/sitemap.xml` through a verified Google Search Console or Bing Webmaster Tools property. A robots file under the project path is not a host-root crawler policy; check the actual host-root policy. Search engines independently decide whether to crawl, index and rank the site. Keep public descriptions consistent with the controlled register and current evidence.

## Checks

`src/engineering/tooling/publication/verify_site.py` verifies:

- internal links and fragment anchors resolve;
- identifiers are unique on every page;
- language, title, description, canonical URL and content security policy are present;
- exactly one main heading and one main landmark exist; a skip link is available;
- images have alternatives and form controls have labels;
- the sitemap lists every page except the 404 page;
- the generated requirement page count matches the register;
- forbidden unfinished markers or positive certification, production-readiness and guaranteed-benefit claims are absent.

The verifier does not fetch external links, run a full WCAG audit, test a browser matrix or replace independent human review. State those limits when reporting a release.

## Claim discipline

Every public page must remain consistent with `transparency.html`. In particular:

- The active requirements decision is pending. The historical signed requirements-only release does not approve the active revision or establish product acceptance.
- Architecture decisions are recorded in a draft package. Development direction, merge, independent review and formal freeze are separate.
- Evidence plans are not results. The controlled requirements register records acceptance as NOT RUN; separately identified candidate development runs do not establish acceptance.
- Commercial figures are hypotheses with tests and falsifiers.
- No organisation is listed as a sponsor or partner without recorded publication authorisation.

## Executive automotive experience

The English landing page is rebuilt in `src/website/overview.py` with independent local `website/executive.css` and `website/executive.js` assets. The six public navigation sections summarize the proposition, complete stack, all 21 draft deployment profiles, future mobility, hypothetical economics and evidence gates. Profile identifiers are checked against ARC-030 on each build. Existing engineering deep links and the German summary remain generated for compatibility; the executive navigation links directly to the repository for detailed engineering. The single laboratory vehicle and its selectable topology and optional ZARC overlay are conceptual, not live telemetry. Motion can be paused and respects reduced-motion preferences. The scenario calculator uses user-supplied assumptions, not pilot results. Offline H0/H1 and embedded LAB/P remain separate. No approved requirements or architecture artefacts are modified.

## Architecture atlas

`src/website/architecture_sections.py` supplies ten architecture reading routes. The index retains existing anchors and all 24 controlled views. The component and interface explorers render the controlled registers, link to requirement records and each other, and remain readable without JavaScript. Explanatory HTML diagrams summarize the draft only; Mermaid sources and registers retain authority. The architecture route list is shared with the builder and sitemap. No new product or approval claims are introduced.

## Prototype plan

`prototype.html` is generated by `src/website/prototype_plan.py`. It captures the proposed DD-001–010 design work, H0 scope and cases, conditional LAB experiments, candidate hardware, proposed source layout and illustrative schedule. The H0 requirement table is generated from the active register. The page links from the main navigation, overview, roadmap and architecture atlas. It is not a design approval, purchase authorization, implementation or acceptance record.

## SDV innovation laboratory

The public landing page starts with a studio render of a supplied Nissan GT-R R35 model. Visitors can load the optimized GLB, orbit the exterior, and switch to the ZARC Architecture view. The R35 is a visual reference. The original concept sedan represents the illustrative architecture. Component selection highlights connected routes, and the topology and communication filters apply to the concept sedan.

The publishable files are `website/assets/r35/gt-r-r35.glb` and `website/assets/r35/gt-r-r35.webp`. The GLB is an optimized derivative of the user-supplied `gtr+r35.glb`, and the poster is a studio render of that source. Three.js r160 and its GLTFLoader are hosted locally with the MIT notice. The browser test checks poster-first loading, the exterior, camera controls, architecture switching and the mobile layout.
