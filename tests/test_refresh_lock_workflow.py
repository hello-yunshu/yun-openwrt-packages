import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class RefreshLockWorkflowContract(unittest.TestCase):
    """The refresh-locks commit must include every file --write updates.

    update_source_lock.py --write rewrites both metadata/source-lock.json and
    the generated top-level src.lock. Leaving src.lock unstaged made the push
    retry's rebase fail with "You have unstaged changes" whenever main moved
    concurrently, blocking a pending release from entering the feed.
    """

    def test_refresh_lock_commit_stages_and_checks_src_lock(self):
        workflow = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
        self.assertIn(
            "git diff --quiet -- metadata/source-lock.json metadata/mainstream-support.json src.lock",
            workflow,
        )
        self.assertIn(
            "git add metadata/source-lock.json metadata/mainstream-support.json src.lock",
            workflow,
        )
        self.assertIn("git rebase -q --autostash origin/main", workflow)

    def test_pm_staging_includes_loopback_endpoint_data_files(self):
        workflow = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
        self.assertIn(
            "package/performance-manager-loopback-endpoint/files",
            workflow,
        )
        self.assertIn(
            "package/performance-manager-loopback-endpoint/files/usr/sbin/performance-manager-loopback-endpoint",
            workflow,
        )
        self.assertIn(
            "package/performance-manager-loopback-endpoint/files/usr/libexec/performance-manager-loopback/pm_companion_agent.py",
            workflow,
        )
        self.assertIn(
            "test ! -e package/performance-manager-loopback-endpoint/Makefile",
            workflow,
        )


if __name__ == "__main__":
    unittest.main()