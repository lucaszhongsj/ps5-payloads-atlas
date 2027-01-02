"""Contract checks for the split catalogue and site workflows."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE_WORKFLOW = ROOT / ".github" / "workflows" / "ps5-payloads-atlas.yml"
SITE_WORKFLOW = ROOT / ".github" / "workflows" / "ps5-payloads-atlas-site.yml"


def read_workflow(path):
    return path.read_text(encoding="utf-8")


def workflow_name(text):
    first = text.splitlines()[0]
    if not first.startswith("name: "):
        raise AssertionError("workflow has no top-level name")
    return first.split(": ", 1)[1]


def job_block(text, job):
    lines = text.splitlines()
    try:
        start = lines.index(f"  {job}:")
    except ValueError:
        raise AssertionError(f"workflow has no {job} job")
    block = []
    for line in lines[start + 1:]:
        if re.fullmatch(r"  [A-Za-z0-9_-]+:\s*", line):
            break
        block.append(line)
    return "\n".join(block)


def push_paths(text):
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line != "  push:":
            continue
        in_paths = False
        paths = []
        for entry in lines[index + 1:]:
            if entry == "    paths:":
                in_paths = True
                continue
            if not in_paths:
                continue
            match = re.fullmatch(r"      - '([^']+)'", entry)
            if match:
                paths.append(match.group(1))
            else:
                break
        return paths
    raise AssertionError("workflow has no push.paths")


def concurrency_settings(text, indent=0):
    prefix = " " * indent
    in_concurrency = False
    group = cancel = None
    for line in text.splitlines():
        if line == f"{prefix}concurrency:":
            in_concurrency = True
        elif in_concurrency and line.startswith(f"{prefix}  group: "):
            group = line.split(": ", 1)[1]
        elif in_concurrency and line.startswith(f"{prefix}  cancel-in-progress: "):
            cancel = line.split(": ", 1)[1]
        elif in_concurrency and line and not line.startswith(f"{prefix}  ") \
                and not line.startswith(f"{prefix}  #"):
            break
    return group, cancel


def matches_any(path, patterns):
    for pattern in patterns:
        if pattern.endswith("/**"):
            prefix = pattern[:-3]
            if path == prefix or path.startswith(prefix + "/"):
                return True
        elif path == pattern:
            return True
    return False


class WorkflowContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = read_workflow(CATALOGUE_WORKFLOW)
        cls.site = read_workflow(SITE_WORKFLOW)

    def test_catalogue_workflow_owns_only_catalogue_inputs(self):
        self.assertIn("  push:\n    branches: [main]\n    paths:\n", self.catalogue)
        paths = push_paths(self.catalogue)
        for expected in ("sources/manual/**", "scripts/**", ".python-version",
                         ".github/workflows/ps5-payloads-atlas.yml"):
            self.assertIn(expected, paths)
        self.assertNotIn("site/**", paths)

    def test_site_workflow_triggers_on_site_edits_and_catalogue_completion(self):
        self.assertIn("  push:\n    branches: [main]\n    paths:\n", self.site)
        paths = push_paths(self.site)
        for expected in ("site/**", "tests/test_catalog.py", "tests/test_workflows.py",
                         ".python-version", ".github/workflows/ps5-payloads-atlas-site.yml"):
            self.assertIn(expected, paths)
        self.assertNotIn("sources/manual/**", paths)
        self.assertNotIn("scripts/**", paths)
        expected_trigger = (
            "  workflow_run:\n"
            f"    workflows: ['{workflow_name(self.catalogue)}']\n"
            "    types: [completed]\n"
        )
        self.assertIn(expected_trigger, self.site)

    def test_generated_outputs_cannot_retrigger_a_workflow(self):
        generated = ("payloads.json", "payloads-cn.json", "icons.json",
                     "sources/mirror/feed.json")
        for name, text in (("catalogue", self.catalogue), ("site", self.site)):
            paths = push_paths(text)
            for generated_path in generated:
                self.assertFalse(matches_any(generated_path, paths),
                                 f"{name} workflow would retrigger on {generated_path}")

    def test_workflows_pin_main_and_read_the_python_version_file(self):
        self.assertTrue((ROOT / ".python-version").is_file())
        for text in (self.catalogue, self.site):
            self.assertIn("ref: main", text)
            self.assertIn("python-version-file: '.python-version'", text)

    def test_catalogue_workflow_builds_without_deploying_pages(self):
        for stage in ("collect", "build", "icons", "mirror"):
            self.assertIn(f"python scripts/atlas.py {stage}", self.catalogue)
        self.assertNotIn("python scripts/atlas.py site", self.catalogue)
        self.assertNotIn("actions/upload-pages-artifact", self.catalogue)
        self.assertNotIn("actions/deploy-pages", self.catalogue)
        self.assertIn("permissions:\n  contents: write\n", self.catalogue)
        self.assertNotIn("  deploy:\n", self.catalogue)

    def test_site_workflow_is_the_only_packaging_and_deploy_path(self):
        package = job_block(self.site, "package")
        self.assertRegex(package, r"(?m)^    if: .*workflow_run\.conclusion == 'success'")
        self.assertIn("python -m unittest tests.test_catalog.SitePackaging", package)
        self.assertIn("python -m unittest tests.test_workflows", package)
        self.assertIn("python scripts/atlas.py site", package)
        for stage in ("collect", "build", "icons", "mirror"):
            self.assertNotIn(f"python scripts/atlas.py {stage}", package)
        self.assertIn("actions/configure-pages@v6", package)
        self.assertIn("actions/upload-pages-artifact@v5", package)

        deploy = job_block(self.site, "deploy")
        self.assertRegex(deploy, r"(?m)^    needs: package\s*$")
        self.assertIn("actions/deploy-pages@v5", deploy)
        self.assertIn("environment:\n      name: github-pages\n", deploy)
        self.assertFalse((ROOT / ".github" / "actions").exists())
        self.assertFalse((ROOT / ".github" / "workflows" / "_deploy-pages.yml").exists())

    def test_workflows_serialize_runs_without_sharing_a_pending_queue(self):
        catalogue_group, catalogue_cancel = concurrency_settings(self.catalogue)
        package = job_block(self.site, "package")
        deploy = job_block(self.site, "deploy")
        package_group, package_cancel = concurrency_settings(package, indent=4)
        deploy_group, deploy_cancel = concurrency_settings(deploy, indent=4)
        groups = [catalogue_group, package_group, deploy_group]
        self.assertTrue(all(groups))
        self.assertEqual(len(set(groups)), len(groups))
        self.assertIsNone(re.search(r"(?m)^concurrency:", self.site))
        for cancel in (catalogue_cancel, package_cancel, deploy_cancel):
            self.assertEqual(cancel, "false")


if __name__ == "__main__":
    unittest.main()
