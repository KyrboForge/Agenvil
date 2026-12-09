import unittest
from ci_platforms import FULL, LINUX, REGISTRY, choose

class MatrixPolicyTest(unittest.TestCase):
    def test_docs_and_manual(self):
        self.assertEqual(LINUX, choose("pull_request", ["README.md", "docs/foo.md"]))
        self.assertEqual(FULL, choose("workflow_dispatch", ["README.md"]))
        self.assertEqual(FULL, choose("pull_request", []))

    def test_queue_and_unknown_changes(self):
        self.assertEqual(LINUX, choose("merge_group", ["src/install/fsops.rs"]))
        for path in ["src/frontmatter.rs", "src/install/fsops.rs", ".github/workflows/ci.yml", "build.rs", "docs/example.rs"]:
            self.assertEqual(FULL, choose("pull_request", [path]))

    def test_reviewed_dependency_update(self):
        old_manifest = {"dependencies": {"serde": {"version": "1.0.1", "features": ["derive"]}}}
        new_manifest = {"dependencies": {"serde": {"version": "1.0.2", "features": ["derive"]}}}
        old = {"version": 4, "package": [{"name": "serde", "version": "1.0.1", "source": REGISTRY, "checksum": "a"}]}
        new = {"version": 4, "package": [{"name": "serde", "version": "1.0.2", "source": REGISTRY, "checksum": "b"}]}
        self.assertEqual(LINUX, choose("pull_request", ["Cargo.toml", "Cargo.lock"], (old_manifest,new_manifest),(old,new)))
        new["package"][0]["dependencies"] = ["libc"]
        self.assertEqual(FULL, choose("pull_request", ["Cargo.lock"], (old_manifest,new_manifest),(old,new)))
        self.assertEqual(FULL, choose("pull_request", ["Cargo.lock"]))

    def test_manifest_feature_change_falls_back(self):
        a = {"dependencies": {"serde": {"version": "1.0.1", "features": ["derive"]}}}
        b = {"dependencies": {"serde": {"version": "1.0.2", "features": ["std"]}}}
        lock = {"version": 4, "package": []}
        self.assertEqual(FULL, choose("pull_request", ["Cargo.toml","Cargo.lock"], (a,b), (lock,lock)))

if __name__ == "__main__":
    unittest.main()
