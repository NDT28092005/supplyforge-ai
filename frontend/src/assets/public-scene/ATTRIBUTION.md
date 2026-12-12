# Public-scene asset provenance

This directory contains the source assets for the decorative public Home scene only. They are generic logistics props; they do not contain, represent, or connect to tenant, CSV, model, SHAP, authentication, or customer data.

## Approved composition

Use at most one of each source asset in release one: one shipping container, one pallet, and one crate. The scene may re-use the same loaded geometry through instancing only after a separate measured performance review. It must not fetch any of these files at runtime from Poly Pizza: the reviewed local copy is bundled by Angular.

| Local file | Purpose | Original author | Source page | Direct source at retrieval | Licence | Verified geometry | Local size | SHA-256 |
| --- | --- | --- | --- | --- | --- | ---: | ---: | --- |
| `source/quaternius-pallet.glb` | cargo/pallet cue | Quaternius | <https://poly.pizza/m/MwOFAOgOhg> | <https://static.poly.pizza/64412a34-1bc1-40d4-905e-2064ffacda87.glb> | [CC0 1.0 / Public Domain](https://creativecommons.org/publicdomain/zero/1.0/) | 240 triangles, 1 primitive; one embedded 512×512 PNG | 25,140 B | `5f4d74d00ad2a8eb5dbd887d645a794b7e8cecc280335215a274844fee75d383` |
| `source/quaternius-shipping-container.glb` | warehouse/logistics structure | Quaternius | <https://poly.pizza/m/dQXRtm5GbO> | <https://static.poly.pizza/e56c8efb-940f-4150-9bf8-d468c0165116.glb> | [CC0 1.0 / Public Domain](https://creativecommons.org/publicdomain/zero/1.0/) | 1,336 triangles, 2 primitives; no embedded image | 57,020 B | `b7e0f6c5775e060ee163a001a155d3dcc978c268edb155a5d6d831e0222a0b97` |
| `source/quaternius-crate.glb` | shipment/decision-object cue | Quaternius | <https://poly.pizza/m/SfJtdV8GDr> | <https://static.poly.pizza/f3d1cf3a-cb48-4204-8cb3-0e43cd5780ee.glb> | [CC0 1.0 / Public Domain](https://creativecommons.org/publicdomain/zero/1.0/) | 2,502 triangles, 2 primitives; no embedded image | 131,500 B | `782913d4b9e5aebd896e5281254fffa9f80422f7780dbef7bd683a98d3b32d98` |

Retrieved and verified on **2026-12-12**. Poly Pizza’s respective public pages identified all three assets as published by Quaternius under **CC0 1.0**, and reported the same triangle counts as the local GLB inspection.

CC0 does not require attribution. This record is retained for supply-chain traceability and respectful source credit. If the source licence or local checksum changes, stop the release and repeat asset review before replacing a file.

## Acceptance result

The approved single-instance composition is 4,078 triangles and five primitives/draw calls before any final scene material consolidation. Its source transfer is 213,660 bytes (about 209 KiB), well below the current 3 MB model-and-texture budget. This does not waive the final production-build and device performance checks.

## Release constraints

- Do not replace source assets with remote URLs, a Sketchfab embed, or a user-uploaded model.
- Do not use more than one model copy in release one without updating this record and re-measuring draw calls and triangles.
- Create any compressed/optimised derivative under `optimized/`, retain this immutable source copy, and add the derivative’s tool version, output checksum, triangle count, draw calls, texture dimensions, and byte size to this file.
- Do not encode business data, copied dashboards, text labels, or claims in the model or its texture.
