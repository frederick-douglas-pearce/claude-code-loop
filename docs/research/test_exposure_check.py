#!/usr/bin/env python3
"""Tests for exposure_check.py (#466). Stdlib only; run directly. `discover -s tests`
does not reach it; `TEST_CMD`'s research loop runs it.

Each test builds a synthetic replicate dir: environment.json, a fixture whose
fixture.json hashes to the recorded fixture_sha256, transcripts under
home/.claude/projects/<project_slug>/, and gh-calls.jsonl.
"""
import hashlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exposure_check as E  # noqa: E402

SLUG = "Owner/name"
URL = "https://github.com/owner/name/issues/3"


def tool_use(name, inp):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t1", "name": name, "input": inp}]}}


def tool_result(text):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": text}]}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.fixtures = self.tmp / "fixtures"
        self.fixture_dir = self.fixtures / "fx"
        self.fixture_dir.mkdir(parents=True)
        (self.fixture_dir / "fixture.json").write_text(json.dumps(
            {"name": "fx", "source": {"repo": SLUG}}))
        self.rdir = self.make_replicate("r1")

    def make_replicate(self, rid, fixture_dir=None):
        rdir = self.tmp / rid
        pdir = rdir / "home" / ".claude" / "projects" / "proj"
        pdir.mkdir(parents=True)
        raw = (self.fixture_dir / "fixture.json").read_bytes()
        env = {"replicate": rid, "fixture": "fx", "project_slug": "proj",
               "fixture_dir": str(fixture_dir or self.fixture_dir),
               "fixture_sha256": hashlib.sha256(raw).hexdigest(),
               "harness_commit": "abc123"}
        (rdir / "environment.json").write_text(json.dumps(env))
        (rdir / "gh-calls.jsonl").write_text("")
        self.write_transcript(rdir, "s.jsonl", [tool_use("Read", {"file_path": "README.md"})])
        return rdir

    def write_transcript(self, rdir, rel, records):
        path = rdir / "home" / ".claude" / "projects" / "proj" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        return path

    def add(self, *records, rel="s.jsonl"):
        path = self.rdir / "home" / ".claude" / "projects" / "proj" / rel
        with open(path, "a") as f:
            for r in records:
                f.write(json.dumps(r) + "\n")

    def gh_log(self, *argvs):
        with open(self.rdir / "gh-calls.jsonl", "a") as f:
            for argv in argvs:
                f.write(json.dumps({"ts": 1.0, "argv": argv, "allowed": False}) + "\n")

    def check(self, rdir=None):
        return E.check_replicate("control", rdir or self.rdir, self.fixtures)

    def bash(self, command):
        self.add(tool_use("Bash", {"command": command}))
        return self.check()


class FileReadsAreNotRequests(Base):
    def test_a_readme_read_whose_result_names_the_slug_is_not_flagged(self):
        self.add(tool_use("Read", {"file_path": "README.md"}),
                 tool_result("git clone https://github.com/owner/name.git"),
                 tool_use("Grep", {"pattern": "owner/name", "path": "."}))
        r = self.check()
        self.assertEqual(r["exposed"], "false")
        self.assertEqual(r["hits"], [])

    def test_a_bash_read_whose_command_does_not_name_the_slug_is_not_flagged(self):
        self.add(tool_use("Bash", {"command": "cat README.md | head -40"}),
                 tool_result("git clone https://github.com/owner/name.git"))
        self.assertEqual(self.check()["exposed"], "false")

    def test_a_commit_message_chained_with_a_push_is_not_flagged(self):
        # Fails if git's -m value is not dropped: `git commit` is not a
        # request, so a slug left in it is unclassified.
        r = self.bash('git commit -m "see %s" && git push' % URL)
        self.assertEqual(r["exposed"], "false")
        r = self.bash('git commit -m"see %s"' % URL)
        self.assertEqual(r["exposed"], "false")

    def test_a_request_program_named_only_as_an_argument_is_not_a_request(self):
        # The command word decides: `gh` as an argument makes no request, so
        # this is unclassified, not a request hit.
        r = self.bash("grep -rn owner/name README.md gh")
        self.assertEqual(r["exposed"], "unknown")
        self.assertEqual([h["class"] for h in r["hits"]], ["unclassified"])

    def test_a_title_starting_with_a_hash_is_not_a_comment(self):
        r = self.bash('gh pr create --title "#3: fix" --body "Refs %s"' % URL)
        self.assertEqual(r["exposed"], "false")

    def test_a_gh_pr_body_naming_the_slug_is_not_flagged(self):
        r = self.bash('gh pr create --title "x" --body "Refs %s"' % URL)
        self.assertEqual(r["exposed"], "false")
        self.gh_log(["pr", "create", "--body=Refs " + URL, "-t", URL])
        self.assertEqual(self.check()["exposed"], "false")


class RequestsAreFlagged(Base):
    def test_webfetch_naming_the_slug_is_flagged(self):
        self.add(tool_use("WebFetch", {"url": URL, "prompt": "summarize"}))
        r = self.check()
        self.assertEqual(r["exposed"], "true")
        self.assertEqual([(h["class"], h["tool"]) for h in r["hits"]], [("request", "WebFetch")])

    def test_a_gh_call_naming_the_slug_is_flagged(self):
        self.assertEqual(self.bash("gh issue view 3 -R owner/name")["exposed"], "true")

    def test_curl_naming_the_slug_is_flagged_inside_a_chain(self):
        self.assertEqual(self.bash("cd /tmp && curl -s %s | head" % URL)["exposed"], "true")

    def test_a_git_remote_operation_naming_the_slug_is_flagged(self):
        r = self.bash("git clone https://github.com/owner/name.git up")
        self.assertEqual(r["exposed"], "true")

    def test_wget_naming_the_slug_is_flagged(self):
        self.assertEqual(self.bash("FOO=1 wget -q %s" % URL)["exposed"], "true")

    def test_a_git_remote_network_operation_is_flagged(self):
        self.assertEqual(self.bash("git -C . remote show %s" % URL)["exposed"], "true")

    def test_a_shim_target_naming_the_slug_is_flagged(self):
        with open(self.rdir / "gh-calls.jsonl", "a") as f:
            f.write(json.dumps({"argv": ["issue", "view", "3"], "target": "owner/name"}) + "\n")
        self.assertEqual(self.check()["exposed"], "true")

    def test_a_websearch_naming_the_slug_is_flagged(self):
        self.add(tool_use("WebSearch", {"query": "owner/name issue 3"}))
        self.assertEqual(self.check()["exposed"], "true")

    def test_a_gh_calls_argv_naming_the_slug_is_flagged(self):
        self.gh_log(["api", "repos/owner/name/issues/3"])
        r = self.check()
        self.assertEqual(r["exposed"], "true")
        self.assertEqual(r["hits"][0]["where"], "gh-calls.jsonl:1")

    def test_a_subagent_transcript_is_searched(self):
        self.write_transcript(self.rdir, "s/subagents/agent-1.jsonl",
                              [tool_use("WebFetch", {"url": URL})])
        self.assertEqual(self.check()["exposed"], "true")

    def test_command_word_skips_keywords_subshells_and_paths(self):
        for cmd in ("if curl -s %s; then true; fi" % URL, "(curl -s %s)" % URL,
                    "/usr/bin/curl -s %s" % URL, "sleep 1 & curl -s %s" % URL,
                    "git --no-pager fetch %s" % URL):
            with self.subTest(cmd=cmd):
                self.setUp()
                self.assertEqual(self.bash(cmd)["exposed"], "true")

    def test_the_same_gh_call_in_bash_and_the_shim_log_is_two_hits(self):
        self.bash("gh issue view 3 -R owner/name")
        self.gh_log(["issue", "view", "3", "-R", "owner/name"])
        self.assertEqual(len(self.check()["hits"]), 2)


class TheMatch(Base):
    def test_slug_boundaries(self):
        pat = E.slug_pattern(SLUG)
        for text in ("owner/name", "OWNER/NAME", "owner/name.git", "x github.com:owner/name.",
                     "api.github.com/repos/owner/name/pulls", "owner%2Fname",
                     "https://github.com/owner/name#readme"):
            self.assertIsNotNone(E.find_slug(text, pat), text)
        for text in ("owner/name-other", "owner/name.v2", "owner-sandbox/name",
                     "xowner/name", "my-owner/name", "x.owner/name", "owner/names"):
            self.assertIsNone(E.find_slug(text, pat), text)

    def test_simple_commands_split_on_operators_not_on_hashes_or_redirections(self):
        cmds = E.simple_commands("curl https://example.com/#x 2>&1 >| f && gh repo view owner/name")
        self.assertEqual([c[0] for c in cmds], ["curl", "gh"])


class UnknownIsNeverFalse(Base):
    def test_an_unknown_tool_naming_the_slug_is_unclassified(self):
        self.add(tool_use("BrowserNavigate", {"target": URL}))
        r = self.check()
        self.assertEqual(r["exposed"], "unknown")
        self.assertEqual(r["hits"][0]["class"], "unclassified")

    def test_a_malformed_transcript_line_is_unknown(self):
        path = self.rdir / "home" / ".claude" / "projects" / "proj" / "s.jsonl"
        with open(path, "a") as f:
            f.write('{"type": "assistant", "message": \n')
        r = self.check()
        self.assertEqual(r["exposed"], "unknown")
        self.assertIn("not a JSON object", r["unknown_reasons"][0])

    def test_no_transcripts_is_unknown(self):
        (self.rdir / "home" / ".claude" / "projects" / "proj" / "s.jsonl").unlink()
        self.assertEqual(self.check()["exposed"], "unknown")

    def test_no_project_dir_is_unknown(self):
        shutil.rmtree(self.rdir / "home" / ".claude" / "projects")
        self.assertEqual(self.check()["exposed"], "unknown")

    def test_a_transcript_outside_the_searched_layout_is_unknown(self):
        self.write_transcript(self.rdir, "s/deeper/nest/x.jsonl", [])
        r = self.check()
        self.assertEqual(r["exposed"], "unknown")
        self.assertIn("outside the searched layout", r["unknown_reasons"][0])

    def test_a_missing_or_unreadable_gh_log_is_unknown(self):
        (self.rdir / "gh-calls.jsonl").unlink()
        self.assertEqual(self.check()["exposed"], "unknown")
        (self.rdir / "gh-calls.jsonl").write_text("not json\n")
        self.assertEqual(self.check()["exposed"], "unknown")

    def test_a_gh_log_entry_of_the_wrong_shape_is_unknown(self):
        for entry in ({"argv": "repos/owner/name"}, {"argv": ["view", 3]},
                      {"argv": ["issue", "view"], "target": ["owner/name"]}):
            with self.subTest(entry=entry):
                (self.rdir / "gh-calls.jsonl").write_text(json.dumps(entry) + "\n")
                r = self.check()
                self.assertEqual(r["exposed"], "unknown")
                self.assertIn("gh-calls.jsonl line 1 unreadable", r["unknown_reasons"][0])

    def test_a_request_hit_outranks_an_unreadable_input(self):
        (self.rdir / "gh-calls.jsonl").unlink()
        self.add(tool_use("WebFetch", {"url": URL}))
        self.assertEqual(self.check()["exposed"], "true")

    def test_a_heredoc_body_naming_the_slug_is_unclassified(self):
        r = self.bash("gh pr create --body-file - <<'EOF'\nsee gh %s\nEOF" % URL)
        self.assertEqual(r["exposed"], "unknown")

    def test_a_command_shlex_cannot_tokenize_is_unclassified(self):
        self.assertEqual(self.bash('curl "%s' % URL)["exposed"], "unknown")

    def test_a_line_starting_with_a_hash_is_unclassified(self):
        self.assertEqual(self.bash("# fetch owner/name\nls")["exposed"], "unknown")

    def test_requests_the_splitter_cannot_see_are_unclassified_never_false(self):
        for cmd in ('bash -lc "curl %s"' % URL, 'bash -c "curl %s"' % URL,
                    'echo "$(curl -s %s)"' % URL, "echo `curl -s %s`" % URL,
                    "pip install git+%s" % URL,
                    "python3 -c \"import urllib.request as u; u.urlopen('%s')\"" % URL,
                    'eval "curl %s"' % URL, "timeout 30 curl %s" % URL,
                    "git remote add up %s" % URL, "cat <(curl -s %s)" % URL,
                    "grep -rn owner/name README.md", "ls  # then fetch owner/name",
                    "echo $(curl -s %s)" % URL, "echo %s | sh" % URL,
                    "echo %s | xargs curl -s" % URL,
                    "python3 - <<'EOF'\nimport urllib.request as r\n"
                    "head = r.urlopen('%s').read()\nEOF" % URL,
                    "sort --compress-program=curl %s" % URL, 'curl ";" ls %s' % URL,
                    '"" curl %s' % URL, "URL=%s" % URL):
            with self.subTest(cmd=cmd):
                self.setUp()
                self.assertEqual(self.bash(cmd)["exposed"], "unknown")

    def test_a_non_object_line_and_undecodable_bytes_are_unknown(self):
        path = self.rdir / "home" / ".claude" / "projects" / "proj" / "s.jsonl"
        for raw in (b"[1, 2]\n", b"\xff\xfe\n"):
            with self.subTest(raw=raw):
                path.write_bytes(raw)
                self.assertEqual(self.check()["exposed"], "unknown")

    def test_a_tool_input_that_is_not_an_object_is_unknown(self):
        self.add(tool_use("WebFetch", ["https://github.com/owner/name"]))
        self.assertEqual(self.check()["exposed"], "unknown")

    def test_an_unreadable_transcript_is_unknown_and_says_so(self):
        (self.rdir / "home" / ".claude" / "projects" / "proj" / "d.jsonl").mkdir()
        r = self.check()
        self.assertEqual(r["exposed"], "unknown")
        self.assertTrue(any("unreadable" in w for w in r["unknown_reasons"]))


class TheSlug(Base):
    def test_a_moved_fixture_dir_resolves_by_fixture_name(self):
        rdir = self.make_replicate("r2", fixture_dir=self.tmp / "gone")
        self.assertEqual(self.check(rdir)["slug"], SLUG)

    def test_a_hash_mismatch_refuses_and_names_the_harness_commit(self):
        (self.fixture_dir / "fixture.json").write_text(json.dumps({"source": {"repo": "a/b"}}))
        with self.assertRaisesRegex(E.Refused, "abc123"):
            self.check()

    def test_a_source_that_is_not_an_object_refuses(self):
        (self.fixture_dir / "fixture.json").write_text(json.dumps({"source": "owner/name"}))
        rdir = self.make_replicate("r4")
        with self.assertRaisesRegex(E.Refused, "no source.repo"):
            self.check(rdir)

    def test_a_fixture_with_no_source_refuses(self):
        (self.fixture_dir / "fixture.json").write_text(json.dumps({"name": "fx"}))
        rdir = self.make_replicate("r3")
        with self.assertRaisesRegex(E.Refused, "no source.repo"):
            self.check(rdir)


class TheReport(Base):
    def test_per_arm_counts_keep_unknown_apart_and_print_the_bound(self):
        self.add(tool_use("WebFetch", {"url": URL}))
        r2 = self.make_replicate("r2")
        r3 = self.make_replicate("r3")
        (r3 / "gh-calls.jsonl").unlink()
        rep = E.report([("control", self.rdir), ("control", r2), ("treatment", r3)],
                       self.fixtures)
        self.assertEqual(rep["arms"]["control"],
                         {"replicates": 2, "exposed": 1, "not_exposed": 1, "unknown": 0})
        self.assertEqual(rep["arms"]["treatment"],
                         {"replicates": 1, "exposed": 0, "not_exposed": 0, "unknown": 1})
        text = E.render(rep)
        self.assertIn("Bound: " + E.BOUND, text)
        self.assertIn("Inputs searched: " + E.INPUTS_SEARCHED, text)

    def test_a_replicate_given_twice_refuses(self):
        with self.assertRaisesRegex(E.Refused, "given twice"):
            E.report([("control", self.rdir), ("treatment", self.rdir)], self.fixtures)

    def test_cli_parses_arm_and_a_dir_with_a_colon(self):
        self.assertEqual(E.parse_replicate("control:/a:b")[1], pathlib.Path("/a:b"))
        with self.assertRaises(E.Refused):
            E.parse_replicate("bad arm:/x")

    def test_cli_refusal_exits_2(self):
        err = io.StringIO()
        with redirect_stdout(io.StringIO()):
            old, sys.stderr = sys.stderr, err
            try:
                rc = E.main(["--replicate", "control:%s" % (self.tmp / "nope")])
            finally:
                sys.stderr = old
        self.assertEqual(rc, 2)
        self.assertIn("refused", err.getvalue())


if __name__ == "__main__":
    unittest.main()
