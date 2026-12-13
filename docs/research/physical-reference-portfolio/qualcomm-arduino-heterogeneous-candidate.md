# Issue #855 — optional heterogeneous evaluation screening

Public source review 2026-12-13. Arduino UNO Q documentation identifies QRB2210 running Debian and STM32U585 running Arduino on Zephyr, with a Bridge between processors. RB3 Gen 2 documentation describes QCS6490/QCS5430 kit variants for Linux/edge inference. These are vendor descriptions, not measurements. Compare with existing i.MX8MP HET and Linux HOST candidates in master-bom.csv (blob 85fa6c7a1810d376859b1f58b50ef5b18b2b76e3).

| Candidate | Proposed purpose | Unresolved admission |
|---|---|---|
| Existing Linux HOST | CPU-only package/recipient baseline | exact available host and resources |
| i.MX8MP EVK | heterogeneous reference | exact SKU, BSP, native core, isolation and provider |
| UNO Q | Linux/MCU benign exchange, optional alternate HET candidate | exact SKU/RAM, board revision, kernel/Zephyr core and Bridge versions, MCU build/debug access, electrical/interface limits, independent measurement |
| RB3 Gen 2 | optional accelerator comparison only | exact QCS6490/QCS5430 variant, image, toolchain, accelerator runtime, operators/fallback, redistribution and energy evidence |

References: https://docs.arduino.cc/hardware/uno-q/ ; https://docs.arduino.cc/tutorials/uno-q/debian-guide/ ; https://www.qualcomm.com/developer/hardware/rb3-gen-2-development-kit ; https://docs.qualcomm.com/bundle/publicresource/topics/80-70015-253/ . Pin exact artifacts and power/thermal/accessory limits before selection. No board acquired. Keep platform interfaces vendor-neutral, CPU-only fallback and advisory authority. Reuse #887/#889/#831 campaigns and original benign fixtures; no new normative profile.

Qualcomm ambassador public page describes possible developer-product access; does not establish a grant, title, loan rights or unconditional free hardware. Source https://www.qualcomm.com/developer/qualcomm-ambassador-program . Full agreement and individual eligibility unverified. Review proposed deliverables/cadence, truthful editorial independence and negative results, sponsorship disclosure, IP/feedback, confidentiality, exclusivity, branding, liability, termination and governing law. Require documented title/return terms, independent reviewer access, permitted lab use and publication; written coverage of shipping, import VAT/customs, accessories, return, travel, subscriptions and services. Any compensation, tax, employment/conflicts and ability to perform are private owner checks. No application, contact, account, licence acceptance or personal expense. Decision: HOLD, not a refusal of a real offer; no arrangement admitted. Actual board execution NOT RUN.
