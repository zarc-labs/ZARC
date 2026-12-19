# Portable review-value representation

This profile is for authoring examples and independent semantic test vectors, not a mandatory application wire format. A value document contains exactly format: oaif.value/2.0.0, value, and either type (a primitive or local named type) or member (property/event/stream). A member applies both referenced type and direct member range. For operations/actions use the declared input/output/feedback type; validating a value says nothing about authorization, lifecycle or delivery.

| Semantic type | Review representation |
| --- | --- |
| bool | JSON boolean |
| unit | null (the sole empty value) |
| int/uint | quoted canonical decimal integer within exact primitive bounds |
| decimal | quoted canonical finite decimal, no redundant zeros |
| rational | quoted canonical integer or reduced n/d, positive denominator > 1 for fractions |
| float16/32/64, bfloat16 | quoted lowercase fixed-width hexadecimal IEEE-style bit pattern, most significant digit first; finite positive zero/subnormal/normal values permitted, negative nonzero permitted; nonfinite and negative zero rejected |
| scalar alias | base review representation plus declared range |
| text | UTF-8 string constrained by byte length |
| bytes | even-length lowercase hexadecimal octets |
| record | closed object with required fields present; absence distinct from nullable null |
| enum | declared symbol string; integer code belongs to a separately defined binding |
| union | object containing exactly tag (variant name) and value, including null for unit variant |
| array/sequence | list within exact or maximum length |
| map | object with bounded entry count and UTF-8 byte length per key |
| nullable | null or referenced value |
| tensor | object with shape (dimension integers) and data (flat ordered list of element review values); layout follows declared row/column major; opaque layout is unsupported by this checker |

Float bit patterns are interpreted mathematically as exact binary rationals before applying ranges. For example float32 41a00000 is 20. This avoids host floating-point rounding in reference value checks. It is not a binary wire/endianness mapping. Non-floating numeric review strings are limited to 80 characters by the reference checker. Numeric values are strings even for 64-bit integers; structural sizes remain safely bounded JSON integers. Reference input size/nesting/node limits apply; a valid high-volume payload might exceed the authoring tool's file limit and needs a target-specific checker. An actual runtime binding must define payload encoding, buffers, errors, transport semantics, interoperability evidence and limits separately.

Run `python -m oaif value examples/temperature.yaml examples/values/temperature.json` or `python -m oaif value examples/structured_data.yaml examples/values/structured.json`. This is a semantic sample check, not runtime conformance.

External types require an independently admitted checker for the pinned external schema and encoded representation. The core sample value command deliberately refuses such values, even if the opaque byte count would fit. Structural contract validation is not external semantic validation.

## Optional portable review payload

An offline envelope has exactly the keys format (constant oaif.review-payload/2.0.0), contract (exact id, version and canonical SHA-256), and document (one validated oaif.value/2.0.0 document). Encode as the candidate's canonical UTF-8 JSON, maximum 1 MiB, without a trailing newline; duplicate keys, mismatched pins, noncanonical bytes and invalid values are refused. The existing value rules apply, including decimal strings for integers, exact rational tokens, bit-pattern floats, explicit null, union tags and bounded tensor shape/data. The envelope never expresses runtime authentication, command authority, delivery or timing; it is only a portable review artifact. Use payload-pack and payload-unpack in the reference CLI.
