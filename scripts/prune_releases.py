"""Keep the three most recently published GitHub releases. Preserve source tags and drafts."""
import json
import subprocess
import sys

def obsolete(releases):
    published = [r for r in releases if not r["draft"] and r.get("published_at")]
    published.sort(key=lambda r: (r["published_at"], r["id"]), reverse=True)
    return [r["tag_name"] for r in published[3:]]

def main(repo):
    pages = json.loads(subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"], text=True))
    for tag in obsolete([r for page in pages for r in page]):
        print(f"Deleting old release {tag}", flush=True)
        subprocess.run(["gh", "release", "delete", tag, "--repo", repo, "--yes"], check=True)

if __name__ == "__main__":
    main(sys.argv[1])
