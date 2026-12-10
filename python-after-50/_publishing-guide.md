# Python After 50 — publishing guide

Release one lesson per week. Keep the live site on the existing Quarto publication workflow. For each release:

1. Add a new lesson `episode-NN.qmd` (stage, learning outcomes, prerequisites, plain-language explanation, tested example, independent exercise, solution, AI tutor prompt, recap).
2. Add a matching notebook under `notebooks/` with clear instructions and saved outputs where useful. Run every code example in a clean Python environment before proposing publication. Never present illustrative or generated output as execution.
3. Update the course index with a link and the next planned topic. Avoid dates until a release schedule is approved.
4. Check links, mobile readability, and Quarto rendering. Open a draft pull request before merging to main.
5. Use practical examples suitable for adult learners without stereotyping them. Explain new terminology when introduced; avoid patronising language. Encourage AI-assisted understanding with independent verification.
6. Do not automatically consume video-generation credits. Use the opening Reel and selected short demonstrations as optional supplements; include accessible captions/transcripts. Prefer a stable video host or embedded player to large video binaries in this repository.

Keep earlier lessons available. Correct errors transparently. Never post private photographs, voice recordings, or other personal assets without confirming that they are cleared for public publication.
