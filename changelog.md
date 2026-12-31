# Changelog

## 2026-12-30T21:04:06-05:00 — docs: introduce PalmBenchV2 and update the ICLR 2025 README

- Announced PalmBenchV2 as a separate project in development and added desktop and mobile diagrams of the proposed workflow.
- Updated the paper byline and citation to match the ICLR proceedings. Linked the published results, evaluation data and Android profiling materials.
- Removed the installation placeholder and replaced the original figure in the README. The original image remains available in the repository.
- Validation: Checked the official ICLR metadata and PDF page references, all six local research links, both SVGs and the GitHub Markdown rendering.

## 2026-12-30T22:05:14-05:00 — feat: expose V1 question and experiment tools for local agents

- Added three JSON commands to list V1 question IDs, check a local server and repeat a first-turn request on a host, Android device or USB-connected iPhone.
- Reused device transport code and kept server selection local. The CLI reports host round-trip times and server token counts without including question text, answers or device identifiers.
- Linked the interface guide and excluded local settings, caches, model files and result folders from new Git additions. Existing datasets and evaluation scripts are unchanged.
- Validation: Seven host tests passed. Four deliberately broken variants failed their intended checks. A real CPU server ran questions 81 and 82. Device transports used simulated peers. Physical phones remain unverified.
