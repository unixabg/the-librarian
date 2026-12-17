# Contributing

Thank you for helping. The project's rules are short:

1. **Keep the core thin.** Python standard library only inside `librarian/`. New capabilities should be
   separate services reached over HTTP, or optional imports that fail gracefully.
2. **Every answer must keep its trail.** Changes may not remove provenance, citations or checks.
3. **Test without hardware.** `python3 -m unittest` must pass with no model, no Kiwix and no network.
   Add a test for each behaviour you change.
4. **Measure on small machines.** If a change affects speed or memory, report numbers from a 4 GB device.
5. **Content needs rights.** Only add importers or sample content for public-domain or openly licensed
   material, and record the license in the provenance header.

Good first contributions: importers for other public-domain collections, better retrieval for
questions phrased unlike the source text, a reviewer tool for `var/to-review/`, translations of the page,
and test reports from real hardware.
