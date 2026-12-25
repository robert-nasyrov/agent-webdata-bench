"""Apply live GitHub Pages URL, repository URL, and newsletter form endpoint across site/ and LAUNCH_PACK.md."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Finalize launch URLs for agent-webdata-bench")
    parser.add_argument("--github-user", required=True, help="GitHub username or org")
    parser.add_argument("--repo", default="agent-webdata-bench", help="GitHub repository name")
    parser.add_argument("--site-url", default="", help="Override live site URL (default: GitHub Pages)")
    parser.add_argument("--form-action", default="", help="Formspree or Buttondown POST endpoint URL")
    parser.add_argument("--run", default="results/v1-2026-12-25-clean")
    parser.add_argument("--urls", default="registry/urls_v1.yaml")
    args = parser.parse_args(argv)

    repo_url = f"https://github.com/{args.github_user}/{args.repo}"
    site_url = args.site_url.strip() or f"https://{args.github_user}.github.io/{args.repo}/"

    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "build_site.py"),
        "--run",
        args.run,
        "--urls",
        args.urls,
        "--out",
        "site",
        "--site-url",
        site_url,
        "--repo-url",
        repo_url,
    ]
    if args.form_action.strip():
        cmd.extend(["--form-action", args.form_action.strip()])
    subprocess.run(cmd, check=True)

    template_path = ROOT / "outreach" / "LAUNCH_PACK.template.md"
    out_path = ROOT / "outreach" / "LAUNCH_PACK.md"
    src = template_path.read_text(encoding="utf-8") if template_path.exists() else out_path.read_text(encoding="utf-8")
    rendered = src.replace("[INSERT_SITE_URL]", site_url).replace("[INSERT_GITHUB_URL]", repo_url)
    out_path.write_text(rendered, encoding="utf-8")

    print(f"finalized -> site_url={site_url}")
    print(f"finalized -> repo_url={repo_url}")
    print(f"updated   -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
