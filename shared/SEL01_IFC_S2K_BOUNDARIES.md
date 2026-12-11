# SEL-01B: exchange reuse boundaries

## IFC
Importer `docs/IFC_MAPPING_SPEC.md` (draft 0.1) describes IFC4 ADD2 TC1 profiles and physical/analytical identity, deterministic GlobalIds and fidelity expectations. It is **not proof of a passing executable IFC exporter**. Reuse the existing Importer specification and implementation whenever gates and licenses permit; do not insert IFC as a mandatory Core-to-GPT-9 path. IfcOpenShell remains an exchange adapter, never a Core catalog or analysis dependency. IFC4.3 requires separate review.

## S2K
Importer SAP2000 parsers and fidelity gates already exist under `src/linkoteq_importer/sap2000_*`; preserve raw records, source IDs, orientation, releases, sections, materials and unknown data. GPT-2 owns calculation/analytical semantics, Importer owns existing exchange logic, GPT-9 consumes accepted Core model with traceable exchange findings. Do not implement a second independent SAP parser in GPT-9. Classify export support as VERIFIED / PROPOSED / NOT_IMPLEMENTED from real tests, not from plan documents.

## Version pinning and rollback
Store Core schema version and commit, source file SHA, catalog version and status, mapping revision, engine version, source standard edition, author/reviewer and loss report. Never silently replace imported physical sections or material grades based on matching text. Keep old project pins and catalogs replayable; no implicit auto-upgrade.

## Supabase
Shared catalog transport is offline-first, pinned and hash-verified; no Supabase tables, keys or edge functions are required. A separate authenticated project evidence/approval workflow could store project-specific review records in the future after security and cost review; it must not be used as the source of engineering truth.
