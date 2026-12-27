import contextlib
import importlib.util
import io
import json
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "shared/skills/application-cost/scripts/update_cost.py"
)
spec = importlib.util.spec_from_file_location("update_cost", SCRIPT)
update_cost = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update_cost)

MILLION = 1_000_000


class UpdateCostTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.repo = self.home / "git/app"
        self.repo.mkdir(parents=True)
        self.git("init", "-q")
        self.claude = self.home / "projects"
        self.claude.mkdir()
        self.database = self.home / "opencode.db"
        self.csv = self.repo / "docs/application/cost_usage.csv"
        self.md = self.repo / "docs/application/cost.md"

    def git(self, *args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "-C", str(self.repo), *identity, *args], check=True,
                       capture_output=True)

    def message(self, identifier, cwd=None, model="claude-opus-5-5", month="2026-12",
                one_hour=0, speed="standard", **usage):
        counts = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0,
                  "cache_read_input_tokens": 0, **usage}
        counts["cache_creation"] = {"ephemeral_1h_input_tokens": one_hour}
        counts["speed"] = speed
        return json.dumps({
            "type": "assistant", "cwd": str(cwd or self.repo),
            "timestamp": f"{month}-10T12:00:00.000Z",
            "message": {"id": identifier, "model": model, "usage": counts},
        })

    def transcript(self, name, *lines):
        path = self.claude / "proj" / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n")
        return path

    def opencode(self, *messages):
        connection = sqlite3.connect(self.database)
        connection.execute("CREATE TABLE session (id, directory)")
        connection.execute("CREATE TABLE message (id, session_id, time_created, data)")
        for index, (directory, cost) in enumerate(messages):
            data = {"role": "assistant", "providerID": "go", "modelID": "deep", "cost": cost,
                    "tokens": {"input": 10, "output": 5, "reasoning": 2,
                               "cache": {"write": 0, "read": 7}}}
            connection.execute("INSERT INTO session VALUES (?, ?)", (f"s{index}", str(directory)))
            connection.execute("INSERT INTO message VALUES (?, ?, ?, ?)",
                               (f"m{index}", f"s{index}", 1797000000000, json.dumps(data)))
        connection.commit()
        connection.close()

    def run_update(self, directory=None):
        self.stderr = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(self.stderr):
            return update_cost.main([
                "--dir", str(directory or self.repo), "--home", str(self.home),
                "--claude-dir", str(self.claude), "--opencode-db", str(self.database),
            ])

    def rows(self, path=None):
        return update_cost.load_usage(path or self.csv)

    def total(self, column):
        return sum(row[column] for row in self.rows().values())

    def test_counts_each_response_once_and_includes_subagents(self):
        line = self.message("msg_1", output_tokens=10)
        self.transcript("s1", line, line)
        self.transcript("s1/subagents/agent-1", self.message("msg_2", output_tokens=5))
        self.assertEqual(self.run_update(), 0)
        self.assertEqual(self.total("mensagens"), 2)
        self.assertEqual(self.total("output"), 15)
        self.assertEqual({key[1] for key in self.rows()}, {"s1"})

    def test_prices_each_cache_duration(self):
        self.transcript("s1", self.message(
            "msg_1", cache_creation_input_tokens=2 * MILLION, one_hour=MILLION))
        self.run_update()
        # Opus 5.5: 1M at US$ 5 (5 min) + 1M at US$ 8 (1 h)
        self.assertIn("**US$ 13,00**", self.md.read_text())

    def test_haiku_long_prompt_uses_the_higher_price(self):
        haiku = "claude-haiku-5-5"
        self.transcript(
            "s1",
            self.message("msg_1", model=haiku, input_tokens=100_000),
            self.message("msg_2", model=haiku, input_tokens=1, cache_read_input_tokens=100_000),
        )
        self.run_update()
        costs = {
            key[4]: update_cost.row_cost(key, row, update_cost.load_prices(update_cost.PRICES_FILE))[0]
            for key, row in self.rows().items()
        }
        self.assertAlmostEqual(costs["padrao"], 0.01)
        self.assertAlmostEqual(costs["longa"], 0.005 + 0.0000005)

    def test_long_prompt_falls_back_to_the_only_price(self):
        self.transcript("s1", self.message("msg_1", input_tokens=MILLION))
        self.run_update()
        self.assertIn("**US$ 4,00**", self.md.read_text())

    def test_unknown_model_is_reported_as_unpriced(self):
        self.transcript("s1", self.message("msg_1", model="claude-novo-9", input_tokens=9))
        self.run_update()
        self.assertIn("**sem preço**", self.md.read_text())
        self.assertIn("Total incompleto", self.md.read_text())

    def test_fast_mode_without_price_does_not_use_the_standard_one(self):
        prices = update_cost.load_prices(update_cost.PRICES_FILE)
        self.assertIsNone(update_cost.find_price(prices, "claude-sonnet-5-5", "rapida", "2026-12"))
        self.assertEqual(
            update_cost.find_price(prices, "claude-opus-5-5", "rapida", "2026-12")["input"], 8)

    def test_price_follows_the_month(self):
        prices = {("m", "padrao"): [{"vigente_desde": "", "input": 1},
                                    {"vigente_desde": "2026-12", "input": 2}]}
        self.assertEqual(update_cost.find_price(prices, "m", "padrao", "2026-11")["input"], 1)
        self.assertEqual(update_cost.find_price(prices, "m", "padrao", "2026-12")["input"], 2)

    def test_second_run_changes_nothing_and_deleted_source_is_kept(self):
        path = self.transcript("s1", self.message("msg_1", output_tokens=10))
        self.opencode((self.repo, 0.1))
        self.run_update()
        first = self.csv.read_text()
        self.run_update()
        self.assertEqual(self.csv.read_text(), first)
        path.unlink()
        self.run_update()
        self.assertEqual(self.csv.read_text(), first)

    def test_growing_session_replaces_its_row(self):
        first = self.message("msg_1", output_tokens=10)
        self.transcript("s1", first)
        self.run_update()
        self.transcript("s1", first, self.message("msg_2", output_tokens=10))
        self.run_update()
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.total("output"), 20)

    def test_removed_worktrees_count_and_similar_names_do_not(self):
        self.transcript("s1", self.message("msg_1", self.home / "orca/workspaces/app/issue-1"))
        self.transcript("s2", self.message("msg_2", self.repo / ".worktrees/old"))
        self.transcript("s3", self.message("msg_3", self.home / "git/app-2"))
        self.transcript("s4", self.message("msg_4", self.home / "orca/workspaces/app-2/x"))
        self.opencode((self.home / ".herdr/worktrees/app/x", 0.5), (self.home / "git/app-2", 9))
        self.run_update()
        self.assertEqual({key[1] for key in self.rows()}, {"s1", "s2", "s0"})

    def test_other_repository_inside_the_project_is_not_counted(self):
        nested = self.repo / "vendor/lib"
        nested.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(nested)], check=True)
        self.transcript("s1", self.message("msg_1"))
        self.transcript("s2", self.message("msg_2", nested))
        self.run_update()
        self.assertEqual({key[1] for key in self.rows()}, {"s1"})

    def test_running_from_a_worktree_sees_every_session(self):
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        tree = self.home / "elsewhere/tree"
        self.git("worktree", "add", "-q", str(tree))
        self.transcript("s1", self.message("msg_1"))
        self.transcript("s2", self.message("msg_2", tree))
        self.assertEqual(self.run_update(tree), 0)
        written = tree / "docs/application/cost_usage.csv"
        self.assertEqual({key[1] for key in self.rows(written)}, {"s1", "s2"})
        self.assertFalse(self.csv.exists())

    def test_opencode_uses_its_own_cost(self):
        self.opencode((self.repo, 1.25))
        self.run_update()
        self.assertIn("**US$ 1,25**", self.md.read_text())
        self.assertEqual(self.total("reasoning"), 2)

    def test_repeated_key_after_merge_keeps_the_fullest_row(self):
        self.transcript("s1", self.message("msg_1", output_tokens=10))
        self.run_update()
        header, row = self.csv.read_text().splitlines()
        fuller = row.replace(",padrao,1,0,10,", ",padrao,3,0,30,")
        self.assertNotEqual(fuller, row)
        self.csv.write_text("\n".join([header, fuller, row]) + "\n")
        self.run_update()
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.total("output"), 30)

    def test_conflict_marker_stops_without_touching_files(self):
        self.transcript("s1", self.message("msg_1"))
        self.run_update()
        broken = self.csv.read_text() + "<<<<<<< HEAD\n"
        self.csv.write_text(broken)
        report = self.md.read_text()
        self.assertEqual(self.run_update(), 1)
        self.assertEqual(self.csv.read_text(), broken)
        self.assertEqual(self.md.read_text(), report)
        self.assertIn("linha 3", self.stderr.getvalue())

    def test_truncated_line_is_a_warning(self):
        self.transcript("s1", self.message("msg_1"), '{"cwd": "/x", "usage"')
        self.assertEqual(self.run_update(), 0)
        self.assertIn("1 linha(s) ilegível(is)", self.md.read_text())

    def test_unreadable_opencode_database_is_a_warning(self):
        self.transcript("s1", self.message("msg_1"))
        self.database.write_text("isto não é um banco de dados" * 50)
        self.assertEqual(self.run_update(), 0)
        self.assertIn("OpenCode: o banco não pôde ser lido", self.md.read_text())

    def test_nothing_found_is_an_error(self):
        shutil.rmtree(self.claude)
        self.assertEqual(self.run_update(), 1)
        self.assertFalse(self.md.exists())


if __name__ == "__main__":
    unittest.main()
