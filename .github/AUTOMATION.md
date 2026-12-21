# Profile Automation & Maintenance

This repository includes three GitHub Actions workflows under `.github/workflows/` designed with least-privilege permissions and zero extra personal secrets required:

1. **`snake.yml` (`Generate Contribution Snake`)**
   - Uses `Platane/snk/svg-only@v3` with the built-in `${{ secrets.GITHUB_TOKEN }}`.
   - Generates dark and light contribution snake animations at:
     - `assets/snake/github-contribution-grid-snake-dark.svg`
     - `assets/snake/github-contribution-grid-snake.svg`
   - Runs daily (`30 0 * * *` UTC) and supports manual runs via `workflow_dispatch`.

2. **`update-analytics.yml` (`Update GitHub Analytics Cards`)**
   - Runs `.github/scripts/generate_analytics.py` using Python 3.12 stdlib and `${{ secrets.GITHUB_TOKEN }}`.
   - Updates `assets/generated/overview-dashboard.svg`, `contribution-activity.svg`, `repo-analytics.svg`, and `coding-metrics.svg`.
   - Runs daily (`0 1 * * *` UTC) and supports manual runs via `workflow_dispatch`.

3. **`validate-profile.yml` (`Validate Profile README & Assets`)**
   - Runs `.github/scripts/validate_readme.py --check-external` on changes to `README.md`, `assets/**`, or `.github/scripts/**`.
   - Validates XML well-formedness of all SVGs, checks for disallowed `<script>`/`<iframe>` tags, verifies local asset paths, and checks external links.

## Repository Settings Required

In your GitHub repository under **Settings → Actions → General → Workflow permissions**, ensure **"Read and write permissions"** is enabled so `snake.yml` and `update-analytics.yml` can commit updated SVGs back to `main` (automated commits include `[skip ci]` to prevent recursive workflow triggers).
