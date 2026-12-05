"""Select the profile that was used to compile this particular data pack."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil


@contextmanager
def profile_scope(data, tid, copy_to_games):
    # Both game.py and android_profile.py honour these variables. The host
    # subprocess and in-process APK metadata must see the same build profile.
    keys = ("DM_GAMES_DIR", "DM_GAMES_FIRST")
    before = {k: os.environ.get(k) for k in keys}
    copied = None
    try:
        root = Path(data).resolve() / "profile"
        if (root / tid / "game.tsv").is_file():
            os.environ["DM_GAMES_DIR"] = str(root)
            os.environ["DM_GAMES_FIRST"] = "1"
        else:
            # Older packs did not include the profile. Preserve upstream fallback.
            copied = copy_to_games(tid)
        yield
    finally:
        for key, value in before.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if copied:
            shutil.rmtree(copied, ignore_errors=True)


def host_error_detail(stderr, stdout):
    # The final CalledProcessError line hides the actual header/compiler failure.
    sections = [s.strip() for s in (stderr, stdout) if s and s.strip()]
    if not sections:
        return "no output"
    output = "\n".join(sections)
    if len(output) <= 4000:
        return output
    return output[:2200] + "\n...\n" + output[-1700:]
