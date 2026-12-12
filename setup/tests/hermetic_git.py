"""Run git in tests without the developer's global/system config, signing or excludes."""
import os
from pathlib import Path
import subprocess

# Inherited repository selectors would redirect git away from the temporary tree.
_REPOSITORY_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                         "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE",
                         "GIT_CONFIG", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS")


def git_env(root):
    """Environment for git and for tools that call git, isolated under ``root``."""
    env = {key: value for key, value in os.environ.items() if key not in _REPOSITORY_VARIABLES}
    env.update({
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        # ~/.config/git/ignore and other XDG files are not covered by GIT_CONFIG_GLOBAL.
        "HOME": str(root),
        "XDG_CONFIG_HOME": str(Path(root) / ".config"),
        # Never discover a repository above the temporary root (for example, TMPDIR in a checkout).
        "GIT_CEILING_DIRECTORIES": str(Path(root).parent),
        "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.com",
    })
    return env


def git(repo, *args, root=None):
    """Run git in ``repo``; ``-c commit.gpgsign=false`` also covers git older than 2.32."""
    return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
                          cwd=repo, env=git_env(root or repo), check=True,
                          capture_output=True, text=True)
